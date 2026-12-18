from datetime import date

import pytest

from meeting_actions.transcript import TranscriptError, load_transcript, parse_transcript
from tests.conftest import DATA

VALID = "TITLE: Sync\nDATE: 2026-09-14\nATTENDEES: A One, B Two\n---\n[00:00] A One: Hello."


def test_parses_header_and_body():
    t = parse_transcript(VALID, "x")
    assert t.meeting_date == date(2026, 9, 14)
    assert t.attendees == ("A One", "B Two")
    assert t.body == "[00:00] A One: Hello."


def test_all_sample_transcripts_load():
    paths = sorted((DATA / "transcripts").glob("*.txt"))
    assert len(paths) == 4
    for path in paths:
        assert load_transcript(path).attendees


@pytest.mark.parametrize(
    "text, message",
    [
        ("TITLE: Sync\nDATE: 2026-09-14\nATTENDEES: A\n[00:00] A: hi", "missing '---'"),
        ("TITLE: Sync\nATTENDEES: A\n---\nhi", "DATE"),
        ("TITLE: Sync\nDATE: 14/09/2026\nATTENDEES: A\n---\nhi", "YYYY-MM-DD"),
        ("TITLE: Sync\nDATE: 2026-09-14\nATTENDEES: A\n---\n   ", "empty"),
        ("TITLE Sync\nDATE: 2026-09-14\nATTENDEES: A\n---\nhi", "malformed"),
    ],
)
def test_rejects_malformed_transcripts(text, message):
    with pytest.raises(TranscriptError, match=message):
        parse_transcript(text, "x")
