"""Load transcripts stored as a small header block, a '---' line, then the dialogue."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from .models import Transcript

REQUIRED_HEADERS = ("TITLE", "DATE", "ATTENDEES")


class TranscriptError(ValueError):
    """The transcript file is missing required structure."""


def parse_transcript(text: str, transcript_id: str) -> Transcript:
    header_text, sep, body = text.partition("\n---\n")
    if not sep:
        raise TranscriptError(f"{transcript_id}: missing '---' line between header and body")

    headers: dict[str, str] = {}
    for line in header_text.strip().splitlines():
        key, colon, value = line.partition(":")
        if not colon:
            raise TranscriptError(f"{transcript_id}: malformed header line {line!r}")
        headers[key.strip().upper()] = value.strip()

    missing = [h for h in REQUIRED_HEADERS if not headers.get(h)]
    if missing:
        raise TranscriptError(f"{transcript_id}: missing header(s) {', '.join(missing)}")

    try:
        meeting_date = date.fromisoformat(headers["DATE"])
    except ValueError as exc:
        raise TranscriptError(f"{transcript_id}: DATE must be YYYY-MM-DD") from exc

    attendees = tuple(a.strip() for a in headers["ATTENDEES"].split(",") if a.strip())
    if not body.strip():
        raise TranscriptError(f"{transcript_id}: transcript body is empty")

    return Transcript(
        transcript_id=transcript_id,
        title=headers["TITLE"],
        company=headers.get("COMPANY", ""),
        meeting_date=meeting_date,
        attendees=attendees,
        body=body.strip(),
    )


def load_transcript(path: str | Path) -> Transcript:
    path = Path(path)
    return parse_transcript(path.read_text(encoding="utf-8"), path.stem)
