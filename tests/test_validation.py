from datetime import date

import pytest

from meeting_actions.models import ActionItem, Rejection
from meeting_actions.validation import validate_item, validate_items


def test_accepts_grounded_item(transcript, raw_item):
    item = validate_item(raw_item, transcript)
    assert isinstance(item, ActionItem)
    assert item.due_date == date(2026, 9, 16)


def test_quote_match_ignores_curly_quotes_case_and_whitespace(transcript, raw_item):
    # transcript uses a curly apostrophe and extra spaces; the quote uses neither
    raw_item["quote"] = "i'll SEND the pricing deck\nto sales"
    assert isinstance(validate_item(raw_item, transcript), ActionItem)


def test_rejects_quote_not_in_transcript(transcript, raw_item):
    raw_item["quote"] = "I'll send the pricing deck to marketing by Friday."
    result = validate_item(raw_item, transcript)
    assert isinstance(result, Rejection)
    assert "does not appear in the transcript" in result.reasons[0]


def test_rejects_too_short_quote(transcript, raw_item):
    raw_item["quote"] = "I'll"
    assert "too short" in validate_item(raw_item, transcript).reasons[0]


def test_rejects_owner_who_is_not_an_attendee(transcript, raw_item):
    raw_item["owner"] = "Jordan Nobody"
    assert "not a meeting attendee" in validate_item(raw_item, transcript).reasons[0]


def test_owner_is_canonicalised(transcript, raw_item):
    raw_item["owner"] = "marcus ode"
    assert validate_item(raw_item, transcript).owner == "Marcus Ode"


def test_null_due_date_is_allowed(transcript, raw_item):
    raw_item["due_date"] = None
    assert validate_item(raw_item, transcript).due_date is None


@pytest.mark.parametrize("bad", ["2026/09/16", "20260916", "2026-02-30", "next week", 20260916, "2026-09-16\n"])
def test_rejects_malformed_due_dates(transcript, raw_item, bad):
    raw_item["due_date"] = bad
    assert "not a valid YYYY-MM-DD" in validate_item(raw_item, transcript).reasons[0]


def test_rejects_due_date_before_meeting(transcript, raw_item):
    raw_item["due_date"] = "2026-09-01"
    assert "before the meeting" in validate_item(raw_item, transcript).reasons[0]


@pytest.mark.parametrize("bad", [1.5, -0.1, "0.9", None, True])
def test_rejects_bad_confidence(transcript, raw_item, bad):
    raw_item["confidence"] = bad
    assert "confidence" in validate_item(raw_item, transcript).reasons[0]


def test_collects_every_reason(transcript):
    result = validate_item({"task": "", "owner": "X", "confidence": 3, "quote": ""}, transcript)
    assert len(result.reasons) == 4


def test_validate_items_splits_good_and_bad(transcript, raw_item):
    result = validate_items([raw_item, "not a dict", {**raw_item, "owner": "Nobody"}], transcript)
    assert len(result.accepted) == 1
    assert len(result.rejected) == 2
    assert result.rejected[0].reasons == ("item is not an object",)
