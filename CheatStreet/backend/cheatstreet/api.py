"""The web API: plays games over HTTP and remembers finished ones.

Interactive docs appear at http://localhost:8000/docs when the server is running.

Games in progress live in memory, so restarting the server ends them. Finished
games go into a small SQLite file, data/cheatstreet.db, through `GameStore`.

The routes are `async def` on purpose: they then run one at a time, so two clicks
can never change the same game at once. Each takes only a few milliseconds.
"""

from __future__ import annotations

import csv
import io
import os
import random
import uuid
from dataclasses import asdict, fields
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import DateTime, Integer, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from . import models
from .exchange import BUY, MAX_ORDER_QTY, SELL, TICK_SIZE, Event, OrderError
from .features import CHECK_EVERY, FEATURES
from .investigator import write_report
from .simulation import GAME_STEPS, Game

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
MAX_GAMES_IN_MEMORY = 50

# ----------------------------------------------------------------- storage


class Base(DeclarativeBase):
    pass


class FinishedGame(Base):
    __tablename__ = "finished_games"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    game_id: Mapped[str] = mapped_column(String(32), unique=True)
    player_name: Mapped[str] = mapped_column(String(40))
    detector: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20))
    score: Mapped[int] = mapped_column(Integer)
    steps: Mapped[int] = mapped_column(Integer)
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class GameStore:
    """All database work happens here, so the routes never touch SQL."""

    def __init__(self, url: str):
        self.engine = create_engine(url)
        Base.metadata.create_all(self.engine)

    def add(self, game_id: str, game: Game, detector: str) -> None:
        with Session(self.engine) as session:
            if session.scalar(select(FinishedGame).where(FinishedGame.game_id == game_id)):
                return
            session.add(
                FinishedGame(
                    game_id=game_id,
                    player_name=game.player_name,
                    detector=detector,
                    status=game.status,
                    score=game.score,
                    steps=game.market.ex.step,
                    finished_at=datetime.now(timezone.utc),
                )
            )
            session.commit()

    def best(self, limit: int) -> list[dict]:
        with Session(self.engine) as session:
            rows = session.scalars(select(FinishedGame).order_by(FinishedGame.score.desc()).limit(limit))
            keep = ("player_name", "detector", "status", "score", "steps")
            return [{name: getattr(row, name) for name in keep} for row in rows]


# ---------------------------------------------------------------- requests


class NewGame(BaseModel):
    player_name: str = Field("Anonymous", min_length=1, max_length=40)
    detector: str = ""  # empty means the default opponent
    seed: int | None = None

    @field_validator("player_name")
    @classmethod
    def tidy_name(cls, name: str) -> str:
        return name.encode("utf-8", "ignore").decode().strip() or "Anonymous"


class Action(BaseModel):
    kind: Literal["order", "wall", "cancel", "cancel_all"]
    side: Literal["BUY", "SELL"] = "BUY"
    price: int = Field(0, ge=0, le=10_000_000, description="paise")
    qty: int = Field(0, ge=0, le=10_000_000)
    order_id: int = 0


class Advance(BaseModel):
    steps: int = Field(1, ge=1, le=50)


# --------------------------------------------------------------------- app

app = FastAPI(title="CheatStreet")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
games: dict[str, tuple[Game, str]] = {}  # id -> (game, detector name)
_store: GameStore | None = None


def store() -> GameStore:
    global _store
    if _store is None:
        DATA_DIR.mkdir(exist_ok=True)
        _store = GameStore(os.environ.get("DATABASE_URL", f"sqlite:///{DATA_DIR / 'cheatstreet.db'}"))
    return _store


def find(game_id: str) -> tuple[Game, str]:
    if game_id not in games:
        raise HTTPException(404, "No such game. The server may have restarted, so start a new one.")
    return games[game_id]


def view(game_id: str) -> dict:
    """What the player may see. Who the traders really are stays secret until the end."""
    game, detector = find(game_id)
    ex, over = game.market.ex, game.status != "playing"
    last = game.checks[-1] if game.checks else None
    return {
        "id": game_id,
        "player_name": game.player_name,
        "detector": detector,
        "status": game.status,
        "step": ex.step,
        "total_steps": GAME_STEPS,
        "next_check": min(GAME_STEPS, (ex.step // CHECK_EVERY + 1) * CHECK_EVERY),
        "tick_size": TICK_SIZE,
        "max_qty": MAX_ORDER_QTY,
        "prices": game.prices,
        "bids": ex.depth(BUY),
        "asks": ex.depth(SELL),
        "shares": game.shares,
        "start_shares": game.start_shares,
        "cash": game.cash,
        "my_orders": [
            {"id": o.order_id, "side": o.side, "price": o.price, "remaining": o.remaining, "qty": o.qty}
            for o in ex.open_orders(game.PLAYER)
        ],
        "my_suspicion": last.suspicion.get(game.PLAYER, 0.0) if last else None,
        "threshold": game.detector.threshold,
        "checks": [
            {"step": c.step, "accused": c.accused, "my_suspicion": c.suspicion.get(game.PLAYER, 0.0)}
            for c in game.checks
        ],
        "recent": [
            {"seq": e.seq, "step": e.step, "side": e.side, "price": e.price, "qty": e.qty,
             "mine": game.PLAYER in (e.trader, e.other)}
            for e in [e for e in ex.events[-200:] if e.kind == "TRADE"][-12:]
        ],
        "profit": game.profit if over else None,
        "score": game.score if over else None,
        "who_was_who": game.market.kinds if over else None,
    }  # fmt: skip


@app.get("/api/info")
async def info() -> dict:
    detectors = [{"name": name, "level": models.LEVELS.get(name, "unknown")} for name in models.available()]
    return {"detectors": detectors, "default_detector": models.choose(models.GAME_DETECTOR), "features": FEATURES}


@app.post("/api/games", status_code=201)
async def new_game(body: NewGame) -> dict:
    name = body.detector or models.choose(models.GAME_DETECTOR)
    try:
        detector = models.load(name)
    except KeyError as problem:
        raise HTTPException(422, problem.args[0]) from problem
    except FileNotFoundError as problem:
        raise HTTPException(422, str(problem)) from problem
    if len(games) >= MAX_GAMES_IN_MEMORY:
        finished = (key for key, (game, _) in games.items() if game.status != "playing")
        games.pop(next(finished, next(iter(games))))  # a finished one if possible, else the oldest
    seed = body.seed if body.seed is not None else random.randrange(1_000_000)
    game_id = uuid.uuid4().hex
    games[game_id] = (Game(detector, seed=seed, player_name=body.player_name), name)
    return view(game_id)


@app.get("/api/games/{game_id}")
async def show_game(game_id: str) -> dict:
    return view(game_id)


@app.post("/api/games/{game_id}/actions")
async def act(game_id: str, body: Action) -> dict:
    game, _ = find(game_id)
    try:
        if body.kind == "order":
            game.order(body.side, body.price, body.qty)
        elif body.kind == "wall":
            game.wall(body.side)
        else:
            game.cancel(body.order_id if body.kind == "cancel" else None)
    except OrderError as problem:
        raise HTTPException(422, str(problem)) from problem
    return view(game_id)


def _progress(game_id: str, move) -> dict:
    game, detector = find(game_id)
    try:
        move(game)
    except OrderError as problem:
        raise HTTPException(422, str(problem)) from problem
    if game.status != "playing":
        store().add(game_id, game, detector)
    return view(game_id)


@app.post("/api/games/{game_id}/advance")
async def advance(game_id: str, body: Advance) -> dict:
    return _progress(game_id, lambda game: game.advance(body.steps))


@app.post("/api/games/{game_id}/walk-away")
async def walk_away(game_id: str) -> dict:
    return _progress(game_id, lambda game: game.walk_away())


@app.get("/api/games/{game_id}/report")
async def report(game_id: str, step: Annotated[int | None, Query(ge=1)] = None) -> dict:
    """The case file on you, at the check you ask for or at the end of the game."""
    game, _ = find(game_id)
    if game.status == "playing":
        raise HTTPException(409, "The case file opens when the game is over.")
    now = min(step or game.market.ex.step, game.market.ex.step)
    return write_report(game.market.ex.events, game.PLAYER, now)


@app.get("/api/games/{game_id}/events.csv")
async def events_csv(game_id: str) -> Response:
    """The full event log of a finished game as CSV, in `save_events` column order."""
    game, _ = find(game_id)
    if game.status == "playing":
        raise HTTPException(409, "The event log opens when the game is over.")
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=[f.name for f in fields(Event)])
    writer.writeheader()
    writer.writerows(asdict(e) for e in game.market.ex.events)
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="events-{game_id}.csv"'},
    )


@app.get("/api/leaderboard")
async def leaderboard(limit: Annotated[int, Query(ge=1, le=100)] = 10) -> list[dict]:
    return store().best(limit)
