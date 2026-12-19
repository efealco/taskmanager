"""Run the breakdown evals.

Offline (default, used by CI through tests/test_evals.py):
    python evals/run_eval.py

Live (needs ANTHROPIC_API_KEY and a migrated database; never run in CI):
    python evals/run_eval.py --live
    python evals/run_eval.py --live --record   # also rewrites evals/fixtures/breakdown_recorded.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from evals.grader import CASES_PATH, FIXTURES_PATH, grade_all, load_cases, load_recorded  # noqa: E402


def run_live(cases: list[dict]) -> dict[str, dict]:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django

    django.setup()

    from apps.ai.breakdown import user_message
    from apps.ai.exceptions import AIError
    from apps.ai.models import AIRequestLog
    from apps.ai.prompts import BREAKDOWN_SYSTEM
    from apps.ai.schemas import TaskBreakdown
    from apps.ai.services import get_service

    service = get_service()
    outputs: dict[str, dict] = {}
    for case in cases:
        try:
            result = service.parse(
                feature=AIRequestLog.Feature.BREAKDOWN,
                output_format=TaskBreakdown,
                max_tokens=4000,
                system=BREAKDOWN_SYSTEM,
                messages=[{"role": "user", "content": user_message("Eval project", case["goal"])}],
            )
            outputs[case["id"]] = result.model_dump()
        except AIError as exc:
            print(f"[{case['id']}] API error: {exc.detail}", file=sys.stderr)
    return outputs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--live", action="store_true", help="call Claude instead of reading fixtures")
    parser.add_argument("--record", action="store_true", help="with --live: save outputs as fixtures")
    parser.add_argument("--threshold", type=float, default=1.0, help="minimum share of passing cases")
    args = parser.parse_args(argv)

    cases = load_cases(CASES_PATH)
    if args.live:
        outputs = run_live(cases)
        if args.record:
            payload = {
                "_note": "Recorded from live Claude output by evals/run_eval.py --live --record.",
                "cases": outputs,
            }
            FIXTURES_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"Recorded {len(outputs)} outputs to {FIXTURES_PATH}")
    else:
        outputs = load_recorded(FIXTURES_PATH)

    results = grade_all(cases, outputs)
    for r in results:
        status = "PASS" if r.passed else "FAIL"
        failed = [k for k, v in r.checks.items() if not v]
        extra = f" failed={failed}" if failed else ""
        note = f" ({'; '.join(r.notes)})" if r.notes else ""
        print(f"{status} {r.case_id:<22} score={r.score:.2f}{extra}{note}")

    pass_rate = sum(r.passed for r in results) / len(results)
    print(f"\n{sum(r.passed for r in results)}/{len(results)} cases passed ({pass_rate:.0%})")
    return 0 if pass_rate >= args.threshold else 1


if __name__ == "__main__":
    raise SystemExit(main())
