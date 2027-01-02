"""The exchange must be right, because everything else trusts its event log."""

import random

import pytest

from cheatstreet.exchange import BUY, SELL, Exchange, OrderError, load_events, save_events


def trades(ex):
    return [(e.trader, e.other, e.price, e.qty) for e in ex.events if e.kind == "TRADE"]


def test_orders_that_do_not_meet_wait_in_the_book():
    ex = Exchange()
    ex.place("A", BUY, 9990, 10)
    ex.place("B", SELL, 10010, 10)
    assert trades(ex) == []
    assert (ex.best(BUY), ex.best(SELL), ex.mid()) == (9990, 10010, 10000)


def test_trade_happens_at_the_waiting_price():
    ex = Exchange()
    ex.place("A", SELL, 10000, 10)
    ex.place("B", BUY, 10050, 10)
    assert trades(ex) == [("B", "A", 10000, 10)]
    assert not ex.orders


def test_better_price_goes_first():
    ex = Exchange()
    ex.place("dear", SELL, 10020, 5)
    ex.place("cheap", SELL, 10010, 5)
    ex.place("B", BUY, 10020, 5)
    assert trades(ex) == [("B", "cheap", 10010, 5)]


def test_big_order_fills_partly_and_the_rest_waits():
    ex = Exchange()
    ex.place("A", SELL, 10000, 4)
    order = ex.place("B", BUY, 10000, 10)
    assert order.remaining == 6
    assert ex.depth(BUY) == [(10000, 6)]


def test_only_the_owner_can_cancel():
    ex = Exchange()
    order = ex.place("A", BUY, 9990, 10)
    with pytest.raises(OrderError):
        ex.cancel("B", order.order_id)
    ex.cancel("A", order.order_id)
    assert not ex.orders and not ex.books[BUY]


@pytest.mark.parametrize("side,price,qty", [("HOLD", 100, 1), (BUY, 0, 1), (BUY, 100, 0), (SELL, 100, 100_000)])
def test_bad_orders_are_refused(side, price, qty):
    ex = Exchange()
    with pytest.raises(OrderError):
        ex.place("A", side, price, qty)
    assert not ex.events


def test_random_orders_never_break_the_book():
    """After 2000 random actions: no crossed book, and no shares made or lost."""
    rng, ex = random.Random(0), Exchange()
    for _ in range(2000):
        if ex.orders and rng.random() < 0.3:
            order = rng.choice(list(ex.orders.values()))
            ex.cancel(order.trader, order.order_id)
        else:
            ex.place(rng.choice("ABCD"), rng.choice((BUY, SELL)), rng.randint(980, 1020) * 10, rng.randint(1, 50))
        bid, ask = ex.best(BUY), ex.best(SELL)
        assert bid is None or ask is None or bid < ask
    placed = sum(e.qty for e in ex.events if e.kind == "NEW")
    traded = sum(e.qty for e in ex.events if e.kind == "TRADE")
    cancelled = sum(e.qty for e in ex.events if e.kind == "CANCEL")
    assert placed == 2 * traded + cancelled + sum(o.remaining for o in ex.orders.values())


def test_events_survive_a_csv_round_trip(tmp_path):
    ex = Exchange()
    ex.place("A", SELL, 10000, 4)
    ex.place("B", BUY, 10000, 10)
    save_events(ex.events, tmp_path / "events.csv")
    assert load_events(tmp_path / "events.csv") == ex.events


def test_imbalance_empty_buyers_only_and_mixed():
    ex = Exchange()
    assert ex.imbalance() == 0.0

    ex.place("A", BUY, 9990, 30)
    assert ex.imbalance() == 1.0

    ex.place("B", SELL, 10010, 10)
    assert ex.imbalance() == 0.5


def test_imbalance_ignores_named_trader():
    ex = Exchange()
    ex.place("A", BUY, 9990, 30)
    ex.place("B", SELL, 10010, 10)
    assert ex.imbalance(ignore="A") == -1.0


def test_imbalance_excludes_orders_farther_than_100_paise_from_mid():
    ex = Exchange()
    ex.place("A", BUY, 9990, 10)
    ex.place("B", SELL, 10010, 10)
    ex.place("far", BUY, 9890, 100)
    assert ex.imbalance() == 0.0


def test_depth_orders_best_price_first_and_joins_same_price():
    ex = Exchange()
    ex.place("A", BUY, 9980, 4)
    ex.place("B", BUY, 9990, 5)
    ex.place("C", BUY, 9980, 6)
    ex.place("D", SELL, 10020, 3)
    ex.place("E", SELL, 10010, 5)
    ex.place("F", SELL, 10020, 7)

    assert ex.depth(BUY) == [(9990, 5), (9980, 10)]
    assert ex.depth(SELL) == [(10010, 5), (10020, 10)]
