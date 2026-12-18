"""Deterministic checks that every proposed item is grounded in the transcript.

The model proposes; this module decides what a human even gets to see as a valid
candidate. An item is rejected (with reasons) if its supporting quote is not
literally in the transcript, its owner is not an attendee, or its fields are malformed.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from .models import ActionItem, Rejection, Transcript, ValidationResult

MIN_QUOTE_CHARS = 12
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_QUOTE_CHARS = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"'})


def normalize(text: str) -> str:
    """Lower-case, unify curly quotes and collapse whitespace for robust matching."""
    return re.sub(r"\s+", " ", text.translate(_QUOTE_CHARS)).strip().lower()


def quote_in_transcript(quote: str, transcript: Transcript) -> bool:
    return normalize(quote) in normalize(transcript.body)


def _resolve_owner(owner: str, attendees: tuple[str, ...]) -> str | None:
    """Map an owner string to the canonical attendee name (case-insensitive exact match)."""
    wanted = normalize(owner)
    for name in attendees:
        if normalize(name) == wanted:
            return name
    return None


def _parse_iso_date(value: Any) -> date | None:
    if not isinstance(value, str) or not _ISO_DATE.fullmatch(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:  # e.g. 2026-02-30
        return None


def validate_item(raw: Any, transcript: Transcript) -> ActionItem | Rejection:
    if not isinstance(raw, dict):
        return Rejection(raw={"value": raw}, reasons=("item is not an object",))

    reasons: list[str] = []

    task = raw.get("task")
    if not isinstance(task, str) or not task.strip():
        reasons.append("task is missing or empty")

    owner = raw.get("owner")
    canonical_owner = _resolve_owner(owner, transcript.attendees) if isinstance(owner, str) else None
    if canonical_owner is None:
        reasons.append(f"owner {owner!r} is not a meeting attendee")

    due: date | None = None
    raw_due = raw.get("due_date")
    if raw_due is not None:
        due = _parse_iso_date(raw_due)
        if due is None:
            reasons.append(f"due_date {raw_due!r} is not a valid YYYY-MM-DD date")
        elif due < transcript.meeting_date:
            reasons.append(f"due_date {due} is before the meeting ({transcript.meeting_date})")

    confidence = raw.get("confidence")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
        reasons.append(f"confidence {confidence!r} is not a number between 0 and 1")

    quote = raw.get("quote")
    if not isinstance(quote, str) or len(quote.strip()) < MIN_QUOTE_CHARS:
        reasons.append("supporting quote is missing or too short")
    elif not quote_in_transcript(quote, transcript):
        reasons.append("supporting quote does not appear in the transcript")

    if reasons:
        return Rejection(raw=raw, reasons=tuple(reasons))
    return ActionItem(
        task=task.strip(),
        owner=canonical_owner,
        due_date=due,
        confidence=float(confidence),
        quote=quote.strip(),
    )


def validate_items(raw_items: list[Any], transcript: Transcript) -> ValidationResult:
    result = ValidationResult()
    for raw in raw_items:
        outcome = validate_item(raw, transcript)
        if isinstance(outcome, ActionItem):
            result.accepted.append(outcome)
        else:
            result.rejected.append(outcome)
    return result
