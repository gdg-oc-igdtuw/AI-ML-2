"""Tests for `run.py demo --save`."""

import subprocess
import sys
from pathlib import Path

from cheatstreet.exchange import load_events

RUN_PY = Path(__file__).resolve().parents[2] / "run.py"


def _run(*args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(RUN_PY), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def test_demo_save_writes_events_readable_by_evaluate(tmp_path):
    csv_path = tmp_path / "layerer.csv"
    demo_result = _run("demo", "--cheat", "layerer", "--save", str(csv_path), cwd=tmp_path)
    assert demo_result.returncode == 0, demo_result.stderr
    assert csv_path.exists()
    events = load_events(csv_path)
    assert events
    assert str(csv_path) in demo_result.stdout

    eval_result = _run("evaluate", "--events", str(csv_path), cwd=tmp_path)
    assert eval_result.returncode == 0, eval_result.stderr
    assert "step   trader   suspicion" in eval_result.stdout


def test_demo_without_save_writes_no_files(tmp_path):
    result = _run("demo", "--cheat", "spoofer", cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    assert list(tmp_path.iterdir()) == []
