"""Plays through the bot's rules against a pretend GitHub. No network needed."""

import csv
import json
import subprocess
import time
from datetime import datetime, timedelta, timezone

import pytest

import bot as cohort

NOW = datetime(2027, 1, 20, 12, tzinfo=timezone.utc)


def stamp(days=0.0):
    return (NOW - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


class FakeGitHub:
    repo = "gdg/AI-ML-2"

    def __init__(self):
        self.things, self.said, self.changed, self.history, self.made = {}, [], {}, {}, []
        self.label_names, self.refuse, self.base = [], set(), "main"

    def add(self, number, labels=(), owner=None, pr_by=None, body="", state="open", merged=None, title="Thing"):
        thing = {
            "number": number, "title": title, "state": state, "body": body, "updated_at": stamp(),
            "labels": [{"name": name} for name in labels], "html_url": f"https://x/{number}",
            "assignees": [{"login": owner}] if owner else [], "closed_at": merged or stamp(),
            "user": {"login": pr_by or "hitakshijoshi20072911", "type": "User"},
        }  # fmt: skip
        if pr_by:
            thing["pull_request"] = {"merged_at": merged}
        self.things[number] = thing
        return thing

    def say(self, number, login, body, days=0.0, kind="User"):
        comment = {
            "id": len(self.said) + 1, "body": body, "user": {"login": login, "type": kind}, "created_at": stamp(days), "updated_at": stamp(days),
            "issue_url": f"https://api.github.com/repos/gdg/AI-ML-2/issues/{number}", "number": number,
        }  # fmt: skip
        self.said.append(comment)

    def issues(self):
        return json.loads(json.dumps(list(self.things.values())))

    def issue(self, number):
        return json.loads(json.dumps(self.things[number]))

    def comments_since(self, since):
        return [c for c in self.said if c["created_at"] >= since]

    def comments(self, number):
        return [c for c in self.said if c["number"] == number]

    def comment(self, number, text):
        self.say(number, cohort.BOT, text, kind="Bot")

    def assign(self, number, login):
        if login not in self.refuse:
            self.things[number]["assignees"].append({"login": login})

    def unassign(self, number, login):
        self.things[number]["assignees"] = [a for a in self.things[number]["assignees"] if a["login"] != login]

    def events(self, number):
        owners = [] if number in self.history else self.things[number]["assignees"]  # assigned 10 days ago
        early = [{"event": "assigned", "assignee": a, "created_at": stamp(10)} for a in owners]
        return self.history.get(number, early)

    def files(self, number):
        return self.changed.get(number, ["CheatStreet/run.py"])

    def pull(self, number):
        return {"base": {"ref": self.base, "repo": {"default_branch": "main"}}}

    def name_of(self, login):
        return {"asha": "Asha Rao", "evil": '=HYPERLINK("http://x")'}.get(login, "")

    def add_labels(self, number, labels):
        have = [label["name"] for label in self.things[number]["labels"]]
        self.things[number]["labels"] += [{"name": n} for n in labels if n not in have]

    def close(self, number):
        self.things[number]["state"] = "closed"

    def labels(self):
        return list(self.label_names)

    def make_label(self, name, colour):
        self.label_names.append(name.lower())

    def make_issue(self, title, body, labels):
        number = 100 + len(self.made)
        self.made.append(title)
        return self.add(number, labels, body=body, title=title)


@pytest.fixture
def gh():
    fake = FakeGitHub()
    for number, level in ((1, "easy"), (2, "medium"), (3, "hard"), (4, "easy")):
        fake.add(number, ["CheatStreet", level])
    fake.add(50, ["mlforge", "easy"])
    return fake


CONFIG = json.loads((cohort.HERE / "projects.json").read_text())


def sweep(gh, tmp_path, daily=False, saves=None, **changes):
    save = (lambda m: saves.append(m)) if saves is not None else None
    robot = cohort.Bot(gh, {**CONFIG, **changes}, tmp_path, NOW, save)
    robot.score(daily)
    robot.check_pulls(daily)
    robot.answer_commands()
    if daily:
        robot.remind()
    return robot


def owners(gh, number):
    return [a["login"] for a in gh.things[number]["assignees"]]


def replies(gh, number):
    return [c["body"] for c in gh.comments(number) if c["user"]["login"] == cohort.BOT]


def scores(tmp_path, name="scores"):
    with open(tmp_path / "CheatStreet" / "scores" / f"{name}.csv", newline="") as handle:
        return list(csv.DictReader(handle))


@pytest.mark.parametrize("command", ["/assign", "/take", "/TAKE please", "  /assign\nthanks"])
def test_taking_a_free_issue(gh, tmp_path, command):
    gh.say(1, "asha", command)
    sweep(gh, tmp_path)
    sweep(gh, tmp_path)
    assert owners(gh, 1) == ["asha"]
    assert len(replies(gh, 1)) == 1 and "2 points" in replies(gh, 1)[0]


@pytest.mark.parametrize("text", ["I want to /assign this", "/assignment", "can I take it?"])
def test_ordinary_comments_are_ignored(gh, tmp_path, text):
    gh.say(1, "asha", text)
    sweep(gh, tmp_path)
    assert owners(gh, 1) == [] and replies(gh, 1) == []


def test_first_comment_wins(gh, tmp_path):
    gh.say(1, "late", "/take", days=0.1)
    gh.say(1, "early", "/take", days=0.2)
    sweep(gh, tmp_path)
    assert owners(gh, 1) == ["early"]
    assert "already taken by early" in replies(gh, 1)[1]


def test_third_issue_is_refused_even_in_one_run(gh, tmp_path):
    for number in (1, 2, 3):
        gh.say(number, "asha", "/take")
    sweep(gh, tmp_path)
    assert [owners(gh, n) for n in (1, 2, 3)] == [["asha"], ["asha"], []]
    assert "#1 and #2" in replies(gh, 3)[0]


def test_other_projects_are_left_alone_but_count(gh, tmp_path):
    gh.say(50, "asha", "/take")
    gh.things[50]["assignees"] = [{"login": "asha"}]
    gh.add(60, pr_by="asha", body="Closes #50", state="closed", merged=stamp())
    gh.add(61, pr_by="asha", body="Closes #50")
    gh.changed[61] = ["mlforge/x.py"]
    sweep(gh, tmp_path)
    assert replies(gh, 50) == replies(gh, 60) == replies(gh, 61) == []
    assert scores(tmp_path) == []
    gh.say(1, "asha", "/take"), gh.say(2, "asha", "/take")
    sweep(gh, tmp_path)
    assert (owners(gh, 1), owners(gh, 2)) == (["asha"], [])
    sweep(gh, tmp_path, count_issues_from="project")
    gh.say(2, "asha", "/take")
    sweep(gh, tmp_path, count_issues_from="project")
    assert owners(gh, 2) == ["asha"]


def test_open_pr_holds_the_place(gh, tmp_path):
    gh.things[1]["assignees"] = [{"login": "asha"}]
    gh.add(10, pr_by="Asha", body="closes #1")
    gh.say(1, "asha", "/unassign")
    sweep(gh, tmp_path)
    assert owners(gh, 1) == ["asha"] and "#10" in replies(gh, 1)[0]


def test_pr_closed_without_merging_keeps_the_place_and_scores_nothing(gh, tmp_path):
    for number in (1, 2):
        gh.things[number]["assignees"] = [{"login": "asha"}]
    gh.add(10, pr_by="asha", body="Closes #1", state="closed")
    gh.say(3, "asha", "/take", days=0.3)
    sweep(gh, tmp_path)
    assert owners(gh, 3) == [] and scores(tmp_path) == []
    assert scores(tmp_path, "activity")[0]["status"] == "closed without merging"
    gh.say(1, "asha", "/unassign", days=0.2), gh.say(3, "asha", "/take", days=0.1)
    sweep(gh, tmp_path)
    assert owners(gh, 1) == [] and owners(gh, 3) == ["asha"]


def test_merge_gives_points_once_and_frees_the_place(gh, tmp_path):
    for number in (1, 2):
        gh.things[number]["assignees"] = [{"login": "asha"}]
    gh.add(10, pr_by="asha", body="Fixes #2", state="closed", merged=stamp())
    saves = []
    sweep(gh, tmp_path, saves=saves)
    sweep(gh, tmp_path, saves=saves)
    assert len(saves) == 1 and len(replies(gh, 10)) == 1
    assert "**5 points**" in replies(gh, 10)[0]
    assert gh.things[2]["state"] == "closed"
    row = scores(tmp_path)[0]
    assert (row["username"], row["name"], row["points"], row["medium"]) == ("asha", "Asha Rao", "5", "1")
    gh.say(3, "asha", "/take")
    sweep(gh, tmp_path)
    assert owners(gh, 3) == ["asha"]


def test_editing_a_merged_pr_changes_nothing(gh, tmp_path):
    for number in (1, 3):
        gh.things[number]["assignees"] = [{"login": "asha"}]
    gh.add(10, pr_by="asha", body="Closes #1", state="closed", merged=stamp())
    sweep(gh, tmp_path)
    gh.things[10]["body"] = "Closes #1, closes #3"
    gh.things[1]["labels"] = [{"name": "CheatStreet"}, {"name": "hard"}]
    sweep(gh, tmp_path)
    assert scores(tmp_path)[0]["points"] == "2"


@pytest.mark.parametrize(
    "body,owner,reason",
    [("no link", "asha", "no issue linked"), ("Closes #1", "ravi", "not assigned"), ("`Closes #1`", "asha", "no issue")],
)
def test_no_points_without_link_and_assignment(gh, tmp_path, body, owner, reason):
    gh.things[1]["assignees"] = [{"login": owner}]
    gh.add(10, ["CheatStreet"], pr_by="asha", body=body, state="closed", merged=stamp())
    sweep(gh, tmp_path)
    assert scores(tmp_path)[0]["points"] == "0" and reason in replies(gh, 10)[0]


def test_old_merged_pr_cannot_be_edited_to_earn_points(gh, tmp_path):
    gh.things[3]["assignees"] = [{"login": "asha"}]
    gh.add(10, pr_by="asha", body="Closes #3", state="closed", merged=stamp(200))
    sweep(gh, tmp_path)
    assert scores(tmp_path)[0]["points"] == "0" and gh.things[3]["state"] == "open"


def test_pr_outside_the_project_folder_earns_nothing(gh, tmp_path):
    gh.things[3]["assignees"] = [{"login": "asha"}]
    gh.add(10, pr_by="asha", body="Closes #3", state="closed", merged=stamp())
    gh.changed[10] = ["mlforge/a.py", "CheatStreet2/b.py"]
    sweep(gh, tmp_path)
    assert scores(tmp_path)[0]["points"] == "0"


def test_hostile_pr_text_does_not_stop_the_bot(gh, tmp_path):
    gh.add(10, pr_by="evil", body="Closes #" + "9" * 5000)
    gh.add(11, pr_by="evil", body="<!--" * 16000)
    gh.say(1, "asha", "/take")
    began = time.monotonic()
    assert not sweep(gh, tmp_path).failed
    assert owners(gh, 1) == ["asha"] and time.monotonic() - began < 3


def test_one_failure_does_not_stop_the_rest(gh, tmp_path):
    gh.things[1]["assignees"] = [{"login": "asha"}]
    gh.add(10, pr_by="asha", body="Closes #1", state="closed", merged=stamp())
    gh.say(2, "ravi", "/take")
    real = gh.comment
    gh.comment = lambda number, text: real(number, text) if number != 10 else 1 / 0
    assert sweep(gh, tmp_path).failed
    assert owners(gh, 2) == ["ravi"]


def test_editing_the_link_away_does_not_free_a_place(gh, tmp_path):
    for number in (1, 2):
        gh.things[number]["assignees"] = [{"login": "asha"}]
        gh.add(number + 9, pr_by="asha", body=f"Closes #{number}")
    sweep(gh, tmp_path)
    for number in (1, 2):
        gh.things[number + 9]["body"] = "nothing"
        gh.say(number, "asha", "/unassign")
    gh.say(3, "asha", "/take")
    sweep(gh, tmp_path)
    assert owners(gh, 3) == []


def test_pr_first_then_assign_works(gh, tmp_path):
    gh.things[2]["assignees"] = [{"login": "asha"}]
    gh.add(10, pr_by="asha", body="Closes #1")
    gh.say(1, "asha", "/assign")
    sweep(gh, tmp_path)
    assert owners(gh, 1) == ["asha"]


def test_next_issue_can_be_taken_in_the_same_run_as_the_merge(gh, tmp_path):
    for number in (1, 2):
        gh.things[number]["assignees"] = [{"login": "asha"}]
    gh.add(10, pr_by="asha", body="Closes #1", state="closed", merged=stamp())
    gh.say(3, "asha", "/take")
    sweep(gh, tmp_path)
    assert owners(gh, 3) == ["asha"]


def test_same_issue_is_rewarded_once(gh, tmp_path):
    gh.things[1]["assignees"] = [{"login": "asha"}]
    gh.add(10, pr_by="asha", body="Closes #1", state="closed", merged=stamp(1))
    gh.add(11, pr_by="asha", body="Closes #1", state="closed", merged=stamp())
    sweep(gh, tmp_path)
    assert scores(tmp_path)[0]["points"] == "2"


def test_merge_into_another_branch_does_not_count(gh, tmp_path):
    gh.things[1]["assignees"], gh.base = [{"login": "asha"}], "dev"
    gh.add(10, pr_by="asha", body="Closes #1", state="closed", merged=stamp())
    sweep(gh, tmp_path)
    assert scores(tmp_path) == []


def test_new_pr_gets_labels_or_help(gh, tmp_path):
    gh.things[1]["assignees"] = [{"login": "asha"}]
    gh.add(10, pr_by="asha", body="Closes #1")
    gh.add(11, pr_by="ravi", body="Closes #1")
    gh.add(12, pr_by="ravi", body="my work")
    gh.changed[12] = ["CheatStreet/run.py"]
    sweep(gh, tmp_path)
    sweep(gh, tmp_path)
    assert [label["name"] for label in gh.things[10]["labels"]] == ["CheatStreet", "easy"]
    assert [len(replies(gh, n)) for n in (10, 11, 12)] == [1, 1, 1]
    assert "isn't assigned to you" in replies(gh, 11)[0] and "Closes #12" in replies(gh, 12)[0]


def test_mentor_adjustments_are_added(gh, tmp_path):
    sweep(gh, tmp_path)
    path = tmp_path / "CheatStreet" / "scores" / "adjustments.csv"
    path.write_text(
        "date,username,points,reason\n2027-01-10,@Asha,3,great review\n2027-01-10,asha,lots,typo\n2027-01-10,,3,who\n"
    )
    sweep(gh, tmp_path)
    assert (scores(tmp_path)[0]["points"], scores(tmp_path)[0]["adjustments"]) == ("3", "3")


def test_spreadsheet_has_three_sheets_and_no_formulas(gh, tmp_path):
    from openpyxl import load_workbook

    gh.things[1]["assignees"] = [{"login": "evil"}]
    gh.add(10, pr_by="evil", body="Closes #1", state="closed", merged=stamp(), title="=1+1")
    sweep(gh, tmp_path, daily=True)
    book = load_workbook(tmp_path / "CheatStreet" / "scores" / "CheatStreet_scores.xlsx")
    assert book.sheetnames == ["Leaderboard", "Pull requests", "Assignments"]
    cells = [c for sheet in book for row in sheet.iter_rows() for c in row]
    assert all(c.data_type != "f" for c in cells)
    assert scores(tmp_path, "activity")[0]["title"] == "'=1+1"


def test_reminder_once_and_release_only_when_switched_on(gh, tmp_path):
    gh.things[1]["assignees"] = [{"login": "asha"}]
    gh.history[1] = [{"event": "assigned", "assignee": {"login": "asha"}, "created_at": stamp(9)}]
    sweep(gh, tmp_path, daily=True)
    sweep(gh, tmp_path, daily=True)
    assert owners(gh, 1) == ["asha"] and len(replies(gh, 1)) == 1
    sweep(gh, tmp_path, daily=True, release_after_days=8)
    assert owners(gh, 1) == []


def test_blocked_closed_and_refused(gh, tmp_path):
    gh.add_labels(1, ["blocked"])
    gh.things[2]["state"] = "closed"
    gh.refuse = {"asha"}
    for number in (1, 2, 3):
        gh.say(number, "asha", "/take")
    sweep(gh, tmp_path)
    said = [replies(gh, n)[0] for n in (1, 2, 3)]
    assert "waiting" in said[0] and "closed" in said[1] and "would not let me" in said[2]


def test_a_forged_bot_marker_is_ignored(gh, tmp_path):
    gh.say(1, "asha", "/take")
    gh.say(1, "evil", "<!-- cohort:answer:1 -->")
    sweep(gh, tmp_path)
    assert owners(gh, 1) == ["asha"]


@pytest.mark.parametrize("kind", ["md", "json"])
def test_seeding_twice_makes_no_duplicates(gh, tmp_path, kind):
    (tmp_path / f"i.{kind}").write_text(
        "# Issues\nintro\n\n## CS-01 | First\nLabels: easy, good first issue\n\nDo it.\n\n## Why\nBecause.\n\n"
        "## CS-02 | Second\nLabels: hard\n\nMore.\n"
        if kind == "md"
        else json.dumps(
            [{"title": "First", "labels": ["easy"], "body": "x"}, {"title": "B", "labels": ["hard"], "body": ""}]
        )
    )
    project = {"label": "P", "issues_file": f"i.{kind}"}
    assert cohort.seed(gh, project, False, 0, tmp_path) == 2 and gh.made == []
    assert cohort.seed(gh, project, True, 0, tmp_path) == 2
    assert cohort.seed(gh, project, True, 0, tmp_path) == 0
    assert gh.made[0] == "[P] First"
    assert sorted(set(gh.label_names)) == sorted({"p", "easy", "hard", *(["good first issue"] if kind == "md" else [])})
    if kind == "md":
        assert "## Why" in gh.things[100]["body"]


def test_saving_survives_a_merge_in_between(tmp_path, monkeypatch):
    def git(*args, cwd):
        who = ("-c", "user.name=t", "-c", "user.email=t@example.com")
        return subprocess.run(["git", *who, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout

    git("init", "--bare", "-b", "main", "origin.git", cwd=tmp_path)
    for name in ("bot", "other"):
        git("clone", "origin.git", name, cwd=tmp_path)
        git("checkout", "-B", "main", cwd=tmp_path / name)
        if name == "bot":
            (tmp_path / "bot" / "a.txt").write_text("a")
            git("add", ".", cwd=tmp_path / "bot"), git("commit", "-m", "a", cwd=tmp_path / "bot")
            git("push", "origin", "main", cwd=tmp_path / "bot")
    git("pull", "origin", "main", cwd=tmp_path / "other")
    monkeypatch.setattr(cohort, "ROOT", tmp_path / "bot")
    branch = cohort.ScoresBranch("main", [{"folder": "CheatStreet"}])
    folder = branch.open()
    (tmp_path / "other" / "b.txt").write_text("b")
    git("add", ".", cwd=tmp_path / "other"), git("commit", "-m", "b", cwd=tmp_path / "other")
    git("push", "origin", "main", cwd=tmp_path / "other")
    (folder / "CheatStreet" / "scores").mkdir(parents=True)
    (folder / "CheatStreet" / "scores" / "scores.csv").write_text("x")
    (folder / "stray.txt").write_text("must not be committed")
    (folder / "mlforge" / "scores").mkdir(parents=True)
    (folder / "mlforge" / "scores" / "scores.csv").write_text("someone else's")
    branch.save("scores")
    files = git("ls-tree", "-r", "--name-only", "main", cwd=tmp_path / "origin.git").split()
    assert files == ["CheatStreet/scores/scores.csv", "a.txt", "b.txt"]
