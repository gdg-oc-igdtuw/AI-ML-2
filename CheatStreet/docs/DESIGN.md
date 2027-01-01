# Design

Why CheatStreet is built the way it is. Useful before a medium or hard issue, and for revising system design.

## Goals

1. Somebody new understands the idea in a minute and has it running in ten.
2. It works as it is. Issues make it better, they don't make it work.
3. The numbers are honest, including the bad ones.

Not goals: real market data, real money, many users at once, or judging real traders.

## The big picture

One Python process and one web page.

| Part | Job | Knows nothing about |
|---|---|---|
| Exchange | Matches orders, writes events | Who is a bot, who cheats |
| Bots | Look at the exchange, place orders | The detector |
| Features | Turn events into numbers | Names, labels |
| Detectors | Numbers in, suspicion out | Everything else |
| Game | Runs the steps, applies the rules, keeps score | HTTP |
| Investigator | Collects evidence, looks up cards | Who is really guilty |
| API | HTTP and storage | How any of it works inside |

**The event log is the centre.** Events are only added, never changed, and detectors see nothing else. So the same
detector works on a live game, on training data and on a CSV file from elsewhere.

### Patterns you can point to

| Pattern | Where | What it gives us |
|---|---|---|
| Strategy | `Bot.act`, `Detector.score` | Swap behaviour without touching the loop |
| Registry and factory | `@register_bot`, `make_bot`, `@register_detector` | A new detector without editing a shared list. Bots also need one entry in `HONEST_MIX` or `CHEAT_KINDS` |
| Event log | `Exchange.events` | One source of truth, easy to replay and export |
| State machine | `Game.status` | playing, then walked_away, time_up or caught, and never back |
| Repository | `GameStore` | Routes don't know there is a database |
| Generator as a script | `Cheat.plan` | A cheat reads like a story, one `yield` per step |

### If this had to serve 100,000 players

Good practice for interviews. Today's limits are: games in memory, one process, SQLite. The steps would be: save
each game's seed and actions so that any server can rebuild it (CS-37), push updates instead of polling (CS-29), put
detector scoring behind a queue, and move to a server database. We don't do this now, because nobody needs it yet.

## Decisions

**A fake wall has to work.** The market maker leans its prices towards the heavier side of the book, up to 75 paise. That
is the weakness you exploit. `test_a_fake_wall_moves_the_price` protects it.

**Doing nothing scores zero.** Profit is compared with simply holding your shares, and shares are valued at a hidden fair
price with no trend. So you can't put up a wall, lift the price and leave. Holding many more or fewer shares
than you started with is still a bet on a random price, which pays nothing on average (see CS-18).

**Leaving is checked too.** When you walk away, your open orders are cancelled and the detector looks again. Otherwise you
could cheat right after a check and go, or hide a wall by never cancelling it.

**Prices have limits.** You can't order more than ₹5 away from the start price, and bots don't trade far from the fair price.
Without this, you could buy every share on offer and then name your own price. Real exchanges have price bands too.

**At most one accusation per check, and often none.** Each detector's threshold is chosen on validation markets, so that
at most 1 market in 10 has an innocent trader accused. An alert budget is how real surveillance teams live.

**Honest bots are awkward on purpose.** Nervous Nita cancels constantly, Big Fund places huge orders, the day trader trades
in bursts. A rule like "cancels a lot" therefore fails.

**Labels cover whole episodes.** A trader is positive if the 50-step window overlaps a cheating episode. Labelling single
orders would miss the selling half of a pump and dump.

**Split by market, never by row.** Rows from one market are related, so splitting them would leak. Uncertainty is also
measured by resampling whole markets.

**The investigator never decides guilt.** It compares, looks up and cites. The detector's score and the case file are separate.

**Few files.** Each file is one topic with 100 to 350 lines. New ideas that stand alone, such as a sequence model, get a file
of their own. Small ones don't.

## Known weak spots

- `boosting` accuses an honest player who quotes on both sides (CS-22).
- Styles of cheating that weren't in training are often missed (CS-20, CS-30).
- The scripted cheats are all ours. A detector may learn our habits rather than cheating. CS-33 and CS-38 attack this.
- Wash trading needs two accounts, so you can't try it as a player. It is only in the training data.
- Players can spend money they don't have (CS-18).

## Background

SEBI's confirmatory order of 11 February 2026 in the matter of Patel Wealth Advisors describes the pattern we simulate: a
large visible order away from the last price, a smaller trade on the other side, then the large order cancelled. It covers
173 scrips and confirms the impounding of about ₹3.22 crore.
[Read the order](https://www.sebi.gov.in/sebi_data/attachdocs/feb-2026/ORDER_1770719314.pdf).
