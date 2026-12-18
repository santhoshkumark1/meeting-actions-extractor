"""A mock task tracker backed by a JSON file (or memory). Stands in for a real tracker API."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from .review import ApprovedItem


@dataclass(frozen=True, slots=True)
class Task:
    task_id: str
    title: str
    assignee: str
    due_date: str | None
    source_transcript: str
    evidence: str


def idempotency_key(approved: ApprovedItem) -> str:
    """Same transcript + owner + task text => same key, so re-running never duplicates tasks."""
    item = approved.item
    raw = f"{approved.transcript_id}|{item.owner.lower()}|{' '.join(item.task.lower().split())}"
    return hashlib.sha256(raw.encode()).hexdigest()[:12]


class MockTaskTracker:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else None
        self._tasks: dict[str, Task] = {}
        if self.path and self.path.exists():
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self._tasks = {t["task_id"]: Task(**t) for t in data}

    def create_task(self, approved: ApprovedItem) -> tuple[Task, bool]:
        """Create a task from an approved item. Returns (task, created)."""
        if not isinstance(approved, ApprovedItem):
            raise TypeError("only human-approved items can be written to the tracker")
        task_id = f"TASK-{idempotency_key(approved)}"
        if task_id in self._tasks:
            return self._tasks[task_id], False
        item = approved.item
        task = Task(
            task_id=task_id,
            title=item.task,
            assignee=item.owner,
            due_date=item.due_date.isoformat() if item.due_date else None,
            source_transcript=approved.transcript_id,
            evidence=item.quote,
        )
        self._tasks[task_id] = task
        self._save()
        return task, True

    def list_tasks(self) -> list[Task]:
        return list(self._tasks.values())

    def _save(self) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps([asdict(t) for t in self._tasks.values()], indent=2), encoding="utf-8")
        tmp.replace(self.path)  # atomic on POSIX, so a crash never leaves a half-written file
