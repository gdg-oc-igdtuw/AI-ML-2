"""Tests for `run.py --detector`."""

import subprocess
import sys
from pathlib import Path

from cheatstreet import models
from cheatstreet.exchange import save_events
from cheatstreet.simulation import Market

RUN_PY = Path(__file__).resolve().parents[2] / "run.py"


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(RUN_PY), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _sample_events(tmp_path: Path) -> Path:
    market = Market(1, ["spoofer"])
    for _ in range(50):
        market.step()
    path = tmp_path / "events.csv"
    save_events(market.ex.events, path)
    return path


def test_demo_accepts_rules_detector():
    result = _run("demo", "--detector", "rules")
    assert result.returncode == 0, result.stderr
    assert "Detector: rules" in result.stdout


def test_evaluate_accepts_rules_detector(tmp_path):
    events = _sample_events(tmp_path)
    result = _run("evaluate", "--events", str(events), "--detector", "rules")
    assert result.returncode == 0, result.stderr
    assert "step   trader   suspicion" in result.stdout


def test_unknown_detector_lists_valid_names(tmp_path):
    events = _sample_events(tmp_path)
    for cmd in (("demo", "--detector", "nope"), ("evaluate", "--events", str(events), "--detector", "nope")):
        result = _run(*cmd)
        assert result.returncode != 0
        for name in models.DETECTORS:
            assert name in result.stderr


def test_untrained_detector_prompts_training(monkeypatch, tmp_path):
    original_load = models.load
    monkeypatch.setattr(models, "load", lambda name: original_load(name, folder=tmp_path))
    events = _sample_events(tmp_path)
    import run

    for args in (["demo", "--detector", "logistic"], ["evaluate", "--events", str(events), "--detector", "logistic"]):
        monkeypatch.setattr(sys, "argv", ["run.py", *args])
        try:
            run.main()
        except SystemExit as exc:
            assert "python run.py train" in str(exc)
        else:
            raise AssertionError("expected SystemExit for untrained detector")


def test_demo_without_detector_uses_default_fallback():
    result = _run("demo")
    assert result.returncode == 0, result.stderr
    assert "Detector:" in result.stdout
