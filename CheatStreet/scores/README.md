# CheatStreet scores

The bot writes these files after every merged PR. Please don't edit them, except `adjustments.csv`.

| File | What is in it |
|---|---|
| `CheatStreet_scores.xlsx` | Leaderboard, pull requests and assignments, as three sheets |
| `scores.csv` | The leaderboard |
| `activity.csv` | Every closed CheatStreet PR and the points it got |
| `assignments.csv` | Who has which issue. Refreshed after a merge and once a day |
| `adjustments.csv` | For mentors: add or take away points by hand, with a reason |

A line in `adjustments.csv` looks like `2027-01-15,some-username,3,helped review two PRs`. It is added to the total the next
time the bot runs. Scored PRs are never scored again, so this is also the way to fix a mistake.
