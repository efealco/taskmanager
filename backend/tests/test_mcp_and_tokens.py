import sys
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

import mcp_server
from apps.accounts.models import ApiToken
from tests.factories import ProjectFactory, TaskFactory, UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner():
    return UserFactory()


def test_issue_and_authenticate_token(owner):
    token, raw = ApiToken.issue(owner, "laptop")
    assert raw.startswith("tm_") and token.prefix == raw[:10]
    assert token.token_hash != raw  # only the digest is stored
    assert ApiToken.authenticate(raw) == owner
    assert ApiToken.objects.get(pk=token.pk).last_used_at is not None


def test_bad_or_inactive_tokens_are_rejected(owner):
    _, raw = ApiToken.issue(owner, "x")
    assert ApiToken.authenticate("tm_wrong") is None
    assert ApiToken.authenticate("") is None
    owner.is_active = False
    owner.save()
    assert ApiToken.authenticate(raw) is None


def test_create_api_token_command_prints_token_once(owner):
    out, err = StringIO(), StringIO()
    call_command("create_api_token", owner.email, "--name=ci", stdout=out, stderr=err)
    raw = out.getvalue().strip()
    assert ApiToken.authenticate(raw) == owner
    assert "cannot be shown again" in err.getvalue()


def test_create_api_token_unknown_user():
    with pytest.raises(CommandError):
        call_command("create_api_token", "nobody@example.com", stdout=StringIO())


def test_mcp_user_requires_valid_token(monkeypatch, owner):
    monkeypatch.delenv(mcp_server.TOKEN_ENV, raising=False)
    with pytest.raises(mcp_server.AuthError):
        mcp_server._current_user()
    _, raw = ApiToken.issue(owner, "mcp")
    monkeypatch.setenv(mcp_server.TOKEN_ENV, raw)
    assert mcp_server._current_user() == owner


def test_list_projects_and_tasks_are_scoped_to_the_token_owner(owner):
    mine = ProjectFactory(owner=owner)
    shared = ProjectFactory()
    shared.members.add(owner)
    other = ProjectFactory()
    my_task = TaskFactory(project=mine, created_by=owner, status="todo")
    shared_task = TaskFactory(project=shared, created_by=owner, status="done")
    TaskFactory(project=other, created_by=UserFactory())

    names = {p["id"] for p in mcp_server.list_projects_for(owner)}
    assert names == {mine.pk, shared.pk}
    ids = {t["id"] for t in mcp_server.list_tasks_for(owner)}
    assert ids == {my_task.pk, shared_task.pk}
    assert [t["id"] for t in mcp_server.list_tasks_for(owner, status="done")] == [shared_task.pk]
    assert [t["id"] for t in mcp_server.list_tasks_for(owner, project_id=mine.pk)] == [my_task.pk]


def test_list_tasks_rejects_unknown_status(owner):
    with pytest.raises(ValueError):
        mcp_server.list_tasks_for(owner, status="archived")


def test_create_task_for_member_project(owner):
    project = ProjectFactory(owner=owner)
    created = mcp_server.create_task_for(
        owner, project.pk, "  Write release notes ", description="Draft", priority="high", due_date="2031-02-01"
    )
    assert created["title"] == "Write release notes"
    assert created["priority"] == "high" and created["due_date"] == "2031-02-01"
    assert created["project_id"] == project.pk


def test_create_task_validates_input(owner):
    project = ProjectFactory(owner=owner)
    with pytest.raises(ValueError, match="priority"):
        mcp_server.create_task_for(owner, project.pk, "Valid title", priority="urgent")
    with pytest.raises(ValueError, match="title"):
        mcp_server.create_task_for(owner, project.pk, "ab")
    with pytest.raises(ValueError):
        mcp_server.create_task_for(owner, project.pk, "Valid title", due_date="next week")


def test_create_task_refuses_projects_the_owner_cannot_access(owner):
    stranger_project = ProjectFactory()
    with pytest.raises(ValueError, match="No project"):
        mcp_server.create_task_for(owner, stranger_project.pk, "Sneaky task")


def test_server_registers_the_three_tools():
    assert {"list_projects", "list_tasks", "create_task"} <= set(_tool_names())


def _tool_names():
    import asyncio

    tools = asyncio.run(mcp_server.mcp.list_tools())
    return [t.name for t in tools]


def test_module_is_importable_as_script():
    assert "mcp_server" in sys.modules


def test_api_token_admin_is_read_only_and_hides_digest(owner, django_user_model):
    from django.test import Client

    admin_user = django_user_model.objects.create_superuser(
        email="root@example.com", password="pw-12345678", username="root"
    )
    token, _ = ApiToken.issue(owner, "admin-check")
    client = Client()
    client.force_login(admin_user)
    assert client.get("/admin/accounts/apitoken/").status_code == 200
    assert client.get("/admin/accounts/apitoken/add/").status_code == 403
    change = client.get(f"/admin/accounts/apitoken/{token.pk}/change/")
    assert change.status_code == 200
    assert token.token_hash not in change.content.decode()
