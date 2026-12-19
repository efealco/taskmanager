import json

import anthropic
import pytest
from django.test import override_settings

from apps.ai import services
from apps.ai.exceptions import AIError, AIRefusalError, AITruncatedError, AIUnavailableError
from apps.ai.models import AIRequestLog, TriageRun, TriageSuggestion
from apps.ai.schemas import TaskBreakdown
from apps.ai.tasks import run_triage_task
from apps.ai.triage import execute_tool, run_triage
from tests.factories import ProjectFactory, TaskFactory, UserFactory
from tests.fakes import api_status_error, connection_error, message, text, tool_use

pytestmark = pytest.mark.django_db


@pytest.fixture
def project():
    return ProjectFactory(owner=UserFactory())


@pytest.fixture
def run(project):
    return TriageRun.objects.create(project=project, requested_by=project.owner)


class TestServiceMapping:
    def test_get_service_raises_when_unconfigured(self):
        with pytest.raises(AIUnavailableError):
            services.get_service()

    def test_parse_refusal_and_truncation(self, ai_client, project):
        service = services.get_service()
        ai_client.messages.parse_queue.append(message([], stop_reason="refusal"))
        with pytest.raises(AIRefusalError):
            service.parse(feature="breakdown", output_format=TaskBreakdown, max_tokens=10, messages=[])
        ai_client.messages.parse_queue.append(message([], stop_reason="max_tokens"))
        with pytest.raises(AITruncatedError):
            service.parse(feature="breakdown", output_format=TaskBreakdown, max_tokens=10, messages=[])
        assert AIRequestLog.objects.filter(outcome__in=["refusal", "truncated"]).count() == 2

    def test_sdk_errors_are_mapped(self, ai_client):
        service = services.get_service()
        cases = [
            (api_status_error(500), 502, "ai_upstream_error"),
            (connection_error(), 503, "ai_unreachable"),
        ]
        for error, expected_status, expected_code in cases:
            ai_client.messages.raise_on_call = error
            with pytest.raises(AIError) as info:
                service.create(feature="triage", max_tokens=10, messages=[])
            assert info.value.status_code == expected_status
            assert info.value.get_codes() == expected_code

    def test_map_sdk_error_fallback(self):
        mapped = services.AIService.map_sdk_error(anthropic.APIError("x", request=None, body=None))
        assert mapped.status_code == 502

    def test_logging_failure_does_not_break_call(self, ai_client, monkeypatch):
        service = services.get_service()
        ai_client.messages.create_queue.append(message([text("hi")]))

        def boom(**_kwargs):
            raise RuntimeError("db down")

        monkeypatch.setattr(AIRequestLog.objects, "create", boom)
        assert service.create(feature="triage", max_tokens=10, messages=[]).content[0].text == "hi"

    def test_usage_defaults_when_missing(self):
        from apps.ai.services import Usage

        assert Usage.from_message(object()).as_dict()["input_tokens"] == 0


class TestExecuteTool:
    def test_list_and_get_are_scoped_to_project(self, run, project):
        inside = TaskFactory(project=project, created_by=project.owner, status="todo")
        outside = TaskFactory(created_by=project.owner)
        content, error = execute_tool(run, "list_tasks", {"status": None})
        assert not error
        assert [row["id"] for row in json.loads(content)] == [inside.pk]
        content, error = execute_tool(run, "get_task", {"task_id": outside.pk})
        assert error and "No task" in content

    def test_list_filters_by_status(self, run, project):
        TaskFactory(project=project, created_by=project.owner, status="done", title="Finished")
        content, _ = execute_tool(run, "list_tasks", {"status": "todo"})
        assert content == "[]"

    def test_invalid_inputs_are_errors_not_exceptions(self, run, project):
        task = TaskFactory(project=project, created_by=project.owner)
        bad = [
            ("list_tasks", {"status": "archived"}),
            ("get_task", {"task_id": 0}),
            ("propose_update", {"task_id": task.pk, "field": "status", "value": "archived", "reason": "x"}),
            ("propose_update", {"task_id": task.pk, "field": "due_date", "value": "soon", "reason": "reason"}),
            ("propose_update", {"task_id": task.pk, "field": "title", "value": "x", "reason": "reason"}),
            ("delete_everything", {}),
        ]
        for name, payload in bad:
            _, error = execute_tool(run, name, payload)
            assert error, name
        assert TriageSuggestion.objects.count() == 0

    def test_propose_update_records_suggestion_without_changing_task(self, run, project):
        task = TaskFactory(project=project, created_by=project.owner, priority="low")
        content, error = execute_tool(
            run,
            "propose_update",
            {"task_id": task.pk, "field": "priority", "value": "high", "reason": "Customer blocked on it"},
        )
        assert not error and "Recorded suggestion" in content
        task.refresh_from_db()
        assert task.priority == "low"
        assert TriageSuggestion.objects.get().proposed_value == "high"

    def test_suggestion_cap(self, run, project, settings):
        task = TaskFactory(project=project, created_by=project.owner)
        from apps.ai import triage

        settings.AI_TRIAGE_MAX_ITERATIONS = 3
        original = triage.MAX_SUGGESTIONS_PER_RUN
        triage.MAX_SUGGESTIONS_PER_RUN = 1
        try:
            payload = {"task_id": task.pk, "field": "priority", "value": "high", "reason": "Reason text"}
            assert not execute_tool(run, "propose_update", payload)[1]
            assert execute_tool(run, "propose_update", payload)[1]
        finally:
            triage.MAX_SUGGESTIONS_PER_RUN = original


class TestTriageLoop:
    def test_full_run_with_read_then_propose(self, run, project, ai_client):
        task = TaskFactory(project=project, created_by=project.owner, status="todo", priority="low")
        ai_client.messages.create_queue.extend(
            [
                message([tool_use("list_tasks", {"status": None}, "t1")], stop_reason="tool_use"),
                message([tool_use("get_task", {"task_id": 999999}, "t2")], stop_reason="tool_use"),
                message(
                    [
                        tool_use(
                            "propose_update",
                            {
                                "task_id": task.pk,
                                "field": "priority",
                                "value": "high",
                                "reason": "Overdue and blocking",
                            },
                            "t3",
                        )
                    ],
                    stop_reason="tool_use",
                ),
                message([text("One priority change proposed.")], stop_reason="end_turn"),
            ]
        )
        result = run_triage(services.get_service(), run)
        assert result.status == TriageRun.Status.SUCCEEDED
        assert result.iterations == 4
        assert result.summary == "One priority change proposed."
        assert TriageSuggestion.objects.filter(run=run, decision="pending").count() == 1
        # The loop sends tool results back as user turns (the same list object is shared by every call).
        history = ai_client.messages.calls[0][1]["messages"]
        tool_turns = [m for m in history if m["role"] == "user" and isinstance(m["content"], list)]
        assert len(tool_turns) == 3
        assert all(block["type"] == "tool_result" for block in tool_turns[-1]["content"])
        assert AIRequestLog.objects.filter(feature="triage").count() == 4

    def test_stops_at_iteration_cap(self, run, ai_client, settings):
        settings.AI_TRIAGE_MAX_ITERATIONS = 2
        for _ in range(2):
            ai_client.messages.create_queue.append(
                message([tool_use("list_tasks", {"status": None})], stop_reason="tool_use")
            )
        result = run_triage(services.get_service(), run)
        assert result.status == TriageRun.Status.FAILED
        assert "2 iterations" in result.error
        assert result.iterations == 2

    def test_max_tokens_fails_run(self, run, ai_client):
        ai_client.messages.create_queue.append(message([text("cut")], stop_reason="max_tokens"))
        result = run_triage(services.get_service(), run)
        assert result.status == TriageRun.Status.FAILED
        assert "max_tokens" in result.error

    def test_api_error_fails_run_with_message(self, run, ai_client):
        ai_client.messages.raise_on_call = api_status_error(429)
        result = run_triage(services.get_service(), run)
        assert result.status == TriageRun.Status.FAILED
        assert "rate limiting" in result.error
        assert result.finished_at is not None

    def test_celery_task_marks_run_failed_when_unconfigured(self, run):
        result = run_triage_task(run.pk)
        run.refresh_from_db()
        assert result == "failed"
        assert "ANTHROPIC_API_KEY" in run.error

    def test_celery_task_runs_with_client(self, run, ai_client):
        ai_client.messages.create_queue.append(message([text("Nothing to do.")]))
        assert run_triage_task(run.pk) == "succeeded"
        run.refresh_from_db()
        assert run.summary == "Nothing to do."

    @override_settings(AI_TRIAGE_MAX_ITERATIONS=1)
    def test_override_settings_is_respected(self, run, ai_client):
        ai_client.messages.create_queue.append(message([text("done")]))
        assert run_triage(services.get_service(), run).status == "succeeded"
