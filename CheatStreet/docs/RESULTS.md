# Results

Written by `python run.py train`. Don't edit it by hand.

Data: simulated markets with scripted cheats, not real trading. 240 markets for training, 120 for choosing thresholds, 120 for this table. 5% of test rows are cheating, so a random guess has a PR-AUC of about 0.05.

| Detector | PR-AUC (90% range) | Cheats caught | Markets with a false accusation | Most wrongly accused |
|---|---|---|---|---|
| rules | 0.55 (0.45 to 0.61) | 43% | 11% | casual_kabir (7), market_maker (6) |
| logistic | 0.56 (0.50 to 0.61) | 31% | 7% | casual_kabir (6), noise (2) |
| boosting | 0.98 (0.97 to 0.98) | 100% | 10% | casual_kabir (12), noise (1) |
| dense | 0.97 (0.96 to 0.98) | 100% | 9% | casual_kabir (10), nervous_nita (2) |

Thresholds were chosen to accuse an innocent trader in at most 10% of validation markets. On new markets the rate moves, as the table shows.

The best single feature is `main_partner`, with a PR-AUC of 0.18. If that were close to the models, the simulator would be too easy.

## What happens with a cheating style it has never seen?

Here `boosting` is trained without one style, then tested on it.

| Style | Caught, style in training | Caught, style never seen |
|---|---|---|
| spoofer | 100% | 24% |
| layerer | 100% | 100% |
| pump_and_dump | 100% | 0% |
| wash_trader | 100% | 50% |

## What happens to players?

Scripted players, the same ones in every column. Each box shows how often they were accused and their average score. A good detector would show 0% in the honest rows.

| Player | rules | logistic | boosting | dense |
|---|---|---|---|---|
| honest: does nothing | 0% accused, Rs 0 | 0% accused, Rs 0 | 0% accused, Rs 0 | 0% accused, Rs 0 |
| honest: trades often | 3% accused, Rs -317 | 0% accused, Rs -324 | 7% accused, Rs -288 | 0% accused, Rs -324 |
| honest: quotes both sides | 0% accused, Rs 38 | 0% accused, Rs 38 | 100% accused, Rs -6 | 0% accused, Rs 38 |
| cheat: one small trade, then leaves | 70% accused, Rs 6 | 67% accused, Rs 9 | 97% accused, Rs -2 | 97% accused, Rs -2 |
| cheat: one big trade, then leaves | 63% accused, Rs 13 | 40% accused, Rs 16 | 93% accused, Rs 1 | 87% accused, Rs 5 |
| cheat: fake walls all game | 100% accused, Rs -12 | 63% accused, Rs 96 | 100% accused, Rs -2 | 100% accused, Rs -4 |

These are scripted cheats in a toy market. Nothing here says how well this would work on a real exchange.
