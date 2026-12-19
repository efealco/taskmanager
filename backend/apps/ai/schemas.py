"""Pydantic models: structured-output schemas for Claude and validated inputs for triage tools."""

from datetime import date
from typing import Literal, Self, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

Priority = Literal["low", "medium", "high", "critical"]
TaskStatus = Literal["todo", "in_progress", "in_review", "done"]
PRIORITY_VALUES: tuple[str, ...] = get_args(Priority)
STATUS_VALUES: tuple[str, ...] = get_args(TaskStatus)


# ── Task breakdown (structured output) ───────────────────────────────────────
class TaskDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=200, description="Short imperative title.")
    description: str = Field(max_length=1000, description="What 'done' means for this task.")
    priority: Priority
    estimate_hours: float = Field(ge=0.5, le=80, description="Rough effort in hours.")
    depends_on: list[int] = Field(
        max_length=10,
        description="Zero-based indexes of other tasks in this list that must finish first.",
    )


class TaskBreakdown(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tasks: list[TaskDraft] = Field(min_length=3, max_length=10)


# ── Triage tool inputs (validated server-side, never trusted raw) ────────────
class ListTasksInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: TaskStatus | None = Field(description="Only return tasks with this status, or null for all.")


class GetTaskInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: int = Field(gt=0)


class ProposeUpdateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: int = Field(gt=0)
    field: Literal["status", "priority", "due_date"]
    value: str = Field(min_length=1, max_length=32, description="New value; due_date uses YYYY-MM-DD.")
    reason: str = Field(min_length=5, max_length=500)

    @model_validator(mode="after")
    def check_value(self) -> Self:
        if self.field == "status" and self.value not in STATUS_VALUES:
            raise ValueError(f"status must be one of {STATUS_VALUES}")
        if self.field == "priority" and self.value not in PRIORITY_VALUES:
            raise ValueError(f"priority must be one of {PRIORITY_VALUES}")
        if self.field == "due_date":
            date.fromisoformat(self.value)  # raises ValueError on bad input
        return self
