"""Goal -> task preview (Claude, structured output) and preview -> tasks (human-confirmed apply)."""

from __future__ import annotations

from typing import Any

from django.db import transaction

from apps.tasks.models import Project, Task

from .models import AIRequestLog
from .prompts import BREAKDOWN_SYSTEM
from .schemas import TaskBreakdown, TaskDraft
from .services import AIService


def _escape_tag(text: str) -> str:
    return text.replace("</", "<\\/")


def normalize_drafts(drafts: list[TaskDraft]) -> list[dict[str, Any]]:
    """Drop dependency indexes that point outside the list or at the task itself."""
    count = len(drafts)
    rows = []
    for index, draft in enumerate(drafts):
        deps = sorted({d for d in draft.depends_on if 0 <= d < count and d != index})
        rows.append({**draft.model_dump(), "depends_on": deps})
    return rows


def user_message(project_name: str, goal: str) -> str:
    return f"<project>{_escape_tag(project_name)}</project>\n<goal>{_escape_tag(goal)}</goal>"


def generate_breakdown(service: AIService, project: Project, goal: str, user) -> list[dict[str, Any]]:
    result: TaskBreakdown = service.parse(
        feature=AIRequestLog.Feature.BREAKDOWN,
        output_format=TaskBreakdown,
        max_tokens=4000,
        system=BREAKDOWN_SYSTEM,
        messages=[{"role": "user", "content": user_message(project.name, goal)}],
        project=project,
        user=user,
    )
    return normalize_drafts(result.tasks)


def render_description(draft: dict[str, Any], titles: list[str]) -> str:
    parts = []
    if draft["description"]:
        parts.append(draft["description"])
    parts.append(f"Estimate: {draft['estimate_hours']:g} h")
    if draft["depends_on"]:
        parts.append("Depends on: " + ", ".join(titles[i] for i in draft["depends_on"]))
    return "\n\n".join(parts)


@transaction.atomic
def apply_breakdown(project: Project, user, drafts: list[dict[str, Any]]) -> list[Task]:
    titles = [d["title"] for d in drafts]
    created = []
    for draft in drafts:
        created.append(
            Task.objects.create(
                project=project,
                created_by=user,
                title=draft["title"],
                description=render_description(draft, titles),
                priority=draft["priority"],
                status=Task.Status.TODO,
            )
        )
    return created
