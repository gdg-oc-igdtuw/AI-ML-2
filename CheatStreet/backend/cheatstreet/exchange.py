"""The stock exchange: orders, matching and the event log.

Read this file first. Everything else in CheatStreet either sends orders to the
`Exchange` or reads the events it writes.

Words used here (the full list is in docs/GLOSSARY.md):
  step   one tick of the simulated clock. A game lasts 300 steps.
  paise  prices are whole numbers of paise, so 10000 means Rs 100.00.
  bid    the highest price anyone is willing to pay right now.
  ask    the lowest price anyone is willing to sell at right now.
  mid    halfway between bid and ask.
"""

from __future__ import annotations

import csv
from collections import deque
from dataclasses import asdict, dataclass, fields
from pathlib import Path

BUY = "BUY"
SELL = "SELL"

TICK_SIZE = 10  # the smallest sensible price move, in paise
MAX_ORDER_QTY = 1000


class OrderError(ValueError):
    """Raised when an order breaks a rule. The message is shown to the player."""


@dataclass
class Order:
    order_id: int
    trader: str
    side: str
    price: int
    qty: int
    remaining: int
    step: int  # when it was placed


@dataclass(frozen=True)
class Event:
    """One line of history. Events are only ever added, never edited.

    This is the only thing detectors are allowed to look at. It holds no hint
    about who is cheating. `run.py evaluate --events` reads the same columns from
    a CSV, so a log from another simulator can be scored too.
    """

    seq: int
    step: int
    kind: str  # NEW, TRADE or CANCEL
    trader: str  # who placed or cancelled. For a TRADE: who crossed the spread
    side: str  # the side of `trader`
    price: int
    qty: int
    order_id: int
    mid: float  # mid price just before this event
    other: str = ""  # TRADE only: the trader whose order was waiting
    other_order_id: int = 0  # TRADE only


class Exchange:
    """A limit order book for one stock, matched by price, then by time.

    Each side of the book is a dict: price -> queue of orders. The queue keeps
    the earliest order at the front, which is what gives us time priority.
    """

    def __init__(self, start_price: int = 10_000):
        self.books: dict[str, dict[int, deque[Order]]] = {BUY: {}, SELL: {}}
        self.orders: dict[int, Order] = {}  # open orders only
        self.events: list[Event] = []
        self.step = 0
        self.last_price = start_price
        self._next_order_id = 1

    # ------------------------------------------------------------- reading

    def best(self, side: str) -> int | None:
        """Best price on a side. Scans every price level, which is slow but clear."""
        levels = self.books[side]
        if not levels:
            return None
        return max(levels) if side == BUY else min(levels)

    def mid(self) -> float:
        bid, ask = self.best(BUY), self.best(SELL)
        if bid is None or ask is None:
            return float(self.last_price)
        return (bid + ask) / 2

    def depth(self, side: str, levels: int = 8) -> list[tuple[int, int]]:
        """[(price, total quantity), ...] starting from the best price."""
        prices = sorted(self.books[side], reverse=(side == BUY))[:levels]
        return [(p, sum(o.remaining for o in self.books[side][p])) for p in prices]

    def imbalance(self, ignore: str = "", reach: int = 100) -> float:
        """How lopsided the book is, from -1 (all sellers) to +1 (all buyers).

        Counts orders within `reach` paise of the mid. Bots use this to guess where
        the price is going, which is exactly the weakness a fake wall exploits.
        """
        mid = self.mid()
        total = {BUY: 0, SELL: 0}
        for order in self.orders.values():
            if order.trader != ignore and abs(order.price - mid) <= reach:
                total[order.side] += order.remaining
        both = total[BUY] + total[SELL]
        return (total[BUY] - total[SELL]) / both if both else 0.0

    def open_orders(self, trader: str) -> list[Order]:
        return [o for o in self.orders.values() if o.trader == trader]

    # ------------------------------------------------------------- writing

    def place(self, trader: str, side: str, price: int, qty: int) -> Order:
        """Add an order, trading at once with any waiting order it can reach."""
        if side not in (BUY, SELL):
            raise OrderError(f"Side must be {BUY} or {SELL}, not {side!r}.")
        if qty <= 0 or qty > MAX_ORDER_QTY:
            raise OrderError(f"Quantity must be between 1 and {MAX_ORDER_QTY}.")
        if price <= 0:
            raise OrderError("Price must be above zero.")
        if price % TICK_SIZE != 0:
            raise OrderError(f"Price must be a multiple of the tick size ({TICK_SIZE} paise).")

        order = Order(self._next_order_id, trader, side, int(price), int(qty), int(qty), self.step)
        self._next_order_id += 1
        self._log("NEW", order, order.price, order.qty)
        self._match(order)
        if order.remaining > 0:
            self.books[side].setdefault(order.price, deque()).append(order)
            self.orders[order.order_id] = order
        return order

    def cancel(self, trader: str, order_id: int) -> Order:
        order = self.orders.get(order_id)
        if order is None or order.trader != trader:
            raise OrderError(f"You have no open order with id {order_id}.")
        self._log("CANCEL", order, order.price, order.remaining)
        self._remove(order)
        return order

    def _match(self, order: Order) -> None:
        other_side = SELL if order.side == BUY else BUY
        while order.remaining > 0:
            best = self.best(other_side)
            if best is None:
                return
            reachable = best <= order.price if order.side == BUY else best >= order.price
            if not reachable:
                return
            waiting = self.books[other_side][best][0]
            qty = min(order.remaining, waiting.remaining)
            # The trade happens at the waiting order's price: it was there first.
            self._log("TRADE", order, best, qty, waiting)
            order.remaining -= qty
            waiting.remaining -= qty
            self.last_price = best
            if waiting.remaining == 0:
                self._remove(waiting)

    def _remove(self, order: Order) -> None:
        queue = self.books[order.side][order.price]
        queue.remove(order)
        if not queue:
            del self.books[order.side][order.price]
        del self.orders[order.order_id]

    def _log(self, kind: str, order: Order, price: int, qty: int, waiting: Order | None = None) -> None:
        self.events.append(
            Event(
                seq=len(self.events) + 1,
                step=self.step,
                kind=kind,
                trader=order.trader,
                side=order.side,
                price=price,
                qty=qty,
                order_id=order.order_id,
                mid=self.mid(),
                other=waiting.trader if waiting else "",
                other_order_id=waiting.order_id if waiting else 0,
            )
        )


# ----------------------------------------------------------------- CSV files


def save_events(events: list[Event], path: str | Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=[f.name for f in fields(Event)])
        writer.writeheader()
        writer.writerows(asdict(e) for e in events)


def load_events(path: str | Path) -> list[Event]:
    with open(path, newline="", encoding="utf-8-sig") as handle:  # Excel adds a hidden mark
        reader = csv.DictReader(handle)
        wanted = [f.name for f in fields(Event)]
        missing = set(wanted) - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path} is missing these columns: {', '.join(sorted(missing))}")
        numbers = {"seq", "step", "price", "qty", "order_id", "other_order_id"}
        return [
            Event(**{k: int(r[k]) if k in numbers else float(r[k]) if k == "mid" else r[k] for k in wanted})
            for r in reader
        ]
