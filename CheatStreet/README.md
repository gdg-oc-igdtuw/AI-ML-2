# CheatStreet

**Can you cheat a stock market without the AI catching you?**

CheatStreet is a small game and a machine learning project in one. You trade an invented stock against
bots. You may cheat: put up a huge fake order, wait for the price to move, trade, and cancel. Meanwhile a
detector watches every trader and can accuse one of them every 25 steps. If it picks you, your profit is gone.

![The game: price chart, controls and order book](docs/images/game.png)

Everything is simulated: company, prices and traders. It runs on your laptop, with no account, no API key
and no real market data. New to trading words? [The glossary](docs/GLOSSARY.md) starts with a worked example.

## Quick start

You need **Python 3.10 or newer** and **Node.js 22.12 or newer** (Node 20.19 also works). Setup takes about five minutes.

```bash
git clone https://github.com/gdg-oc-igdtuw/AI-ML-2.git
cd AI-ML-2/CheatStreet
python -m venv .venv
```

Switch the environment on. You need this again in every new terminal:

| System | Command |
|---|---|
| Windows, PowerShell | `.venv\Scripts\Activate.ps1` |
| Windows, cmd | `.venv\Scripts\activate.bat` |
| macOS, Linux | `source .venv/bin/activate` |

On macOS and Linux, type `python3` if `python` isn't found. If PowerShell refuses to run scripts, use cmd.

```bash
pip install -r requirements.txt
python run.py train     # trains the detectors, takes 1 to 3 minutes
python run.py demo      # a cheat gets hunted in your terminal
```

To play, open two terminals in `CheatStreet/`:

```bash
python run.py api                                   # terminal 1, with the environment switched on
cd frontend && npm install && npm run dev           # terminal 2 (in PowerShell, run the three parts one by one)
```

Then open **http://localhost:5173**, or the address that terminal 2 shows. The neural network detector is optional. To add it, follow the two lines in
`requirements-dl.txt` and train again.

## Commands

| Command | What it does |
|---|---|
| `python run.py demo --cheat layerer` | Shows one cheat being hunted. Also: spoofer, pump_and_dump, wash_trader. Add `--detector rules` to pick a detector |
| `python run.py train` | Makes the dataset, trains every detector, rewrites [docs/RESULTS.md](docs/RESULTS.md) |
| `python run.py balance` | Plays scripted honest and cheating players against each detector |
| `python run.py evaluate --events data/sample_events.csv` | Scores an event log from a file, yours or ours. Add `--detector rules` to pick a detector |
| `python run.py data` | Saves the training rows as `data/features.csv`, and a sample event log |
| `python run.py api` | Starts the backend. Interactive API docs: http://localhost:8000/docs |
| `pytest` | Runs the tests, in about 10 seconds |

## How it works

```mermaid
flowchart LR
    You --> Exchange
    Bots --> Exchange
    Exchange --> Log[Event log]
    Log --> Features
    Features --> Detector
    Detector -->|accuses one trader, or nobody| Game
    Log --> Investigator
    Investigator --> Case[Case file]
```

| File | What is in it |
|---|---|
| `backend/cheatstreet/exchange.py` | Orders, matching and the event log. **Start here** |
| `backend/cheatstreet/agents.py` | Honest bots and scripted cheats |
| `backend/cheatstreet/simulation.py` | The market loop, the game and its score, the dataset |
| `backend/cheatstreet/features.py` | Turns events into 12 numbers per trader |
| `backend/cheatstreet/models.py` | The detectors, thresholds and measurements |
| `backend/cheatstreet/investigator.py` | Looks up pattern cards and writes the case file |
| `backend/cheatstreet/api.py` | Web API and high scores |
| `frontend/src/` | `App.jsx` (screens), `Market.jsx` (while playing), `Results.jsx` (afterwards) |
| `run.py` | All commands |

[docs/DESIGN.md](docs/DESIGN.md) explains the decisions and the system design ideas behind them.

## How good is the AI?

Very good at what it was trained on, and poor at what it wasn't. [docs/RESULTS.md](docs/RESULTS.md) has the full
tables, including the failures:

- It catches every scripted cheat it has trained on, and almost none of some styles it has never seen.
- The strongest detector accuses one of our *honest* test players in nearly every game. That is
  [an open issue](docs/ISSUES.md), and a good one.

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md), pick an
[open CheatStreet issue](https://github.com/gdg-oc-igdtuw/AI-ML-2/issues?q=is%3Aopen+label%3ACheatStreet+no%3Aassignee),
and comment `/assign`. Points are in [`scores/`](scores).

## Please note

Spoofing, wash trading and pump-and-dump are illegal on real markets. This project exists to show how they work and
how they are caught. Its detectors learned from scripted bots in a toy market, so never use them to judge real people.

Licence: [MIT](LICENSE)
