"""Writes up the evidence after an accusation. It never decides who is guilty.

Three steps, all of them readable:
  1. evidence()  compares the trader with everyone else in the same window.
  2. search()    finds the pattern cards that match that evidence (TF-IDF, the
                 "retrieval" half of RAG). Cards live in knowledge/pattern_cards.md.
  3. write_report()  fills in a template and cites the cards and event numbers it used.

There is no language model in the baseline. Adding an optional local one, with a
check that it only cites real evidence, is an open issue.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from statistics import median

from sklearn.feature_extraction.text import TfidfVectorizer

from .exchange import Event
from .features import FEATURES, WINDOW, to_dicts, trader_features

CARDS_FILE = Path(__file__).resolve().parents[2] / "knowledge" / "pattern_cards.md"


@dataclass(frozen=True)
class Card:
    card_id: str
    title: str
    text: str


@lru_cache(maxsize=1)
def load_cards() -> tuple[Card, ...]:
    parts = re.split(r"^## ", CARDS_FILE.read_text(encoding="utf-8"), flags=re.MULTILINE)[1:]
    cards = []
    for part in parts:
        heading, _, body = part.partition("\n")
        card_id, _, title = heading.partition(":")
        cards.append(Card(card_id.strip(), title.strip(), body.strip()))
    return tuple(cards)


def search(query: str, top: int = 2) -> list[Card]:
    """The cards most similar to the query, best first. Cards with nothing in common are left out."""
    cards = load_cards()
    vectors = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
    matrix = vectors.fit_transform([f"{c.title} {c.text}" for c in cards])
    scores = (matrix @ vectors.transform([query]).T).toarray().ravel()
    ranked = sorted(zip(scores, cards, strict=True), key=lambda pair: -pair[0])
    return [card for score, card in ranked[:top] if score > 0]


def evidence(events: list[Event], trader: str, now: int) -> list[dict]:
    """The features where this trader differs most from the typical trader."""
    table = {t: to_dicts(row) for t, row in trader_features(events, now).items()}
    if trader not in table:
        return []
    found = []
    for name, meaning in FEATURES.items():
        others = [row[name] for t, row in table.items() if t != trader]
        typical = median(others) if others else 0.0
        spread = median(abs(v - typical) for v in others) if others else 0.0
        value = table[trader][name]
        found.append(
            {
                "feature": name,
                "meaning": meaning,
                "value": round(value, 2),
                "typical": round(typical, 2),
                "gap": round(min(99.0, (value - typical) / (spread + 0.05)), 1),
            }
        )
    return sorted((f for f in found if f["gap"] > 1), key=lambda f: -f["gap"])[:4]


def key_events(events: list[Event], trader: str, now: int, most: int = 8) -> list[Event]:
    """The trader's biggest recent actions, in the order they happened."""
    mine = [e for e in events if now - WINDOW < e.step <= now and trader in (e.trader, e.other)]
    return sorted(sorted(mine, key=lambda e: -e.qty)[:most], key=lambda e: e.seq)


def write_report(events: list[Event], trader: str, now: int) -> dict:
    facts = evidence(events, trader, now)
    cards = search(" ".join(f"{f['feature'].replace('_', ' ')} {f['meaning']}" for f in facts)) if facts else []
    timeline = key_events(events, trader, now)
    lines = [f"Case file: {trader}, steps {max(0, now - WINDOW) + 1} to {now}", "", "What stands out:"]
    lines += [f"  - {f['meaning']}: {f['value']} (a typical trader: {f['typical']})" for f in facts]
    if not facts:
        lines.append("  - nothing unusual")
    lines += ["", "Biggest actions:"]
    lines += [f"  [event {e.seq}] step {e.step}: {describe(e, trader)}" for e in timeline]
    lines += ["", "Patterns to compare with:"]
    lines += [f"  [{c.card_id}] {c.title}" for c in cards] or ["  none matched"]
    lines += ["", "This is a summary of evidence, not a verdict. Similar behaviour can be honest."]
    return {
        "trader": trader,
        "step": now,
        "evidence": facts,
        "events": [{"seq": e.seq, "step": e.step, "text": describe(e, trader)} for e in timeline],
        "cards": [{"id": c.card_id, "title": c.title, "text": c.text} for c in cards],
        "text": "\n".join(lines),
    }


def describe(event: Event, trader: str) -> str:
    price = f"Rs {event.price / 100:.2f}"
    if event.kind == "TRADE":
        bought = (event.side == "BUY") == (event.trader == trader)
        other = event.other if event.trader == trader else event.trader
        return f"{'bought' if bought else 'sold'} {event.qty} at {price} (with {other})"
    word = "placed" if event.kind == "NEW" else "cancelled"
    return f"{word} a {event.side} order for {event.qty} at {price}"
