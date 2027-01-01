# Contributing to CheatStreet

First open source project? You're in the right place. This page has everything you need, in order.

## 1. Get an issue

1. Browse the [free CheatStreet issues](https://github.com/gdg-oc-igdtuw/AI-ML-2/issues?q=is%3Aopen+label%3ACheatStreet+no%3Aassignee). Start with a `good first issue` if you're new.
2. Comment **`/assign`** or **`/take`** on it, as the first thing in your comment. The bot usually answers within a minute or two.
3. Wait for the bot to say it is yours before you start.

| Rule | |
|---|---|
| How many | **2 issues at a time**, counted over this whole repository |
| When a place frees up | When your PR is **merged**. An open PR still counts |
| PR closed without merging | You keep the issue and get no points. Send a new PR, or comment `/unassign` |
| Changed your mind | Comment `/unassign` on the issue. Close your open PR for it first |

| Label | Points for a merged PR |
|---|---|
| `easy` (and `good first issue`) | 2 |
| `medium` | 5 |
| `hard` | 10 |

You only get points if the issue was assigned to you and your PR says `Closes #` with its number. There are no
negative points. The table in [`scores/`](scores) is filled in by the bot, so please don't edit it.

## 2. Set up

Press **Fork** on GitHub, then:

```bash
git clone https://github.com/YOUR-USERNAME/AI-ML-2.git
cd AI-ML-2
git remote add upstream https://github.com/gdg-oc-igdtuw/AI-ML-2.git
cd CheatStreet
```

Continue with "Quick start" in the [README](README.md), from `python -m venv .venv`.

## 3. Make your change

```bash
git checkout main
git pull upstream main
git checkout -b cheatstreet-12-dark-mode      # the issue number and a few words
```

- Change only files in `CheatStreet/`. Other folders belong to other projects.
- Solve only your issue. Small PRs are reviewed faster. If you see another problem, open an issue whose title starts with `[CheatStreet]`. A mentor adds the labels.
- Put your code where the issue says. Add it to an existing file, unless the issue asks for a new one.
- A new detector only needs a class with `@register_detector("name")`. A new bot needs a class with `@register_bot("name")` and an entry in `HONEST_MIX` or `CHEAT_KINDS` in `simulation.py`.
- Don't commit `models/`, `.venv/`, `node_modules/` or anything in `scores/`.
- If you changed bots, features or detectors, install PyTorch (see `requirements-dl.txt`), run `python run.py train` and commit the new `docs/RESULTS.md`. Without PyTorch, the `dense` rows would disappear. Worse numbers are fine if you explain them.
- AI tools are allowed. You must understand your change and be able to answer questions about it.

## 4. Check it

Run this in `CheatStreet/`. It is what our CI runs too.

```bash
ruff check . --fix
ruff format .
pytest
```

If you changed the page:

```bash
cd frontend
npm run lint
npm run build
```

## 5. Open the pull request

```bash
git add path/to/the/files/you/changed
git commit -m "Add dark mode (#12)"
git push origin cheatstreet-12-dark-mode
```

GitHub shows a button to open the PR. Start the title with `[CheatStreet]`, and copy this into the description, with your
issue's number. Without the first line, the PR can't earn points.

```text
Closes #12

What I changed:
How I checked it:
```

Add a screenshot if the page looks different. A draft PR is fine if you want early feedback.

**"Workflow awaiting approval"** on your first PR is normal. A mentor has to press a button, and it isn't your fault.

### If GitHub says there are conflicts

```bash
git checkout cheatstreet-12-dark-mode
git fetch upstream
git merge upstream/main
```

Git marks the conflicting places with `<<<<<<<` and `>>>>>>>`. Keep what is right from both sides, delete the
marks, run the checks again, then `git add`, `git commit` and `git push`. For `docs/RESULTS.md`, don't merge by hand:
run `python run.py train` again.

## Stuck?

Ask on your issue, and say what you tried and what happened. Paste error messages as text. Be kind: everyone here is learning.
