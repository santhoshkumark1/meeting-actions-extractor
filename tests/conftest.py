from datetime import date
from pathlib import Path

import pytest

from meeting_actions.models import ActionItem, Transcript

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


@pytest.fixture
def transcript() -> Transcript:
    return Transcript(
        transcript_id="t_test",
        title="Test sync",
        company="Examplecorp (fictional)",
        meeting_date=date(2026, 9, 14),
        attendees=("Priya Raman", "Marcus Ode"),
        body=(
            "[00:00] Priya Raman: Let's start.\n"
            "[00:05] Marcus Ode: I\u2019ll send the   pricing deck to sales by Wednesday.\n"
            "[00:10] Priya Raman: Thanks."
        ),
    )


@pytest.fixture
def raw_item() -> dict:
    return {
        "task": "Send the pricing deck to sales",
        "owner": "Marcus Ode",
        "due_date": "2026-09-16",
        "confidence": 0.9,
        "quote": "I'll send the pricing deck to sales by Wednesday.",
    }


def make_item(**overrides) -> ActionItem:
    fields = dict(
        task="Send the pricing deck to sales",
        owner="Marcus Ode",
        due_date=date(2026, 9, 16),
        confidence=0.9,
        quote="I'll send the pricing deck to sales by Wednesday.",
    )
    fields.update(overrides)
    return ActionItem(**fields)
