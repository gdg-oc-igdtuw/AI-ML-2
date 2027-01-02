"""CLI error handling for run.py evaluate."""

import subprocess
import sys
from pathlib import Path

from cheatstreet.exchange import Event, save_events

RUN_PY = Path(__file__).resolve().parents[2] / "run.py"
HEADER = "seq,step,kind,trader,side,price,qty,order_id,mid,other,other_order_id\n"


def run_evaluate(path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(RUN_PY), "evaluate", "--events", str(path)],
        capture_output=True,
        text=True,
        check=False,
    )


def test_evaluate_missing_file(tmp_path):
    result = run_evaluate(tmp_path / "missing.csv")
    assert result.returncode != 0
    assert "Traceback" not in result.stderr
    assert len(result.stderr.strip().splitlines()) == 1
    assert "missing.csv" in result.stderr


def test_evaluate_header_only_file(tmp_path):
    path = tmp_path / "empty.csv"
    path.write_text(HEADER, encoding="utf-8")
    result = run_evaluate(path)
    assert result.returncode != 0
    assert "Traceback" not in result.stderr
    assert len(result.stderr.strip().splitlines()) == 1
    assert "no events" in result.stderr


def test_evaluate_missing_columns(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("seq,step,kind\n1,1,NEW\n", encoding="utf-8")
    result = run_evaluate(path)
    assert result.returncode != 0
    assert "Traceback" not in result.stderr
    assert len(result.stderr.strip().splitlines()) == 1
    assert "missing these columns" in result.stderr


def test_evaluate_log_too_short(tmp_path):
    path = tmp_path / "short.csv"
    save_events(
        [Event(seq=1, step=10, kind="NEW", trader="A", side="BUY", price=10000, qty=5, order_id=1, mid=10000.0)],
        path,
    )
    result = run_evaluate(path)
    assert result.returncode != 0
    assert "Traceback" not in result.stderr
    assert len(result.stderr.strip().splitlines()) == 1
    assert "too short" in result.stderr
