from datetime import date

from eval.run_eval import evaluate, main
from meeting_actions.evaluation import GoldItem, score_transcript, similarity
from meeting_actions.extractor import FixtureExtractor
from tests.conftest import DATA, make_item

GOLD = [GoldItem("Send the pricing deck to sales", "Marcus Ode", date(2026, 9, 16))]


def test_similarity_ignores_stopwords_and_case():
    assert similarity("Send THE deck to sales", "send deck sales") == 1.0
    assert similarity("Book the venue", "Fix the bug") == 0.0


def test_perfect_match():
    s = score_transcript([make_item()], GOLD)
    assert (s.true_pos, s.false_pos, s.false_neg, s.due_correct) == (1, 0, 0, 1)
    assert s.f1 == 1.0


def test_wrong_owner_is_a_false_positive_and_a_miss():
    s = score_transcript([make_item(owner="Priya Raman")], GOLD)
    assert (s.true_pos, s.false_pos, s.false_neg) == (0, 1, 1)


def test_unrelated_task_does_not_match():
    s = score_transcript([make_item(task="Organise the team offsite")], GOLD)
    assert s.true_pos == 0


def test_wrong_due_date_still_matches_but_lowers_due_accuracy():
    s = score_transcript([make_item(due_date=None)], GOLD)
    assert s.true_pos == 1 and s.due_accuracy == 0.0


def test_each_gold_item_matches_at_most_once():
    s = score_transcript([make_item(), make_item()], GOLD)
    assert (s.true_pos, s.false_pos) == (1, 1)


def test_empty_prediction_and_gold():
    s = score_transcript([], [])
    assert s.precision == 1.0 and s.recall == 1.0


def test_offline_eval_regression():
    """Pins the offline numbers documented in the README."""
    total, confident, _ = evaluate(FixtureExtractor(DATA / "fixtures"), DATA, min_confidence=0.5)
    assert (total.true_pos, total.false_pos, total.false_neg, total.rejected) == (11, 1, 0, 1)
    assert total.due_correct == 10
    assert (confident.true_pos, confident.false_pos) == (11, 0)


def test_eval_cli_fails_below_threshold(capsys):
    assert main(["--offline", "--min-f1", "0.99"]) == 1
    assert main(["--offline", "--min-f1", "0.9"]) == 0
    assert "precision 0.92" in capsys.readouterr().out
