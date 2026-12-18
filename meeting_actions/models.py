"""Core data types shared across the pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True, slots=True)
class Transcript:
    transcript_id: str
    title: str
    company: str
    meeting_date: date
    attendees: tuple[str, ...]
    body: str


@dataclass(frozen=True, slots=True)
class ActionItem:
    """One candidate action item as proposed by the extractor."""

    task: str
    owner: str
    due_date: date | None
    confidence: float
    quote: str


@dataclass(frozen=True, slots=True)
class Rejection:
    """A proposed item that failed validation, with every reason it failed."""

    raw: dict
    reasons: tuple[str, ...]


@dataclass(slots=True)
class ValidationResult:
    accepted: list[ActionItem] = field(default_factory=list)
    rejected: list[Rejection] = field(default_factory=list)
