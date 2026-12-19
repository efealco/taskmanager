"""Rule-based grader for task-breakdown outputs. Pure Python: no Django, no network."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from apps.ai.schemas import TaskBreakdown

HERE = Path(__file__).resolve().parent
CASES_PATH = HERE / "breakdown_cases.jsonl"
FIXTURES_PATH = HERE / "fixtures" / "breakdown_recorded.json"


@dataclass
class CaseResult:
    case_id: str
    checks: dict[str, bool] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return bool(self.checks) and all(self.checks.values())

    @property
    def score(self) -> float:
        return sum(self.checks.values()) / len(self.checks) if self.checks else 0.0


def load_cases(path: Path = CASES_PATH) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def load_recorded(path: Path = FIXTURES_PATH) -> dict[str, dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return data["cases"]


def _has_cycle(deps: list[list[int]]) -> bool:
    state = [0] * len(deps)  # 0 = unvisited, 1 = visiting, 2 = done

    def visit(node: int) -> bool:
        state[node] = 1
        for nxt in deps[node]:
            if state[nxt] == 1:
                return True
            if state[nxt] == 0 and visit(nxt):
                return True
        state[node] = 2
        return False

    return any(state[i] == 0 and visit(i) for i in range(len(deps)))


def grade(case: dict[str, Any], payload: dict[str, Any]) -> CaseResult:
    result = CaseResult(case_id=case["id"])
    try:
        breakdown = TaskBreakdown.model_validate(payload)
    except ValidationError as exc:
        result.checks["schema_valid"] = False
        result.notes.append(f"schema: {exc.errors(include_url=False)[0]['msg']}")
        return result
    result.checks["schema_valid"] = True

    tasks = breakdown.tasks
    count = len(tasks)
    result.checks["task_count_in_range"] = case["min_tasks"] <= count <= case["max_tasks"]
    if not result.checks["task_count_in_range"]:
        result.notes.append(f"{count} tasks, expected {case['min_tasks']}-{case['max_tasks']}")

    corpus = " ".join(f"{t.title} {t.description}" for t in tasks).lower()
    for keyword in case.get("must_mention", []):
        result.checks[f"mentions:{keyword}"] = keyword.lower() in corpus

    deps = [t.depends_on for t in tasks]
    in_range = all(0 <= d < count and d != i for i, ds in enumerate(deps) for d in ds)
    result.checks["depends_on_in_range"] = in_range
    result.checks["dependencies_acyclic"] = in_range and not _has_cycle(deps)

    budget = case.get("max_total_hours")
    if budget is not None:
        total = sum(t.estimate_hours for t in tasks)
        result.checks["effort_within_budget"] = total <= budget
        if total > budget:
            result.notes.append(f"{total:.1f} h exceeds budget {budget} h")
    return result


def grade_all(cases: list[dict[str, Any]], outputs: dict[str, dict[str, Any]]) -> list[CaseResult]:
    results = []
    for case in cases:
        if case["id"] not in outputs:
            missing = CaseResult(case_id=case["id"], checks={"output_present": False})
            missing.notes.append("no output for this case")
            results.append(missing)
            continue
        results.append(grade(case, outputs[case["id"]]))
    return results
