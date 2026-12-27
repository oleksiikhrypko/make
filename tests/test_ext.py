import json
import os
import re

import pytest

from helpers import (
    NO_CODE,
    ROLLOUT_DUE,
    append,
    commit,
    copy_of,
    git,
    has,
    has_line,
    has_not,
    links_to,
    mate_of,
    programs,
    refused_by_ssh,
    revision,
    row,
    script,
    state,
    write_rounds,
    write_task,
)

NO_SUCH_HEAD = "1" * 40
BODY = "Fixes the timeout when the queue is empty."
MR_URL = "https://gitlab.example.com/g/app/-/merge_requests/7"
# as gh, the stub prints only the fields of --json
GH = """
[ "$1 $2 $3" = "pr view 7" ] || { echo "GraphQL: Could not resolve to a PullRequest" >&2; exit 1; }
f=; while [ "$#" -gt 0 ]; do [ "$1" = --json ] && f=$2; shift; done
jq -c --arg f "$f" '. as $o | reduce ($f | split(","))[] as $k ({}; . + {($k): $o[$k]})' "%s"
"""
GLAB = """
[ "$1 $2 $3" = "mr view 7" ] && exec cat "%s"
[ "$1" = api ] && { echo "[]"; exit 0; }
echo "ERROR: 404 Not Found" >&2
exit 1
"""


# a pull request of another developer, from feature/x to release, which moved on after the fork


@pytest.fixture(scope="session")
def ready_pr(ready_calc, tmp_path_factory):
    folder = tmp_path_factory.mktemp("pr")
    app = copy_of(ready_calc, folder)
    commit(app, ".gitignore", "context\n", "ignore context")
    git(app, "switch", "-q", "-c", "release")
    commit(app, "rel.txt", "release only\n", "release")
    git(app, "switch", "-q", "-c", "feature/x")
    commit(app, "x.txt", "feature line\n", "x")
    git(app, "switch", "-q", "release")
    commit(app, "rel.txt", "release after fork\n", "release: after")
    git(app, "push", "-q", "origin", "main", "release", "feature/x")
    git(app, "switch", "-q", "main")
    return folder


@pytest.fixture
def app(ready_pr, tmp_path):
    return copy_of(ready_pr, tmp_path)


@pytest.fixture
def opened(app):
    """The clone after the first open of the PR."""
    has_line(open_pr(app), "run=1")
    return app


def reviews(app):
    return app / "context/ext_reviews"


def review_of(app):
    return reviews(app) / "feature_x"


def worktree_of(app):
    return review_of(app) / app.name


def pushed(app, branch):
    return revision(app.parent.parent / "origin.git", f"refs/heads/{branch}")


def open_pr(app, head="feature/x", base="release", number=7, oid=None, repo=".", env=None):
    return script("ext.sh", "open", app, repo, head, base, number, oid or pushed(app, head), env=env).stdout


def another_clone(app, name, *options):
    clone = app.parent / name
    git(app, "clone", "-q", *options, app.parent.parent / "origin.git", clone)
    return clone


def new_push(app):
    """The other developer pushes a commit to the PR; returns the new head."""
    mate = mate_of(app)
    git(mate, "switch", "-q", "feature/x")
    commit(mate, "x2.txt", "second\n", "x2.txt")
    git(mate, "push", "-q", "origin", "feature/x")
    return revision(mate)


def end_run(app, number=1):
    (review_of(app) / f"review_result_v{number}.md").touch()


def glab(app, **fields):
    """An environment with a glab that knows the PR as merge request 7 and no other one."""
    answer = app.parent.parent / "mr7.json"
    data = {
        "iid": 7,
        "web_url": MR_URL,
        "title": "Add x",
        "state": "opened",
        "draft": False,
        "author": {"username": "bob"},
        "target_branch": "release",
        "source_branch": "feature/x",
        "diff_refs": {"head_sha": pushed(app, "feature/x")},
        "description": BODY,
    }
    answer.write_text(json.dumps({**data, **fields}))
    return programs(app.parent.parent / "glab", glab=GLAB % answer)


def test_open_puts_the_head_of_the_pr_in_a_detached_worktree(app):
    out = open_pr(app)

    has_line(out, f"ctx={review_of(app)}")
    has_line(out, f"worktree={worktree_of(app)}")
    has_line(out, "base=origin/release")
    has_line(out, f"merge_base={git(app, 'merge-base', 'origin/feature/x', 'origin/release').strip()}")
    assert revision(worktree_of(app)) == pushed(app, "feature/x")
    assert git(worktree_of(app), "branch", "--show-current") == ""


def test_open_keeps_the_branch_the_head_and_the_changes_of_the_clone(app):
    (app / "wip.txt").write_text("wip\n")
    append(app / "calc.go", "// local edit\n")

    def checkout():
        status = git(app, "status", "--porcelain", "--untracked-files=all")
        return git(app, "branch", "--show-current"), revision(app), status

    before = checkout()
    has(before[2], "wip.txt")
    has(before[2], "calc.go")

    has_line(open_pr(app), "run=1")

    assert checkout() == before


def test_open_stops_when_origin_does_not_have_the_head_branch(app):
    out = open_pr(app, head="nobranch", oid=NO_SUCH_HEAD)

    # git names the branch again in its reason
    assert re.search("STOP: FETCH FAILED: origin nobranch: .*nobranch", out)
    assert not reviews(app).exists()


def test_open_stops_when_origin_does_not_have_the_base_branch(app):
    out = open_pr(app, base="nobase")

    has(out, "STOP: FETCH FAILED: origin nobase")
    assert not reviews(app).exists()


def test_open_stops_when_the_head_branch_of_origin_is_not_at_the_head_of_the_pr(app):
    # the head branch of a PR from a fork can have a name that origin also has
    out = open_pr(app, head="release", base="main", number=9, oid=NO_SUCH_HEAD)

    has_line(
        out,
        f"STOP: OTHER HEAD: origin release is at {pushed(app, 'release')[:7]}, not at 1111111, the PR head; "
        "a PR from a fork is out of scope, and so is a closed PR whose head branch moved on; "
        "after a new push to an open PR, call again",
    )
    assert not reviews(app).exists()


def test_open_stops_when_the_base_holds_the_head_of_the_pr(app):
    mate = mate_of(app)
    git(mate, "switch", "-q", "-c", "feature/m", "origin/release")
    commit(mate, "m.txt", "m line\n", "m")
    git(mate, "switch", "-q", "-c", "stable", "origin/release")
    git(mate, "merge", "-q", "--no-ff", "-m", "Merge feature/m", "feature/m")
    git(mate, "push", "-q", "origin", "feature/m", "stable")
    # only the fetch of open can bring the merge to the clone
    has_not(git(app, "for-each-ref"), "stable")

    out = open_pr(app, head="feature/m", base="stable", number=13)

    has_line(
        out,
        f"STOP: HEAD IN BASE: origin/stable already holds {pushed(app, 'feature/m')[:7]}, the PR head, so the PR has "
        "no change to review; for example, the PR is merged with a merge commit",
    )
    assert not reviews(app).exists()


def test_open_stops_at_a_folder_that_is_no_repo(app):
    # git takes the clone around the folder for its repo
    (app / "plain").mkdir()

    has(open_pr(app, repo="plain"), f"STOP: not a git repo: {app}/plain")
    assert not reviews(app).exists()


def test_open_works_in_a_single_branch_clone(app):
    # there, "git fetch origin <branch>" does not update origin/<branch>
    single = another_clone(app, "single", "--single-branch", "-b", "main")

    has_line(open_pr(single), "base=origin/release")
    assert revision(worktree_of(single)) == pushed(app, "feature/x")


@pytest.mark.parametrize(
    "configured, variable, options",
    [
        (True, False, "-i configkey -o BatchMode=yes -o ConnectTimeout=5"),
        (True, True, "-i envkey -o BatchMode=yes -o ConnectTimeout=5"),
        (False, False, "-o BatchMode=yes -o ConnectTimeout=5"),
    ],
    ids=["core.sshCommand", "GIT_SSH_COMMAND of the user", "the ssh of PATH"],
)
def test_the_fetch_keeps_the_ssh_command_of_the_user(app, tmp_path, monkeypatch, configured, variable, options):
    calls = tmp_path / "ssh-calls"
    # a user's global or system config can hold a core.sshCommand
    env = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
    env |= programs(tmp_path / "ssh", ssh=f'echo "ssh $@" >> "{calls}"\nexit 1')
    programs(tmp_path / "other", myssh=f'echo "myssh $@" >> "{calls}"\nexit 1')
    monkeypatch.delenv("GIT_SSH_COMMAND", raising=False)
    # .invalid never resolves, so no real ssh connects
    git(app, "remote", "set-url", "origin", "ssh://h.invalid/x.git")
    if configured:
        git(app, "config", "core.sshCommand", f"{tmp_path}/other/myssh -i configkey")
    if variable:
        env["GIT_SSH_COMMAND"] = f"{tmp_path}/other/myssh -i envkey"

    has(open_pr(app, env=env), "STOP: FETCH FAILED: origin feature/x")
    has(calls.read_text(), f"{'myssh' if configured else 'ssh'} {options}")


def test_open_gives_the_reason_and_not_the_warning_of_ssh(app, tmp_path):
    env = refused_by_ssh(app, tmp_path, "Warning: Permanently added (ED25519) to the list of known hosts.")

    has_line(open_pr(app, env=env), "STOP: FETCH FAILED: origin feature/x: Permission denied (publickey).")


# the runs of a review: a line of the file runs for each head that open gives to a review


def test_the_first_open_starts_run_1(app):
    has_line(open_pr(app), "run=1")

    head = pushed(app, "feature/x")
    assert (review_of(app) / "runs").read_text() == f"run 1 round 1 head {head} base origin/release pr 7 repo .\n"


def test_a_run_with_no_result_continues_at_its_head(opened):
    head = pushed(opened, "feature/x")
    new_push(opened)

    out = open_pr(opened)

    has(out, f"run 1 continues at {head[:7]}")
    has_line(out, f"merge_base={git(opened, 'merge-base', head, 'origin/release').strip()}")
    assert revision(worktree_of(opened)) == head


def test_a_new_head_after_a_result_starts_the_next_run(opened):
    before = pushed(opened, "feature/x")
    write_full_rounds(review_of(opened), "", "")
    end_run(opened)
    head = new_push(opened)

    out = open_pr(opened)

    has_line(out, "run=2")
    has_line(out, f"previous_head={before}")
    assert revision(worktree_of(opened)) == head
    has_line((review_of(opened) / "runs").read_text(), f"run 2 round 3 head {head} base origin/release pr 7 repo .")


def test_a_finished_run_on_the_same_head_starts_no_run(opened):
    end_run(opened)
    new_push(opened)
    has_line(open_pr(opened), "run=2")
    end_run(opened, 2)

    has(open_pr(opened), "NOTHING NEW: run 2 reviewed")
    has_not((review_of(opened) / "runs").read_text(), "run 3")


@pytest.mark.parametrize("ended", [False, True], ids=["a run with no result", "a run with a result"])
def test_another_pr_with_the_same_head_branch_stops(opened, ended):
    head, runs = pushed(opened, "feature/x"), (review_of(opened) / "runs").read_text()
    if ended:
        end_run(opened)
    new_push(opened)

    out = open_pr(opened, number=12)

    has_line(
        out,
        f"STOP: OTHER PR: {review_of(opened)} holds the review of PR 7 in repo ., not of PR 12 in repo .; "
        "remove its worktrees (git worktree remove) and the folder, then call again",
    )
    assert (review_of(opened) / "runs").read_text() == runs
    assert revision(worktree_of(opened)) == head


def test_a_pr_of_another_repo_with_the_same_head_branch_and_number_stops(opened):
    runs = (review_of(opened) / "runs").read_text()
    end_run(opened)
    git(opened, "clone", "-q", opened.parent.parent / "origin.git", opened / "sub")

    out = open_pr(opened, repo="sub")

    has(out, f"STOP: OTHER PR: {review_of(opened)} holds the review of PR 7 in repo ., not of PR 7 in repo sub;")
    assert not (review_of(opened) / "sub").exists()
    assert (review_of(opened) / "runs").read_text() == runs


def test_a_review_round_reads_the_change_of_the_pr_only(opened):
    ctx = review_of(opened)

    has(script("review.sh", "round", ctx, ctx, "auto", "origin/release", "app").stdout, "round 1: full (first round)")

    diff = (ctx / "review/app.diff").read_text()
    has(diff, "+feature line")
    has_not(diff, "release only")
    has_not(diff, "release after fork")


def test_the_first_round_of_a_second_run_reads_the_whole_change(opened):
    ctx = review_of(opened)
    start = ("review.sh", "round", ctx, ctx, "auto", "origin/release", "app")
    script(*start)
    (ctx / "review/rollout.md").write_text("No findings.\n")
    (ctx / "review/triage.md").write_text("## 2026-12-01 10:00 (round 1, full)\nreviewers: edge cases 0\n")
    script("review.sh", "done", ctx)
    commit(worktree_of(opened), "y.txt", "one more line\n", "y")

    has(script(*start).stdout, "round 2: full")

    has((ctx / "review/app.diff").read_text(), "+feature line")


def test_the_threads_of_the_pr_come_from_its_worktree(opened):
    ctx = review_of(opened)

    out = script("pr.sh", "fetch", ctx, ctx, 7, "app", env=glab(opened)).stdout

    has(out, "written: review/mr-7.threads.md, review/mr-7.body.md")
    has((ctx / "review/mr-7.body.md").read_text(), BODY)
    has((ctx / "review/mr-7.threads.md").read_text(), "the checkout of app is at the PR head")


def test_the_review_folder_is_no_task(opened):
    git(opened, "switch", "-q", "-c", "T-9")
    write_task(opened / "context/T-9")

    out = state(opened)

    has_line(out, "task=T-9")
    has_not(out, "ext_reviews")
    has_not(out, "SEVERAL TASKS")


@pytest.mark.parametrize("repo, name", [(".github", "_github"), ("my.app", "my.app")])
def test_pr_sh_finds_the_description_by_the_name_that_describe_sh_gives(app, repo, name):
    another_clone(app, repo, "-b", "feature/x")
    workspace = app.parent
    ctx = workspace / "context/T-49"
    ctx.mkdir(parents=True)

    has(script("describe.sh", workspace, ctx, "origin/release", repo).stdout, f"=== repo: {name} ")
    (ctx / f"description.{name}.md").write_text(f"{BODY}\n")
    script("pr.sh", "fetch", workspace, ctx, 7, repo, env=glab(app))

    has((ctx / "review/mr-7.threads.md").read_text(), f"the PR body is description.{name}.md")


def test_meta_prints_the_data_of_a_merge_request(app):
    out = script("pr.sh", "meta", app, 7, ".", env=glab(app)).stdout

    has_line(out, "repo=.")
    has_line(out, "number=7")
    has_line(out, "name=mr-7")
    has_line(out, "state=open")
    has_line(out, "draft=false")
    has_line(out, "base=release")
    has_line(out, "head=feature/x")
    has_line(out, f"head_oid={pushed(app, 'feature/x')}")


def test_meta_reads_the_url_of_a_merge_request(app):
    env = glab(app)
    git(app, "remote", "set-url", "origin", "https://gitlab.example.com/g/app.git")

    has_line(script("pr.sh", "meta", app, MR_URL, ".", env=env).stdout, "head=feature/x")


@pytest.fixture
def github_repo(app):
    repo = app.parent / "hub"
    git(app, "init", "-q", repo)
    git(repo, "remote", "add", "origin", "https://github.com/o/hub.git")
    return repo


def test_meta_prints_the_head_of_a_pull_request_of_github(app, github_repo, tmp_path):
    head = pushed(app, "feature/x")
    answer = tmp_path / "pr7.json"
    data = {
        "number": 7,
        "title": "Add x",
        "state": "OPEN",
        "isDraft": False,
        "author": {"login": "bob"},
        "baseRefName": "release",
        "headRefName": "feature/x",
        "headRefOid": head,
        "url": "https://github.com/o/hub/pull/7",
        "reviewDecision": "",
        "statusCheckRollup": [],
        "body": BODY,
    }
    answer.write_text(json.dumps(data))

    out = script("pr.sh", "meta", app.parent, 7, "hub", env=programs(tmp_path / "gh", gh=GH % answer)).stdout

    has_line(out, f"head_oid={head}")


@pytest.fixture
def no_gh(app, github_repo, tmp_path):
    """An environment with glab and no gh; the clone has a URL of GitLab."""
    env = glab(app)
    git(app, "remote", "set-url", "origin", "https://gitlab.example.com/g/app.git")
    needed = links_to(tmp_path / "needed", "git", "jq", "sed", "tr", "grep", "awk", "mktemp", "head", "cat", "cp", "mv", "rm")
    return {"PATH": f"{env['PATH'].split(':')[0]}:{needed}"}


def test_a_url_needs_no_cli_for_a_repo_of_another_host(app, no_gh):
    out = script("pr.sh", "meta", app.parent, MR_URL, "app", "hub", env=no_gh).stdout

    has_line(out, "head=feature/x")
    has_not(out, "FETCH FAILED")


def test_a_number_needs_the_cli_of_each_repo(app, no_gh):
    out = script("pr.sh", "meta", app.parent, 7, "app", "hub", env=no_gh).stdout

    has(out, "FETCH FAILED: no gh for hub")


def plan(app, number=7, **fields):
    return script("ext.sh", "plan", app, number, env=glab(app, **fields)).stdout


def test_the_plan_of_an_open_pr_asks_nothing(app):
    out = plan(app)

    has_line(out, "head=feature/x")
    has_line(out, f"ctx={review_of(app)}")
    has_line(out, f"worktree={worktree_of(app)}")
    has_not(out, "ASK:")
    has_not(out, "STOP:")


def test_the_plan_of_a_closed_pr_asks(app):
    has(plan(app, state="closed"), "ASK: CLOSED: the PR is closed")


def test_the_plan_of_a_draft_asks_nothing(app):
    out = plan(app, draft=True)

    has_line(out, "draft=true")
    has_not(out, "ASK:")


def test_the_plan_stops_at_a_pr_that_does_not_exist(app):
    has(plan(app, 9), "STOP: NO PR")
    assert not reviews(app).exists()


def test_the_plan_asks_when_git_does_not_ignore_context(app):
    (app / ".gitignore").write_text("")

    has(plan(app), "ASK: NOT IGNORED")
    assert not (app / "context").exists()


def test_the_plan_takes_a_context_ignored_at_the_root(app):
    (app / ".gitignore").write_text("/context/\n")

    out = plan(app)

    has_line(out, "head=feature/x")
    has_not(out, "ASK: NOT IGNORED")


# a case-insensitive file system takes Review for review
@pytest.mark.parametrize("name", ["review", "runs", "Review", "Runs"])
def test_a_repo_folder_with_a_name_of_the_review_folder_stops(app, name):
    clone = another_clone(app, name)
    stop = f"STOP: REPO NAME: the repo folder {name} has a name that the review folder uses"

    has(script("ext.sh", "plan", clone, 7, env=glab(app)).stdout, stop)
    has(open_pr(clone), stop)
    assert not (clone / "context").exists()


def run_line(run, first_round):
    return f"run {run} round {first_round} head {str(run) * 40} base origin/release pr 7 repo .\n"


def run_row(verdict, evidence="a.txt:1", claim="c"):
    return row(1, "app/a.txt:1 (f)", claim, verdict, evidence=evidence)


def write_full_rounds(ctx, *rounds):
    """A finished review round for each text of rows."""
    write_rounds(ctx, {f"round {number}, full": rows for number, rows in enumerate(rounds, 1)})


def next_stage(ctx):
    return script("ext.sh", "state", ctx).stdout


@pytest.fixture
def new_run(tmp_path):
    """The folder of a review with its first run and nothing else."""
    ctx = tmp_path / "feature_x"
    (ctx / "review").mkdir(parents=True)
    (ctx / "runs").write_text(run_line(1, 1))
    return ctx


@pytest.fixture
def with_facts(new_run):
    script("ext.sh", "mark", new_run, "facts")
    return new_run


GO_DIFF = """diff --git a/note.go b/note.go
--- a/note.go
+++ b/note.go
@@ -1 +1,2 @@
 package note
+const Kind = 1
"""
README_DIFF = """diff --git a/README.md b/README.md
--- a/README.md
+++ b/README.md
@@ -1 +1,2 @@
 # note
+more
"""


def start_round_1(ctx, diff):
    """Round 1 is started: one report is of this round, and one is older than its diff."""
    review = ctx / "review"
    (review / "app.diff").write_text(diff)
    (review / "app.reviewed.next").touch()
    (review / "edge-cases.md").write_text("No findings.\n")
    (review / "simplicity.md").write_text("No findings.\n")
    os.utime(review / "simplicity.md", (0, 0))


def test_a_run_starts_with_the_facts(new_run):
    out = next_stage(new_run)

    has(out, "run: 1, from round 1")
    has_line(out, "next: facts")


def test_the_first_round_comes_after_the_facts(with_facts):
    has_line((with_facts / "runs").read_text(), "facts 1")
    has_line(next_stage(with_facts), "next: round 1, first of the run: auto")


def test_a_started_round_lists_its_own_reports(with_facts):
    start_round_1(with_facts, "")

    out = next_stage(with_facts)

    has(out, "next: round 1 is started; this round's reports: edge-cases.md")
    has_not(out, "simplicity.md")


def test_a_started_round_says_that_the_rollout_report_is_missing(with_facts):
    start_round_1(with_facts, GO_DIFF)

    out = next_stage(with_facts)

    has_line(out, f"{ROLLOUT_DUE}; review/rollout.md is missing")
    has_line(out, "round: full")
    assert out.splitlines()[-1] == "next: round 1 is started; this round's reports: edge-cases.md"


def test_a_started_round_lists_the_rollout_report(with_facts):
    start_round_1(with_facts, GO_DIFF)
    (with_facts / "review/rollout.md").write_text("No findings.\n")

    has_line(next_stage(with_facts), "next: round 1 is started; this round's reports: edge-cases.md rollout.md")


def test_a_started_round_on_documents_needs_no_rollout_reviewer(with_facts):
    start_round_1(with_facts, README_DIFF)

    has_line(next_stage(with_facts), NO_CODE)


def test_a_round_with_no_row_ends_the_run(with_facts):
    write_full_rounds(with_facts, "")

    has_line(next_stage(with_facts), "next: result review_result_v1.md")


@pytest.mark.parametrize("claim", ["c", r"zero \| odd"], ids=["plain", "an escaped pipe in the claim"])
def test_a_new_medium_finding_asks_for_one_more_round(with_facts, claim):
    write_full_rounds(with_facts, run_row("medium", claim=claim))

    has_line(next_stage(with_facts), "next: round 2, later: full")


@pytest.mark.parametrize(
    "last",
    [
        run_row("low"),
        run_row("false"),
        run_row("maybe-false"),
        run_row("medium", evidence="carried r1 #1"),
        run_row("high", evidence="raised T1"),
    ],
    ids=["low", "false", "maybe-false", "carried from an earlier round", "raised in a thread of the PR"],
)
def test_a_round_with_no_new_finding_of_weight_ends_the_run(with_facts, last):
    write_full_rounds(with_facts, run_row("medium"), last)

    has_line(next_stage(with_facts), "next: result review_result_v1.md")


def test_a_run_with_a_result_is_done(with_facts):
    write_full_rounds(with_facts, "")
    (with_facts / "review_result_v1.md").touch()

    has_line(next_stage(with_facts), "next: none, run 1 is done: review_result_v1.md")


@pytest.fixture
def second_run(new_run):
    """The second run, which starts at round 5, with its facts."""
    (new_run / "runs").write_text(f"{run_line(1, 1)}facts 1\n{run_line(2, 5)}facts 2\n")
    (new_run / "review_result_v1.md").touch()
    return new_run


def test_four_rounds_of_one_run_with_new_findings_ask_the_user(second_run):
    write_full_rounds(second_run, "", "", "", "", *[run_row("high")] * 4)

    has(
        next_stage(second_run),
        "next: ask: 4 rounds ran in run 2, and round 8 found new high or medium findings",
    )


def test_the_rounds_of_an_earlier_run_do_not_count(second_run):
    write_full_rounds(second_run, "", "", "", "", run_row("medium"))

    out = next_stage(second_run)

    has_line(out, "next: round 6, later: full")
    has_not(out, "ask")


@pytest.mark.parametrize(
    "url, page",
    [
        ("git@github.com:o/r.git", "https://github.com/o/r/blob/"),
        ("https://gitlab.example.com/g/s/r.git", "https://gitlab.example.com/g/s/r/-/blob/"),
        ("https://gitlab.example.com:8443/g/s/r.git", "https://gitlab.example.com:8443/g/s/r/-/blob/"),
        ("ssh://git@gitlab.example.com:2222/g/s/r.git", "https://gitlab.example.com/g/s/r/-/blob/"),
    ],
    ids=["github", "gitlab over https", "gitlab over https with a port", "gitlab over ssh with a port"],
)
def test_link_prints_the_page_of_a_line_at_the_reviewed_head(opened, url, page):
    head = pushed(opened, "feature/x")
    git(opened, "remote", "set-url", "origin", url)

    # a range links its first line
    out = script("ext.sh", "link", review_of(opened), "app/a/b.go:12", "app/a/b.go:12-15").stdout

    assert out == f"{page}{head}/a/b.go#L12\n" * 2
