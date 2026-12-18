"""Score extracted action items against hand-labelled gold items."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from .models import ActionItem

STOPWORDS = frozenset(
    "a an and are as at be before by for from in into is it of on or so the to up with".split()
)
MATCH_THRESHOLD = 0.3


@dataclass(frozen=True, slots=True)
class GoldItem:
    task: str
    owner: str
    due_date: date | None


@dataclass(slots=True)
class Score:
    true_pos: int = 0
    false_pos: int = 0
    false_neg: int = 0
    due_correct: int = 0
    rejected: int = 0  # items the grounding validator blocked
    misses: list[str] = field(default_factory=list)
    extras: list[str] = field(default_factory=list)

    def add(self, other: "Score") -> None:
        self.true_pos += other.true_pos
        self.false_pos += other.false_pos
        self.false_neg += other.false_neg
        self.due_correct += other.due_correct
        self.rejected += other.rejected
        self.misses += other.misses
        self.extras += other.extras

    @property
    def precision(self) -> float:
        denom = self.true_pos + self.false_pos
        return self.true_pos / denom if denom else 1.0

    @property
    def recall(self) -> float:
        denom = self.true_pos + self.false_neg
        return self.true_pos / denom if denom else 1.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p + r else 0.0

    @property
    def due_accuracy(self) -> float:
        return self.due_correct / self.true_pos if self.true_pos else 0.0


def tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOPWORDS}


def similarity(a: str, b: str) -> float:
    ta, tb = tokens(a), tokens(b)
    return len(ta & tb) / len(ta | tb) if ta | tb else 0.0


def parse_gold(data: dict) -> list[GoldItem]:
    return [
        GoldItem(
            task=g["task"],
            owner=g["owner"],
            due_date=date.fromisoformat(g["due_date"]) if g.get("due_date") else None,
        )
        for g in data["action_items"]
    ]


def score_transcript(predicted: list[ActionItem], gold: list[GoldItem], rejected: int = 0) -> Score:
    """Greedy one-to-one matching: owner must match exactly, task text must be similar."""
    pairs = sorted(
        (
            (similarity(p.task, g.task), pi, gi)
            for pi, p in enumerate(predicted)
            for gi, g in enumerate(gold)
            if p.owner.lower() == g.owner.lower()
        ),
        reverse=True,
    )
    used_p: set[int] = set()
    used_g: set[int] = set()
    score = Score(rejected=rejected)
    for sim, pi, gi in pairs:
        if sim < MATCH_THRESHOLD or pi in used_p or gi in used_g:
            continue
        used_p.add(pi)
        used_g.add(gi)
        score.true_pos += 1
        if predicted[pi].due_date == gold[gi].due_date:
            score.due_correct += 1
    score.false_pos = len(predicted) - len(used_p)
    score.false_neg = len(gold) - len(used_g)
    score.extras = [f"{p.owner}: {p.task}" for i, p in enumerate(predicted) if i not in used_p]
    score.misses = [f"{g.owner}: {g.task}" for i, g in enumerate(gold) if i not in used_g]
    return score
