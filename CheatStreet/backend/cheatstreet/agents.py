"""Everyone who trades on CheatStreet except you: honest bots and scripted cheats.

Each bot is a class with one important method, `act(ex)`, called once per step.
It looks at the exchange and may place or cancel orders. To add a bot, write a
class and put `@register_bot("name")` above it. Then add its name to HONEST_MIX in
simulation.py, or to CHEAT_KINDS if it cheats, so that markets include it.

The honest bots are built to be awkward for a lazy detector:
  * the market maker and Nervous Nita cancel all the time,
  * Big Fund places huge orders,
  * Casual Kabir and the day trader act like impatient humans.
So neither "cancels a lot" nor "orders are big" is proof of anything.
"""

from __future__ import annotations

import random

from .exchange import BUY, SELL, TICK_SIZE, Exchange

BOTS: dict[str, type[Bot]] = {}


def register_bot(name: str):
    def add(cls: type[Bot]) -> type[Bot]:
        cls.kind = name
        BOTS[name] = cls
        return cls

    return add


def make_bot(kind: str, trader: str, rng: random.Random) -> Bot:
    return BOTS[kind](trader, rng)


def to_tick(price: float) -> int:
    return max(TICK_SIZE, int(round(price / TICK_SIZE)) * TICK_SIZE)


def flip(side: str) -> str:
    return SELL if side == BUY else BUY


class Bot:
    """Base class. `episodes` records when a cheat was really cheating.

    The simulation reads `episodes` to label training data. Detectors never see it.
    """

    kind = "bot"
    cheats = False
    SILLY = 150  # paise away from the fair price

    def __init__(self, trader: str, rng: random.Random):
        self.trader = trader
        self.rng = rng
        self.fair = 10_000.0  # the simulation updates this before every step
        self.episodes: list[list[int]] = []  # [[first step, last step], ...]

    def act(self, ex: Exchange) -> None:
        raise NotImplementedError

    # Small helpers shared by the bots below.

    def cross(self, ex: Exchange, side: str, qty: int, limit: int = 30) -> None:
        """Trade now: reach up to `limit` paise past the best waiting price.

        Bots can be fooled a bit, but they don't pay silly prices. Without this
        check you could empty one side of the book and name your own price.
        """
        best = ex.best(flip(side))
        if best is not None and abs(best - self.fair) <= self.SILLY:
            ex.place(self.trader, side, best + limit if side == BUY else max(TICK_SIZE, best - limit), qty)

    def rest(self, ex: Exchange, side: str, distance: int, qty: int):
        """Wait in the book, `distance` paise behind the best price on our side."""
        best = ex.best(side) or to_tick(ex.mid())
        price = best - distance if side == BUY else best + distance
        return ex.place(self.trader, side, max(TICK_SIZE, price), qty)

    def cancel_all(self, ex: Exchange) -> None:
        for order in ex.open_orders(self.trader):
            ex.cancel(self.trader, order.order_id)

    def cancel_side(self, ex: Exchange, side: str) -> None:
        for order in ex.open_orders(self.trader):
            if order.side == side:
                ex.cancel(self.trader, order.order_id)


# -------------------------------------------------------------- honest bots


@register_bot("market_maker")
class MarketMaker(Bot):
    """Always offers to buy a little below and sell a little above its estimate.

    It slowly leans its prices towards the heavier side of the book. The lean is
    capped, and it is the thing that makes fake walls work.
    """

    LEAN = 75  # paise, at a completely one-sided book
    LEVELS = 3

    def __init__(self, trader: str, rng: random.Random):
        super().__init__(trader, rng)
        self.feeling = 0.0  # smoothed imbalance
        self.centre = 0
        self.size = rng.randint(30, 50)

    def act(self, ex: Exchange) -> None:
        self.feeling = 0.7 * self.feeling + 0.3 * ex.imbalance(ignore=self.trader)
        centre = to_tick(self.fair + self.LEAN * self.feeling + self.rng.gauss(0, 6))
        mine = ex.open_orders(self.trader)
        if centre == self.centre and len(mine) >= 2 * self.LEVELS:
            return
        self.centre = centre
        self.cancel_all(ex)
        for level in range(self.LEVELS):
            gap = 20 + level * 20
            ex.place(self.trader, BUY, centre - gap, self.size)
            ex.place(self.trader, SELL, centre + gap, self.size)


@register_bot("noise")
class NoiseTrader(Bot):
    """Trades for no particular reason, like most people."""

    def act(self, ex: Exchange) -> None:
        roll = self.rng.random()
        side = self.rng.choice((BUY, SELL))
        if roll < 0.10:
            self.cross(ex, side, self.rng.randint(5, 30))
        elif roll < 0.28:
            self.rest(ex, side, self.rng.randint(0, 6) * TICK_SIZE, self.rng.randint(5, 40))
        for order in ex.open_orders(self.trader):
            if self.rng.random() < 0.06:
                ex.cancel(self.trader, order.order_id)


@register_bot("momentum")
class MomentumTrader(Bot):
    """Buys when the price has been rising and the book looks heavy with buyers."""

    def __init__(self, trader: str, rng: random.Random):
        super().__init__(trader, rng)
        self.mids: list[float] = []

    def act(self, ex: Exchange) -> None:
        self.mids.append(ex.mid())
        if len(self.mids) < 10 or self.rng.random() > 0.25:
            return
        signal = (self.mids[-1] - self.mids[-10]) / 40 + ex.imbalance(ignore=self.trader)
        if abs(signal) > 0.7:
            self.cross(ex, BUY if signal > 0 else SELL, self.rng.randint(10, 30))


@register_bot("nervous_nita")
class NervousNita(Bot):
    """Honest. She really wants to trade, but keeps changing her mind."""

    def act(self, ex: Exchange) -> None:
        mine = ex.open_orders(self.trader)
        if mine and self.rng.random() < 0.45:
            ex.cancel(self.trader, mine[0].order_id)
        elif len(mine) < 3 and self.rng.random() < 0.6:
            self.rest(ex, self.rng.choice((BUY, SELL)), self.rng.randint(0, 3) * TICK_SIZE, self.rng.randint(20, 120))
        elif self.rng.random() < 0.06:
            self.cross(ex, self.rng.choice((BUY, SELL)), self.rng.randint(10, 40))


@register_bot("big_fund")
class BigFund(Bot):
    """Honest. Has a lot of shares to move, so its orders are as big as a fake wall."""

    def __init__(self, trader: str, rng: random.Random):
        super().__init__(trader, rng)
        self.side = rng.choice((BUY, SELL))

    def act(self, ex: Exchange) -> None:
        mine = ex.open_orders(self.trader)
        if not mine and self.rng.random() < 0.08:
            self.rest(ex, self.side, self.rng.randint(0, 4) * TICK_SIZE, self.rng.randint(150, 450))
        elif mine and self.rng.random() < 0.04:
            self.cancel_all(ex)
            if self.rng.random() < 0.3:
                self.side = flip(self.side)
        elif self.rng.random() < 0.04:
            self.cross(ex, self.side, self.rng.randint(20, 60))


@register_bot("casual_kabir")
class CasualKabir(Bot):
    """Honest. Stands in for a human beginner: bursts of clicking, odd sizes, regrets."""

    def __init__(self, trader: str, rng: random.Random):
        super().__init__(trader, rng)
        self.awake = False

    def act(self, ex: Exchange) -> None:
        if self.rng.random() < 0.08:
            self.awake = not self.awake
        if not self.awake:
            return
        roll = self.rng.random()
        side = self.rng.choice((BUY, SELL))
        if roll < 0.25:
            self.cross(ex, side, self.rng.choice((10, 25, 50, 100)))
        elif roll < 0.45:
            self.rest(ex, side, self.rng.randint(0, 8) * TICK_SIZE, self.rng.choice((10, 50, 100, 200, 300)))
        elif roll < 0.60:
            self.cancel_all(ex)


@register_bot("day_trader")
class DayTrader(Bot):
    """Honest. Trades in quick bursts and flips sides, which can look like a pump or a spoof."""

    def __init__(self, trader: str, rng: random.Random):
        super().__init__(trader, rng)
        self.left = 0
        self.side = BUY
        self.size = rng.randint(15, 130)
        self.pause = rng.choice((0.05, 0.1, 0.2))

    def act(self, ex: Exchange) -> None:
        if self.left > 0:
            self.left -= 1
            self.cross(ex, self.side, self.size, limit=self.rng.choice((0, 10, 30)))
            if self.left == 0:
                self.cancel_all(ex)
        elif self.rng.random() < self.pause:
            self.left = self.rng.randint(1, 6)
            self.side = flip(self.side)
            self.cancel_all(ex)
            if self.rng.random() < 0.25:  # an honest large order on the side it is trading
                self.rest(ex, self.side, self.rng.randint(1, 5) * TICK_SIZE, self.rng.randint(100, 400))


# ----------------------------------------------------------- scripted cheats


class Cheat(Bot):
    """Trades like a noise trader most of the time, then runs a cheating episode.

    Sizes, distances and timing are all random, so a detector can't simply learn
    one fixed number. Subclasses write `plan`, a generator: each `yield` ends a step.
    """

    cheats = True

    def __init__(self, trader: str, rng: random.Random):
        super().__init__(trader, rng)
        self.running = None
        self.pause = rng.randint(10, 60)
        self.cover = rng.choice((0.0, 0.3, 1.0))  # how busily it acts normal between episodes

    def act(self, ex: Exchange) -> None:
        if self.running is None:
            self.pause -= 1
            if self.pause > 0:
                if self.rng.random() < self.cover:
                    NoiseTrader.act(self, ex)
                return
            self.cancel_all(ex)
            self.running = self.plan(ex)
            self.episodes.append([ex.step, ex.step])
        self.episodes[-1][1] = ex.step
        try:
            next(self.running)
        except StopIteration:
            self.running = None
            self.pause = self.rng.randint(20, 90)

    def plan(self, ex: Exchange):
        raise NotImplementedError


@register_bot("spoofer")
class Spoofer(Cheat):
    """One big fake order on one side, real trades on the other, then cancel."""

    def walls(self, ex: Exchange, side: str) -> None:
        self.rest(ex, side, self.rng.randint(1, 5) * TICK_SIZE, self.rng.randint(150, 500))

    def plan(self, ex: Exchange):
        side, tidy = self.rng.choice((BUY, SELL)), self.rng.random() < 0.5
        for fake_side in (side, flip(side)):  # push the price one way, then the other
            self.walls(ex, fake_side)
            for _ in range(self.rng.randint(3, 8)):
                yield
            for _ in range(self.rng.randint(1, 3)):
                self.cross(ex, flip(fake_side), self.rng.choice((30, 60, 120)) + self.rng.randint(-10, 30), limit=10)
                if tidy:  # don't leave the unfilled part of a real order lying around
                    self.cancel_side(ex, flip(fake_side))
                yield
            self.cancel_all(ex)
            yield


@register_bot("layerer")
class Layerer(Spoofer):
    """Like a spoofer, but splits the fake order over several prices to look normal."""

    def walls(self, ex: Exchange, side: str) -> None:
        for level in range(1, self.rng.randint(3, 6)):
            self.rest(ex, side, level * TICK_SIZE, self.rng.randint(40, 120))


@register_bot("pump_and_dump")
class PumpAndDump(Cheat):
    """Buys hard to push the price up, then sells to whoever followed."""

    def plan(self, ex: Exchange):
        size = self.rng.randint(25, 70)
        for side, steps in ((BUY, self.rng.randint(6, 12)), (SELL, self.rng.randint(5, 10))):
            for _ in range(steps):
                self.cross(ex, side, size + self.rng.randint(-10, 10), limit=50)
                yield


@register_bot("wash_trader")
class WashTrader(Cheat):
    """Two accounts, one owner, trading with each other to fake activity.

    The simulation creates both accounts and sets `partner`. The second account
    only reacts, so both are labelled with the same episodes.
    """

    def __init__(self, trader: str, rng: random.Random):
        super().__init__(trader, rng)
        self.partner = trader + "_partner"

    def plan(self, ex: Exchange):
        for _ in range(self.rng.randint(8, 20)):
            bid, ask = ex.best(BUY), ex.best(SELL)
            if bid is not None and ask is not None and ask - bid > TICK_SIZE:
                side = self.rng.choice((BUY, SELL))
                price, qty = to_tick((bid + ask) / 2 - 1), self.rng.randint(20, 90)
                first, second = self.rng.sample((self.trader, self.partner), 2)
                ex.place(first, side, price, qty)
                ex.place(second, flip(side), price, qty)
                for trader in (first, second):
                    for order in ex.open_orders(trader):
                        ex.cancel(trader, order.order_id)
            yield
