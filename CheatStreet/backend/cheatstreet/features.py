"""Turns the event log into numbers a detector can learn from.

One row describes one trader over the last WINDOW steps. Only public events are
used. Trader ids, bot names and labels never go in, and a test checks that.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from statistics import median

from .exchange import BUY, TICK_SIZE, Event

WINDOW = 50  # how far back a check looks
CHECK_EVERY = 25  # how often the detector checks

# name -> what it means, shown in the dashboard and in reports
FEATURES = {
    "orders": "orders placed",
    "cancel_ratio": "share of their orders they cancelled",
    "cancelled_volume": "share of the quantity they ordered that they cancelled",
    "biggest_order": "their biggest order, compared with a typical order in the market",
    "cancel_speed": "how quickly cancelled orders vanished (1 = same step, 0 = never)",
    "distance": "how far from the mid price their orders were, in ticks",
    "one_sided_cancels": "how much their cancelled quantity was all on one side",
    "opposite_fills": "share of their trading done on one side while bigger orders waited on the other",
    "main_partner": "share of their trading done with a single other trader",
    "volume_share": "share of all trading in the market",
    "aggressive": "share of their trading where they crossed the spread",
    "round_trip": "how evenly they bought and sold (1 = bought as much as they sold)",
}


def trader_features(events: list[Event], now: int) -> dict[str, list[float]]:
    """{trader: [one number per entry of FEATURES]} for everyone active in the window."""
    start = now - WINDOW
    placed: dict[str, list[Event]] = defaultdict(list)
    cancelled: dict[str, list[Event]] = defaultdict(list)
    trades: dict[str, list[tuple[str, int, str, bool, int]]] = defaultdict(list)
    placed_at: dict[int, Event] = {}
    total_volume = 0

    first = len(events)
    while first > 0 and events[first - 1].step > start:
        first -= 1
    for event in events[first:]:
        if event.step > now:
            break
        if event.kind == "NEW":
            placed[event.trader].append(event)
            placed_at[event.order_id] = event
        elif event.kind == "CANCEL":
            cancelled[event.trader].append(event)
        else:
            total_volume += event.qty
            other_side = "SELL" if event.side == BUY else BUY
            trades[event.trader].append((event.side, event.qty, event.other, True, event.seq))
            trades[event.other].append((other_side, event.qty, event.trader, False, event.seq))

    sizes = [e.qty for many in placed.values() for e in many]
    typical = median(sizes) if sizes else 1
    return {
        trader: _row(placed[trader], cancelled[trader], trades[trader], placed_at, typical, total_volume)
        for trader in sorted(set(placed) | set(cancelled) | set(trades))
    }


def _row(placed, cancelled, trades, placed_at, typical, total_volume) -> list[float]:
    ordered_qty = sum(e.qty for e in placed)
    cancelled_qty = sum(e.qty for e in cancelled)
    side_qty = Counter()
    for event in cancelled:
        side_qty[event.side] += event.qty
    speeds = [1 / (1 + e.step - placed_at[e.order_id].step) for e in cancelled if e.order_id in placed_at]

    traded = sum(t[1] for t in trades)
    bought = sum(t[1] for t in trades if t[0] == BUY)
    partners = Counter()
    for _, qty, other, _, _ in trades:
        partners[other] += qty

    # The spoofing fingerprint: selling while your own, bigger, buy orders sit in the
    # book and are later cancelled (or the same thing the other way round).
    opposite = 0
    for side, qty, _, _, seq in trades:
        waiting = sum(
            e.qty
            for e in cancelled
            # An order placed before this window isn't in placed_at, so it was already waiting.
            if e.side != side and e.seq > seq and (e.order_id not in placed_at or placed_at[e.order_id].seq < seq)
        )
        if waiting > 2 * qty:
            opposite += qty

    return [
        float(len(placed)),
        min(1.0, len(cancelled) / max(1, len(placed))),
        min(1.0, cancelled_qty / max(1, ordered_qty)),
        max((e.qty for e in placed), default=0) / typical,
        sum(speeds) / len(speeds) if speeds else 0.0,
        sum(abs(e.price - e.mid) for e in placed) / max(1, len(placed)) / TICK_SIZE,
        abs(2 * side_qty[BUY] - cancelled_qty) / max(1, cancelled_qty),
        opposite / max(1, traded),
        max(partners.values(), default=0) / max(1, traded),
        traded / max(1, total_volume),
        sum(t[1] for t in trades if t[3]) / max(1, traded),
        1 - abs(2 * bought - traded) / traded if traded else 0.0,
    ]


def to_dicts(row: list[float]) -> dict[str, float]:
    return dict(zip(FEATURES, row, strict=True))
