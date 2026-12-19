"""Agentic triage: a manual tool loop with a hard iteration cap.

Claude gets three tools. Two are read-only and scoped to the run's project. The one write
tool, propose_update, only inserts a TriageSuggestion; nothing changes until a human approves.
Every tool input is validated with Pydantic before it touches the database.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from pydantic import BaseModel, ValidationError

from apps.tasks.models import Task

from .exceptions import AIError
from .models import TriageRun, TriageSuggestion
from .prompts import TRIAGE_SYSTEM
from .schemas import GetTaskInput, ListTasksInput, ProposeUpdateInput
from .services import AIService

MAX_SUGGESTIONS_PER_RUN = 20
LIST_LIMIT = 50


def _tool_schema(name: str, description: str, model: type[BaseModel]) -> dict[str, Any]:
    schema = model.model_json_schema()
    schema.pop("title", None)
    return {"name": name, "description": description, "input_schema": schema, "strict": True}


TOOLS: list[dict[str, Any]] = [
    _tool_schema("list_tasks", "List tasks in this project, optionally filtered by status.", ListTasksInput),
    _tool_schema("get_task", "Get one task in this project, including its description.", GetTaskInput),
    _tool_schema(
        "propose_update",
        "Record a suggested change to one task for a human to approve. Does not modify the task.",
        ProposeUpdateInput,
    ),
]


def _task_row(task: Task) -> dict[str, Any]:
    return {
        "id": task.pk,
        "title": task.title,
        "status": task.status,
        "priority": task.priority,
        "due_date": task.due_date.isoformat() if task.due_date else None,
        "assignee": task.assignee.username if task.assignee else None,
        "updated_at": task.updated_at.isoformat(),
    }


def execute_tool(run: TriageRun, name: str, raw_input: dict[str, Any]) -> tuple[str, bool]:
    """Run one tool call. Returns (content, is_error). Never raises for bad model input."""
    project_tasks = Task.objects.filter(project=run.project)
    try:
        if name == "list_tasks":
            list_args = ListTasksInput.model_validate(raw_input)
            qs = project_tasks.select_related("assignee").order_by("-updated_at")
            if list_args.status:
                qs = qs.filter(status=list_args.status)
            return json.dumps([_task_row(t) for t in qs[:LIST_LIMIT]]), False

        if name == "get_task":
            get_args_ = GetTaskInput.model_validate(raw_input)
            task = project_tasks.select_related("assignee").filter(pk=get_args_.task_id).first()
            if task is None:
                return f"No task {get_args_.task_id} in this project.", True
            return json.dumps({**_task_row(task), "description": task.description[:2000]}), False

        if name == "propose_update":
            update = ProposeUpdateInput.model_validate(raw_input)
            task = project_tasks.filter(pk=update.task_id).first()
            if task is None:
                return f"No task {update.task_id} in this project.", True
            if TriageSuggestion.objects.filter(run=run).count() >= MAX_SUGGESTIONS_PER_RUN:
                return "Suggestion limit reached for this run. Finish with a summary.", True
            suggestion = TriageSuggestion.objects.create(
                run=run,
                task=task,
                field=update.field,
                proposed_value=update.value,
                reason=update.reason,
            )
            return f"Recorded suggestion {suggestion.pk} for human review.", False

        return f"Unknown tool {name!r}.", True
    except ValidationError as exc:
        return f"Invalid input: {exc.errors(include_url=False)[0]['msg']}", True


def _final_text(message: Any) -> str:
    return "".join(block.text for block in message.content if block.type == "text").strip()


def run_triage(service: AIService, run: TriageRun) -> TriageRun:
    run.status = TriageRun.Status.RUNNING
    run.save(update_fields=["status"])
    max_iterations = settings.AI_TRIAGE_MAX_ITERATIONS
    messages: list[dict[str, Any]] = [
        {
            "role": "user",
            "content": (
                f"Review the open work in the project named {run.project.name!r}. "
                "Start with list_tasks, look closer at anything suspicious with get_task, "
                "then propose updates where the evidence is clear."
            ),
        }
    ]
    try:
        for iteration in range(1, max_iterations + 1):
            message = service.create(
                feature="triage",
                max_tokens=4000,
                system=TRIAGE_SYSTEM,
                messages=messages,
                tools=TOOLS,
                project=run.project,
                user=run.requested_by,
            )
            run.iterations = iteration
            messages.append({"role": "assistant", "content": message.content})

            if message.stop_reason == "end_turn":
                run.summary = _final_text(message)
                run.status = TriageRun.Status.SUCCEEDED
                break
            if message.stop_reason != "tool_use":
                raise AIError(detail=f"Triage stopped early: {message.stop_reason}.", code="ai_bad_stop")

            results = []
            for block in message.content:
                if block.type != "tool_use":
                    continue
                content, is_error = execute_tool(run, block.name, block.input)
                results.append(
                    {"type": "tool_result", "tool_use_id": block.id, "content": content, "is_error": is_error}
                )
            messages.append({"role": "user", "content": results})
        else:
            run.status = TriageRun.Status.FAILED
            run.error = f"Stopped after {max_iterations} iterations without finishing."
    except AIError as exc:
        run.status = TriageRun.Status.FAILED
        run.error = str(exc.detail)
    finally:
        run.finished_at = timezone.now()
        run.save()
    return run


def _coerce(field: str, value: str) -> Any:
    if field == "due_date":
        return date.fromisoformat(value)
    return value


@transaction.atomic
def decide_suggestion(suggestion: TriageSuggestion, user, *, approve: bool) -> TriageSuggestion:
    """Record a human decision. Approval applies the single proposed field to the task."""
    locked = TriageSuggestion.objects.select_for_update().select_related("task").get(pk=suggestion.pk)
    if locked.decision != TriageSuggestion.Decision.PENDING:
        raise AlreadyDecidedError()
    if approve:
        task = locked.task
        setattr(task, locked.field, _coerce(locked.field, locked.proposed_value))
        task.save(update_fields=[locked.field, "updated_at"])
    locked.decision = TriageSuggestion.Decision.APPROVED if approve else TriageSuggestion.Decision.REJECTED
    locked.decided_by = user
    locked.decided_at = timezone.now()
    locked.save(update_fields=["decision", "decided_by", "decided_at"])
    return locked


class AlreadyDecidedError(Exception):
    """Raised when a suggestion was already approved or rejected."""
