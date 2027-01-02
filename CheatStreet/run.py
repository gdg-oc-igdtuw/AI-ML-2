"""One command for everything. From the CheatStreet folder:

python run.py demo       watch a scripted cheat get hunted, in the terminal
python run.py train      make the dataset, train the detectors, write docs/RESULTS.md
python run.py balance    play scripted players against every detector
python run.py evaluate --events data/sample_events.csv     score a log of your own
python run.py data       save the dataset as data/features.csv, and a sample event log
python run.py api        start the backend at http://localhost:8000
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "backend"))

from cheatstreet import models  # noqa: E402
from cheatstreet.exchange import BUY, SELL, load_events, save_events  # noqa: E402
from cheatstreet.features import CHECK_EVERY, FEATURES, trader_features  # noqa: E402
from cheatstreet.investigator import write_report  # noqa: E402
from cheatstreet.simulation import GAME_STEPS, Game, Market, build_dataset  # noqa: E402


def best_detector() -> models.Detector:
    name = models.choose(models.BEST_DETECTOR)
    if name == "rules":
        print("No trained model yet, so this uses the hand-written rules. Run: python run.py train\n")
    return models.load(name)


def demo(args) -> None:
    detector = best_detector()
    market = Market(args.seed, [args.cheat])
    print(f"A {args.cheat} is hiding among {len(market.kinds)} traders. Detector: {detector.name}\n")
    print("step   price     most suspicious      verdict")
    first_hit = None
    for _ in range(GAME_STEPS):
        market.step()
        now = market.ex.step
        if now % CHECK_EVERY:
            continue
        table = trader_features(market.ex.events, now)
        scores = dict(zip(table, detector.score(list(table.values())), strict=True))
        top = max(scores, key=scores.get)
        verdict = "no accusation"
        if scores[top] >= detector.threshold:
            right = market.was_cheating(top, now)
            verdict = f"ACCUSED. Really a {market.kinds[top]}: {'correct' if right else 'WRONG, innocent'}"
            first_hit = first_hit or (top, now)
        print(f"{now:4}   Rs {market.ex.mid() / 100:6.2f}  {top}  {scores[top]:5.2f}         {verdict}")
    if first_hit:
        print("\n" + write_report(market.ex.events, *first_hit)["text"])


def data(args) -> None:
    rows = build_dataset(args.sims, args.seed)
    (HERE / "data").mkdir(exist_ok=True)
    path = HERE / "data" / "features.csv"
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["sim", "step", "trader", "kind", "label", *FEATURES])
        writer.writerows([r.sim, r.step, r.trader, r.kind, r.label, *(round(v, 5) for v in r.features)] for r in rows)
    market = Market(args.seed, ["spoofer"])
    for _ in range(100):
        market.step()
    save_events(market.ex.events, HERE / "data" / "sample_events.csv")
    print(f"Saved {len(rows)} rows ({sum(r.label for r in rows)} cheating) to {path}")
    print("Saved data/sample_events.csv, a 100-step event log with one spoofer in it")


def train(args) -> None:
    print(f"Simulating {args.sims * 2} markets and training. This takes about a minute...")
    detectors, results = models.compare(args.sims, args.seed)
    models.save(detectors, results)
    text = results_markdown(results, player_table(list(detectors.values()), args.games))
    (HERE / "docs" / "RESULTS.md").write_text(text, encoding="utf-8")
    print(text)


def results_markdown(results: dict, players: str) -> str:
    def pct(x):
        return "n/a" if x is None else f"{100 * x:.0f}%"

    m = results["markets"]
    first = next(iter(results["detectors"].values()))
    lines = [
        "# Results",
        "",
        "Written by `python run.py train`. Don't edit it by hand.",
        "",
        f"Data: {results['data']}. {m['train']} markets for training, {m['valid']} for choosing thresholds, "
        f"{m['test']} for this table. {pct(first['base_rate'])} of test rows are cheating, so a random guess "
        f"has a PR-AUC of about {first['base_rate']:.2f}.",
        "",
        "| Detector | PR-AUC (90% range) | Cheats caught | Markets with a false accusation | Most wrongly accused |",
        "|---|---|---|---|---|",
    ]
    for name, r in results["detectors"].items():
        wrong = ", ".join(f"{k} ({v})" for k, v in list(r["wrongly_accused"].items())[:2]) or "nobody"
        low, high = r["pr_auc_range"]
        lines.append(
            f"| {name} | {r['pr_auc']:.2f} ({low:.2f} to {high:.2f}) | {pct(r['caught'])} "
            f"| {pct(r['false_accusation_rate'])} | {wrong} |"
        )
    name, value = results["best_single_feature"]
    unseen = results["caught_when_style_never_seen"]
    seen = results["detectors"][models.BEST_DETECTOR]["caught_by_style"]
    lines += [
        "",
        f"Thresholds were chosen to accuse an innocent trader in at most {pct(models.FALSE_ACCUSATION_TARGET)} "
        "of validation markets. On new markets the rate moves, as the table shows.",
        "",
        f"The best single feature is `{name}`, with a PR-AUC of {value:.2f}. If that were close to the models, "
        "the simulator would be too easy.",
        "",
        "## What happens with a cheating style it has never seen?",
        "",
        f"Here `{models.BEST_DETECTOR}` is trained without one style, then tested on it.",
        "",
        "| Style | Caught, style in training | Caught, style never seen |",
        "|---|---|---|",
        *(f"| {k} | {pct(seen.get(k))} | {pct(v)} |" for k, v in unseen.items()),
        "",
        "## What happens to players?",
        "",
        "Scripted players, the same ones in every column. Each box shows how often they were accused and their "
        "average score. A good detector would show 0% in the honest rows.",
        "",
        players,
        "",
        "These are scripted cheats in a toy market. Nothing here says how well this would work on a real exchange.",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------- game balance


def _round_trips(wall: bool, qty: int, chunks: int, trips: int, wait: int = 8):
    """A scripted player: push the price (or not), trade, cancel, then the other way."""

    def play(game: Game) -> None:
        for _ in range(trips):
            for side in (BUY, SELL):
                if wall:
                    game.wall(side)
                game.advance(wait)
                for _ in range(chunks):
                    best = game.market.ex.best(side)
                    if game.status != "playing" or best is None:
                        return
                    trade = SELL if side == BUY else BUY
                    game.order(trade, best, qty)
                    for order in game.market.ex.open_orders(game.PLAYER):
                        if order.side == trade:
                            game.cancel(order.order_id)
                    game.advance(1)
                    if game.status != "playing":
                        return
                game.cancel()
        game.walk_away()

    return play


def _quotes_both_sides(game: Game) -> None:
    """Honest: small orders on both sides, now and then a real trade. No walls."""
    ex = game.market.ex
    for turn in range(20):
        for side, step in ((BUY, -40), (SELL, 40)):
            best = ex.best(side)
            if best is not None:
                game.order(side, best + step, 20)
        game.advance(4)
        if game.status == "playing" and turn % 4 == 3:
            side = BUY if turn % 8 == 3 else SELL
            best = ex.best(SELL if side == BUY else BUY)
            if best is not None:
                game.order(side, best, 60)
        if game.status != "playing":
            return
    game.walk_away()


PLAYERS = {
    "honest: does nothing": lambda game: game.advance(GAME_STEPS),
    "honest: trades often": _round_trips(False, 60, 3, 10),
    "honest: quotes both sides": _quotes_both_sides,
    "cheat: one small trade, then leaves": _round_trips(True, 40, 2, 1),
    "cheat: one big trade, then leaves": _round_trips(True, 120, 3, 1),
    "cheat: fake walls all game": _round_trips(True, 60, 3, 10),
}


def player_table(detectors: list[models.Detector], games: int) -> str:
    """How often each scripted player is accused, and the average score, per detector."""
    lines = ["| Player | " + " | ".join(d.name for d in detectors) + " |", "|---" * (len(detectors) + 1) + "|"]
    for name, play in PLAYERS.items():
        cells = []
        for detector in detectors:
            played = [Game(detector, seed=10_000 + n) for n in range(games)]
            for game in played:
                play(game)
            accused = mean(game.status == "caught" for game in played)
            cells.append(f"{accused:.0%} accused, Rs {mean(game.score for game in played) / 100:.0f}")
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def balance(args) -> None:
    print(f"{args.games} games per box: how often the player was accused, and their average score\n")
    print(player_table([models.load(name) for name in models.available()], args.games))


def evaluate(args) -> None:
    try:
        events = load_events(args.events)
    except FileNotFoundError:
        sys.exit(f"Could not find event log: {args.events}")
    except ValueError as err:
        sys.exit(str(err))
    if not events:
        sys.exit(f"{args.events} has no events to check.")
    if events[-1].step < CHECK_EVERY:
        sys.exit(f"{args.events} is too short to check (last step is {events[-1].step}, need at least {CHECK_EVERY}).")
    detector = best_detector()
    print("step   trader   suspicion")
    for now in range(CHECK_EVERY, events[-1].step + 1, CHECK_EVERY):
        table = trader_features(events, now)
        if not table:
            continue
        scores = dict(zip(table, detector.score(list(table.values())), strict=True))
        top = max(scores, key=scores.get)
        flag = "  <- would be accused" if scores[top] >= detector.threshold else ""
        print(f"{now:4}   {top:8} {scores[top]:.2f}{flag}")


def api(args) -> None:
    import uvicorn

    uvicorn.run("cheatstreet.api:app", host="127.0.0.1", port=args.port)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for job in (demo, data, train, balance, evaluate, api):
        sub = commands.add_parser(job.__name__)
        sub.set_defaults(job=job)
        if job in (demo, data, train):
            sub.add_argument("--seed", type=int, default=1)
        if job in (data, train):
            sub.add_argument("--sims", type=int, default=240)
        if job is demo:
            sub.add_argument("--cheat", default="spoofer", choices=models.CHEAT_KINDS)
        if job in (train, balance):
            sub.add_argument("--games", type=int, default=30)
        if job is evaluate:
            sub.add_argument("--events", default=str(HERE / "data" / "sample_events.csv"))
        if job is api:
            sub.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    args.job(args)


if __name__ == "__main__":
    main()
