import json

import pytest

from meeting_actions.review import ApprovedItem, Decision, prompt_decider, review_items
from meeting_actions.tracker import MockTaskTracker
from tests.conftest import make_item


def approve_all(items, transcript_id="t1"):
    return review_items(items, transcript_id, lambda _: Decision.APPROVE)


def test_approved_item_cannot_be_forged():
    with pytest.raises(PermissionError):
        ApprovedItem(item=make_item(), transcript_id="t1", _token=object())


def test_review_respects_each_decision():
    items = [make_item(task="a"), make_item(task="b"), make_item(task="c"), make_item(task="d")]
    decisions = iter([Decision.APPROVE, Decision.REJECT, Decision.APPROVE, Decision.APPROVE])
    approved = review_items(items, "t1", lambda _: next(decisions))
    assert [a.item.task for a in approved] == ["a", "c", "d"]


def test_stop_rejects_remaining_items():
    decisions = iter([Decision.APPROVE, Decision.STOP])
    approved = review_items([make_item(task="a"), make_item(task="b"), make_item(task="c")], "t1",
                            lambda _: next(decisions))
    assert [a.item.task for a in approved] == ["a"]


@pytest.mark.parametrize("answer, expected", [("y", Decision.APPROVE), ("YES", Decision.APPROVE),
                                              ("n", Decision.REJECT), ("", Decision.REJECT),
                                              ("sure", Decision.REJECT), ("q", Decision.STOP)])
def test_prompt_decider_is_default_deny(answer, expected):
    decide = prompt_decider(0.5, input_fn=lambda _: answer, print_fn=lambda _: None)
    assert decide(make_item()) is expected


def test_prompt_decider_stops_on_eof():
    def eof(_):
        raise EOFError

    assert prompt_decider(0.5, input_fn=eof, print_fn=lambda _: None)(make_item()) is Decision.STOP


def test_prompt_decider_flags_low_confidence():
    shown = []
    prompt_decider(0.5, input_fn=lambda _: "n", print_fn=shown.append)(make_item(confidence=0.3))
    assert "LOW CONFIDENCE" in shown[0]


def test_tracker_refuses_unapproved_items():
    with pytest.raises(TypeError, match="human-approved"):
        MockTaskTracker().create_task(make_item())


def test_tracker_is_idempotent():
    tracker = MockTaskTracker()
    (first,) = approve_all([make_item()])
    (again,) = approve_all([make_item(task="  send the PRICING deck to sales ")])
    task1, created1 = tracker.create_task(first)
    task2, created2 = tracker.create_task(again)
    assert created1 and not created2
    assert task1.task_id == task2.task_id
    assert len(tracker.list_tasks()) == 1


def test_same_task_in_different_meetings_is_not_deduplicated():
    tracker = MockTaskTracker()
    tracker.create_task(approve_all([make_item()], "t1")[0])
    tracker.create_task(approve_all([make_item()], "t2")[0])
    assert len(tracker.list_tasks()) == 2


def test_tracker_persists_to_disk(tmp_path):
    path = tmp_path / "nested" / "tasks.json"
    task, _ = MockTaskTracker(path).create_task(approve_all([make_item()])[0])
    assert json.loads(path.read_text())[0]["assignee"] == "Marcus Ode"
    reloaded = MockTaskTracker(path).list_tasks()
    assert reloaded == [task]
    assert reloaded[0].evidence == make_item().quote
