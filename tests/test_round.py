import shutil
import signal

import pytest

from helpers import (
    NO_CODE,
    ONE_PHASE,
    ROLLOUT_DUE,
    append,
    commit,
    copy_of,
    copy_two_repos,
    ctx_of,
    finish_round,
    git,
    git_that,
    has,
    has_line,
    has_not,
    mate_of,
    move_base,
    revision,
    rollout,
    row,
    run_round,
    script,
    start_round,
    state,
    write_task,
)

OPEN_ROW = "| 1 | app/note.go:1 | edge cases | x | low | patch | fix now | x | x |\n"
FIX_NOW = "review: 1 finding(s) decided fix now"
NEW_IN_APP = "review: stale, not reviewed yet: app: 1 commit"


def review_file(workspace, name):
    return (ctx_of(workspace) / "review" / name).read_text()


def stop_round(folder, workspace, command, at, *repos, **options):
    """A start of a round that a signal stops at the first call of this git command in the repo at."""
    env = git_that(folder, command, f'[ "$2" = "{workspace / at}" ] && kill $PPID')
    run_round(workspace, *repos, env=env, code=-signal.SIGTERM, **options)


def begin_steps(app):
    """The task T-7 in a workspace that is its repo: one commit changes each step and adds a file."""
    git(app, "switch", "-q", "-c", "T-7")
    write_task(ctx_of(app))
    steps = app / "steps.go"
    steps.write_text(steps.read_text().replace("\n}", " + 1\n}"))
    git(app, "add", "steps.go")
    commit(app, "conf.go", 'package conf\n\nconst Mode = "task"\n', "T-7: steps")


@pytest.fixture
def begun(steps):
    begin_steps(steps)
    return steps


@pytest.fixture(scope="session")
def ready_reviewed_steps(ready_steps, tmp_path_factory):
    folder = tmp_path_factory.mktemp("reviewed-steps")
    app = copy_of(ready_steps, folder)
    begin_steps(app)
    git(app, "push", "-q", "-u", "origin", "T-7")
    start_round(app)
    finish_round(app, 1, "full")
    return folder


@pytest.fixture
def reviewed_steps(ready_reviewed_steps, tmp_path):
    """The task of begun after its first review round, with its branch on the remote."""
    return copy_of(ready_reviewed_steps, tmp_path)


@pytest.fixture
def documents_and_code(steps):
    """The task T-7 in a project folder with two repos: docs has a new README, svc has new code too."""
    docs = steps.rename(steps.parent / "docs")
    git(docs, "switch", "-q", "-c", "T-7")
    commit(docs, "README.md", "note\n", "T-7: readme")
    svc = shutil.copytree(docs, docs.parent / "svc")
    commit(svc, "note.go", "// note\n", "T-7: note")
    (svc / "new.go").write_text("// new\n")
    write_task(ctx_of(docs.parent), ONE_PHASE)
    return docs.parent


@pytest.fixture(scope="session")
def ready_two_repos(ready_steps, tmp_path_factory):
    folder = tmp_path_factory.mktemp("two-repos")
    app = copy_of(ready_steps, folder)
    git(app, "switch", "-q", "-c", "T-7")
    commit(app, "note.go", "// note\n" * 10, "T-7: one")
    svc = shutil.copytree(app, app.parent / "svc")
    write_task(ctx_of(app.parent), ONE_PHASE)
    start_round(app.parent, "app", "svc")
    finish_round(app.parent, 1, "full")
    for repo in (app, svc):
        commit(repo, "note.go", "// two\n", "T-7: two")
    start_round(app.parent, "app", "svc")
    finish_round(app.parent, 2, "full")
    return folder


@pytest.fixture
def two_repos(ready_two_repos, tmp_path):
    """The task T-7 in a project folder with the repos app and svc, after two rounds."""
    return copy_two_repos(ready_two_repos, tmp_path)


def test_the_diff_of_a_round_has_the_format_of_git(begun):
    commit(begun, "steps_test.go", "package conf\n", "T-7: test")

    out = start_round(begun, base="main")

    has_line(out, "round 1: full (first round)")
    has_line(out, "ROOT: 3 changed, 0 untracked")
    diff = review_file(begun, "ROOT.diff")
    has_line(diff, "+\treturn 1 + 1")
    has_not(diff, "\x1b")


def test_the_description_finds_a_squash_of_the_branch_on_the_base(begun):
    git(begun, "switch", "-q", "main")
    git(begun, "checkout", "-q", "T-7", "--", "steps.go", "conf.go")
    git(begun, "commit", "-q", "-m", "T-7: steps, squashed")
    git(begun, "switch", "-q", "T-7")
    (begun / "store.js").write_text("export const $scope = {};\nexport const user$ = load();\n")

    out = script("describe.sh", begun, ctx_of(begun), "main", ".", cwd=begun).stdout

    has(out, f"merged: the branch up to {revision(begun, '--short', 'T-7')} is already on main")
    has_line(out, "+export const $scope = {};")


@pytest.fixture
def merged_by_hand(reviewed_steps):
    """The branch took main in, and the merge commit resolves a conflict by hand."""
    git(reviewed_steps, "switch", "-q", "main")
    commit(reviewed_steps, "conf.go", 'package conf\n\nconst Mode = "main"\n', "main: mode")
    git(reviewed_steps, "switch", "-q", "T-7")
    git(reviewed_steps, "merge", "-q", "--no-commit", "-X", "ours", "main")
    (reviewed_steps / "conf.go").write_text('package conf\n\nconst Mode = "both"\n')
    git(reviewed_steps, "add", "conf.go")
    git(reviewed_steps, "commit", "-q", "-S", "--no-edit")
    return reviewed_steps


def test_a_later_round_shows_what_a_merge_changed_by_hand(merged_by_hand):
    has(start_round(merged_by_hand, base="main"), "round 2: full")

    delta = review_file(merged_by_hand, "ROOT.delta.diff")
    has(delta, "=== merge")
    has_line(delta, '+const Mode = "both"')
    has_not(delta, "signature")


def test_a_merge_that_git_cannot_show_stays_to_review(merged_by_hand, tmp_path):
    out = start_round(merged_by_hand, base="main", env=git_that(tmp_path, "--remerge-diff", "exit 128"))

    has(out, "ROOT: not reviewed yet: 1 commit")
    has(out, "git show --remerge-diff failed")
    has_not(out, "left out")
    has(review_file(merged_by_hand, "ROOT.delta.diff"), "show --cc")


def test_a_later_round_reads_the_whole_change_and_shows_the_new_commit(reviewed_steps):
    git(reviewed_steps, "switch", "-q", "main")
    commit(reviewed_steps, "other.go", "package conf\n\nconst Other = 1\n", "main: other")
    git(reviewed_steps, "switch", "-q", "T-7")
    git(reviewed_steps, "merge", "-q", "-S", "--no-edit", "main")
    steps = reviewed_steps / "steps.go"
    steps.write_text(steps.read_text().replace("return 1 + 1\n", "return 1 + 2\n"))
    git(reviewed_steps, "commit", "-q", "-S", "-am", "T-7: step one")
    append(reviewed_steps / "conf.go", "\nconst Level = 2\n")

    out = start_round(reviewed_steps, base="main")

    has(out, "round 2: full")
    has(out, "ROOT: 1 commit(s) left out")
    has(out, "T-7: step one), 1 uncommitted file")
    diff = review_file(reviewed_steps, "ROOT.diff")
    has_line(diff, '+const Mode = "task"')
    has_line(diff, "+\treturn 1 + 2")
    delta = review_file(reviewed_steps, "ROOT.delta.diff")
    has_line(delta, "+\treturn 1 + 2")
    has_line(delta, "+const Level = 2")
    has_not(delta, "\x1b")


def test_done_says_nothing_when_each_finding_has_a_row(begun):
    start_round(begun)

    reviewers = "simplicity 0, conventions 0, edge cases 0, verification gaps 0"

    has_not(finish_round(begun, 1, "full", reviewers), "done:")


def test_done_warns_about_findings_with_no_row_and_ends_the_round(begun):
    start_round(begun)
    reviewers = "simplicity not in this round, conventions not run, edge cases 2, verification gaps 1"
    row = "| 1 | conf.go:3 (Mode) | edge cases | both is not a mode | medium | patch |  | conf.go:3 | pick one |\n"

    out = finish_round(begun, 1, "full", reviewers, row)

    has(out, "done: the reviewers: line counts 3 finding(s) and the round's table has 1 row(s)")
    review = ctx_of(begun) / "review"
    assert (review / "ROOT.reviewed").is_file()
    assert not (review / "ROOT.reviewed.next").exists()


def test_done_names_a_low_missing_test_that_the_table_keeps(begun):
    start_round(begun)
    rows = [
        row(1, verdict="low", fix="Test only: x"),
        row(2, fix="Test only: x", run="normal: x"),
        row(3, verdict="low"),
        row(4, verdict="low", route="drop", fix="Test only: x"),
        row(5, verdict="low", decision="fixed 2026-12-26 abc1234", evidence="carried", fix="Test only: x"),
    ]

    out = finish_round(begun, 1, "full", "edge cases 0, verification gaps 5", "".join(rows))

    has_line(
        out,
        "done: the table keeps a low finding that needs only a test: #1: "
        "drop each with the reason in its evidence, or correct the verdict",
    )


@pytest.fixture
def asked_for_breaks(begun):
    """The user asked for breaks in the started round, and the step keeps the words in a file."""
    start_round(begun)
    (ctx_of(begun) / "review/breaks.ask").write_text('The user asks for breaks: "check the tests with breaks"\n')
    return begun


def test_done_ends_the_request_for_breaks(asked_for_breaks):
    finish_round(asked_for_breaks, 1, "full")

    assert not (ctx_of(asked_for_breaks) / "review/breaks.ask").exists()


def test_a_request_for_breaks_outlives_a_new_start_of_the_round(asked_for_breaks):
    append(asked_for_breaks / "conf.go", "\nconst Level = 2\n")

    start_round(asked_for_breaks)

    has(review_file(asked_for_breaks, "breaks.ask"), "check the tests with breaks")


def test_a_round_that_stays_open_keeps_the_request_for_breaks(asked_for_breaks):
    rollout(asked_for_breaks, "ask")

    has(finish_round(asked_for_breaks, 1, "full", report=False), "done: the round stays open")

    has(review_file(asked_for_breaks, "breaks.ask"), "check the tests with breaks")


@pytest.fixture
def mate(reviewed_steps):
    """The clone of another developer, who pushed a commit to main."""
    move_base(reviewed_steps, "main1.go")
    return mate_of(reviewed_steps)


def add_level(repo):
    commit(repo, "level.go", "package conf\n\nconst Level = 2\n", "T-7: level")


def test_a_round_fetches_the_base_and_says_that_it_is_ahead(reviewed_steps, mate):
    add_level(reviewed_steps)
    append(reviewed_steps / "steps.go", "// note\n")

    out = start_round(reviewed_steps)

    has(out, "ROOT: origin/main is 1 commit(s) ahead of the branch, newest ")
    has(out, "main: main1.go; 1 of the branch's commits are on its upstream; 1 tracked file(s) changed and not committed")


def test_a_base_that_the_branch_took_in_is_not_to_review(reviewed_steps, mate):
    add_level(reviewed_steps)
    git(reviewed_steps, "fetch", "-q", "origin")
    git(reviewed_steps, "merge", "-q", "--no-edit", "origin/main")

    out = start_round(reviewed_steps)

    has_not(out, "ahead of the branch")
    has(out, "T-7: level); ")


def test_a_rebase_on_the_remote_brings_no_commit_of_the_base_to_review(reviewed_steps, mate):
    add_level(reviewed_steps)
    git(reviewed_steps, "push", "-q", "origin", "T-7")
    git(mate, "fetch", "-q", "origin")
    git(mate, "switch", "-q", "T-7")
    git(mate, "rebase", "-q", "origin/main")
    git(mate, "push", "-q", "-f", "origin", "T-7")
    git(reviewed_steps, "fetch", "-q", "origin", "T-7")
    git(reviewed_steps, "reset", "-q", "--hard", "FETCH_HEAD")

    out = start_round(reviewed_steps)

    has(out, "ROOT: not reviewed yet: 1 commit (")
    has_not(out, "main: main1.go")
    has_not(review_file(reviewed_steps, "ROOT.diff"), "main1.go")


def test_a_round_with_no_remote_says_that_the_base_may_be_stale(begun, tmp_path):
    git(begun, "remote", "set-url", "origin", tmp_path / "gone.git")

    has(start_round(begun), "ROOT: FETCH FAILED: origin/main may be stale")


def test_a_repo_that_left_the_task_leaves_no_file_to_the_next_start(documents_and_code):
    has_line(start_round(documents_and_code, "docs", "svc"), ROLLOUT_DUE)

    has_line(start_round(documents_and_code, "docs"), NO_CODE)


def test_a_repo_that_comes_back_is_to_review(documents_and_code):
    start_round(documents_and_code, "docs", "svc")
    start_round(documents_and_code, "docs")
    finish_round(documents_and_code, 1, "full")

    has(start_round(documents_and_code, "docs", "svc"), "svc: not reviewed yet: 2 commits")


@pytest.mark.parametrize("repos", [["docs", "svc"], ["docs"]], ids=" ".join)
def test_a_stopped_start_leaves_no_started_round(documents_and_code, tmp_path, repos):
    start_round(documents_and_code, "docs", "svc")

    stop_round(tmp_path, documents_and_code, "fetch", "docs", *repos)

    has_line(rollout(documents_and_code), "rollout: no started round")


def test_a_stopped_start_leaves_the_task_at_review(documents_and_code, tmp_path):
    start_round(documents_and_code, "docs", "svc")

    stop_round(tmp_path, documents_and_code, "fetch", "svc", "docs", "svc")

    has(state(documents_and_code), "review: stale, not reviewed yet: ")


def old_diffs(workspace):
    review = ctx_of(workspace) / "review"
    return {path.name: path.read_bytes() for path in review.iterdir() if path.suffix in (".diff", ".untracked")}


# an earlier version had rounds that read only the new commits
def test_a_review_comes_after_a_last_delta_round(two_repos):
    triage = ctx_of(two_repos) / "review/triage.md"
    triage.write_text(triage.read_text().replace("(round 2, full)", "(round 2, delta)"))

    out = state(two_repos)

    has_line(out, "review: the last round read only new commits: one review of the whole change is next")
    has_line(out, "next: review")
    has_line(start_round(two_repos, "app", "svc"), "round 3: full (the last round read only new commits)")


@pytest.mark.parametrize("stop", ["fetch app", "fetch svc", "diff app", "diff svc"])
@pytest.mark.parametrize(
    ("new_code", "open_row", "review_line", "next_step"),
    [
        (None, False, "next: outside", "outside"),
        (None, True, FIX_NOW, "fix"),
        ("app", False, NEW_IN_APP, "review"),
        ("app", True, FIX_NOW, "fix"),
        ("svc", True, FIX_NOW, "fix"),
    ],
)
def test_a_stopped_start_changes_nothing(two_repos, tmp_path, stop, new_code, open_row, review_line, next_step):
    if new_code:
        commit(two_repos / new_code, "note.go", "// three\n", "T-7: three")
    if open_row:
        append(ctx_of(two_repos) / "review/triage.md", f"\n{OPEN_ROW}")
    before = old_diffs(two_repos)

    command, repo = stop.split()
    stop_round(tmp_path, two_repos, command, repo, "app", "svc", kind="auto" if new_code else "full")

    out = state(two_repos)
    has(out, review_line)
    has_line(out, f"next: {next_step}")
    assert before and old_diffs(two_repos) == before


@pytest.mark.parametrize("repo", ["app", "svc"])
def test_a_repo_with_no_merge_base_starts_no_round(two_repos, repo):
    start_round(two_repos, "app", "svc", kind="full")
    git(two_repos / repo, "remote", "remove", "origin")

    out = start_round(two_repos, "app", "svc", kind="full")

    has(out, "round: not started, a repo has no merge base")
    has_line(rollout(two_repos), "rollout: no started round")
    has_line(state(two_repos), "next: outside")


def test_a_start_with_each_commit_reviewed_starts_no_round(two_repos):
    start_round(two_repos, "app", "svc", kind="full")

    out = start_round(two_repos, "app", "svc")

    has(out, "round: nothing to review since round 2")
    has_line(rollout(two_repos), "rollout: no started round")


def test_a_start_with_no_change_starts_no_round(two_repos):
    start_round(two_repos, "app", "svc", kind="full")
    for repo in ("app", "svc"):
        git(two_repos / repo, "reset", "-q", "--hard", "origin/main")

    out = start_round(two_repos, "app", "svc", kind="full")

    has_line(out, "round: nothing changed against the base")
    has_line(rollout(two_repos), "rollout: no started round")
