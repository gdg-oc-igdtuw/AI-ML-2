"""The detectors: who looks suspicious, and is it suspicious enough to accuse them?

Every detector has the same three methods, so the game and the results table treat
them all alike. To add one, write a class and put `@register_detector("name")`
above it.

    fit(X, y)     learn from training rows (X is a list of feature rows, y is 0/1)
    score(X)      one number from 0 (fine) to 1 (very suspicious) per row
    threshold     set for you by `pick_threshold`, never by hand
"""

from __future__ import annotations

import json
import pickle
import random
from collections import defaultdict
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .features import FEATURES
from .simulation import CHEAT_KINDS, Row, build_dataset

DETECTORS: dict[str, type[Detector]] = {}
MODEL_DIR = Path(__file__).resolve().parents[2] / "models"
BEST_DETECTOR = "boosting"  # used by the demo and the results page
GAME_DETECTOR = "logistic"  # a fair opponent: beatable, but not by being greedy
LEVELS = {"rules": "simple, has a blind spot", "logistic": "fair fight", "dense": "hard", "boosting": "very hard"}
FALSE_ACCUSATION_TARGET = 0.10  # at most 1 market in 10 may accuse an honest trader


def register_detector(name: str):
    def add(cls: type[Detector]) -> type[Detector]:
        cls.name = name
        DETECTORS[name] = cls
        return cls

    return add


class Detector:
    name = "detector"
    threshold = 0.5

    def fit(self, X, y) -> Detector:
        return self

    def score(self, X) -> np.ndarray:
        raise NotImplementedError


@register_detector("rules")
class Rules(Detector):
    """Two hand-written rules and no learning. The one every model has to beat."""

    threshold = 0.65  # used until you train, which picks a better one

    def score(self, X) -> np.ndarray:
        X = np.asarray(X, dtype=float)
        col = {name: X[:, i] for i, name in enumerate(FEATURES)}
        big = np.clip(col["biggest_order"] / 12, 0, 1)  # so layering, with its smaller orders, slips through
        spoofing = col["opposite_fills"] * col["cancelled_volume"] * big
        washing = np.clip((col["main_partner"] - 0.5) * 2, 0, 1) * np.clip(col["volume_share"] * 3, 0, 1)
        return np.maximum(spoofing, washing)


@register_detector("logistic")
class Logistic(Detector):
    """One weight per feature. Easy to explain."""

    def fit(self, X, y):
        self.model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, class_weight="balanced"))
        self.model.fit(np.asarray(X), y)
        return self

    def score(self, X):
        return self.model.predict_proba(np.asarray(X))[:, 1]


@register_detector("boosting")
class Boosting(Detector):
    """Many small decision trees, each fixing the mistakes of the ones before it."""

    def fit(self, X, y):
        self.model = HistGradientBoostingClassifier(
            max_iter=150, learning_rate=0.06, max_leaf_nodes=15, l2_regularization=1.0, random_state=0
        )
        self.model.fit(np.asarray(X), y)
        return self

    def score(self, X):
        return self.model.predict_proba(np.asarray(X))[:, 1]


@register_detector("dense")
class Dense(Detector):
    """A small neural network in PyTorch. Skipped when PyTorch isn't installed."""

    EPOCHS = 25

    def fit(self, X, y):
        import torch
        from torch import nn

        torch.manual_seed(0)
        X = np.asarray(X, dtype=np.float32)
        self.mean, self.std = X.mean(axis=0), X.std(axis=0) + 1e-6
        inputs = torch.tensor((X - self.mean) / self.std)
        target = torch.tensor(np.asarray(y, dtype=np.float32)).unsqueeze(1)
        self.net = nn.Sequential(
            nn.Linear(X.shape[1], 32), nn.ReLU(), nn.Dropout(0.1), nn.Linear(32, 16), nn.ReLU(), nn.Linear(16, 1)
        )
        loss_fn = nn.BCEWithLogitsLoss()
        optimiser = torch.optim.Adam(self.net.parameters(), lr=3e-3, weight_decay=1e-4)
        for _ in range(self.EPOCHS):
            self.net.train()
            for batch in torch.randperm(len(inputs)).split(256):
                optimiser.zero_grad()
                loss_fn(self.net(inputs[batch]), target[batch]).backward()
                optimiser.step()
        self.net.eval()
        return self

    def score(self, X):
        import torch

        X = np.asarray(X, dtype=np.float32)
        with torch.no_grad():
            return torch.sigmoid(self.net(torch.tensor((X - self.mean) / self.std))).numpy()[:, 0]


# ------------------------------------------------- thresholds and measurement


def split(rows: list[Row]) -> tuple[list[list[float]], list[int]]:
    """Features and labels, ready for fit and score."""
    return [r.features for r in rows], [r.label for r in rows]


def accusations(rows: list[Row], scores) -> dict[int, list[tuple[float, Row]]]:
    """Who each check would pick: the most suspicious trader, one per check, by market."""
    checks: dict[tuple[int, int], list[tuple[float, Row]]] = defaultdict(list)
    for row, score in zip(rows, scores, strict=True):
        checks[(row.sim, row.step)].append((float(score), row))
    picks = defaultdict(list)
    for (sim, _), options in checks.items():
        picks[sim].append(max(options, key=lambda pair: pair[0]))
    return picks


def pick_threshold(rows: list[Row], scores, target: float = FALSE_ACCUSATION_TARGET) -> float:
    """The lowest threshold that keeps false accusations under the target.

    A market counts as a false accusation if any check picks a trader whose label is 0.
    """
    picks = accusations(rows, scores)
    worst = sorted((max((s for s, r in p if not r.label), default=0.0) for p in picks.values()), reverse=True)
    allowed = int(target * len(worst))
    return float(worst[allowed]) + 1e-6  # can pass 1.0, which means: never accuse


def measure(rows: list[Row], scores, threshold: float) -> dict:
    """The numbers that matter in the game, plus PR-AUC."""
    labels = np.array([r.label for r in rows])
    scores = np.asarray(scores)
    picks = accusations(rows, scores)
    cheat_sims = {r.sim: r.kind for r in rows if r.label}
    caught, accused_kinds, false_sims = set(), defaultdict(int), set()
    for sim, options in picks.items():
        for score, row in options:
            if score < threshold:
                continue
            if row.label:
                caught.add(sim)
            else:
                false_sims.add(sim)
                accused_kinds[row.kind] += 1
    by_style = {}
    for kind in CHEAT_KINDS:
        sims = [s for s, k in cheat_sims.items() if k == kind]
        if sims:
            by_style[kind] = round(len(caught & set(sims)) / len(sims), 3)
    return {
        "pr_auc": round(float(average_precision_score(labels, scores)), 3),
        "pr_auc_range": _bootstrap(rows, labels, scores),
        "base_rate": round(float(labels.mean()), 4),
        "caught": round(len(caught) / max(1, len(cheat_sims)), 3),
        "caught_by_style": by_style,
        "false_accusation_rate": round(len(false_sims) / len(picks), 3),
        "wrongly_accused": dict(sorted(accused_kinds.items(), key=lambda kv: -kv[1])),
        "threshold": round(float(threshold), 4),
    }


def _bootstrap(rows, labels, scores, times: int = 200) -> list[float]:
    """90% range for PR-AUC. Resamples whole markets, because rows in one market are related."""
    where = defaultdict(list)
    for i, row in enumerate(rows):
        where[row.sim].append(i)
    sims, rng, values = list(where.values()), random.Random(0), []
    for _ in range(times):
        index = np.concatenate([rng.choice(sims) for _ in sims])
        if labels[index].any():
            values.append(average_precision_score(labels[index], scores[index]))
    return [round(float(np.quantile(values, q)), 3) for q in (0.05, 0.95)] if values else []


# ------------------------------------------------------- training and results


def train_all(train: list[Row], valid: list[Row], names: list[str] | None = None) -> dict[str, Detector]:
    """Fit on `train`, choose thresholds on `valid`. The test markets stay untouched."""
    fitted = {}
    for name in names or DETECTORS:
        try:
            detector = DETECTORS[name]().fit(*split(train))
        except ImportError:
            print(f"  skipping {name}: PyTorch is not installed (see requirements-dl.txt)")
            continue
        detector.threshold = pick_threshold(valid, detector.score(split(valid)[0]))
        fitted[name] = detector
    return fitted


def compare(sims: int = 240, seed: int = 1) -> tuple[dict[str, Detector], dict]:
    """Train everything and produce the results table, including the awkward parts."""
    train = build_dataset(sims, seed)
    valid = build_dataset(sims // 2, seed + 1)
    test = build_dataset(sims // 2, seed + 2)
    X_test, y_test = split(test)
    fitted = train_all(train, valid)
    results = {
        "data": "simulated markets with scripted cheats, not real trading",
        "markets": {"train": sims, "valid": sims // 2, "test": sims // 2},
        "detectors": {n: measure(test, d.score(X_test), d.threshold) for n, d in fitted.items()},
    }
    # If one feature alone is nearly as good as a model, the simulator is too easy.
    columns = np.asarray(X_test)
    single = {n: round(float(average_precision_score(y_test, columns[:, i])), 3) for i, n in enumerate(FEATURES)}
    results["best_single_feature"] = max(single.items(), key=lambda kv: kv[1])

    # Train without one cheating style, then see whether that style still gets caught.
    unseen = {}
    for kind in CHEAT_KINDS:
        fresh = train_all(_without(train, kind), _without(valid, kind), [BEST_DETECTOR])[BEST_DETECTOR]
        unseen[kind] = measure(test, fresh.score(X_test), fresh.threshold)["caught_by_style"].get(kind)
    results["caught_when_style_never_seen"] = unseen
    return fitted, results


def _without(rows: list[Row], kind: str) -> list[Row]:
    """Drop every market that contained this kind of cheat."""
    tainted = {r.sim for r in rows if r.kind == kind}
    return [r for r in rows if r.sim not in tainted]


# ---------------------------------------------------------- saving and loading


def save(detectors: dict[str, Detector], results: dict, folder: Path = MODEL_DIR) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, detector in detectors.items():
        (folder / f"{name}.pkl").write_bytes(pickle.dumps(detector))
    (folder / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")


def load(name: str, folder: Path = MODEL_DIR) -> Detector:
    """A trained detector from disk. Only load files you trained yourself: pickles can run code."""
    if name not in DETECTORS:
        raise KeyError(f"Unknown detector {name!r}. Choose from: {', '.join(DETECTORS)}")
    path = folder / f"{name}.pkl"
    if path.exists():
        return pickle.loads(path.read_bytes())
    if name == "rules":
        return Rules()
    raise FileNotFoundError(f"The {name} detector isn't trained yet. Run: python run.py train")


def choose(wanted: str, folder: Path = MODEL_DIR) -> str:
    """The detector we'd like, or the hand-written rules when it isn't trained yet."""
    return wanted if wanted in available(folder) else "rules"


def available(folder: Path = MODEL_DIR) -> list[str]:
    return [n for n in DETECTORS if n == "rules" or (folder / f"{n}.pkl").exists()]
