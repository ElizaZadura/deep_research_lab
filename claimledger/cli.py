"""
Command-line entry point.

    python -m claimledger "your research topic"            interactive intake, live API
    python -m claimledger "topic" --no-intake              skip questions, sensible defaults
    python -m claimledger --demo                           full offline run on canned data
    python -m claimledger "topic" --max-queries 4

Reads OPENAI_API_KEY from the environment or a .env file in the project root.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

from .llm import make_backend
from .pipeline import run_pipeline
from .steps import intake


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="claimledger",
        description="Trust-aware deep research: evidence-flagged claims, computed confidence.",
    )
    parser.add_argument("topic", nargs="?", help="The research topic")
    parser.add_argument("--demo", action="store_true",
                        help="Run fully offline on canned fixtures (no API key needed)")
    parser.add_argument("--mock", action="store_true",
                        help="Use the mock backend (same as --demo but with your topic label)")
    parser.add_argument("--no-intake", action="store_true",
                        help="Skip clarifying questions; use a balanced default brief")
    parser.add_argument("--max-queries", type=int, default=6, help="Search query budget (default 6)")
    parser.add_argument(
        "--max-freshness-followups",
        type=int,
        default=2,
        help="Extra retry queries when temporal coverage is incomplete (default 2)",
    )
    parser.add_argument("--out", type=Path, default=Path("runs"), help="Output root (default runs/)")
    args = parser.parse_args(argv)

    # override=True: a fresh key in .env must beat any stale machine-level env var
    load_dotenv(override=True)

    use_mock = args.demo or args.mock
    if args.demo and not args.topic:
        args.topic = "Do standing desks measurably improve office worker productivity?"
    if not args.topic:
        parser.error("a topic is required (or use --demo)")

    try:
        backend = make_backend(mock=use_mock)
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.no_intake or use_mock or not sys.stdin.isatty():
        brief = intake.default_brief(args.topic, as_of_date=date.today())
        if not use_mock:
            print("Intake skipped - using a balanced default brief.")
    else:
        print("Three quick questions to scope the research (enter to skip any):\n")
        questions = intake.generate_questions(backend, args.topic)
        qa: dict[str, str] = {}
        for q in questions.questions:
            try:
                qa[q] = input(f"  {q}\n  > ").strip()
            except EOFError:
                qa[q] = ""
        brief = intake.build_brief(backend, args.topic, qa, as_of_date=date.today())
        print(f"\nLocked brief: {brief.topic} ({brief.desired_angle})\n")

    try:
        result = run_pipeline(
            backend,
            brief,
            out_root=args.out,
            max_queries=args.max_queries,
            max_freshness_followups=max(0, args.max_freshness_followups),
        )
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"\n{result.report.short_summary}")
    print(f"\nOpen the full trust report: {result.run_dir / 'report.html'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
