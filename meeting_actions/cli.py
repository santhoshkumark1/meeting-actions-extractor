"""Command line entry point.

    python -m meeting_actions extract data/transcripts/01_lumenvale_launch.txt --offline
    python -m meeting_actions tasks
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .extractor import ClaudeExtractor, ExtractionError, Extractor, FixtureExtractor
from .review import prompt_decider, review_items
from .tracker import MockTaskTracker
from .transcript import TranscriptError, load_transcript
from .validation import validate_items

DEFAULT_FIXTURES = Path(__file__).resolve().parent.parent / "data" / "fixtures"
DEFAULT_TRACKER = Path(".tracker/tasks.json")


def _offline_requested(flag: bool) -> bool:
    return flag or os.environ.get("MAE_OFFLINE", "").strip().lower() in ("1", "true", "yes")


def cmd_extract(args: argparse.Namespace) -> int:
    transcript = load_transcript(args.transcript)
    offline = _offline_requested(args.offline)
    extractor: Extractor = FixtureExtractor(args.fixtures) if offline else ClaudeExtractor()

    print(f"{transcript.title} | {transcript.company} | {transcript.meeting_date}")
    print(f"Extractor: {'offline fixture' if offline else 'Claude API'}")

    result = validate_items(extractor.extract(transcript), transcript)

    if result.rejected:
        print(f"\nBlocked {len(result.rejected)} item(s) that failed validation (never sent to tracker):")
        for rej in result.rejected:
            print(f"  - {rej.raw.get('task', rej.raw)!r}: {'; '.join(rej.reasons)}")

    if not result.accepted:
        print("\nNo valid action items to review.")
        return 0

    print(f"\n{len(result.accepted)} candidate action item(s) for review:")
    approved = review_items(result.accepted, transcript.transcript_id, prompt_decider(args.min_confidence))

    tracker = MockTaskTracker(args.tracker)
    print(f"\nApproved {len(approved)} of {len(result.accepted)}.")
    for item in approved:
        task, created = tracker.create_task(item)
        status = "created" if created else "already exists"
        due = task.due_date or "no due date"
        print(f"  {task.task_id} {status}: {task.title} -> {task.assignee} ({due})")
    return 0


def cmd_tasks(args: argparse.Namespace) -> int:
    tasks = MockTaskTracker(args.tracker).list_tasks()
    if not tasks:
        print("Tracker is empty.")
    for t in tasks:
        print(f"{t.task_id}  {t.assignee:<16} {t.due_date or '-':<10}  {t.title}  [{t.source_transcript}]")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="meeting_actions", description="Meeting transcript -> reviewed tasks")
    parser.add_argument("--tracker", type=Path, default=DEFAULT_TRACKER, help="mock tracker JSON file")
    sub = parser.add_subparsers(dest="command", required=True)

    ex = sub.add_parser("extract", help="extract, review and create tasks from one transcript")
    ex.add_argument("transcript", type=Path)
    ex.add_argument("--offline", action="store_true", help="use data/fixtures instead of the Claude API")
    ex.add_argument("--fixtures", type=Path, default=DEFAULT_FIXTURES)
    ex.add_argument("--min-confidence", type=float, default=0.5, help="flag items below this for extra care")
    ex.set_defaults(func=cmd_extract)

    ls = sub.add_parser("tasks", help="list tasks in the mock tracker")
    ls.set_defaults(func=cmd_tasks)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (TranscriptError, ExtractionError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
