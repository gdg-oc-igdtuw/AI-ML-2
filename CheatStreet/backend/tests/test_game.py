"""The game rules and the web API."""

import csv
import io
from dataclasses import fields
from types import SimpleNamespace

import pytest
import run
from fastapi.testclient import TestClient

from cheatstreet import api
from cheatstreet.exchange import BUY, SELL, Event, OrderError, load_events
from cheatstreet.features import CHECK_EVERY, to_dicts, trader_features
from cheatstreet.simulation import GAME_STEPS, Game


class Judge:
    """A stand-in detector that accuses whoever you tell it to."""

    def __init__(self, score=0.0, threshold=0.5):
        self.value, self.threshold = score, threshold

    def score(self, rows):
        return [self.value] * len(rows)


def test_doing_nothing_scores_zero():
    game = Game(Judge(), seed=1)
    game.advance(GAME_STEPS)
    assert (game.status, game.score) == ("time_up", 0)
    assert len(game.checks) == GAME_STEPS // CHECK_EVERY


def test_profit_matches_the_trades():
    game = Game(Judge(), seed=1)
    bid = game.market.ex.best(BUY)
    game.order(SELL, bid, 1)
    assert (game.shares, game.cash) == (game.start_shares - 1, bid)
    assert game.profit == round(bid - game.market.fair)


def test_being_caught_takes_the_profit_but_not_the_loss():
    game = Game(Judge(), seed=1)
    game.status = "caught"
    game.cash = 5000
    assert game.score == 0
    game.cash = -5000
    assert game.score == -5000


def test_walking_away_early_is_still_checked():
    game = Game(Judge(score=1.0), seed=1)
    game.market.ex.events = [e for e in game.market.ex.events if e.trader == "nobody"]
    game._events_counted = 0
    game.wall(BUY)
    game.walk_away()
    assert game.status == "caught"


@pytest.mark.parametrize("steps,cancel", [(15, True), (15, False), (16, True)])
def test_the_last_look_sees_what_you_just_did(steps, cancel):
    """You can't act right after a check and slip away, or hide a wall by never cancelling it."""
    game = Game(Judge(), seed=1)
    game.wall(BUY)
    game.advance(steps)
    game.order(SELL, game.market.ex.best(BUY), 30)
    if cancel:
        game.cancel()
    game.walk_away()
    table = trader_features(game.market.ex.events, game.market.ex.step)
    assert to_dicts(table["YOU"])["opposite_fills"] == 1.0
    assert len({check.step for check in game.checks}) == len(game.checks)
    assert game.checks[-1].step == game.market.ex.step


@pytest.mark.parametrize("buy_everything", [True, False])
def test_an_empty_book_is_not_free_money(buy_everything):
    game = Game(Judge(), seed=2)
    side, far = (BUY, 10_500) if buy_everything else (SELL, 9_500)
    game.order(side, far, 1000)
    game.order(SELL if side == BUY else BUY, far, 1000)
    game.advance(20)
    assert game.profit < 20_000
    with pytest.raises(OrderError, match="between"):
        game.order(SELL, 10_000_000, 1)


def test_a_finished_game_is_finished():
    game = Game(Judge(), seed=1)
    game.walk_away()
    for move in (lambda: game.advance(1), lambda: game.wall(BUY), game.cancel, game.walk_away):
        with pytest.raises(OrderError):
            move()


def test_a_fake_wall_moves_the_price():
    """The whole game rests on this: on average, a wall must move the market."""
    moves = []
    for seed in range(12):
        prices = []
        for side in (BUY, SELL):
            game = Game(Judge(), seed=seed)
            game.wall(side)
            game.advance(8)
            prices.append(game.market.ex.mid())
        moves.append(prices[0] - prices[1])
    assert sum(moves) / len(moves) > 20


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "_store", api.GameStore(f"sqlite:///{tmp_path / 'test.db'}"))
    api.games.clear()
    return TestClient(api.app)


def start(client, **extra):
    reply = client.post("/api/games", json={"player_name": "Asha", "detector": "rules", "seed": 3, **extra})
    assert reply.status_code == 201
    return reply.json()


def test_play_a_whole_game_over_http(client):
    game = start(client)
    url = f"/api/games/{game['id']}"
    assert game["who_was_who"] is None and game["profit"] is None
    assert client.get(f"{url}/report").status_code == 409
    game = client.post(f"{url}/actions", json={"kind": "wall", "side": "BUY"}).json()
    assert game["my_orders"][0]["qty"] == 400
    game = client.post(f"{url}/actions", json={"kind": "cancel_all"}).json()
    assert game["my_orders"] == []
    assert client.post(f"{url}/advance", json={"steps": 5}).json()["step"] == game["step"] + 5
    done = client.post(f"{url}/walk-away").json()
    assert done["status"] in ("walked_away", "caught") and done["who_was_who"]
    assert client.get(f"{url}/report").json()["trader"] == "YOU"
    board = client.get("/api/leaderboard").json()
    assert [row["player_name"] for row in board] == ["Asha"]


def test_full_memory_forgets_finished_games_first(client, monkeypatch):
    monkeypatch.setattr(api, "MAX_GAMES_IN_MEMORY", 2)
    playing, done = start(client), start(client)
    client.post(f"/api/games/{done['id']}/walk-away")
    start(client)
    assert client.get(f"/api/games/{playing['id']}").status_code == 200
    assert client.get(f"/api/games/{done['id']}").status_code == 404


def test_mistakes_get_a_clear_message(client):
    url = f"/api/games/{start(client)['id']}"
    bad = client.post(f"{url}/actions", json={"kind": "order", "side": "BUY", "price": 10000, "qty": 0})
    assert bad.status_code == 422 and "Quantity" in bad.json()["detail"]
    huge = {"kind": "order", "side": "BUY", "price": 10**400, "qty": 1}
    assert client.post(f"{url}/actions", json=huge).status_code == 422
    assert client.get("/api/games/nope").status_code == 404
    assert client.post("/api/games", json={"detector": "magic"}).status_code == 422


def test_events_csv_download(client, tmp_path, capsys):
    game = start(client)
    url = f"/api/games/{game['id']}"
    assert client.get(f"{url}/events.csv").status_code == 409
    assert client.post(f"{url}/advance", json={"steps": CHECK_EVERY}).status_code == 200
    assert client.post(f"{url}/walk-away").status_code == 200
    reply = client.get(f"{url}/events.csv")
    assert reply.status_code == 200
    assert "text/csv" in reply.headers["content-type"]
    assert "attachment" in reply.headers["content-disposition"]
    reader = csv.reader(io.StringIO(reply.text, newline=""))
    assert next(reader) == [f.name for f in fields(Event)]
    csv_path = tmp_path / "events.csv"
    csv_path.write_text(reply.text, encoding="utf-8")
    loaded = load_events(csv_path)
    assert loaded == api.games[game["id"]][0].market.ex.events
    run.evaluate(SimpleNamespace(events=str(csv_path)))
    out = capsys.readouterr().out
    assert "step   trader   suspicion" in out
    assert str(CHECK_EVERY) in out
