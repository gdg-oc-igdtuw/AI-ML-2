# CheatStreet issues

The "CheatStreet create issues" workflow turns each section below into a GitHub issue.
Once they exist, **GitHub is the truth**: check there for who has what. Editing this file
doesn't change issues that were already created.

Format: `## ID | Title`, then a `Labels:` line with exactly one of easy, medium or hard.

16 easy (9 of them good first issues), 12 medium, 10 hard.

---

## CS-01 | Refuse prices that aren't a multiple of 10 paise
Labels: easy, good first issue, backend

**Why:** Real exchanges have a smallest price step. Ours is `TICK_SIZE` (10 paise), but the exchange still accepts a price like 10005, which gives odd rows in the order book.

**Where:** `Exchange.place` in `backend/cheatstreet/exchange.py`, next to the other checks.

**Done when:**
- [ ] An order at 10005 raises `OrderError` with a message that names the tick size.
- [ ] An order at 10010 still works.
- [ ] Both cases are in `test_bad_orders_are_refused` or a new test in `test_exchange.py`.
- [ ] All existing tests still pass, which shows no bot relied on odd prices.

## CS-02 | Show the spread in the order book
Labels: easy, good first issue, frontend

**Why:** The gap between the best buyer and the best seller is what a trade costs you. Players can't see it without doing the sum.

**Where:** `OrderBook` in `frontend/src/Market.jsx`. The middle row says "sellers above, buyers below".

**Done when:**
- [ ] The middle row shows the spread, for example "gap ₹0.40".
- [ ] It uses the `rupees` helper from `api.js`.
- [ ] Nothing breaks when one side of the book is empty.
- [ ] The PR has a screenshot.

## CS-03 | Count down to the next AI check
Labels: easy, good first issue, frontend

**Why:** "Next check at step 50" makes players subtract in their heads while trading.

**Where:** `Suspicion` in `frontend/src/Market.jsx`. `game.next_check` and `game.step` are already there.

**Done when:**
- [ ] It says something like "Next check in 7 steps (step 50)".
- [ ] It says "1 step", not "1 steps".
- [ ] The PR has a screenshot.

## CS-04 | Pattern card: a real wash trading case
Labels: easy, good first issue, documentation

**Why:** The investigator looks up short "pattern cards". WASH-1 is only a general description, with no public source.

**Where:** `knowledge/pattern_cards.md`. Use SPOOF-1 as the model.

**Done when:**
- [ ] WASH-1 now also describes one public SEBI order about wash, synchronised or circular trades, in your own words.
- [ ] It links the order on sebi.gov.in, gives its date, and says whether it is interim or final.
- [ ] Nothing is stated as proven if the order only alleges it.
- [ ] `pytest backend/tests/test_detection.py` passes.

## CS-05 | Pattern card: marking the close
Labels: easy, good first issue, documentation

**Why:** Some traders push the price in the last minutes of the day, because the closing price is used to value things. We have no card for it.

**Where:** `knowledge/pattern_cards.md`.

**Done when:**
- [ ] A new card CLOSE-1 has a title, a Keywords line, two or three sentences of explanation, an innocent explanation and a Source line.
- [ ] The source is public and linked.
- [ ] `search("price pushed up in the last minutes before the close")` returns CLOSE-1 first, and a test in `test_detection.py` checks it.

## CS-06 | Let the demo save its event log
Labels: easy, good first issue, backend

**Why:** `run.py evaluate` can read an event log, but there is no easy way to make one with the cheat you choose.

**Where:** `demo` and `main` in `run.py`. `save_events` already exists.

**Done when:**
- [ ] `python run.py demo --cheat layerer --save my.csv` writes the events.
- [ ] `python run.py evaluate --events my.csv` can read that file.
- [ ] Without `--save`, the demo behaves as before.
- [ ] The option is mentioned in the README's command table.

## CS-07 | Mark your own orders in the order book
Labels: easy, good first issue, frontend

**Why:** After you place a wall, you can't tell which row of the book is yours.

**Where:** `OrderBook` in `frontend/src/Market.jsx`. Compare each row's price and side with `game.my_orders`.

**Done when:**
- [ ] Rows that contain your orders have a text mark such as "you", not only a colour.
- [ ] The mark disappears after you cancel.
- [ ] The PR has a screenshot.

## CS-08 | Add a favicon and a useful tab title
Labels: easy, good first issue, frontend

**Why:** The browser asks for a favicon and gets a 404. The tab always says "CheatStreet", even when it is time to come back.

**Where:** `frontend/index.html`, a new `frontend/public/favicon.svg`, and `App.jsx`.

**Done when:**
- [ ] A simple SVG icon you drew yourself shows in the tab, and the 404 is gone.
- [ ] During a game the title shows the step, for example "Step 75 of 300 · CheatStreet".
- [ ] It goes back to "CheatStreet" on the start screen.

## CS-09 | Test the depth and imbalance helpers
Labels: easy, good first issue, testing

**Why:** Every bot relies on `Exchange.imbalance`, and no test covers it.

**Where:** `backend/tests/test_exchange.py`. You don't need to change the exchange.

**Done when:** there are tests for
- [ ] `imbalance()` on an empty book (0), with only buyers (1.0), and with 30 to buy and 10 to sell (0.5).
- [ ] `imbalance(ignore="A")` leaving out A's orders.
- [ ] `imbalance()` leaving out an order more than 100 paise from the mid.
- [ ] `depth()` giving the best price first on both sides, and joining two orders at the same price.

## CS-10 | Dark mode
Labels: easy, frontend

**Why:** The page is bright, and people play at night.

**Where:** `frontend/src/styles.css`, where every colour is already a variable, and a button in `App.jsx`.

**Done when:**
- [ ] It follows the system setting at first, and a button switches it.
- [ ] The choice is remembered after a reload (localStorage).
- [ ] Text is readable on every card, button, chart line and the suspicion meter in both themes.
- [ ] The PR has screenshots of both.

## CS-11 | Keyboard shortcuts
Labels: easy, frontend

**Why:** Spoofing is about timing, and clicking is slow.

**Where:** `Controls` in `frontend/src/Market.jsx`.

**Done when:**
- [ ] There are keys for: fake buy wall, fake sell wall, buy now, sell now, cancel all, and one step.
- [ ] Keys do nothing while the cursor is in an input box, or while a request is running.
- [ ] Each button shows its key.
- [ ] The listener is removed when the component goes away.

## CS-12 | Download a finished game as CSV
Labels: easy, backend, frontend

**Why:** People may want to study their own game, or score it with `run.py evaluate`.

**Where:** a route in `backend/cheatstreet/api.py`, a link in `CaseFile` in `frontend/src/Results.jsx`. `save_events` has the column order.

**Done when:**
- [ ] `GET /api/games/{id}/events.csv` returns the full event log of a finished game.
- [ ] It answers 409 while the game is still on, because the log would be an unfair hint.
- [ ] `run.py evaluate` can read the downloaded file.
- [ ] Both cases are tested in `test_game.py`.

## CS-13 | Filter the high scores by detector
Labels: easy, backend, frontend

**Why:** Beating "rules" is much easier than beating "boosting", but both share one list.

**Where:** `GameStore.best` and `leaderboard` in `api.py`, `Leaderboard` in `Results.jsx`.

**Done when:**
- [ ] `GET /api/leaderboard?detector=boosting` returns only those games.
- [ ] Without the parameter it returns everything, as now.
- [ ] The page has a way to choose, with "All" as the default.
- [ ] A test covers the filter.

## CS-14 | Play the same market again
Labels: easy, backend, frontend

**Why:** To learn, you want to retry the same market with a different plan. The API accepts a `seed`, but the page never shows or reuses it.

**Where:** `view` in `api.py`, `newGame` in `api.js`, `Verdict` in `Results.jsx`.

**Done when:**
- [ ] The seed is part of a finished game's data, and is hidden (null) while playing.
- [ ] A "Same market again" button starts a game with the same seed, detector and name.
- [ ] A test checks that two games with one seed start with the same prices.

## CS-15 | Clear errors from `run.py evaluate`
Labels: easy, backend

**Why:** A missing file, an empty log or a file without the right columns ends in a long Python traceback (`FileNotFoundError`, `IndexError` or `ValueError`).

**Where:** `evaluate` in `run.py`, maybe `load_events` in `exchange.py`.

**Done when:**
- [ ] A missing file, a file with only a header, and a file with missing columns each print one clear line and exit with a code that isn't 0.
- [ ] A log shorter than 25 steps says that it is too short to check, and also exits with a code that isn't 0.
- [ ] Each case has a test, in a new file `backend/tests/test_run.py`.

## CS-16 | Choose the detector from the command line
Labels: easy, backend

**Why:** `demo` and `evaluate` always use the best detector. Comparing it with the rules is the most interesting thing you can do.

**Where:** `best_detector` and `main` in `run.py`.

**Done when:**
- [ ] `--detector rules` works for `demo` and `evaluate`.
- [ ] An unknown name lists the valid ones, and an untrained one says to run `python run.py train`.
- [ ] Without the option, nothing changes.
- [ ] The README's command table mentions it.

## CS-17 | Market orders
Labels: medium, backend, frontend

**Why:** "Buy 50 right now at any price" is the most common order in real life. We fake it with a limit order a bit past the best price.

**Where:** `Exchange.place` and `_match` in `exchange.py`, `Game.order` in `simulation.py`, `Action` in `api.py`, `Controls` in `Market.jsx`.

**Done when:**
- [ ] A market order trades through as many price levels as it needs.
- [ ] Any part that can't fill is dropped and never waits in the book.
- [ ] An empty opposite side gives a clear `OrderError`.
- [ ] The NEW event still has a whole-number price, and your PR says what you chose and why.
- [ ] "Buy now" and "Sell now" use it. Tests cover one level, several levels and the empty book.

## CS-18 | Stop players spending money they don't have
Labels: medium, backend, frontend

**Why:** You can buy without limit and sell shares you don't own, so a player can bet far more than any real person could, and win or lose thousands just because the price moved.

**Where:** `Game.order` in `simulation.py`, `view` in `api.py`, `Controls` in `Market.jsx`. Bots are not affected. The scripted players in `run.py` use the same `Game`, so they must handle a refused order.

**Done when:**
- [ ] The player has a starting balance, shown on the page.
- [ ] Buy orders can't cost more than the free balance, counting money tied up in open buy orders. The same goes for shares and open sell orders.
- [ ] Fake walls of 400 shares are still possible on both sides at the start, or the game can't be played.
- [ ] `python run.py train` and `python run.py balance` still finish, and the PR includes the new `docs/RESULTS.md`.
- [ ] Breaking a limit gives an `OrderError` with the numbers in it. Tests cover both sides, and cancelling frees the money.

## CS-19 | Stop traders from trading with themselves
Labels: medium, backend

**Why:** If you buy at a price where your own sell order is waiting, you trade with yourself. Many real exchanges prevent this.

**Where:** `_match` in `exchange.py`.

**Done when:**
- [ ] When an order would meet the same trader's waiting order, the waiting one is cancelled, with a CANCEL event, and matching goes on.
- [ ] Two linked accounts (the wash trader) can still trade with each other, because the exchange doesn't know they are linked.
- [ ] `test_random_orders_never_break_the_book` also checks that no TRADE has the same trader on both sides.
- [ ] You retrain, and the PR includes the new `docs/RESULTS.md`.

## CS-20 | A detector that has never seen a cheat
Labels: medium, machine learning

**Why:** Our best model catches every style it was trained on and almost none of some styles it wasn't (see `docs/RESULTS.md`). An anomaly detector learns only what normal looks like.

**Where:** a new class in `models.py` with `@register_detector`. Scikit-learn's `IsolationForest` is a good start.

**Done when:**
- [ ] `fit` uses only rows with label 0.
- [ ] `score` returns 0 to 1, where higher means more suspicious.
- [ ] It shows up in the results table and the game. Give it a difficulty name in `LEVELS`.
- [ ] The PR compares it with `boosting` on styles that boosting never saw. If it is worse, say so: that is a useful result.

## CS-21 | Are the suspicion scores honest?
Labels: medium, machine learning

**Why:** When the model says 80%, is the trader guilty 8 times out of 10? Players see this number, so it should mean something.

**Where:** `models.py` (`measure`) and `results_markdown` in `run.py`.

**Done when:**
- [ ] The results show, per detector, a small reliability table (score range, how many rows, share that were cheating) and the Brier score.
- [ ] One detector is also calibrated with isotonic or Platt scaling, fitted on validation markets only.
- [ ] The PR shows before and after on test markets.
- [ ] The game still works, with thresholds chosen after calibration.

## CS-22 | The best detector accuses an honest player
Labels: medium, machine learning

**Why:** In `docs/RESULTS.md`, the scripted player "honest: quotes both sides" is accused by `boosting` in almost every game. It has never cheated. This is the worst bug we know of.

**Where:** start with `_quotes_both_sides` in `run.py` and the honest bots in `agents.py`. The likely cause is that no honest bot behaves like this, so the model never learned that it is normal.

**Done when:**
- [ ] The PR explains which features caused the accusations, with numbers.
- [ ] `boosting` accuses this player in under 20% of games, and still accuses "fake walls all game" in over 80%.
- [ ] The fix is not a copy of the scripted player. Write a more general bot, with random sizes and timing.
- [ ] The PR includes the new `docs/RESULTS.md`.

## CS-23 | Show your own moves on the price chart
Labels: medium, frontend, backend

**Why:** After a game you want to see what the price did when you put up the wall. The chart shows only the price.

**Where:** `view` in `api.py`, `PriceChart` in `Market.jsx`.

**Done when:**
- [ ] Your walls (placed and cancelled), buys and sells are marked at their step.
- [ ] Kinds differ by shape, not only by colour, and there is a legend.
- [ ] Hovering or focusing a mark gives its details.
- [ ] A game with 100 moves is still readable. The PR has a screenshot.

## CS-24 | Which features does the model really use?
Labels: medium, machine learning

**Why:** Boosting scores far better than any single feature. We don't know why.

**Where:** `compare` in `models.py`, `results_markdown` in `run.py`.

**Done when:**
- [ ] The results page ranks features by permutation importance, measured with PR-AUC on test markets.
- [ ] It shows the spread over at least 5 shuffles, not just one number.
- [ ] Two or three sentences say what you learned, including one surprise.
- [ ] `python run.py train` still finishes in about two minutes on a laptop.

## CS-25 | Run everything with Docker
Labels: medium, devops

**Why:** Some contributors struggle to install Python and Node.

**Where:** new files in `CheatStreet/`: a Dockerfile for each side and a `compose.yaml`. Both servers only listen to, or call, 127.0.0.1 today, so you also need a small option in `run.py` and `vite.config.js`.

**Done when:**
- [ ] `docker compose up` in `CheatStreet/` gives a playable game at http://localhost:5173.
- [ ] Trained models and the database survive a restart.
- [ ] PyTorch is left out by default, so the image stays small. Give the size in the PR.
- [ ] The README has a short section, and the normal setup still works.

## CS-26 | A new honest bot: Value Vikram
Labels: medium, backend, machine learning

**Why:** All our bots follow the crowd or trade at random. A value trader buys when the price falls too far below its average and sells when it rises too far above. That should make walls less profitable.

**Where:** a new class in `agents.py` with `@register_bot`, and `HONEST_MIX` in `simulation.py`.

**Done when:**
- [ ] It keeps its own moving average and never uses `self.fair`.
- [ ] You retrain, and the PR includes the new `docs/RESULTS.md`.
- [ ] `test_a_fake_wall_moves_the_price` still passes, so cheating still works.
- [ ] The PR says whether cheating became harder, using the player table.

## CS-27 | Market presets
Labels: medium, backend, frontend

**Why:** The detector sets how hard the game is, but the market is always the same.

**Where:** `Market` in `simulation.py`, `NewGame` in `api.py`, `StartScreen` in `App.jsx`.

**Done when:**
- [ ] There are three presets: "normal" (today's values), "quiet" (fewer noise traders) and "jumpy" (the fair price moves more).
- [ ] Each preset is a small dictionary of values in one place, not `if` statements spread around.
- [ ] The preset is shown in the high scores, and an existing `data/cheatstreet.db` still works. `create_all` does not add columns to an existing table.
- [ ] The PR gives the player table for each preset, so we know all three can be won.

## CS-28 | How quickly are cheats caught?
Labels: medium, machine learning

**Why:** The results say how many cheats are caught, not how long it took. Being caught after 250 steps is not much use.

**Where:** `measure` in `models.py`. Each market's `episodes` hold the true start steps, so `Row` or `build_dataset` needs to pass them on.

**Done when:**
- [ ] The results table shows the median number of steps from the start of the first episode to the first correct accusation.
- [ ] Cheats that were never caught are counted separately, not dropped without a word.
- [ ] The time never goes into the features. `test_features_never_look_into_the_future` still passes.
- [ ] A test with a hand-made example checks the sum.

## CS-29 | Live updates over WebSocket
Labels: hard, backend, frontend, system design

**Why:** Auto-play sends one request per step. A live connection would be smoother, and it is how real trading screens work.

**Where:** a WebSocket route in `api.py`, `App.jsx`, and the proxy in `vite.config.js` (`ws: true`). Uvicorn needs an extra package for WebSockets, so change it to `uvicorn[standard]` in `requirements.txt`. The tests can pass without it while the real server refuses to connect.

**Done when:**
- [ ] With auto-play on, the server moves the game and pushes each step. Buttons still work in between.
- [ ] Two messages never change one game at the same time. Explain how in the PR.
- [ ] If the connection drops, the page goes back to normal requests and the game goes on.
- [ ] Closing the tab stops the server's loop for that game.
- [ ] Tests cover a normal run, a dropped connection, and an action during auto-play.

## CS-30 | A detector that reads the event sequence
Labels: hard, machine learning, deep learning

**Why:** Our features squash 50 steps into 12 numbers, so the order of things is mostly lost. A spoof is a story: wall, wait, trade, cancel.

**Where:** a new file `backend/cheatstreet/sequence.py`, registered as a detector. PyTorch only. Detectors only get feature rows today, so you need a small change to how `build_dataset` and `Game._check` pass data.

**Done when:**
- [ ] A short design note in the issue is agreed with the mentor before you write code.
- [ ] A GRU reads each trader's own events in the window, without trader ids.
- [ ] It is compared with `boosting` on the same test markets, and on styles it has never seen.
- [ ] It trains on a CPU in under 10 minutes, and everything still runs without PyTorch.
- [ ] The results are reported even if it loses.

## CS-31 | Catch a ring of wash traders
Labels: hard, machine learning, algorithms

**Why:** Our wash trader uses two accounts. A ring of three or more, A to B to C to A, hides better, because no pair trades a lot.

**Where:** a new cheat in `agents.py`, and a new file `backend/cheatstreet/rings.py`. `Market.__init__` in `simulation.py` creates the second account for `wash_trader` only, and `test_every_cheat_cheats_and_is_labelled` expects one account for other cheats, so both need a change.

**Done when:**
- [ ] A `wash_ring` cheat with 3 to 5 accounts exists, with all of its accounts labelled.
- [ ] `rings.py` builds a graph of who sold to whom in the window, and finds cycles where the quantities nearly match.
- [ ] Its worst-case running time is explained, and it stays fast with 200 traders.
- [ ] It is compared with the `main_partner` feature alone: rings found and honest groups wrongly flagged.
- [ ] Tests include a clear ring, a near miss and a market without rings.

## CS-32 | Two stocks at once
Labels: hard, backend, system design

**Why:** Real cheats sometimes push one product to profit in a related one. With one stock, this can't happen.

**Where:** `Market` in `simulation.py`. Keep `Exchange` as it is: one exchange per stock.

**Done when:**
- [ ] A one-page design note, `docs/two-stocks.md`, is merged first, in its own PR. Write "Part of #" and the issue number there, **not** "Closes", or the issue ends too early. The note covers how the prices are linked, what an event looks like, and what the detector sees.
- [ ] A market can run two linked stocks, with at least one bot trading both.
- [ ] One new cheat uses a wall in stock A to profit in stock B.
- [ ] Everything with a single stock works as before, and the tests prove it.
- [ ] Changing the web page is not part of this issue.

## CS-33 | A cheat that learns
Labels: hard, machine learning

**Why:** Our cheats follow scripts. A real one adapts when it gets caught. How good can it get?

**Where:** a new file `backend/cheatstreet/learner.py` that plays through `Game`, like the scripted players in `run.py`.

**Done when:**
- [ ] The learner chooses the wall size, distance, waiting time and trade size. A bandit or the cross-entropy method is enough, deep learning isn't needed.
- [ ] Its reward is the game score, so being caught costs it the profit.
- [ ] It learns on some seeds and is measured on others, against every detector.
- [ ] `python run.py learn --detector logistic` prints how the score improves and the best plan it found.
- [ ] The PR says which weakness of the detector it used.

## CS-34 | Let a local language model write the case file
Labels: hard, genai, backend

**Why:** The case file is a template. A language model could explain it better, but it must never invent evidence or decide guilt.

**Where:** `write_report` in `investigator.py`. Use a small model through Ollama, on your own machine, without keys.

**Done when:**
- [ ] It is off by default. When Ollama isn't running, or is slow, the template is used.
- [ ] The model only gets the facts, events and cards that `write_report` already collected.
- [ ] A checker rejects text that cites an event or card that wasn't given, contains a number that isn't in the evidence, or states that someone is guilty. Rejected text falls back to the template.
- [ ] The checker is tested with made-up bad answers, so CI needs no model.
- [ ] The PR reports how many of 20 real answers passed.

## CS-35 | A faster order book
Labels: hard, backend, algorithms

**Why:** `best()` looks at every price level, and `cancel` searches the queue. It is clear but slow when the book is large.

**Where:** `Exchange` in `exchange.py`.

**Done when:**
- [ ] First, a benchmark script measures orders per second with 100, 1,000 and 10,000 waiting orders.
- [ ] Best price and cancel no longer scan everything. Heaps with lazy deletion, or sorted levels, are both fine.
- [ ] For 50 seeds, the old and new versions produce exactly the same events.
- [ ] The PR shows the benchmark before and after, and is honest if the normal game doesn't get faster.
- [ ] The code is still readable by a second-year student.

**Good to know:** CS-17, CS-19 and CS-36 change the same functions. Merge from `main` often.

## CS-36 | Iceberg orders
Labels: hard, backend, machine learning

**Why:** An iceberg shows only part of its size. Honest funds use them to hide, which is the opposite of a fake wall. Can the detector tell the difference?

**Where:** `exchange.py`, and `BigFund` in `agents.py`.

**Done when:**
- [ ] An order can have a visible quantity. When the visible part is used up, the next part joins the back of the queue at that price.
- [ ] `depth()` and `imbalance()` only count the visible part, and events don't reveal the hidden part.
- [ ] `BigFund` sometimes uses them, and the detectors are retrained.
- [ ] Tests cover refilling, lost time priority, cancelling, and one large order that eats several refills.
- [ ] The PR reports what happened to false accusations of `big_fund`.

## CS-37 | Games that survive a restart
Labels: hard, backend, system design

**Why:** Games in progress live in memory. Restart the server, and they are gone.

**Where:** `GameStore` and `games` in `api.py`.

**Done when:**
- [ ] The seed and the player's actions are saved with their step, not the whole market. A game is rebuilt by replaying them.
- [ ] After a restart, an unfinished game continues with exactly the same prices, orders and checks.
- [ ] If the detector was retrained in between, this is noticed and handled, not ignored.
- [ ] Old unfinished games are cleaned up.
- [ ] A test plays half a game, clears the memory, and compares the rest with an uninterrupted game.

## CS-38 | A benchmark for anyone's detector
Labels: hard, machine learning, system design

**Why:** CheatStreet can be more than a game: a small, fair test for manipulation detectors. People should be able to bring their own.

**Where:** a `benchmark` command in `run.py`, and `models.py`.

**Done when:**
- [ ] `python run.py benchmark --detector my_file.py` loads a detector from a file that isn't part of the project.
- [ ] It uses fixed seeds that `train` never uses with its default settings, and a test checks that they don't overlap.
- [ ] It reports the same numbers as `docs/RESULTS.md`, including styles never seen and honest players accused.
- [ ] `docs/BENCHMARK.md` explains the rules, gives a 20-line example, and warns that it runs the code you give it.
- [ ] Two runs give the same numbers.
