# Glossary

You don't need to know finance to work on CheatStreet. This page is enough.

**One example to start with.** The best buyer offers ₹99.80 and the best seller asks ₹100.20. You put up an
order to buy 400 shares at ₹99.60. You don't want them. Bots see a lot of demand and raise their prices. Now
someone offers ₹100.10, so you sell 50 shares to them, then cancel the order for 400. That is spoofing.

## The market

| Word | Meaning |
|---|---|
| Order | "I want to buy (or sell) this many shares at this price." |
| Order book | All orders that are waiting, sorted by price. |
| Bid | The highest price a waiting buyer offers. |
| Ask | The lowest price a waiting seller accepts. |
| Spread | The gap between bid and ask. Buying now and selling now costs you this gap. |
| Mid | The point halfway between bid and ask. We use it as "the price". |
| Tick size | The smallest price step: 10 paise. |
| Step | One moment of simulated time. A game has 300, and you join after step 10. |
| Price-time priority | The best price trades first. At the same price, whoever came first. |
| Cross the spread | Trade right away with a waiting order, rather than wait yourself. |
| Market maker | A trader who always offers to buy and to sell, and earns the spread. |
| Imbalance | How much more is waiting on one side. +1 means only buyers, -1 only sellers. |
| Fair price | The hidden "true" value in our simulator. Real markets have no such number. |
| Impounded | Taken away by the authorities while a case is decided. |

## Cheating

| Word | Meaning |
|---|---|
| Wall | A very large order. It is fake if you never want it to trade. |
| Spoofing | One fake wall, a real trade on the other side, then cancel. |
| Layering | The same with several medium orders at different prices. |
| Wash trading | Two accounts of one owner trade with each other, to look busy. |
| Pump and dump | Buy hard to push the price up, then sell to those who followed. |
| Episode | One stretch of steps in which a scripted cheat is really cheating. |

## Machine learning

| Word | Meaning |
|---|---|
| Feature | One number that describes a trader, such as the share of orders cancelled. |
| Label | The right answer for training: 1 for cheating in this window, 0 for not. |
| Window | The last 50 steps, which is what the detector looks at. |
| Threshold | The suspicion score above which the detector accuses someone. |
| False accusation | The detector picks an honest trader. This is the mistake we care about most. |
| Precision, recall | Of those accused, how many cheated. Of those who cheated, how many were accused. |
| PR-AUC | Sums up precision and recall over all thresholds. 1 is perfect. Guessing gives the share of cheats. |
| Validation, test | Markets for choosing the threshold, and markets that are only used for the final numbers. |
| Unseen style | A kind of cheating that was left out of training, to see if the detector can still spot it. |
| RAG | Retrieval-augmented generation: look up relevant text first, then write using it. We have the lookup. |
