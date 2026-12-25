import re
from subprocess import CalledProcessError

import pytest

from helpers import (
    append,
    begin,
    commit,
    copy_of,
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
    script,
    start_round,
    state,
    step,
)


def squash(app):
    return script("commit.sh", "squash", app, ".", "T-7: steps").stdout


def plan(app):
    return script("commit.sh", "plan", app, ".", "-").stdout


def save(app, label):
    commit(app, "steps.go", f"// {label}\n", f"T-7: wip {label}", "-S")


def merge_base_in(app, *options):
    git(app, "fetch", "-q", "origin", "main")
    git(app, "merge", "-q", *(options or ["--no-edit"]), "origin/main")


def rebase(app):
    git(app, "fetch", "-q", "origin", "main")
    git(app, "rebase", "-q", "origin/main")


def resolve_by_hand(app, name, text, take_base, *go_on):
    """A new base that appended to the file too, with this text as the resolution of the conflict."""
    move_base(app, name, "// base\n")
    with pytest.raises(CalledProcessError):
        take_base(app)
    (app / name).write_text(text)
    git(app, "add", name)
    git(app, *go_on)


def lose_the_read_commits(app):
    """git no longer has the commits that the rounds read, as after a gc."""
    reviewed = ctx_of(app) / "review/ROOT.reviewed"
    text, count = re.subn(r"(?m)^(c|w \S+) \S+", rf"\1 {'1' * 40}", reviewed.read_text())
    assert count
    reviewed.write_text(text)


def read_by_an_earlier_version(app):
    """The list of the finished rounds as 0.1.24 wrote it: with no id of the code without its tests."""
    reviewed = ctx_of(app) / "review/ROOT.reviewed"
    lines = reviewed.read_text().splitlines(keepends=True)
    kept = [line for line in lines if not line.endswith(" the whole change without its tests\n")]
    assert len(kept) < len(lines)
    reviewed.write_text("".join(kept))


def base_moves_the_lines(app, name):
    """Another developer pushes a new first line of the file to main."""
    mate = mate_of(app)
    (mate / name).write_text("// base\n" + (mate / name).read_text())
    git(mate, "commit", "-q", "-am", f"main: {name}")
    git(mate, "push", "-q", "origin", "main")


def rebase_by_hand(app, name, text):
    resolve_by_hand(app, name, text, rebase, "-c", "core.editor=true", "rebase", "--continue")


def merge_by_hand(app, name, text):
    resolve_by_hand(app, name, text, merge_base_in, "commit", "-q", "--no-edit")


def mate_pushes_to_the_branch(app, start):
    mate = mate_of(app)
    git(mate, "fetch", "-q", "origin")
    git(mate, "switch", "-q", "--no-track", "-c", "T-7", start)
    commit(mate, "steps.go", "// mate\n", "T-7: mate")
    git(mate, "push", "-q", "origin", "T-7")
    git(mate, "switch", "-q", "main")
    git(app, "fetch", "-q", "origin")


@pytest.fixture
def unreviewed(begun):
    """The user dropped the review, and finish ran before the first commit."""
    step(begun, "skip", "review", "the user: no review")
    step(begun, "done", "finish", "nothing to squash")
    return begun


@pytest.fixture(scope="session")
def ready_built(ready_steps, tmp_path_factory):
    folder = tmp_path_factory.mktemp("built")
    app = copy_of(ready_steps, folder)
    begin(app)
    save(app, "build 1")
    save(app, "build 2")
    start_round(app)
    finish_round(app, 1, "full")
    return folder


@pytest.fixture
def built(ready_built, tmp_path):
    """The task T-7 with two wip commits and a finished review round."""
    return copy_of(ready_built, tmp_path)


@pytest.fixture(scope="session")
def ready_finished(ready_built, tmp_path_factory):
    folder = tmp_path_factory.mktemp("finished")
    app = copy_of(ready_built, folder)
    has(squash(app), "T-7: steps")
    step(app, "done", "finish", "squashed 2")
    (ctx_of(app) / "record.md").write_text("# T-7: record\n")
    step(app, "mark", ".")
    step(app, "done", "record", "recorded")
    git(app, "push", "-q", "origin", "T-7")
    return folder


@pytest.fixture
def finished(ready_finished, tmp_path):
    """The task of built after finish and record; a push with no -u put its one commit on the remote."""
    return copy_of(ready_finished, tmp_path)


@pytest.fixture(scope="session")
def ready_fixed(ready_finished, tmp_path_factory):
    folder = tmp_path_factory.mktemp("fixed")
    app = copy_of(ready_finished, folder)
    save(app, "fix r1 #1")
    save(app, "fix r1 #2")
    start_round(app, kind="full")
    finish_round(app, 2, "full")
    return folder


@pytest.fixture
def fixed(ready_fixed, tmp_path):
    """The task of finished with two more wip commits, and a review round that read them."""
    return copy_of(ready_fixed, tmp_path)


def test_a_squash_leaves_the_new_commits_of_the_base_out(steps):
    git(steps, "switch", "-q", "-c", "T-7", "--track", "origin/main")
    save(steps, "build 1")
    save(steps, "build 2")
    move_base(steps)
    git(steps, "fetch", "-q", "origin", "main")

    out = squash(steps)

    has(out, "ROOT: squashing 2 commit(s)")
    has_not(out, "NOT SQUASHED")
    assert git(steps, "rev-list", "--count", "origin/main..HEAD").strip() == "1"


def test_a_squash_takes_only_the_commits_after_the_upstream(begun):
    save(begun, "build 1")
    git(begun, "push", "-q", "-u", "origin", "T-7")
    save(begun, "fix 1")
    save(begun, "fix 2")

    has(squash(begun), "ROOT: squashing 2 commit(s)")

    assert revision(begun, "HEAD^") == revision(begun, "@{u}")


def test_a_squash_stops_when_the_upstream_diverged(begun):
    save(begun, "build 1")
    git(begun, "push", "-q", "-u", "origin", "T-7")
    mate_pushes_to_the_branch(begun, "origin/T-7")
    save(begun, "fix 1")
    head = revision(begun)

    has(squash(begun), "ROOT: NOT SQUASHED, the branch and its upstream origin/T-7 have diverged")

    assert revision(begun) == head


def test_a_squash_keeps_the_commits_of_a_named_base(steps):
    git(steps, "switch", "-q", "-c", "staging")
    commit(steps, "steps.go", "// staging\n", "staging: one")
    git(steps, "push", "-q", "origin", "staging")
    git(steps, "switch", "-q", "-c", "T-7")
    save(steps, "build 1")
    save(steps, "build 2")

    out = script("commit.sh", "squash", steps.parent, "app", "T-7: steps", "origin/staging").stdout

    has(out, "app: squashing 2 commit(s)")
    assert revision(steps, "HEAD^") == revision(steps, "origin/staging")


def test_a_squash_with_no_commit_changes_nothing(begun):
    out = squash(begun)

    has(out, "nothing to squash")
    has_not(out, "NOT SQUASHED")
    assert revision(begun) == revision(begun, "origin/main")


def test_a_squash_stops_at_the_newest_merge(fixed):
    move_base(fixed, "one.go")
    merge_base_in(fixed)
    save(fixed, "fix r2 #1")
    move_base(fixed, "two.go")
    merge_base_in(fixed)
    merge = revision(fixed)
    save(fixed, "fix r2 #2")

    has(squash(fixed), "ROOT: squashing 1 commit(s)")

    assert revision(fixed, "HEAD^") == merge


def test_the_plan_has_no_action_when_the_base_did_not_move(built):
    out = plan(built)

    has(out, "ROOT: squash: 2 commit(s)")
    has_line(out, "ROOT: action: none, the base did not move")


def test_the_plan_is_a_rebase_with_no_commit_on_the_remote(built):
    move_base(built)

    out = plan(built)

    has_line(out, "ROOT: origin/main is 1 commit(s) ahead of the branch")
    has_line(out, "ROOT: action: rebase, no commit of the branch is on its upstream")


def test_the_plan_is_a_merge_with_a_commit_on_the_remote(finished):
    move_base(finished)

    has(plan(finished), "ROOT: action: merge, 1 of the branch's commits are on the remote")


def test_the_plan_does_not_count_a_dirty_submodule_as_a_changed_file(finished):
    move_base(finished)
    origin = finished.parent.parent / "origin.git"
    git(finished, "-c", "protocol.file.allow=always", "submodule", "add", "-q", origin, "sub")
    git(finished, "commit", "-q", "-m", "sub")
    append(finished / "sub/steps.go", "// dirty\n")

    out = plan(finished)

    has(out, "ROOT: action: merge")
    has_not(out, "tracked file(s) changed and not committed")


def test_a_review_round_counts_the_commits_on_the_remote_as_the_plan_does(finished):
    save(finished, "fix r1 #1")
    move_base(finished)

    out = start_round(finished, kind="full")

    has(out, "1 of the branch's commits are on its upstream")
    has(out, "full (asked for)")


def test_the_outside_review_comes_before_finish(built):
    has_line(state(built), "next: outside")


def test_finish_comes_after_the_outside_review(built):
    append(ctx_of(built) / "review/triage.md", "\n## 2026-12-12 12:00 (round 2, outside)\n")

    has_line(state(built), "next: finish")


def test_an_old_task_with_a_record_and_wip_commits_keeps_its_step(built):
    (ctx_of(built) / "record.md").write_text("# T-7: record\n")
    step(built, "skip", "pr", "the user: no PR")

    has_line(state(built), "next: none: the PR is the user's to open (pr was skipped)")


NO_SQUASH = ("done", "finish", "no squash")
SKIP = ("skip", "finish", "the user: no finish")
STARTED = ("started", "finish")


@pytest.mark.parametrize(
    ("log", "next_line"),
    [
        ([NO_SQUASH], "next: finish"),
        ([NO_SQUASH, SKIP], "next: record"),
        ([NO_SQUASH, SKIP, STARTED], "next: finish"),
        ([NO_SQUASH, SKIP, STARTED, SKIP], "next: record"),
    ],
    ids=["no squash", "a skip after it", "a start after the skip", "a skip after the start"],
)
def test_wip_commits_that_stay_bring_finish_back_until_a_skip(built, log, next_line):
    for line in log:
        step(built, *line)

    has_line(state(built), next_line)


def test_a_squash_and_a_rebase_need_no_review(built):
    move_base(built)
    squash(built)
    rebase(built)
    step(built, "done", "finish", "squashed 2, rebased")

    out = state(built)

    has_line(out, "next: record")
    has_not(out, "review:")


@pytest.mark.parametrize(
    ("task", "take_base"),
    [("built", None), ("built", rebase), ("built", merge_base_in), ("fixed", merge_base_in)],
    ids=["no new base", "a rebase", "a merge", "a merge after a push"],
)
def test_a_squash_with_later_tests_needs_no_review(request, task, take_base):
    app = request.getfixturevalue(task)
    commit(app, "steps_test.go", "// one\n", "T-7: wip fix r2 #1")
    commit(app, "steps_test.go", "// two\n", "T-7: wip fix r2 #2")
    if take_base:
        move_base(app)
    squash(app)
    if take_base:
        take_base(app)
    step(app, "done", "finish", "squashed")

    out = state(app)

    has_line(out, "next: record")
    has_not(out, "review:")


@pytest.mark.parametrize("task", ["built", "fixed"])
def test_a_squash_with_unread_code_and_tests_is_reviewed(request, task):
    app = request.getfixturevalue(task)
    commit(app, "steps_test.go", "// one\n", "T-7: wip fix r2 #1")
    save(app, "fix r2 #2")
    squash(app)
    step(app, "done", "finish", "squashed")

    has_line(state(app), "next: review")


def squash_an_unread_indentation(app):
    steps = app / "steps.go"
    steps.write_text(steps.read_text().replace("// build 1\n", "\t// build 1\n"))
    git(app, "commit", "-q", "-am", "T-7: wip fix r1 #1")
    squash(app)
    step(app, "done", "finish", "squashed")


def test_a_squash_with_an_unread_indentation_is_reviewed(built):
    squash_an_unread_indentation(built)

    has_line(state(built), "next: review")


def test_a_squash_of_one_read_commit_with_an_unread_indentation_is_reviewed(begun):
    save(begun, "build 1")
    start_round(begun)
    finish_round(begun, 1, "full")
    squash_an_unread_indentation(begun)

    has_line(state(begun), "next: review")


@pytest.mark.parametrize("gone", [False, True], ids=["the read commits are there", "the read commits are gone"])
def test_a_rebase_of_read_commits_onto_moved_lines_needs_no_review(built, gone):
    base_moves_the_lines(built, "steps.go")
    rebase(built)
    if gone:
        lose_the_read_commits(built)

    out = state(built)

    has_line(out, "next: outside")
    has_not(out, "review:")


@pytest.mark.parametrize("later_test", [True, False], ids=["a later test", "no later test"])
def test_a_squash_and_a_rebase_onto_moved_lines_need_no_review(built, later_test):
    if later_test:
        commit(built, "steps_test.go", "// one\n", "T-7: wip fix r1 #1")
    base_moves_the_lines(built, "steps.go")
    squash(built)
    rebase(built)
    step(built, "done", "finish", "squashed, rebased")

    out = state(built)

    has_line(out, "next: record")
    has_not(out, "review:")


@pytest.mark.parametrize("moved_lines", [False, True], ids=["a new file", "moved lines"])
def test_a_squash_that_an_earlier_version_read_needs_no_review(built, moved_lines):
    read_by_an_earlier_version(built)
    if moved_lines:
        base_moves_the_lines(built, "steps.go")
    else:
        move_base(built)
    squash(built)
    rebase(built)
    step(built, "done", "finish", "squashed 2, rebased")

    out = state(built)

    has_line(out, "next: record")
    has_not(out, "review:")


def test_a_squash_with_code_that_an_earlier_version_did_not_read_is_reviewed(built):
    read_by_an_earlier_version(built)
    save(built, "fix r1 #1")
    squash(built)
    step(built, "done", "finish", "squashed 3")

    has_line(state(built), "next: review")


def test_a_code_conflict_with_the_same_patch_is_reviewed(built):
    squash(built)
    both = (built / "steps.go").read_text().replace("// build 1\n", "// base\n// build 1\n")
    rebase_by_hand(built, "steps.go", both)
    step(built, "done", "finish", "squashed 2, rebased")

    has_line(state(built), "next: review")

    start_round(built)
    finish_round(built, 2, "full")

    has_not(state(built), "next: review")


def rebase_over_a_line(app):
    """A conflict with a new line of the base, resolved by hand with each line of the task as it was."""
    text = (app / "steps.go").read_text()
    rebase_by_hand(app, "steps.go", text.replace("// build 1\n", "// base\n// build 1\n"))


@pytest.fixture
def read_conflict(begun):
    """One commit, with a finished round before and after its conflict."""
    save(begun, "build 1")
    start_round(begun)
    finish_round(begun, 1, "full")
    rebase_over_a_line(begun)
    start_round(begun)
    finish_round(begun, 2, "full")
    return begun


def test_a_clean_rebase_after_the_review_of_a_conflict_needs_no_review(read_conflict):
    move_base(read_conflict)
    rebase(read_conflict)

    out = state(read_conflict)

    has_line(out, "next: outside")
    has_not(out, "review:")


def test_a_new_conflict_after_the_review_of_a_conflict_is_reviewed(read_conflict):
    rebase_over_a_line(read_conflict)

    has_line(state(read_conflict), "next: review")


def test_a_conflict_with_a_later_commit_is_reviewed(begun):
    """The first round read the first commit, which has no conflict with the new base."""
    steps = begun / "steps.go"
    steps.write_text("// task\n" + steps.read_text())
    git(begun, "commit", "-q", "-am", "T-7: wip build 1")
    start_round(begun)
    finish_round(begun, 1, "full")
    save(begun, "fix r1 #1")
    start_round(begun)
    finish_round(begun, 2, "full")

    rebase_by_hand(begun, "steps.go", steps.read_text().replace("// fix r1", "// base\n// fix r1"))

    out = state(begun)
    has_line(out, "next: review")
    has(out, "1 commit ")


def read_before_commit(app, name, text, again=False):
    """A round, or two, that read this text of the file before its commit. Then the commit and the squash."""
    commit(app, "fares.go", "package conf\n", "T-7: wip build 1")
    (app / name).write_text(text)
    start_round(app)
    finish_round(app, 1, "full")
    if again:
        commit(app, "fares.go", "// more\n", "T-7: wip fix r1 #1")
        start_round(app)
        finish_round(app, 2, "full")
    git(app, "commit", "-q", "-am", "T-7: wip build 2")
    squash(app)


@pytest.mark.parametrize("again", [False, True], ids=["one round", "a later round too"])
def test_a_conflict_in_code_read_before_its_commit_is_reviewed(begun, again):
    text = (begun / "steps.go").read_text()
    read_before_commit(begun, "steps.go", f"{text}// task\n", again)
    rebase_by_hand(begun, "steps.go", f"{text}// base\n// task\n")
    step(begun, "done", "finish", "squashed 2, rebased")

    has_line(state(begun), "next: review")


def test_a_clean_rebase_of_code_read_before_its_commit_needs_no_review(begun):
    text = (begun / "steps.go").read_text()
    read_before_commit(begun, "steps.go", f"// task\n{text}")
    move_base(begun, "steps.go", "// base\n")
    rebase(begun)
    step(begun, "done", "finish", "squashed 2, rebased")

    has_line(state(begun), "next: record")


@pytest.mark.parametrize(
    ("later", "next_line"),
    [("", "next: record"), ("// task\n// more\n", "next: review")],
    ids=["dropped", "changed"],
)
def test_a_squash_without_the_uncommitted_code_that_a_round_read(begun, later, next_line):
    save(begun, "build 1")
    save(begun, "build 2")
    committed = (begun / "steps.go").read_text()
    append(begun / "steps.go", "// task\n")
    start_round(begun)
    finish_round(begun, 1, "full")
    (begun / "steps.go").write_text(committed)
    if later:
        commit(begun, "steps.go", later, "T-7: wip build 3")
    move_base(begun)
    squash(begun)
    rebase(begun)
    step(begun, "done", "finish", "squashed, rebased")

    has_line(state(begun), next_line)


@pytest.mark.parametrize("read", [True, False], ids=["a read test", "a later test"])
@pytest.mark.parametrize("take_base", [rebase_by_hand, merge_by_hand])
def test_a_conflict_in_a_test_needs_no_review(built, take_base, read):
    commit(built, "steps_test.go", "// task\n", "T-7: wip fix r1 #1")
    if read:
        # with new code, only this round knows the squash
        save(built, "fix r1 #2")
        start_round(built, kind="full")
        finish_round(built, 2, "full")
    squash(built)
    take_base(built, "steps_test.go", "// base and task\n")
    step(built, "done", "finish", "squashed 3, took the base in")

    out = state(built)

    has_line(out, "next: record")
    has_not(out, "review:")


def test_a_rebase_that_git_cannot_judge_is_reviewed(built, tmp_path):
    move_base(built)
    squash(built)
    rebase(built)
    step(built, "done", "finish", "squashed 2, rebased")

    has_line(state(built, env=git_that(tmp_path, "merge-tree", "exit 129")), "next: review")


def test_a_new_message_on_the_same_base_needs_no_review(built, tmp_path):
    second = revision(built)
    git(built, "reset", "-q", "--hard", "HEAD^")
    git(built, "commit", "-q", "--amend", "-m", "T-7: wip build one")
    git(built, "cherry-pick", second)

    has_not(state(built, env=git_that(tmp_path, "merge-tree", "exit 129")), "review:")


def test_a_read_commit_that_is_gone_leaves_the_id_to_decide(built):
    move_base(built)
    squash(built)
    rebase(built)
    step(built, "done", "finish", "squashed 2, rebased")
    lose_the_read_commits(built)

    has_line(state(built), "next: record")


def test_the_pr_comes_after_finish_and_record(finished):
    has_line(state(finished), "next: pr")


def test_a_new_commit_after_finish_is_reviewed(finished):
    save(finished, "fix r1 #1")

    has_line(state(finished), "next: review")


def test_reviewed_wip_commits_after_finish_bring_it_back(fixed):
    out = state(fixed)

    has_line(out, "next: finish")
    has_line(out, "  wip commits: 2")


def test_a_finish_that_stopped_after_its_squash_stays_next(fixed):
    step(fixed, "started", "finish")

    has(squash(fixed), "ROOT: squashing 2 commit(s)")

    has_line(state(fixed), "next: finish")


def test_a_finish_that_stopped_inside_a_merge_stays_next(fixed):
    move_base(fixed)
    step(fixed, "started", "finish")
    squash(fixed)
    merge_base_in(fixed, "--no-ff", "--no-commit")

    has_line(state(fixed), "next: finish")


def test_a_clean_merge_needs_no_review(fixed):
    move_base(fixed)
    squash(fixed)
    merge_base_in(fixed)
    step(fixed, "done", "finish", "squashed 2, merged")

    out = state(fixed)

    has_line(out, "next: record")
    has_not(out, "review:")


def test_a_merge_with_a_change_by_hand_is_reviewed(fixed):
    move_base(fixed)
    squash(fixed)
    merge_base_in(fixed, "--no-commit")
    commit(fixed, "steps.go", "// by hand\n", "Merge origin/main")
    step(fixed, "done", "finish", "squashed 2, merged")

    has_line(state(fixed), "next: review")


def test_a_change_by_a_hook_at_the_squash_is_reviewed(built):
    hook = built / ".git/hooks/pre-commit"
    hook.write_text('#!/bin/sh\necho "// hooked" >> steps.go && git add steps.go\n')
    hook.chmod(0o755)
    squash(built)
    step(built, "done", "finish", "squashed 2")

    has_line(state(built), "next: review")


@pytest.mark.parametrize("end", ["merged", "closed"])
def test_a_wip_commit_does_not_bring_finish_back_after_the_end_of_the_pr(fixed, end):
    commit(fixed, "steps_test.go", "package conf\n", "T-7: wip fix r2 #1")
    step(fixed, "mark", ".")
    step(fixed, "done", "record", "recorded")
    step(fixed, "done", "pr", f"{end} #9")

    has_line(state(fixed), f"next: none: the PR is {end}")


def test_wip_commits_under_a_merge_do_not_bring_finish_back(fixed):
    move_base(fixed)
    merge_base_in(fixed)
    save(fixed, "fix r2 #1")
    start_round(fixed, kind="full")
    finish_round(fixed, 3, "full")
    squash(fixed)
    step(fixed, "done", "finish", "squashed 1, merged")

    has_line(state(fixed), "next: record")


def test_a_wip_commit_under_a_merge_brings_finish_back_with_no_commit_on_the_remote(unreviewed):
    git(unreviewed, "push", "-q", "origin", "T-7")
    save(unreviewed, "fix r1 #1")
    move_base(unreviewed)
    merge_base_in(unreviewed)

    has_line(state(unreviewed), "next: finish")


def test_wip_commits_on_the_remote_do_not_bring_finish_back(unreviewed):
    save(unreviewed, "fix r1 #1")
    git(unreviewed, "push", "-q", "origin", "T-7")
    save(unreviewed, "fix r1 #2")

    has(squash(unreviewed), "ROOT: squashing 1 commit(s)")

    step(unreviewed, "done", "finish", "squashed 1")
    out = state(unreviewed)
    has_line(out, "next: record")
    has_line(out, "  wip commits: 1 (0 that finish can squash)")


def test_a_wip_commit_under_a_merge_brings_finish_back_when_the_remote_branch_diverged(unreviewed):
    save(unreviewed, "fix r1 #1")
    git(unreviewed, "push", "-q", "origin", "T-7")
    mate_pushes_to_the_branch(unreviewed, "origin/T-7")
    save(unreviewed, "fix r2 #1")
    move_base(unreviewed)
    merge_base_in(unreviewed)

    out = state(unreviewed)

    has_line(out, "next: finish")
    has_line(out, "  wip commits: 2 (0 that finish can squash: the branch and origin/T-7 have diverged)")


def test_a_remote_branch_with_no_commit_of_the_branch_leaves_the_squash_at_the_base(unreviewed):
    save(unreviewed, "fix r1 #1")
    mate_pushes_to_the_branch(unreviewed, "origin/main")

    has_line(state(unreviewed), "next: finish")

    has(plan(unreviewed), f"ROOT: squash: 1 commit(s) after {revision(unreviewed, '--short', 'origin/main')} (the base)")


@pytest.fixture
def upstream_gone(unreviewed):
    save(unreviewed, "build 1")
    git(unreviewed, "push", "-q", "-u", "origin", "T-7")
    git(unreviewed, "push", "-q", "origin", "--delete", "T-7")
    git(unreviewed, "fetch", "-q", "--prune", "origin")
    return unreviewed


def test_a_wip_commit_brings_finish_back_when_the_upstream_is_gone(upstream_gone):
    out = state(upstream_gone)

    has_line(out, "next: finish")
    has_not(out, "fatal")


def test_the_plan_squashes_from_the_base_when_the_upstream_is_gone(upstream_gone):
    append(upstream_gone / "steps.go", "// open\n")

    out = plan(upstream_gone)

    has(out, f"ROOT: squash: 1 commit(s) after {revision(upstream_gone, '--short', 'origin/main')} (the base)")
    has_line(out, "ROOT: 1 tracked file(s) changed and not committed")
    has_not(out, "fatal")
