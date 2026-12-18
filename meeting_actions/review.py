"""Human-in-the-loop approval gate.

``ApprovedItem`` can only be created through ``review_items`` (enforced with a private
token), and the tracker only accepts ``ApprovedItem``. So there is no code path that
writes a task the reviewer did not explicitly approve.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from .models import ActionItem

_GATE = object()


class Decision(Enum):
    APPROVE = "approve"
    REJECT = "reject"
    STOP = "stop"  # reject this and every remaining item


@dataclass(frozen=True, slots=True)
class ApprovedItem:
    item: ActionItem
    transcript_id: str
    _token: object

    def __post_init__(self) -> None:
        if self._token is not _GATE:
            raise PermissionError("ApprovedItem can only be created by review_items()")


def review_items(
    items: list[ActionItem],
    transcript_id: str,
    decide: Callable[[ActionItem], Decision],
) -> list[ApprovedItem]:
    approved: list[ApprovedItem] = []
    for item in items:
        decision = decide(item)
        if decision is Decision.STOP:
            break
        if decision is Decision.APPROVE:
            approved.append(ApprovedItem(item=item, transcript_id=transcript_id, _token=_GATE))
    return approved


def format_item(item: ActionItem, min_confidence: float) -> str:
    due = item.due_date.isoformat() if item.due_date else "no due date"
    flag = "  [LOW CONFIDENCE - check carefully]" if item.confidence < min_confidence else ""
    return (
        f"  Task:       {item.task}\n"
        f"  Owner:      {item.owner}\n"
        f"  Due:        {due}\n"
        f"  Confidence: {item.confidence:.2f}{flag}\n"
        f'  Evidence:   "{item.quote}"'
    )


def prompt_decider(
    min_confidence: float,
    input_fn: Callable[[str], str] = input,
    print_fn: Callable[[str], None] = print,
) -> Callable[[ActionItem], Decision]:
    """Interactive decider. Anything other than an explicit 'y' rejects (default deny)."""

    def decide(item: ActionItem) -> Decision:
        print_fn("\n" + format_item(item, min_confidence))
        try:
            answer = input_fn("  Create this task? [y]es / [n]o / [q]uit: ").strip().lower()
        except EOFError:
            print_fn("  (no input; rejecting remaining items)")
            return Decision.STOP
        if answer in ("y", "yes"):
            return Decision.APPROVE
        if answer in ("q", "quit"):
            return Decision.STOP
        return Decision.REJECT

    return decide
