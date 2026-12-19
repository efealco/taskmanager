"""Offline eval run: grades the recorded breakdown outputs. Live runs are never part of CI."""

from evals.grader import grade, grade_all, load_cases, load_recorded
from evals.run_eval import main as run_eval_main


def test_recorded_outputs_pass_every_case():
    cases = load_cases()
    outputs = load_recorded()
    assert len(cases) >= 10
    results = grade_all(cases, outputs)
    failures = [(r.case_id, r.notes, [k for k, v in r.checks.items() if not v]) for r in results if not r.passed]
    assert failures == []


def test_cli_exits_zero_on_recorded_fixtures():
    assert run_eval_main([]) == 0


def _case(**overrides):
    base = {
        "id": "c",
        "goal": "goal text",
        "min_tasks": 3,
        "max_tasks": 4,
        "must_mention": ["alpha"],
        "max_total_hours": 10,
    }
    return {**base, **overrides}


def _task(title="alpha task", deps=(), hours=1.0):
    return {"title": title, "description": "", "priority": "low", "estimate_hours": hours, "depends_on": list(deps)}


def test_grader_flags_too_few_tasks():
    result = grade(
        _case(),
        {
            "tasks": [
                _task(),
                _task(),
            ]
        },
    )
    assert result.checks["schema_valid"] is False  # TaskBreakdown requires at least 3 tasks


def test_grader_flags_out_of_range_count_and_missing_keyword():
    payload = {
        "tasks": [
            _task(title="beta"),
            _task(title="beta"),
            _task(title="beta"),
            _task(title="beta"),
            _task(title="beta"),
        ]
    }
    result = grade(_case(), payload)
    assert result.checks["task_count_in_range"] is False
    assert result.checks["mentions:alpha"] is False
    assert not result.passed


def test_grader_flags_cycles_and_budget_overrun():
    payload = {"tasks": [_task(deps=[1]), _task(deps=[2]), _task(deps=[0], hours=20)]}
    result = grade(_case(), payload)
    assert result.checks["depends_on_in_range"] is True
    assert result.checks["dependencies_acyclic"] is False
    assert result.checks["effort_within_budget"] is False
    assert "exceeds budget" in result.notes[-1]


def test_grader_reports_missing_output_and_passes_clean_case():
    results = grade_all([_case()], {})
    assert results[0].checks == {"output_present": False}
    clean = grade(_case(), {"tasks": [_task(), _task(deps=[0]), _task(deps=[1])]})
    assert clean.passed and clean.score == 1.0
