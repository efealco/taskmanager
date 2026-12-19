from unittest.mock import patch

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.tasks.models import Task
from tests.factories import CommentFactory, ProjectFactory, TaskFactory, UserFactory


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def auth_client(api_client):
    user = UserFactory()
    response = api_client.post(
        reverse("token_obtain_pair"),
        {"email": user.email, "password": "password123"},
    )
    token = response.data["access"]
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    api_client._user = user
    return api_client


@pytest.mark.django_db
class TestProjects:
    def test_create_project(self, auth_client):
        url = reverse("project-list")
        response = auth_client.post(url, {"name": "My Project", "description": "Test"})
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["name"] == "My Project"
        assert response.data["owner"]["email"] == auth_client._user.email

    def test_list_projects_only_shows_own_and_member(self, auth_client):
        # Own project
        own = ProjectFactory(owner=auth_client._user)
        # Member project
        member_project = ProjectFactory()
        member_project.members.add(auth_client._user)
        # Unrelated project
        ProjectFactory()

        response = auth_client.get(reverse("project-list"))
        assert response.status_code == status.HTTP_200_OK
        ids = {p["id"] for p in response.data["results"]}
        assert own.pk in ids
        assert member_project.pk in ids
        assert len(ids) == 2

    def test_non_member_cannot_access_project(self, auth_client):
        other_project = ProjectFactory()
        url = reverse("project-detail", kwargs={"pk": other_project.pk})
        response = auth_client.get(url)
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_project_stats_endpoint(self, auth_client):
        project = ProjectFactory(owner=auth_client._user)
        TaskFactory(project=project, status=Task.Status.DONE, created_by=auth_client._user)
        TaskFactory(project=project, status=Task.Status.TODO, created_by=auth_client._user)

        url = reverse("project-stats", kwargs={"pk": project.pk})
        response = auth_client.get(url)
        assert response.status_code == status.HTTP_200_OK
        assert response.data["total"] == 2
        assert response.data["by_status"]["done"] == 1


@pytest.mark.django_db
class TestTasks:
    def test_create_task(self, auth_client):
        project = ProjectFactory(owner=auth_client._user)
        url = reverse("task-list")
        payload = {
            "title": "Fix the bug",
            "project": project.pk,
            "priority": "high",
            "status": "todo",
        }
        response = auth_client.post(url, payload)
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["title"] == "Fix the bug"
        assert response.data["created_by"]["email"] == auth_client._user.email

    def test_filter_tasks_by_status(self, auth_client):
        project = ProjectFactory(owner=auth_client._user)
        TaskFactory(project=project, status=Task.Status.DONE, created_by=auth_client._user)
        TaskFactory(project=project, status=Task.Status.TODO, created_by=auth_client._user)

        response = auth_client.get(reverse("task-list"), {"status": "done"})
        assert response.status_code == status.HTTP_200_OK
        assert all(t["status"] == "done" for t in response.data["results"])

    def test_assign_task_triggers_celery_email(self, auth_client):
        project = ProjectFactory(owner=auth_client._user)
        assignee = UserFactory()
        project.members.add(assignee)
        task = TaskFactory(project=project, created_by=auth_client._user)

        with patch("apps.tasks.tasks.send_task_assignment_email.delay") as mock_task:
            url = reverse("task-detail", kwargs={"pk": task.pk})
            auth_client.patch(url, {"assignee_id": assignee.pk})
            mock_task.assert_called_once()

    def test_non_member_cannot_view_task(self, auth_client):
        task = TaskFactory()  # belongs to unrelated project
        url = reverse("task-detail", kwargs={"pk": task.pk})
        response = auth_client.get(url)
        assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
class TestComments:
    def test_add_comment_to_task(self, auth_client):
        project = ProjectFactory(owner=auth_client._user)
        task = TaskFactory(project=project, created_by=auth_client._user)
        url = reverse("comment-list", kwargs={"task_pk": task.pk})
        response = auth_client.post(url, {"body": "Looks good to me!"})
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["body"] == "Looks good to me!"

    def test_only_author_can_delete_comment(self, auth_client):
        project = ProjectFactory(owner=auth_client._user)
        task = TaskFactory(project=project, created_by=auth_client._user)
        other_user = UserFactory()
        comment = CommentFactory(task=task, author=other_user)

        url = reverse("comment-detail", kwargs={"task_pk": task.pk, "pk": comment.pk})
        response = auth_client.delete(url)
        assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
class TestCeleryTasks:
    def test_send_due_date_reminders_fires_for_tasks_due_tomorrow(self):
        from datetime import date, timedelta
        from unittest.mock import patch

        from apps.tasks.tasks import send_due_date_reminders

        # Creating an assigned task enqueues an assignment email via Celery;
        # stub the broker call so the test does not need a running Redis.
        # send_mail is patched where tasks.py looks it up, not at its origin.
        with patch("apps.tasks.tasks.send_task_assignment_email.delay"):
            assignee = UserFactory()
            project = ProjectFactory(owner=assignee)
            TaskFactory(
                project=project,
                assignee=assignee,
                created_by=assignee,
                due_date=date.today() + timedelta(days=1),
                status=Task.Status.IN_PROGRESS,
            )

        with patch("apps.tasks.tasks.send_mail") as mock_mail:
            send_due_date_reminders()
            assert mock_mail.called
