"""Bots, features, detectors and the investigator."""

from dataclasses import replace

import pytest

from cheatstreet import models
from cheatstreet.exchange import BUY, SELL, Exchange
from cheatstreet.features import FEATURES, to_dicts, trader_features
from cheatstreet.investigator import load_cards, search, write_report
from cheatstreet.simulation import CHEAT_KINDS, Market, build_dataset


@pytest.fixture(scope="module")
def rows():
    return build_dataset(16, seed=5)


def spoof_by_hand():
    ex = Exchange()
    for step in range(1, 11):
        ex.step = step
        ex.place("buyer", BUY, 10000, 20)
        if step == 2:
            wall = ex.place("crook", BUY, 9980, 400)
        if step in (5, 6):
            ex.place("crook", SELL, 10000, 20)
        if step == 8:
            ex.cancel("crook", wall.order_id)
    return ex.events


def test_same_seed_gives_the_same_market():
    a, b = Market(7, ["spoofer"]), Market(7, ["spoofer"])
    for _ in range(50):
        a.step(), b.step()
    assert a.ex.events == b.ex.events


@pytest.mark.parametrize("kind", CHEAT_KINDS)
def test_every_cheat_cheats_and_is_labelled(kind):
    market = Market(3, [kind])
    for _ in range(300):
        market.step()
    cheats = [t for t, k in market.kinds.items() if k == kind]
    assert len(cheats) == (2 if kind == "wash_trader" else 1)
    assert all(market.episodes[t] for t in cheats)
    traded = {e.trader for e in market.ex.events if e.kind == "TRADE"}
    assert traded & set(cheats)


def test_spoofing_leaves_its_fingerprint():
    table = {t: to_dicts(r) for t, r in trader_features(spoof_by_hand(), 10).items()}
    assert table["crook"]["opposite_fills"] == 1.0
    assert table["crook"]["cancel_ratio"] == pytest.approx(1 / 3)
    assert table["buyer"]["opposite_fills"] == 0.0


def test_features_do_not_depend_on_trader_names():
    events = spoof_by_hand()
    swap = {"crook": "zzz", "buyer": "aaa", "": ""}
    renamed = [replace(e, trader=swap[e.trader], other=swap[e.other]) for e in events]
    before, after = trader_features(events, 10), trader_features(renamed, 10)
    assert before["crook"] == after["zzz"] and before["buyer"] == after["aaa"]


def test_features_never_look_into_the_future():
    market = Market(1, ["layerer"])
    for _ in range(120):
        market.step()
    past = [e for e in market.ex.events if e.step <= 75]
    assert trader_features(market.ex.events, 75) == trader_features(past, 75)


def test_dataset_has_honest_and_cheating_rows(rows):
    assert {r.label for r in rows} == {0, 1}
    assert all(len(r.features) == len(FEATURES) for r in rows)
    assert all(not r.label for r in rows if r.kind not in CHEAT_KINDS)
    assert any(all(r.kind not in CHEAT_KINDS for r in rows if r.sim == sim) for sim in range(16))


@pytest.mark.parametrize("name", list(models.DETECTORS))
def test_detectors_learn_something(name, rows):
    if name == "dense":
        pytest.importorskip("torch")
    X, y = models.split(rows)
    scores = models.DETECTORS[name]().fit(X, y).score(X)
    assert len(scores) == len(X) and scores.min() >= 0 and scores.max() <= 1
    suspicious = [s for s, label in zip(scores, y, strict=True) if label]
    fine = [s for s, label in zip(scores, y, strict=True) if not label]
    assert sum(suspicious) / len(suspicious) > sum(fine) / len(fine)


def test_threshold_limits_false_accusations(rows):
    scores = models.Rules().score(models.split(rows)[0])
    threshold = models.pick_threshold(rows, scores, target=0.0)
    assert models.measure(rows, scores, threshold)["false_accusation_rate"] == 0


def test_saved_detector_gives_the_same_scores(rows, tmp_path):
    X, y = models.split(rows)
    detector = models.DETECTORS["logistic"]().fit(X, y)
    detector.threshold = 0.42
    models.save({"logistic": detector}, {}, tmp_path)
    again = models.load("logistic", tmp_path)
    assert again.threshold == 0.42
    assert list(again.score(X)) == list(detector.score(X))


def test_search_finds_the_right_card():
    assert search("two linked accounts trading with the same partner")[0].card_id == "WASH-1"
    assert search("zzz qqq") == []


def test_cards_have_ids_and_sources():
    cards = load_cards()
    assert len({c.card_id for c in cards}) == len(cards)
    assert all("Source:" in c.text for c in cards)


def test_report_only_cites_real_events():
    events = spoof_by_hand()
    report = write_report(events, "crook", 10)
    assert {e["seq"] for e in report["events"]} <= {e.seq for e in events if "crook" in (e.trader, e.other)}
    assert report["cards"][0]["id"] == "SPOOF-1"
    assert "not a verdict" in report["text"]
