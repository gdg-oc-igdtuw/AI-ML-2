"""The issue and points bot. Only the projects in projects.json use it.

It only ever acts on issues and pull requests that belong to a project listed in
projects.json. Everything else in the repository is left alone.

  python bot.py sweep            answer /assign, /take and /unassign, check new PRs, update scores
  python bot.py sweep --daily    the same, and also refresh the Assignments sheet and reminders
  python bot.py seed CheatStreet            list the issues that would be created
  python bot.py seed CheatStreet --apply    create them (safe to run again)

Each run looks at what is new and not yet handled, so a missed or cancelled run
loses nothing: the next one catches up. GitHub itself is the memory. The bot's
own replies mark which commands were answered, and activity.csv marks which
merged PRs were scored.

It never checks out or runs code from a pull request.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BOT = "github-actions[bot]"
LEVELS = ("easy", "medium", "hard")
COMMAND = re.compile(r"^\s*/(assign|take|unassign)\b", re.IGNORECASE)
LABEL_COLOURS = {"easy": "2da44e", "medium": "d4a72c", "hard": "cf222e", "good first issue": "7057ff"}
ACTIVITY = ["pr", "title", "username", "name", "issue", "level", "good_first_issue", "points", "status", "closed_at", "url"]
SCORES = ["rank", "username", "name", "points", "merged_prs", "easy", "medium", "hard", "good_first_issues", "adjustments"]
ASSIGNMENTS = ["issue", "title", "level", "username", "open_pr", "url"]
ADJUSTMENTS = ["date", "username", "points", "reason"]


# ------------------------------------------------------------------- GitHub


class GitHub:
    """The few REST calls the bot needs."""

    def __init__(self, repo: str, token: str, api: str = "https://api.github.com"):
        self.repo, self.token, self.api = repo, token, api

    def call(self, method: str, path: str, body: dict | None = None):
        url = path if path.startswith("http") else f"{self.api}{path}"
        request = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None)
        request.add_header("Authorization", f"Bearer {self.token}")
        request.add_header("Accept", "application/vnd.github+json")
        request.add_header("X-GitHub-Api-Version", "2022-11-28")
        for attempt in range(4):
            try:
                with urllib.request.urlopen(request, timeout=30) as reply:
                    text = reply.read().decode()
                    return json.loads(text) if text else None
            except urllib.error.HTTPError as problem:
                # Wait and retry for rate limits. Repeating a write after a 5xx could
                # post the same comment twice, so only reads are retried then.
                limited = problem.code == 429 or (problem.code == 403 and problem.headers.get("Retry-After"))
                if attempt < 3 and (limited or (problem.code >= 500 and method == "GET")):
                    time.sleep(min(60, int(problem.headers.get("Retry-After") or 2**attempt)))
                    continue
                raise RuntimeError(f"{method} {path} -> {problem.code}: {problem.read().decode()[:300]}") from problem

    def pages(self, path: str) -> list:
        found, page, join = [], 1, "&" if "?" in path else "?"
        while True:
            batch = self.call("GET", f"{path}{join}per_page=100&page={page}")
            found += batch
            if len(batch) < 100:
                return found
            page += 1

    def issues(self) -> list:  # every issue and pull request, open or closed
        return self.pages(f"/repos/{self.repo}/issues?state=all&sort=created&direction=asc")

    def issue(self, number: int) -> dict:
        return self.call("GET", f"/repos/{self.repo}/issues/{number}")

    def comments_since(self, since: str) -> list:
        return self.pages(f"/repos/{self.repo}/issues/comments?since={since}")

    def comments(self, number: int) -> list:
        return self.pages(f"/repos/{self.repo}/issues/{number}/comments")

    def events(self, number: int) -> list:
        return self.pages(f"/repos/{self.repo}/issues/{number}/events")

    def files(self, number: int) -> list:
        return [f["filename"] for f in self.pages(f"/repos/{self.repo}/pulls/{number}/files")]

    def pull(self, number: int) -> dict:
        return self.call("GET", f"/repos/{self.repo}/pulls/{number}")

    def name_of(self, login: str) -> str:
        try:
            return (self.call("GET", f"/users/{login}") or {}).get("name") or ""
        except RuntimeError:
            return ""

    def comment(self, number: int, text: str) -> None:
        self.call("POST", f"/repos/{self.repo}/issues/{number}/comments", {"body": text})

    def assign(self, number: int, login: str) -> None:
        self.call("POST", f"/repos/{self.repo}/issues/{number}/assignees", {"assignees": [login]})

    def unassign(self, number: int, login: str) -> None:
        self.call("DELETE", f"/repos/{self.repo}/issues/{number}/assignees", {"assignees": [login]})

    def add_labels(self, number: int, labels: list[str]) -> None:
        self.call("POST", f"/repos/{self.repo}/issues/{number}/labels", {"labels": labels})

    def close(self, number: int) -> None:
        self.call("PATCH", f"/repos/{self.repo}/issues/{number}", {"state": "closed", "state_reason": "completed"})

    def labels(self) -> list:
        return [label["name"].lower() for label in self.pages(f"/repos/{self.repo}/labels")]

    def make_label(self, name: str, colour: str) -> None:
        self.call("POST", f"/repos/{self.repo}/labels", {"name": name, "color": colour})

    def make_issue(self, title: str, body: str, labels: list[str]) -> dict:
        return self.call("POST", f"/repos/{self.repo}/issues", {"title": title, "body": body, "labels": labels})


# ------------------------------------------------------------ small helpers


def same(a: str, b: str) -> bool:  # GitHub names ignore upper and lower case
    return a.lower() == b.lower()


def names(issue: dict) -> list[str]:
    return [label["name"].lower() for label in issue["labels"]]


def level_of(issue: dict) -> str:
    return next((level for level in LEVELS if level in names(issue)), "")


def assignees(issue: dict) -> list[str]:
    return [person["login"].lower() for person in issue.get("assignees") or []]


def linked_issues(text: str | None, repo: str) -> list[int]:
    """Issue numbers after Closes, Fixes or Resolves, as GitHub reads them."""
    # Leave out hidden comments and code. Done with split, because a pattern can be made very slow.
    first, *rest = (text or "").split("<!--")
    text = " ".join([first, *(part.partition("-->")[2] for part in rest)])
    text = re.sub(r"`[^`\n]*`", " ", " ".join(text.split("```")[::2]))
    word = r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\b:?\s+"
    here = rf"(?:https://github\.com/{re.escape(repo)}/issues/|{re.escape(repo)}#|#)"
    return list(dict.fromkeys(int(n) for n in re.findall(rf"{word}{here}(\d{{1,9}})\b", text, flags=re.IGNORECASE)))


def when(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def safe(value):
    """Stops a title such as =HYPERLINK(...) from running as a formula in a spreadsheet."""
    if isinstance(value, str):
        value = re.sub(r"[\x00-\x1f\x7f]", " ", value)[:200]
        if value.lstrip()[:1] in ("=", "+", "-", "@"):
            return "'" + value
    return value


# --------------------------------------------------------------------- bot


class Bot:
    def __init__(self, gh, config: dict, scores_dir: Path, now: datetime | None = None, save=None):
        self.gh, self.config, self.scores_dir = gh, config, Path(scores_dir)
        self.now = now or datetime.now(timezone.utc)
        self.save = save or (lambda message: None)  # commits the score files
        self.projects = config["projects"]
        everything = gh.issues()
        self.issues = {i["number"]: i for i in everything if "pull_request" not in i}
        self.pulls = {i["number"]: i for i in everything if "pull_request" in i}
        self.links: dict[int, list[int]] = {}
        self.failed = False

    def project_of(self, issue: dict) -> dict | None:
        return next((p for p in self.projects if p["label"].lower() in names(issue)), None)

    def project_issues(self, pull: dict) -> list[dict]:
        number = pull["number"]
        if number not in self.links:
            self.links[number] = linked_issues(pull["body"], self.gh.repo)
        return [self.issues[n] for n in self.links[number] if n in self.issues and self.project_of(self.issues[n])]

    def attempt(self, job, *args) -> None:
        """One bad comment, PR or project must not stop the others. The run still ends as failed."""
        try:
            job(*args)
        except Exception as problem:  # noqa: BLE001
            self.failed = True
            print(f"::error::{' '.join(str(problem).split())[:500]}")

    def open_pulls_for(self, issue: dict, login: str) -> list[dict]:
        return [
            p for p in self.pulls.values()
            if p["state"] == "open" and same(p["user"]["login"], login) and issue in self.project_issues(p)
        ]  # fmt: skip

    def slots(self, login: str, project: dict) -> list[int]:
        """Issues this person is holding: assigned and open, or waiting in an open PR of theirs."""
        whole_repo = self.config["count_issues_from"] == "repo"
        held = []
        for issue in self.issues.values():
            if issue["state"] != "open" or not (whole_repo or self.project_of(issue) is project):
                continue
            if login.lower() in assignees(issue) or self.open_pulls_for(issue, login):
                held.append(issue["number"])
        # A PR that we labelled but that no longer names an issue still takes a place.
        # Otherwise you could edit the text, take more issues, and put the text back.
        for pull in self.pulls.values():
            ours = self.project_of(pull)
            if pull["state"] == "open" and ours and same(pull["user"]["login"], login) and not self.project_issues(pull):
                if whole_repo or ours is project:
                    held.append(pull["number"])
        return held

    # --- commands

    def answer_commands(self) -> None:
        since = self.now - timedelta(days=3)
        comments = self.gh.comments_since(since.strftime("%Y-%m-%dT%H:%M:%SZ"))
        answered = {
            int(n) for c in comments if c["user"] and c["user"]["login"] == BOT
            for n in re.findall(r"<!-- cohort:answer:(\d+) -->", c["body"] or "")
        }  # fmt: skip
        waiting = [c for c in comments if c["user"] and COMMAND.match(c["body"] or "")]
        # Sorted by the last edit, so nobody jumps the queue by editing an older comment.
        for comment in sorted(waiting, key=lambda c: (c["updated_at"], c["id"])):
            self.attempt(self.answer, comment, answered, since)

    def answer(self, comment: dict, answered: set[int], since: datetime) -> None:
        issue = self.issues.get(int(comment["issue_url"].rsplit("/", 1)[1]))
        if issue is None or comment["id"] in answered or when(comment["created_at"]) < since:
            return
        project = self.project_of(issue)
        if project is None or comment["user"]["type"] == "Bot":
            return
        command = COMMAND.match(comment["body"]).group(1).lower()
        login = comment["user"]["login"]
        reply = self.release(issue, login) if command == "unassign" else self.take(issue, login, project)
        self.gh.comment(issue["number"], f"{reply}\n\n<!-- cohort:answer:{comment['id']} -->")

    def take(self, issue: dict, login: str, project: dict) -> str:
        number, limit = issue["number"], self.config["max_open_issues"]
        now = self.gh.issue(number)  # a mentor may have changed it since this run started
        issue["state"], issue["assignees"] = now["state"], now["assignees"]
        if issue["state"] != "open":
            return f"@{login} this issue is already closed. Please pick an open one."
        if "blocked" in names(issue):
            return f"@{login} this issue is waiting for another one to be finished. Please pick a different one for now."
        if login.lower() in assignees(issue):
            return f"@{login} this issue is already yours. Put `Closes #{number}` in your pull request."
        if assignees(issue):
            return f"@{login} this issue is already taken by {issue['assignees'][0]['login']}. Please pick another one."
        held = [n for n in self.slots(login, project) if n != number]
        if len(held) >= limit:
            mine = " and ".join(f"#{n}" for n in held)
            return (
                f"@{login} you already hold {len(held)} ({mine}), and the limit is {limit}. "
                "A place frees up when your PR is merged. An open PR still counts. "
                "To give an issue up, comment `/unassign` on it."
            )
        self.gh.assign(number, login)
        fresh = self.gh.issue(number)
        if login.lower() not in assignees(fresh):
            return f"@{login} GitHub would not let me assign you. {self.ping(project)}please assign this one by hand."
        issue["assignees"] = fresh["assignees"]
        level = level_of(issue)
        worth = f" It is worth {self.config['points'][level]} points when your PR is merged." if level else ""
        return (
            f"@{login} this issue is yours.{worth} Work in the `{project['folder']}` folder, "
            f"and put `Closes #{number}` in your pull request. {self.ping(project, 'for your information')}"
        )

    def release(self, issue: dict, login: str) -> str:
        if login.lower() not in assignees(issue):
            return f"@{login} this issue isn't assigned to you."
        pulls = self.open_pulls_for(issue, login)
        if pulls:
            return f"@{login} you have an open pull request for this issue (#{pulls[0]['number']}). Close it first."
        self.gh.unassign(issue["number"], login)
        issue["assignees"] = [p for p in issue["assignees"] if not same(p["login"], login)]
        return f"@{login} done. This issue is free again, and anyone can comment `/assign`."

    @staticmethod
    def ping(project: dict, why: str = "") -> str:
        people = " ".join(f"@{m}" for m in project["mentors"])
        return f"({people} {why})" if why else f"{people} "

    # --- pull requests

    def check_pulls(self, daily: bool = False) -> None:
        """Label PRs that belong to a project, and explain what is missing if they can't score."""
        recent = self.now - (timedelta(days=3) if daily else timedelta(hours=2))  # saves API calls
        for pull in self.pulls.values():
            # A level label on a PR means it was already checked and fine.
            if pull["state"] == "open" and not level_of(pull) and when(pull["updated_at"]) >= recent:
                self.attempt(self.check_pull, pull)

    def check_pull(self, pull: dict) -> None:
        number, login = pull["number"], pull["user"]["login"]
        issues = self.project_issues(pull)
        project = self.project_of(issues[0]) if issues else self.project_of(pull) or self.project_by_files(number)
        if project is None or pull["user"]["type"] == "Bot":
            return
        if not issues:
            text = (
                f"@{login} thanks! I can't tell which issue this is for, so it can't earn points yet. "
                "Edit the description and add a line such as `Closes #12`, with your issue's number."
            )
            self.tell_once(number, "no-issue", text)
        elif not_theirs := [i["number"] for i in issues if login.lower() not in assignees(i)]:
            text = (
                f"@{login} thanks! Issue #{not_theirs[0]} isn't assigned to you, so this PR can't earn points yet. "
                f"If the issue is free, comment `/assign` on it. If someone else has it, please talk to them first."
            )
            self.tell_once(number, f"not-assigned-{not_theirs[0]}", text)
        else:
            good = [n for n in ("good first issue",) if n in names(issues[0])]
            level = [level_of(issues[0])] if level_of(issues[0]) else []
            self.gh.add_labels(number, [project["label"], *level, *good])
            listed = ", ".join(f"#{i['number']}" for i in issues)
            self.tell_once(number, "linked", f"Linked to {listed}. {self.ping(project, 'ready for review')}")
            return
        if project["label"].lower() not in names(pull):
            self.gh.add_labels(number, [project["label"]])

    def project_by_files(self, number: int) -> dict | None:
        files = self.gh.files(number)
        return next((p for p in self.projects if any(f.startswith(p["folder"] + "/") for f in files)), None)

    def tell_once(self, number: int, key: str, text: str) -> None:
        mark = f"<!-- cohort:{key} -->"
        if not any(c["user"] and c["user"]["login"] == BOT and mark in (c["body"] or "") for c in self.gh.comments(number)):
            self.gh.comment(number, f"{text}\n\n{mark}")

    # --- scores

    def score(self, daily: bool = False) -> None:
        for project in self.projects:
            self.attempt(self.score_project, project, daily)

    def score_project(self, project: dict, daily: bool) -> None:
        folder = self.scores_dir / project["folder"] / "scores"
        before = read_csv(folder / "activity.csv")
        # A scored PR is never scored again, even if someone edits its text or labels later.
        # Fixes go into adjustments.csv, where everybody can see them.
        kept = [r for r in before if not r["status"].startswith("closed")]
        scored = {int(r["pr"]) for r in kept}
        rewarded = {int(r["issue"]) for r in kept if r["issue"] and int(r["points"] or 0) > 0}
        known = {r["username"].lower(): r["name"] for r in before}
        fresh, closed = [], []
        pulls = [p for p in self.pulls.values() if p["state"] == "closed" and p["number"] not in scored]
        for pull in sorted(pulls, key=lambda p: (p["pull_request"].get("merged_at") or p["closed_at"], p["number"])):
            issues = [i for i in self.project_issues(pull) if self.project_of(i) is project]
            if (not issues and self.project_of(pull) is not project) or pull["user"]["type"] == "Bot":
                continue
            merged = pull["pull_request"].get("merged_at")
            if not merged:
                closed += [self.row(pull, i, 0, "closed without merging", known) for i in issues or [None]]
                continue
            detail = self.gh.pull(pull["number"])
            if detail["base"]["ref"] != detail["base"]["repo"]["default_branch"]:
                continue
            for issue in issues or [None]:
                points, status = self.judge(pull, issue, rewarded, project)
                if points:
                    rewarded.add(issue["number"])
                fresh.append(self.row(pull, issue, points, status, known))

        activity = kept + fresh + closed
        adjustments = read_csv(folder / "adjustments.csv")
        board = leaderboard(activity, adjustments)
        changed = write_csv(folder / "activity.csv", ACTIVITY, activity)
        changed |= write_csv(folder / "scores.csv", SCORES, board)
        if not (folder / "adjustments.csv").exists():
            changed |= write_csv(folder / "adjustments.csv", ADJUSTMENTS, [])
        assignments = self.assignments(project)
        if changed or daily:
            changed |= write_csv(folder / "assignments.csv", ASSIGNMENTS, assignments)
        if changed:
            write_workbook(folder / f"{project['folder']}_scores.xlsx", board, activity, assignments)
        # Speak first, save second. If saving fails, the next run scores the same PRs again,
        # and tell_once makes sure nobody hears it twice.
        for row in fresh:
            self.attempt(self.announce, row, board)
        if changed:
            self.save(f"chore({project['label']}): update scores")

    def judge(self, pull: dict, issue: dict | None, rewarded: set[int], project: dict) -> tuple[int, str]:
        if issue is None:
            return 0, "merged, no issue linked"
        if issue["number"] in rewarded:
            return 0, "merged, issue already rewarded"
        if pull["user"]["login"].lower() not in assignees(issue):
            return 0, "merged, issue was not assigned to them"
        if not level_of(issue):
            return 0, "merged, issue has no level label"
        # These two stop people from adding "Closes #12" to an old, unrelated merged PR.
        merged = when(pull["pull_request"]["merged_at"])
        login, events = pull["user"]["login"], self.gh.events(issue["number"])
        given = [e for e in events if e["event"] == "assigned" and same((e.get("assignee") or {}).get("login", ""), login)]
        if not any(when(e["created_at"]) <= merged for e in given):
            return 0, "merged, issue was assigned only after the merge"
        if not any(name.startswith(project["folder"] + "/") for name in self.gh.files(pull["number"])):
            return 0, f"merged, no change in {project['folder']}/"
        return self.config["points"][level_of(issue)], "merged"

    def row(self, pull: dict, issue: dict | None, points: int, status: str, known: dict) -> dict:
        login = pull["user"]["login"]
        if login.lower() not in known:
            known[login.lower()] = safe(self.gh.name_of(login))
        return {
            "pr": pull["number"],
            "title": safe(pull["title"]),
            "username": login,
            "name": known[login.lower()],
            "issue": issue["number"] if issue else "",
            "level": level_of(issue) if issue else "",
            "good_first_issue": "yes" if issue and "good first issue" in names(issue) else "",
            "points": points,
            "status": status,
            "closed_at": pull["closed_at"][:10],
            "url": pull["html_url"],
        }

    def assignments(self, project: dict) -> list[dict]:
        rows = []
        for issue in self.issues.values():
            if issue["state"] == "open" and self.project_of(issue) is project:
                for person in issue.get("assignees") or []:
                    pulls = self.open_pulls_for(issue, person["login"])
                    rows.append(
                        {
                            "issue": issue["number"],
                            "title": safe(issue["title"]),
                            "level": level_of(issue),
                            "username": person["login"],
                            "open_pr": pulls[0]["number"] if pulls else "",
                            "url": issue["html_url"],
                        }
                    )
        return rows

    def announce(self, row: dict, board: list[dict]) -> None:
        login = row["username"]
        total = next((r["points"] for r in board if same(r["username"], login)), 0)
        if row["points"]:
            text = f"@{login} earned **{row['points']} points** for #{row['issue']} ({row['level']}). Total: **{total}**."
        else:
            text = f"No points for this one: {row['status'].removeprefix('merged, ')}. A mentor can correct this."
        self.tell_once(row["pr"], f"points-{row['issue'] or 'none'}", text)
        issue = self.issues.get(row["issue"])
        if row["points"] and issue and issue["state"] == "open":
            self.gh.close(issue["number"])  # frees the place, in case GitHub didn't close it
            issue["state"] = "closed"

    # --- reminders

    def remind(self) -> None:
        """Nudge people with no PR. Releasing an issue is off unless release_after_days is set."""
        remind, release = self.config["remind_after_days"], self.config["release_after_days"]
        if not remind and not release:
            return
        for issue in self.issues.values():
            project = self.project_of(issue)
            if issue["state"] == "open" and project and assignees(issue):
                self.attempt(self.remind_one, issue, project, remind, release)

    def remind_one(self, issue: dict, project: dict, remind: int, release: int) -> None:
        events = [e for e in self.gh.events(issue["number"]) if e["event"] == "assigned" and e.get("assignee")]
        for person in list(issue["assignees"]):
            login = person["login"]
            if self.open_pulls_for(issue, login) or any(same(login, m) for m in project["mentors"]):
                continue
            dates = [when(e["created_at"]) for e in events if same(e["assignee"]["login"], login)]
            if not dates:
                continue
            days, key = (self.now - max(dates)).days, max(dates).strftime("%Y%m%d%H%M%S")
            if release and days >= release:
                self.gh.unassign(issue["number"], login)
                self.tell_once(
                    issue["number"], f"released-{login}-{key}",
                    f"@{login} there is no PR after {days} days, so this issue is free again. "
                    "Comment `/assign` if you still want it.",
                )  # fmt: skip
            elif remind and days >= remind:
                self.tell_once(
                    issue["number"], f"reminder-{login}-{key}",
                    f"@{login} how is it going? If you are stuck, ask here. A draft PR is fine. "
                    "If you no longer have time, comment `/unassign` so someone else can try.",
                )  # fmt: skip


# ------------------------------------------------------------- score files


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, columns: list[str], rows: list[dict]) -> bool:
    """Returns True when the file really changed."""
    text = io.StringIO()
    writer = csv.DictWriter(text, columns, lineterminator="\n", extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    if path.exists() and path.read_text(encoding="utf-8") == text.getvalue():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.getvalue(), encoding="utf-8", newline="\n")
    return True


def leaderboard(activity: list[dict], adjustments: list[dict]) -> list[dict]:
    people: dict[str, dict] = {}

    def person(login: str) -> dict:
        blank = {"username": login, "name": "", "pulls": set(), **dict.fromkeys(SCORES[3:], 0)}
        return people.setdefault(login.lower(), blank)

    for row in activity:
        if row["status"].startswith("closed"):
            continue
        who = person(row["username"])
        who["name"] = row["name"] or who["name"]
        who["pulls"].add(str(row["pr"]))
        who["points"] += int(row["points"])
        if int(row["points"]):
            who[row["level"]] += 1
            who["good_first_issues"] += row["good_first_issue"] == "yes"
    for row in adjustments:
        try:
            extra = int(row["points"])
            login = row["username"].strip().lstrip("@")
        except (TypeError, ValueError, KeyError, AttributeError):
            login = ""
        if not login:
            print(f"::warning::adjustments.csv has a row without a username or a whole number of points: {row}")
            continue
        who = person(login)
        who["points"] += extra
        who["adjustments"] += extra
    for who in people.values():
        who["merged_prs"] = len(who.pop("pulls"))
    ordered = sorted(people.values(), key=lambda w: (-w["points"], -w["hard"], -w["medium"], w["username"].lower()))
    for who in ordered:
        who["rank"] = 1 + sum(other["points"] > who["points"] for other in ordered)
    return ordered


def write_workbook(path: Path, board: list[dict], activity: list[dict], assignments: list[dict]) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter

    book = Workbook()
    book.remove(book.active)
    for title, columns, rows in (
        ("Leaderboard", SCORES, board),
        ("Pull requests", ACTIVITY, activity),
        ("Assignments", ASSIGNMENTS, assignments),
    ):
        sheet = book.create_sheet(title)
        sheet.append([c.replace("_", " ").capitalize() for c in columns])
        for row in rows:
            values = [row.get(c, "") for c in columns]
            sheet.append([int(v) if isinstance(v, str) and v.isdecimal() else v for v in values])
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                if isinstance(cell.value, str):
                    cell.data_type = "s"  # always text, never a formula
        for i, column in enumerate(columns, 1):
            longest = max([len(column), *(len(str(r.get(column, ""))) for r in rows)])
            sheet.column_dimensions[get_column_letter(i)].width = min(60, longest + 3)
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
    book.save(path)


class ScoresBranch:
    """A separate checkout of the branch that holds the score files."""

    def __init__(self, branch: str, projects: list[dict]):
        self.paths = [f"{project['folder']}/scores" for project in projects]
        self.branch, self.folder = branch, Path(tempfile.mkdtemp()) / "scores"

    def git(self, *args: str, check: bool = True, cwd: Path | None = None) -> subprocess.CompletedProcess:
        done = subprocess.run(["git", *args], cwd=cwd or self.folder, capture_output=True, text=True)
        if check and done.returncode:
            raise RuntimeError(f"git {' '.join(args)} failed: {done.stderr.strip()}")
        return done

    def fetch(self) -> str:
        """The newest commit of the branch, or "" if it doesn't exist yet."""
        # Network commands run in the main checkout, which is where the login is stored.
        found = self.git("fetch", "--depth=50", "origin", f"refs/heads/{self.branch}", check=False, cwd=ROOT)
        if found.returncode == 0:
            return self.git("rev-parse", "FETCH_HEAD", cwd=ROOT).stdout.strip()
        if "couldn't find remote ref" in found.stderr:
            return ""
        raise RuntimeError(f"git fetch failed: {found.stderr.strip()}")

    def open(self) -> Path:
        self.git("worktree", "add", "--detach", str(self.folder), self.fetch() or "HEAD", cwd=ROOT)
        return self.folder

    def save(self, message: str) -> None:
        # Only our own score folders, whatever else may have changed.
        self.git("add", "--all", "--", *(path for path in self.paths if (self.folder / path).exists()))
        if not self.git("diff", "--cached", "--name-only").stdout:
            return
        who = ["-c", f"user.name={BOT}", "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com"]
        self.git(*who, "commit", "-m", message)
        for _ in range(4):
            commit = self.git("rev-parse", "HEAD").stdout.strip()
            pushed = self.git("push", "origin", f"{commit}:refs/heads/{self.branch}", check=False, cwd=ROOT)
            if pushed.returncode == 0:
                return
            if "protected" in pushed.stderr.lower() or "rule violations" in pushed.stderr.lower():
                break
            # Someone merged in between. Only the bot writes these files, so a rebase is safe.
            self.git(*who, "rebase", self.fetch())
        raise RuntimeError(
            f"Could not push the scores to '{self.branch}'. If that branch is protected, set scores_branch "
            f"in projects.json to an unprotected one, such as cohort-scores. {pushed.stderr}"
        )


# ------------------------------------------------------------------ seeding


def read_issues_file(path: Path) -> list[dict]:
    """Issues from a Markdown file (## ID | Title, then Labels: ...) or a JSON list."""
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        found = [{"id": i.get("id") or i["title"], **i} for i in json.loads(text)]
    else:
        found = []
        for part in re.split(r"^## (?=[A-Z]+-\d+ \| )", text, flags=re.MULTILINE)[1:]:
            heading, _, rest = part.partition("\n")
            key, _, title = heading.partition(" | ")
            labels, _, body = rest.strip().partition("\n")
            if not labels.lower().startswith("labels:"):
                raise ValueError(f"{key}: the line after the title must start with 'Labels:'")
            wanted = [one.strip() for one in labels.split(":", 1)[1].split(",") if one.strip()]
            found.append({"id": key.strip(), "title": title.strip(), "labels": wanted, "body": body.strip()})
    if len({i["id"] for i in found}) != len(found):
        raise ValueError(f"{path.name}: two issues share an id")
    for issue in found:
        if sum(label.lower() in LEVELS for label in issue["labels"]) != 1:
            raise ValueError(f"{issue['id']}: needs exactly one of the labels {', '.join(LEVELS)}")
    return found


def seed(gh, project: dict, apply: bool, pause: float = 3.0, root: Path = ROOT) -> int:
    wanted = read_issues_file(root / project["issues_file"])
    existing = [i for i in gh.issues() if "pull_request" not in i and project["label"].lower() in names(i)]
    bodies, titles = " ".join(i["body"] or "" for i in existing), {i["title"] for i in existing}
    have_labels, made = gh.labels(), 0
    for issue in wanted:
        mark = f"<!-- cohort:seed:{project['label']}:{issue['id']} -->"
        title = issue["title"] if issue["title"].startswith("[") else f"[{project['label']}] {issue['title']}"
        if mark in bodies or title in titles:
            print(f"exists   {issue['id']}  {title}")
            continue
        others = [label for label in issue["labels"] if not same(label, project["label"])]
        labels = [project["label"], *others]
        print(f"{'create ' if apply else 'would create'}  {issue['id']}  {title}  {labels}")
        made += 1
        if not apply:
            continue
        for label in labels:
            if label.lower() not in have_labels:
                gh.make_label(label, LABEL_COLOURS.get(label.lower(), "0969da"))
                have_labels.append(label.lower())
        gh.make_issue(title, f"{issue['body']}\n\n{mark}", labels)
        time.sleep(pause)  # GitHub slows down accounts that create things too quickly
    print(f"\n{made} issue(s) {'created' if apply else 'to create. Nothing was changed. Add --apply to create them'}.")
    return made


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    sweep_args = commands.add_parser("sweep")
    sweep_args.add_argument("--daily", action="store_true")
    seed_args = commands.add_parser("seed")
    seed_args.add_argument("project")
    seed_args.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    config = json.loads((HERE / "projects.json").read_text(encoding="utf-8"))
    gh = GitHub(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"])
    if args.command == "seed":
        project = next((p for p in config["projects"] if same(p["label"], args.project)), None)
        if project is None:
            sys.exit(f"No project {args.project!r} in projects.json")
        seed(gh, project, args.apply)
        return
    branch = ScoresBranch(config["scores_branch"], config["projects"])
    bot = Bot(gh, config, branch.open(), save=branch.save)
    # Scores first: a merged PR frees a place, and someone may be asking for the next issue.
    bot.score(args.daily)
    bot.check_pulls(args.daily)
    bot.attempt(bot.answer_commands)
    if args.daily:
        bot.remind()
    sys.exit(bot.failed)


if __name__ == "__main__":
    main()
