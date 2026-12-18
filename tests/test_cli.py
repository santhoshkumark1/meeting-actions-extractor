import io
import json

from meeting_actions.cli import main
from tests.conftest import DATA

TRANSCRIPT = str(DATA / "transcripts" / "03_kestrel_bay_it.txt")


def run(monkeypatch, tmp_path, answers, *extra):
    monkeypatch.setattr("sys.stdin", io.StringIO(answers))
    tracker = tmp_path / "tasks.json"
    code = main(["--tracker", str(tracker), "extract", TRANSCRIPT, "--offline", *extra])
    return code, tracker


def test_only_approved_items_reach_the_tracker(monkeypatch, tmp_path, capsys):
    code, tracker = run(monkeypatch, tmp_path, "y\nn\ny\n")
    out = capsys.readouterr().out
    assert code == 0
    assert "Blocked 1 item(s)" in out
    tasks = json.loads(tracker.read_text())
    assert [t["assignee"] for t in tasks] == ["Ana Lima", "Chloe Park"]


def test_no_input_creates_nothing(monkeypatch, tmp_path, capsys):
    code, tracker = run(monkeypatch, tmp_path, "")
    assert code == 0
    assert not tracker.exists()
    assert "Approved 0 of 3" in capsys.readouterr().out


def test_rerun_does_not_duplicate(monkeypatch, tmp_path, capsys):
    run(monkeypatch, tmp_path, "y\ny\ny\n")
    _, tracker = run(monkeypatch, tmp_path, "y\ny\ny\n")
    assert len(json.loads(tracker.read_text())) == 3
    assert "already exists" in capsys.readouterr().out


def test_missing_file_exits_2(capsys, tmp_path):
    assert main(["--tracker", str(tmp_path / "t.json"), "extract", "nope.txt", "--offline"]) == 2
    assert "error:" in capsys.readouterr().err


def test_offline_env_var(monkeypatch, tmp_path):
    monkeypatch.setenv("MAE_OFFLINE", "1")
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert main(["--tracker", str(tmp_path / "t.json"), "extract", TRANSCRIPT]) == 0


def test_tasks_command(monkeypatch, tmp_path, capsys):
    _, tracker = run(monkeypatch, tmp_path, "y\n")
    capsys.readouterr()
    assert main(["--tracker", str(tracker), "tasks"]) == 0
    assert "Ana Lima" in capsys.readouterr().out
