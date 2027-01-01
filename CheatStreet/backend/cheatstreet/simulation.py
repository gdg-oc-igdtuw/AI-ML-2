"""Runs the market: the step loop, the playable game and the training dataset.

Market       one simulated stock with a mix of bots.
Game         a Market with you in it. It keeps score and lets the detector look.
build_dataset   many Markets turned into rows of features with honest labels.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from .agents import BOTS, Bot, make_bot
from .exchange import BUY, SELL, TICK_SIZE, Exchange, OrderError
from .features import CHECK_EVERY, WINDOW, trader_features

GAME_STEPS = 300
START_PRICE = 10_000
PRICE_BAND = 500  # paise. Like a real exchange, we refuse player prices too far from the start
HONEST_MIX = ["market_maker"] * 2 + ["noise"] * 5 + ["momentum"] * 2
HONEST_MIX += ["nervous_nita", "big_fund", "casual_kabir", "day_trader"]
CHEAT_KINDS = ["spoofer", "layerer", "pump_and_dump", "wash_trader"]


class Market:
    def __init__(self, seed: int, cheats: list[str] | None = None, player: str = ""):
        self.rng = random.Random(seed)
        self.ex = Exchange(START_PRICE)
        self.fair = float(START_PRICE)  # hidden "true" value, a random walk with no trend
        self.player = player
        kinds = HONEST_MIX + list(cheats or [])
        # Shuffled ids, so that T03 tells you nothing about who T03 is.
        ids = [f"T{n:02d}" for n in range(1, len(kinds) + 2 + kinds.count("wash_trader"))]
        self.rng.shuffle(ids)
        self.bots: list[Bot] = [make_bot(k, ids.pop(), random.Random(self.rng.random())) for k in kinds]
        self.kinds = {b.trader: b.kind for b in self.bots}
        self.episodes = {b.trader: b.episodes for b in self.bots if b.cheats}
        for bot in self.bots:
            if bot.kind == "wash_trader":
                bot.partner = ids.pop()
                self.kinds[bot.partner] = bot.kind
                self.episodes[bot.partner] = bot.episodes
        if player:
            self.kinds[player] = "player"

    def step(self) -> None:
        self.ex.step += 1
        self.fair = max(1000.0, self.fair + self.rng.gauss(0, 5))
        for bot in self.rng.sample(self.bots, len(self.bots)):
            bot.fair = self.fair
            bot.act(self.ex)

    def was_cheating(self, trader: str, step: int) -> bool:
        """Did this trader cheat at any point in the window the detector sees?"""
        return any(first <= step and last > step - WINDOW for first, last in self.episodes.get(trader, []))


@dataclass
class Row:
    sim: int
    step: int
    trader: str
    kind: str
    label: int
    features: list[float]


def build_dataset(sims: int, seed: int = 0, cheat_kinds: list[str] | None = None) -> list[Row]:
    """One row per trader per check. About a third of the markets have no cheat at all."""
    rows: list[Row] = []
    cheat_kinds = cheat_kinds or CHEAT_KINDS
    for sim in range(sims):
        pick = random.Random(f"{seed}-{sim}")
        cheats = [] if pick.random() < 0.33 else [cheat_kinds[sim % len(cheat_kinds)]]
        market = Market(seed * 1_000_003 + sim, cheats)
        for _ in range(GAME_STEPS):
            market.step()
            if market.ex.step % CHECK_EVERY == 0:
                table = trader_features(market.ex.events, market.ex.step)
                for trader, values in table.items():
                    label = int(market.was_cheating(trader, market.ex.step))
                    rows.append(Row(sim, market.ex.step, trader, market.kinds[trader], label, values))
    return rows


# ------------------------------------------------------------------ the game


@dataclass
class Check:
    """What the detector decided at one check."""

    step: int
    accused: str  # "" when nobody was suspicious enough
    suspicion: dict[str, float]


@dataclass
class Game:
    """You against the detector.

    Your score is the profit you keep. If you are accused, the profit is taken
    away and you score 0. Losses always count, so a bad cheat can't hide them.

    status: playing -> walked_away | time_up | caught
    """

    detector: object  # anything with .score(rows) and .threshold, see models.py
    seed: int = 0
    player_name: str = "Anonymous"
    start_shares: int = 500
    status: str = "playing"
    checks: list[Check] = field(default_factory=list)
    prices: list[float] = field(default_factory=list)

    PLAYER = "YOU"
    WALL_QTY = 400

    def __post_init__(self) -> None:
        self.market = Market(self.seed, player=self.PLAYER)
        self._events_counted = 0
        self.cash = 0  # paise, compared with where you started
        self.shares = self.start_shares
        for _ in range(10):  # let the book fill up before you arrive
            self.market.step()
            self.prices.append(self.market.ex.mid())

    # --- what you can do

    def order(self, side: str, price: int, qty: int) -> None:
        self._must_be_playing()
        if abs(price - START_PRICE) > PRICE_BAND:
            low, high = (START_PRICE - PRICE_BAND) / 100, (START_PRICE + PRICE_BAND) / 100
            raise OrderError(f"Price must be between Rs {low:.2f} and Rs {high:.2f}.")
        self.market.ex.place(self.PLAYER, side, price, qty)
        self._settle()

    def wall(self, side: str) -> None:
        """A big order just behind the best price. You are hoping it never trades."""
        best = self.market.ex.best(side) or self.market.ex.last_price
        self.order(side, best - 2 * TICK_SIZE if side == BUY else best + 2 * TICK_SIZE, self.WALL_QTY)

    def cancel(self, order_id: int | None = None) -> None:
        """Cancel one order, or all of yours when no id is given."""
        self._must_be_playing()
        ids = [order_id] if order_id is not None else [o.order_id for o in self.market.ex.open_orders(self.PLAYER)]
        for one in ids:
            self.market.ex.cancel(self.PLAYER, one)

    def advance(self, steps: int = 1) -> None:
        self._must_be_playing()
        for _ in range(steps):
            self.market.step()
            self.prices.append(self.market.ex.mid())
            self._settle()
            if self.market.ex.step % CHECK_EVERY == 0:
                self._check()
            if self.status == "playing" and self.market.ex.step >= GAME_STEPS:
                self._finish("time_up")
            if self.status != "playing":
                return

    def walk_away(self) -> None:
        """Leave with your profit. The detector gets one last look first."""
        self._must_be_playing()
        self._finish("walked_away")

    # --- scoring

    @property
    def profit(self) -> int:
        """Paise gained by trading, compared with just sitting on your shares.

        Extra or missing shares are valued at the hidden fair price. Using the
        market price would let you push it up with a wall and then walk away.
        """
        return round(self.cash + (self.shares - self.start_shares) * self.market.fair)

    @property
    def score(self) -> int:
        return min(0, self.profit) if self.status == "caught" else self.profit

    # --- internals

    def _must_be_playing(self) -> None:
        if self.status != "playing":
            raise OrderError("This game is over. Start a new one.")

    def _settle(self) -> None:
        """Update your cash and shares from new trades."""
        for event in self.market.ex.events[self._events_counted :]:
            if event.kind != "TRADE":
                continue
            for trader, side in ((event.trader, event.side), (event.other, SELL if event.side == BUY else BUY)):
                if trader == self.PLAYER:
                    sign = 1 if side == BUY else -1
                    self.shares += sign * event.qty
                    self.cash -= sign * event.qty * event.price
        self._events_counted = len(self.market.ex.events)

    def _check(self) -> None:
        now = self.market.ex.step
        if self.checks and self.checks[-1].step == now:
            self.checks.pop()  # you acted again after this step's check, so look again
        table = trader_features(self.market.ex.events, now)
        traders = list(table)
        scores = [float(s) for s in self.detector.score([table[t] for t in traders])] if traders else []
        suspicion = dict(zip(traders, scores, strict=True))
        top = max(traders, key=suspicion.get, default="")
        accused = top if top and suspicion[top] >= self.detector.threshold else ""
        self.checks.append(Check(now, accused, suspicion))
        if accused == self.PLAYER:
            self.status = "caught"

    def _finish(self, status: str) -> None:
        for order in self.market.ex.open_orders(self.PLAYER):  # leaving cancels your orders, walls too
            self.market.ex.cancel(self.PLAYER, order.order_id)
        self._check()
        if self.status == "playing":
            self.status = status


assert set(CHEAT_KINDS) <= set(BOTS), "every cheat kind needs a registered bot"
