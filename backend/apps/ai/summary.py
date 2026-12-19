"""Project status summary streamed to the browser as Server-Sent Events."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import anthropic
from django.db.models import Count

from apps.tasks.models import Project, Task

from .exceptions import AIError
from .models import AIRequestLog
from .prompts import SUMMARY_SYSTEM
from .services import AIService


def build_project_data(project: Project) -> str:
    tasks = list(
        Task.objects.filter(project=project)
        .select_related("assignee")
        .order_by("-updated_at")[:100]
        .values("title", "status", "priority", "due_date", "assignee__username", "updated_at")
    )
    counts = dict(Task.objects.filter(project=project).values_list("status").annotate(n=Count("id")))
    lines = [
        f"Project: {project.name}",
        f"Description: {project.description or '(none)'}",
        f"Task counts by status: {json.dumps(counts)}",
        "Tasks (most recently updated first):",
    ]
    for t in tasks:
        lines.append(
            f"- [{t['status']}/{t['priority']}] {t['title']} | due {t['due_date'] or 'none'} | "
            f"assignee {t['assignee__username'] or 'unassigned'} | updated {t['updated_at']:%Y-%m-%d}"
        )
    if not tasks:
        lines.append("- (no tasks yet)")
    return "\n".join(lines)


def sse_event(event: str, payload: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n"


def stream_summary(service: AIService, project: Project, user) -> Iterator[str]:
    """Yield SSE frames: `delta` per text chunk, then `done` (or `error`)."""
    messages = [{"role": "user", "content": f"<project_data>\n{build_project_data(project)}\n</project_data>"}]
    try:
        with service.stream_text(
            feature=AIRequestLog.Feature.SUMMARY,
            max_tokens=1200,
            system=SUMMARY_SYSTEM,
            messages=messages,
            project=project,
            user=user,
        ) as (chunks, finish):
            for chunk in chunks:
                yield sse_event("delta", {"text": chunk})
            usage = finish()
        yield sse_event("done", {"usage": usage.as_dict()})
    except AIError as exc:
        yield sse_event("error", {"code": str(exc.get_codes()), "message": str(exc.detail)})
    except anthropic.APIError:
        yield sse_event("error", {"code": "ai_error", "message": "The AI service failed mid-stream."})
