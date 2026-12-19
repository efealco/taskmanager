import json
from unittest.mock import patch

import pytest
from django.test import Client
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.ai import tickets
from apps.ai.models import AIRequestLog, TriageRun, TriageSuggestion
from apps.ai.schemas import TaskBreakdown, TaskDraft
from apps.tasks.models import Task
from tests.factories import ProjectFactory, TaskFactory, UserFactory
from tests.fakes import api_status_error, message, text

pytestmark = pytest.mark.django_db


@pytest.fixture
def user():
    return UserFactory()


@pytest.fixture
def client_for(user):
    api = APIClient()
    api.force_authenticate(user=user)
    return api


@pytest.fixture
def project(user):
    return ProjectFactory(owner=user)


def _draft(title, deps=(), priority="medium", hours=2.0):
    return TaskDraft(
        title=title, description=f"Do {title}", priority=priority, estimate_hours=hours, depends_on=list(deps)
    )


def _breakdown(*drafts):
    return TaskBreakdown(tasks=list(drafts))


def breakdown_url(pk):
    return reverse("ai-breakdown", kwargs={"pk": pk})


class TestStatus:
    def test_status_reports_disabled_without_key(self, client_for):
        assert client_for.get("/api/ai/status/").data["enabled"] is False

    def test_status_reports_enabled_and_never_leaks_key(self, client_for, ai_client, settings):
        settings.ANTHROPIC_API_KEY = "sk-secret-value"
        response = client_for.get("/api/ai/status/")
        assert response.data["enabled"] is True
        assert "sk-secret-value" not in response.content.decode()

    def test_status_requires_auth(self):
        assert APIClient().get("/api/ai/status/").status_code == status.HTTP_401_UNAUTHORIZED


class TestUnconfigured:
    def test_breakdown_returns_503_without_key(self, client_for, project):
        response = client_for.post(breakdown_url(project.pk), {"goal": "Ship the reporting feature soon"})
        assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        assert response.data["code"] == "ai_unavailable"
        assert "ANTHROPIC_API_KEY" in response.data["detail"]

    def test_summary_ticket_returns_503_without_key(self, client_for, project):
        url = reverse("ai-summary-ticket", kwargs={"pk": project.pk})
        assert client_for.post(url).status_code == status.HTTP_503_SERVICE_UNAVAILABLE

    def test_triage_create_returns_503_without_key(self, client_for, project):
        url = reverse("ai-triage", kwargs={"pk": project.pk})
        assert client_for.post(url).status_code == status.HTTP_503_SERVICE_UNAVAILABLE

    def test_stream_returns_503_without_key(self, user, project):
        ticket = tickets.issue(user.pk, project.pk)
        url = reverse("ai-summary-stream", kwargs={"pk": project.pk})
        response = APIClient().get(url, {"ticket": ticket})
        assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE


class TestBreakdown:
    def test_returns_preview_and_logs_usage(self, client_for, project, ai_client):
        ai_client.messages.parse_queue.append(
            message(
                [],
                parsed=_breakdown(
                    _draft("Design schema"), _draft("Build API", deps=[0, 0, 9, 1]), _draft("Write tests", deps=[1])
                ),
                input_tokens=321,
                output_tokens=123,
            )
        )
        response = client_for.post(breakdown_url(project.pk), {"goal": "Ship the reporting feature soon"})
        assert response.status_code == status.HTTP_200_OK
        titles = [t["title"] for t in response.data["tasks"]]
        assert titles == ["Design schema", "Build API", "Write tests"]
        # Out-of-range and self-referencing dependency indexes are dropped; duplicates collapse.
        assert response.data["tasks"][1]["depends_on"] == [0]
        call = ai_client.messages.calls[-1][1]
        assert call["output_config"] == {"effort": "medium"}
        assert "temperature" not in call and "thinking" not in call
        log = AIRequestLog.objects.get()
        assert (log.feature, log.outcome, log.input_tokens, log.output_tokens) == ("breakdown", "ok", 321, 123)
        assert log.project == project

    def test_refusal_maps_to_422(self, client_for, project, ai_client):
        ai_client.messages.parse_queue.append(message([], stop_reason="refusal"))
        response = client_for.post(breakdown_url(project.pk), {"goal": "Ship the reporting feature soon"})
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        assert response.data["code"] == "ai_refusal"
        assert AIRequestLog.objects.get().outcome == "refusal"

    def test_truncation_maps_to_422(self, client_for, project, ai_client):
        ai_client.messages.parse_queue.append(message([], stop_reason="max_tokens"))
        response = client_for.post(breakdown_url(project.pk), {"goal": "Ship the reporting feature soon"})
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        assert response.data["code"] == "ai_truncated"

    def test_missing_parsed_output_is_bad_output(self, client_for, project, ai_client):
        ai_client.messages.parse_queue.append(message([text("oops")], parsed=None))
        response = client_for.post(breakdown_url(project.pk), {"goal": "Ship the reporting feature soon"})
        assert response.status_code == status.HTTP_502_BAD_GATEWAY
        assert response.data["code"] == "ai_bad_output"

    def test_rate_limit_maps_to_429(self, client_for, project, ai_client):
        ai_client.messages.raise_on_call = api_status_error(429)
        response = client_for.post(breakdown_url(project.pk), {"goal": "Ship the reporting feature soon"})
        assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        assert AIRequestLog.objects.get().error_type == "RateLimitError"

    def test_validates_goal_length(self, client_for, project, ai_client):
        response = client_for.post(breakdown_url(project.pk), {"goal": "short"})
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert ai_client.messages.calls == []

    def test_non_member_gets_404(self, project, ai_client):
        stranger = APIClient()
        stranger.force_authenticate(user=UserFactory())
        response = stranger.post(breakdown_url(project.pk), {"goal": "Ship the reporting feature soon"})
        assert response.status_code == status.HTTP_404_NOT_FOUND


class TestApply:
    def test_creates_tasks_with_rendered_description(self, client_for, project, user):
        url = reverse("ai-breakdown-apply", kwargs={"pk": project.pk})
        payload = {
            "tasks": [
                {
                    "title": "Design schema",
                    "description": "Tables and indexes",
                    "priority": "high",
                    "estimate_hours": 3,
                    "depends_on": [],
                },
                {
                    "title": "Build API",
                    "description": "",
                    "priority": "medium",
                    "estimate_hours": 5.5,
                    "depends_on": [0],
                },
                {
                    "title": "Write tests",
                    "description": "",
                    "priority": "low",
                    "estimate_hours": 2,
                    "depends_on": [0, 1],
                },
            ]
        }
        response = client_for.post(url, payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED
        assert len(response.data["created"]) == 3
        build = Task.objects.get(title="Build API")
        assert build.description == "Estimate: 5.5 h\n\nDepends on: Design schema"
        assert build.created_by == user and build.status == Task.Status.TODO
        assert Task.objects.get(title="Write tests").description.endswith("Depends on: Design schema, Build API")

    def test_rejects_self_or_out_of_range_dependency(self, client_for, project):
        url = reverse("ai-breakdown-apply", kwargs={"pk": project.pk})
        payload = {
            "tasks": [
                {"title": "Only task", "description": "", "priority": "low", "estimate_hours": 1, "depends_on": [0]},
            ]
        }
        response = client_for.post(url, payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert Task.objects.count() == 0

    def test_non_member_cannot_apply(self, project):
        stranger = APIClient()
        stranger.force_authenticate(user=UserFactory())
        url = reverse("ai-breakdown-apply", kwargs={"pk": project.pk})
        payload = {"tasks": [{"title": "Sneaky", "description": "", "priority": "low", "estimate_hours": 1}]}
        assert stranger.post(url, payload, format="json").status_code == status.HTTP_404_NOT_FOUND
        assert Task.objects.count() == 0


class TestSummaryStream:
    def _ticket_url(self, project):
        return reverse("ai-summary-ticket", kwargs={"pk": project.pk})

    def _stream_url(self, project):
        return reverse("ai-summary-stream", kwargs={"pk": project.pk})

    def _events(self, response):
        body = b"".join(response.streaming_content).decode()
        events = []
        for block in body.strip().split("\n\n"):
            lines = dict(line.split(": ", 1) for line in block.splitlines())
            events.append((lines["event"], json.loads(lines["data"])))
        return events

    def test_ticket_then_stream(self, client_for, project, ai_client):
        ticket = client_for.post(self._ticket_url(project)).data
        assert ticket["expires_in"] > 0
        TaskFactory(project=project, created_by=project.owner, title="Ship login")
        ai_client.messages.stream_chunks = ["Status: ", "on track."]
        ai_client.messages.stream_final = message([text("Status: on track.")], input_tokens=40, output_tokens=9)

        response = APIClient().get(self._stream_url(project), {"ticket": ticket["ticket"]})
        assert response.status_code == status.HTTP_200_OK
        assert response["Content-Type"].startswith("text/event-stream")
        events = self._events(response)
        assert events[0] == ("delta", {"text": "Status: "})
        assert events[-1][0] == "done"
        assert events[-1][1]["usage"]["input_tokens"] == 40
        call = ai_client.messages.calls[-1][1]
        assert "Ship login" in call["messages"][0]["content"]
        assert AIRequestLog.objects.get(feature="summary").outcome == "ok"

    def test_jwt_header_is_accepted(self, client_for, project, user, ai_client):
        ai_client.messages.stream_chunks = ["ok"]
        ai_client.messages.stream_final = message([text("ok")])
        token = str(AccessToken.for_user(user))
        api = APIClient()
        api.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        response = api.get(self._stream_url(project))
        assert response.status_code == status.HTTP_200_OK
        assert self._events(response)[-1][0] == "done"

    def test_no_credentials_gets_401(self, project, ai_client):
        assert APIClient().get(self._stream_url(project)).status_code == status.HTTP_401_UNAUTHORIZED

    def test_ticket_for_other_project_is_rejected(self, user, project, ai_client):
        other = ProjectFactory(owner=user)
        ticket = tickets.issue(user.pk, other.pk)
        response = APIClient().get(self._stream_url(project), {"ticket": ticket})
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_garbage_ticket_is_rejected(self, project, ai_client):
        response = APIClient().get(self._stream_url(project), {"ticket": "not-a-ticket"})
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_expired_ticket_is_rejected(self, user, project, ai_client, settings):
        ticket = tickets.issue(user.pk, project.pk)
        settings.AI_STREAM_TICKET_MAX_AGE = -1  # any ticket is now older than the window
        response = APIClient().get(self._stream_url(project), {"ticket": ticket})
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_ticket_for_deleted_user_is_rejected(self, user, project, ai_client):
        ticket = tickets.issue(user.pk, project.pk)
        user.delete()
        assert APIClient().get(self._stream_url(project), {"ticket": ticket}).status_code == 401

    def test_non_member_ticket_gets_404(self, project, ai_client):
        stranger = UserFactory()
        ticket = tickets.issue(stranger.pk, project.pk)
        response = APIClient().get(self._stream_url(project), {"ticket": ticket})
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_upstream_error_mid_stream_emits_error_event(self, user, project, ai_client):
        ai_client.messages.stream_chunks = ["partial"]
        ai_client.messages.stream_error = api_status_error(500)
        ticket = tickets.issue(user.pk, project.pk)
        response = APIClient().get(self._stream_url(project), {"ticket": ticket})
        events = self._events(response)
        assert events[-1][0] == "error"
        assert events[-1][1]["code"] == "ai_upstream_error"

    def test_refusal_during_stream_emits_error_event(self, user, project, ai_client):
        ai_client.messages.stream_chunks = ["no"]
        ai_client.messages.stream_final = message([text("no")], stop_reason="refusal")
        ticket = tickets.issue(user.pk, project.pk)
        events = self._events(APIClient().get(self._stream_url(project), {"ticket": ticket}))
        assert events[-1] == ("error", {"code": "ai_refusal", "message": "The model declined to answer this request."})

    def test_incomplete_stream_is_logged_as_error(self, user, project, ai_client):
        ai_client.messages.stream_chunks = []
        ai_client.messages.stream_final = None
        ticket = tickets.issue(user.pk, project.pk)
        events = self._events(APIClient().get(self._stream_url(project), {"ticket": ticket}))
        assert events[-1][0] == "done"
        assert AIRequestLog.objects.get().error_type == "incomplete_stream"


class TestTriageEndpoints:
    def test_create_enqueues_after_commit(self, client_for, project, ai_client, django_capture_on_commit_callbacks):
        url = reverse("ai-triage", kwargs={"pk": project.pk})
        with patch("apps.ai.views.run_triage_task.delay") as delay:
            with django_capture_on_commit_callbacks(execute=True):
                response = client_for.post(url)
        assert response.status_code == status.HTTP_202_ACCEPTED
        run = TriageRun.objects.get()
        assert response.data["id"] == run.pk and response.data["status"] == "pending"
        delay.assert_called_once_with(run.pk)

    def test_list_and_detail_with_suggestions(self, client_for, project, user):
        run = TriageRun.objects.create(project=project, requested_by=user, status="succeeded", summary="Done")
        task = TaskFactory(project=project, created_by=user)
        TriageSuggestion.objects.create(
            run=run, task=task, field="priority", proposed_value="high", reason="Blocks release"
        )
        listing = client_for.get(reverse("ai-triage", kwargs={"pk": project.pk}))
        assert listing.status_code == status.HTTP_200_OK
        assert listing.data["results"][0]["id"] == run.pk
        detail = client_for.get(reverse("ai-triage-detail", kwargs={"pk": project.pk, "run_pk": run.pk}))
        assert detail.data["summary"] == "Done"
        assert detail.data["suggestions"][0]["task"]["title"] == task.title

    def test_suggestion_list_filters_by_decision(self, client_for, project, user):
        run = TriageRun.objects.create(project=project, requested_by=user)
        task = TaskFactory(project=project, created_by=user)
        TriageSuggestion.objects.create(run=run, task=task, field="status", proposed_value="done", reason="Shipped")
        url = reverse("ai-suggestions", kwargs={"pk": project.pk})
        assert len(client_for.get(url).data["results"]) == 1
        assert client_for.get(url, {"decision": "rejected"}).data["results"] == []
        assert len(client_for.get(url, {"decision": "all"}).data["results"]) == 1


class TestSuggestionDecisions:
    def _suggestion(self, project, user, field="priority", value="critical"):
        run = TriageRun.objects.create(project=project, requested_by=user)
        task = TaskFactory(project=project, created_by=user, priority="low")
        return TriageSuggestion.objects.create(run=run, task=task, field=field, proposed_value=value, reason="Urgent")

    def test_approve_applies_change_once(self, client_for, project, user):
        suggestion = self._suggestion(project, user)
        url = reverse("ai-suggestion-approve", kwargs={"pk": project.pk, "suggestion_pk": suggestion.pk})
        response = client_for.post(url)
        assert response.status_code == status.HTTP_200_OK
        suggestion.task.refresh_from_db()
        assert suggestion.task.priority == "critical"
        suggestion.refresh_from_db()
        assert suggestion.decision == "approved" and suggestion.decided_by == user
        assert client_for.post(url).status_code == status.HTTP_400_BAD_REQUEST

    def test_approve_due_date_is_parsed(self, client_for, project, user):
        suggestion = self._suggestion(project, user, field="due_date", value="2030-01-15")
        url = reverse("ai-suggestion-approve", kwargs={"pk": project.pk, "suggestion_pk": suggestion.pk})
        assert client_for.post(url).status_code == 200
        suggestion.task.refresh_from_db()
        assert suggestion.task.due_date.isoformat() == "2030-01-15"

    def test_reject_leaves_task_unchanged(self, client_for, project, user):
        suggestion = self._suggestion(project, user)
        url = reverse("ai-suggestion-reject", kwargs={"pk": project.pk, "suggestion_pk": suggestion.pk})
        assert client_for.post(url).status_code == 200
        suggestion.task.refresh_from_db()
        assert suggestion.task.priority == "low"
        assert TriageSuggestion.objects.get(pk=suggestion.pk).decision == "rejected"

    def test_non_member_cannot_decide(self, project, user):
        suggestion = self._suggestion(project, user)
        stranger = APIClient()
        stranger.force_authenticate(user=UserFactory())
        url = reverse("ai-suggestion-approve", kwargs={"pk": project.pk, "suggestion_pk": suggestion.pk})
        assert stranger.post(url).status_code == status.HTTP_404_NOT_FOUND


class TestTaskCreationScope:
    def test_cannot_create_task_in_project_you_do_not_belong_to(self, client_for):
        other = ProjectFactory()
        response = client_for.post(
            reverse("task-list"), {"title": "Intruder", "project": other.pk, "priority": "low", "status": "todo"}
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not Task.objects.filter(title="Intruder").exists()


class TestSchemaAndAdmin:
    def test_openapi_schema_and_docs_are_served(self):
        client = APIClient()
        assert client.get("/api/schema/").status_code == status.HTTP_200_OK
        assert client.get("/api/docs/").status_code == status.HTTP_200_OK

    def test_admin_usage_page_renders(self, django_user_model):
        admin_user = django_user_model.objects.create_superuser(
            email="admin@example.com", password="pw-12345678", username="admin"
        )
        AIRequestLog.objects.create(
            feature="breakdown",
            model="m",
            effort="medium",
            outcome="ok",
            input_tokens=10,
            output_tokens=5,
            latency_ms=12,
        )
        client = Client()
        client.force_login(admin_user)
        response = client.get("/admin/ai/airequestlog/")
        assert response.status_code == status.HTTP_200_OK
        assert b"Claude usage" in response.content
