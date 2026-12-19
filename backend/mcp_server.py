"""TaskManager MCP server (stdio).

Exposes projects and tasks to MCP clients such as Claude Desktop and Claude Code. Every call runs
as the owner of a per-user API token, read from the TASKMANAGER_API_TOKEN environment variable.
Issue a token with:  python manage.py create_api_token you@example.com

Run:  python mcp_server.py        (see the README for client configuration)
"""

from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from django.db.models import Q  # noqa: E402
from mcp.server import MCPServer  # noqa: E402

from apps.accounts.models import ApiToken, User  # noqa: E402
from apps.tasks.models import Project, Task  # noqa: E402

TOKEN_ENV = "TASKMANAGER_API_TOKEN"  # noqa: S105 (env var name, not a secret)
STATUS_CHOICES = {choice for choice, _ in Task.Status.choices}
PRIORITY_CHOICES = {choice for choice, _ in Task.Priority.choices}


class AuthError(PermissionError):
    """Raised when the token is missing or invalid."""


def user_from_token(raw: str | None) -> User:
    user = ApiToken.authenticate(raw or "")
    if user is None:
        raise AuthError(f"Missing or invalid API token. Set {TOKEN_ENV} to a token from create_api_token.")
    return user


def _visible_projects(user: User):
    return Project.objects.filter(Q(owner=user) | Q(members=user)).distinct()


def _project_dict(project: Project) -> dict[str, Any]:
    return {"id": project.pk, "name": project.name, "description": project.description}


def _task_dict(task: Task) -> dict[str, Any]:
    return {
        "id": task.pk,
        "project_id": task.project_id,
        "title": task.title,
        "status": task.status,
        "priority": task.priority,
        "due_date": task.due_date.isoformat() if task.due_date else None,
    }


# ── Tool implementations (plain functions: unit-tested without an MCP transport) ────────────────
def list_projects_for(user: User) -> list[dict[str, Any]]:
    return [_project_dict(p) for p in _visible_projects(user).order_by("name")[:100]]


def list_tasks_for(user: User, project_id: int | None = None, status: str | None = None) -> list[dict[str, Any]]:
    if status is not None and status not in STATUS_CHOICES:
        raise ValueError(f"status must be one of {sorted(STATUS_CHOICES)}")
    qs = Task.objects.filter(project__in=_visible_projects(user))
    if project_id is not None:
        qs = qs.filter(project_id=project_id)
    if status:
        qs = qs.filter(status=status)
    return [_task_dict(t) for t in qs.order_by("-created_at")[:100]]


def create_task_for(
    user: User,
    project_id: int,
    title: str,
    *,
    description: str = "",
    priority: str = "medium",
    due_date: str | None = None,
) -> dict[str, Any]:
    if priority not in PRIORITY_CHOICES:
        raise ValueError(f"priority must be one of {sorted(PRIORITY_CHOICES)}")
    title = title.strip()
    if not 3 <= len(title) <= 300:
        raise ValueError("title must be between 3 and 300 characters")
    project = _visible_projects(user).filter(pk=project_id).first()
    if project is None:
        raise ValueError(f"No project {project_id} that you can access.")
    parsed_due = date.fromisoformat(due_date) if due_date else None
    task = Task.objects.create(
        project=project,
        created_by=user,
        title=title,
        description=description,
        priority=priority,
        due_date=parsed_due,
    )
    return _task_dict(task)


# ── MCP server ─────────────────────────────────────────────────────────────────────────────────
mcp = MCPServer(
    "taskmanager",
    instructions="Read and create tasks in TaskManager projects the token owner can access.",
)


def _current_user() -> User:
    return user_from_token(os.environ.get(TOKEN_ENV))


@mcp.tool()
def list_projects() -> list[dict[str, Any]]:
    """List the projects you own or belong to."""
    return list_projects_for(_current_user())


@mcp.tool()
def list_tasks(project_id: int | None = None, status: str | None = None) -> list[dict[str, Any]]:
    """List up to 100 tasks, newest first. status is one of todo, in_progress, in_review, done."""
    return list_tasks_for(_current_user(), project_id=project_id, status=status)


@mcp.tool()
def create_task(
    project_id: int,
    title: str,
    description: str = "",
    priority: str = "medium",
    due_date: str | None = None,
) -> dict[str, Any]:
    """Create a task in a project you can access. priority: low, medium, high, critical. due_date: YYYY-MM-DD."""
    return create_task_for(
        _current_user(),
        project_id=project_id,
        title=title,
        description=description,
        priority=priority,
        due_date=due_date,
    )


if __name__ == "__main__":
    mcp.run()
