# Issue and points bot

This bot looks after **CheatStreet** only. It acts on issues with the `CheatStreet` label and PRs for the `CheatStreet/`
folder. It never comments on, labels, assigns or closes anything that belongs to another project, never changes an existing
label, and only commits to `CheatStreet/scores/`.

| You do | It does |
|---|---|
| Comment `/assign` or `/take` | Gives you the issue, if it is free and you hold fewer than 2 |
| Comment `/unassign` | Frees your issue. Close your open PR for it first |
| Open a PR with `Closes #12` | Copies the labels, tells the mentor. Explains what is missing otherwise |
| Merge a PR | Adds the points to `<project>/scores/`, and comments with the new total |
| Close a PR without merging | Logs it with 0 points. The person keeps the issue |

It runs after comments, merges and CheatStreet CI runs, and every half hour. GitHub sometimes delays timed runs.

## Settings in `projects.json`

| Setting | Meaning |
|---|---|
| `max_open_issues` | How many issues one person may hold |
| `count_issues_from` | `"repo"`: count all their issues in this repository. `"project"`: only this project's |
| `points` | Points per level |
| `remind_after_days` | Ask how it is going when there is no PR after this many days. 0 is off |
| `release_after_days` | Free the issue when there is no PR after this many days. 0 is off |
| `scores_branch` | Where the score files go. Use another branch if `main` is protected |

## For other mentors

You don't have to do anything. If you would like the same bot for your project, talk to @hitakshijoshi20072911 first, then
add an entry with `label`, `folder`, `issues_file` and `mentors`. Issues need your project's label and one of
`easy`, `medium`, `hard`. Your entry also needs your label in the `if` and your folder in `push: paths` of
`cheatstreet-bot.yml`. To create issues from a file, copy `cheatstreet-issues.yml`. It reads the format of `CheatStreet/docs/ISSUES.md`, or a JSON list of `{"title", "labels", "body"}`. To have your new PRs noticed
quickly, add your CI's name to `workflow_run` in `cheatstreet-bot.yml`.

## Good to know

- No secrets are needed. It uses the token GitHub gives every workflow.
- A merged PR is scored once. Later edits to its text or labels change nothing. Use `adjustments.csv` for corrections.
- It doesn't use `pull_request_target`, which GitHub blocks by default in public repositories, and never runs code from a PR.
- Test it with `pip install -r requirements.txt pytest && pytest` in this folder.
