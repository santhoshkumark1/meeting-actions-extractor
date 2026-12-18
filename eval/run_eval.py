"""Run the extractor over every labelled transcript and report precision/recall.

    python -m eval.run_eval --offline          # uses data/fixtures, no API key needed
    python -m eval.run_eval                    # calls Claude
    python -m eval.run_eval --offline --min-f1 0.9   # non-zero exit below threshold (for CI)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from meeting_actions.evaluation import Score, parse_gold, score_transcript
from meeting_actions.extractor import ClaudeExtractor, Extractor, FixtureExtractor
from meeting_actions.transcript import load_transcript
from meeting_actions.validation import validate_items

DEFAULT_DATA = Path(__file__).resolve().parent.parent / "data"


def evaluate(extractor: Extractor, data_dir: Path, min_confidence: float) -> tuple[Score, Score, list[str]]:
    """Returns (score over all accepted items, score over items >= min_confidence, report lines)."""
    total, confident = Score(), Score()
    lines = [f"{'transcript':<28} {'TP':>3} {'FP':>3} {'FN':>3} {'blocked':>7} {'due ok':>6}"]
    for label_path in sorted((data_dir / "labels").glob("*.json")):
        gold = parse_gold(json.loads(label_path.read_text(encoding="utf-8")))
        transcript = load_transcript(data_dir / "transcripts" / f"{label_path.stem}.txt")
        result = validate_items(extractor.extract(transcript), transcript)

        s = score_transcript(result.accepted, gold, rejected=len(result.rejected))
        high = [i for i in result.accepted if i.confidence >= min_confidence]
        total.add(s)
        confident.add(score_transcript(high, gold))
        lines.append(
            f"{label_path.stem:<28} {s.true_pos:>3} {s.false_pos:>3} {s.false_neg:>3} "
            f"{s.rejected:>7} {s.due_correct:>3}/{s.true_pos:<2}"
        )
    return total, confident, lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--offline", action="store_true", help="use canned fixtures instead of the Claude API")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--min-confidence", type=float, default=0.5)
    parser.add_argument("--min-f1", type=float, default=0.0, help="exit 1 if overall F1 is below this")
    args = parser.parse_args(argv)

    extractor: Extractor = (
        FixtureExtractor(args.data_dir / "fixtures") if args.offline else ClaudeExtractor()
    )
    total, confident, lines = evaluate(extractor, args.data_dir, args.min_confidence)

    print(f"Mode: {'offline fixtures' if args.offline else 'Claude API'}\n")
    print("\n".join(lines))
    print(
        f"\nAll grounded items:     precision {total.precision:.2f}  recall {total.recall:.2f}  "
        f"F1 {total.f1:.2f}  due-date accuracy {total.due_accuracy:.2f}"
    )
    print(
        f"Confidence >= {args.min_confidence:.2f}:     precision {confident.precision:.2f}  "
        f"recall {confident.recall:.2f}  F1 {confident.f1:.2f}"
    )
    print(f"Blocked by grounding check: {total.rejected}")
    for miss in total.misses:
        print(f"  missed: {miss}")
    for extra in total.extras:
        print(f"  extra:  {extra}")
    return 1 if total.f1 < args.min_f1 else 0


if __name__ == "__main__":
    sys.exit(main())
