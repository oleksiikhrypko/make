import shutil

import pytest

from helpers import (
    ONE_PHASE,
    TABLE,
    append,
    commit,
    configure,
    copy_of,
    copy_two_repos,
    ctx_of,
    finish_round,
    git,
    has,
    has_line,
    has_not,
    has_row,
    move_base,
    old_log,
    preview,
    reviewed_rounds,
    revision,
    script,
    start_round,
    state,
    step,
    write_options,
    write_task,
    write_triage,
)

OUTSIDE_RUNS = "outside: opus xhigh (the values of review)"
AGAIN = "the user: run the outside review again"
NO_REVIEW = "the user: without review"
KEPT_PLAN = "redirect: next is plan, not finish: the user: decision B"
KNOWN_ROW = "| 1 | app/calc.go:3 (Add) | simplicity | the sum is odd | low | patch | leave | app/calc.go:3 | drop the zero |\n"
NEW_ROW = "| 1 | app/refund.go:3 (Refund) | code-review xhigh | the value is lost | high | patch |  | app/refund.go:3 | keep it |\n"
BOTH_REPORTS = "reports to write: outside-errors.md outside-code-review.md"
ONE_REPORT = "reports to write: outside-code-review.md"


@pytest.fixture
def clean(built):
    """The task T-7 after one full review round with no findings."""
    reviewed_rounds(built, "full")
    return built


@pytest.fixture
def ended(clean):
    """The clean task after its outside review."""
    write_triage(ctx_of(clean), "full", "outside")
    step(clean, "done", "outside", "0 findings")
    return clean


@pytest.fixture
def after_plan(ended):
    """The user changed the decision, and then asked for the outside review: plan waits behind it."""
    step(ended, "next", "plan", "the user: decision B")
    step(ended, "next", "outside", AGAIN)
    return ended


def test_the_outside_review_comes_after_a_clean_round(clean):
    has_line(state(clean), "next: outside")


@pytest.mark.parametrize("limit", ["4", "0"])
def test_the_outside_review_is_next_at_each_limit(clean, limit):
    write_options(clean, review_rounds=limit)

    out = state(clean)

    has_line(out, "next: outside")
    has(out, "settings: spec")
    has(out, f"review rounds {limit}")
    has_not(out, "settings: ask")
    has_not(out, "limit:")


def test_the_preview_of_a_run_starts_at_the_outside_review(clean):
    write_options(clean, review="opus xhigh")

    out = preview(clean)

    has_line(out, OUTSIDE_RUNS)
    has_line(out, "finish: opus medium (the values of record)")
    has_not(out, "review: opus xhigh")


def test_the_preview_of_a_run_from_review_has_the_outside_review(clean):
    write_options(clean, review="opus xhigh")
    step(clean, "next", "review", "the test")

    out = preview(clean)

    has_line(out, "review: opus xhigh")
    has_line(out, OUTSIDE_RUNS)


def test_the_preview_of_the_outside_review_is_its_row_of_the_step_table(clean):
    has_row(preview(clean), "outside")


def test_the_user_can_drop_the_outside_review(clean):
    words = "the user: without outside review"
    has_not(step(clean, "skip", "outside", words), "not a step")

    out = state(clean)

    has_line(out, "next: finish")
    has(out, f"skip: outside — {words}")


def test_a_skip_of_review_drops_the_outside_review(clean):
    step(clean, "skip", "review", NO_REVIEW)

    has_line(state(clean), "next: finish")


def test_a_skip_of_the_closing_pass_keeps_the_outside_review(clean):
    old_log(ctx_of(clean), "skip: review full — the user: no closing pass")

    has_line(state(clean), "next: outside")


@pytest.mark.parametrize("name", ["outside", "review"])
def test_a_skip_of_review_clears_the_words_that_asked_for_a_review(clean, name):
    step(clean, "next", name, "the user: run it")
    step(clean, "skip", "review", NO_REVIEW)

    out = state(clean)

    has_line(out, "next: finish")
    has_not(out, "redirect:")


def test_a_skip_of_review_keeps_a_different_change_of_course(clean):
    step(clean, "next", "plan", "the user: decision B")
    step(clean, "skip", "review", NO_REVIEW)

    has_line(state(clean), "next: plan")


def test_the_user_can_ask_for_the_outside_review_after_a_skip_of_review(clean):
    step(clean, "skip", "review", NO_REVIEW)
    step(clean, "next", "outside", "the user: run the outside review")

    has_line(state(clean), "next: outside")


def test_an_interrupted_outside_review_stays_next(clean):
    step(clean, "started", "outside")

    out = state(clean)

    has(out, "interrupted: outside was started at")
    has_line(out, "next: outside")
    has((ctx_of(clean) / "state.md").read_text(), "| outside |")


def test_the_outside_review_runs_one_time(ended):
    has_line(state(ended), "next: finish")


def test_the_preview_of_a_run_has_no_second_outside_review(ended):
    write_options(ended, review="opus xhigh")
    step(ended, "next", "review", "the test")

    out = preview(ended)

    has_line(out, "review: opus xhigh")
    has_not(out, "outside: ")


def test_the_outside_review_runs_again_on_the_users_words(ended):
    write_options(ended, review="opus xhigh")
    step(ended, "next", "outside", AGAIN)

    has_line(state(ended), "next: outside")
    has_line(preview(ended), OUTSIDE_RUNS)


def test_a_skip_clears_the_words_that_asked_for_the_outside_review(ended):
    step(ended, "next", "outside", AGAIN)
    step(ended, "skip", "outside", "the user: no")

    out = state(ended)

    has_line(out, "next: finish")
    has_not(out, "redirect:")


def test_finish_comes_after_a_second_outside_review(ended):
    step(ended, "next", "outside", AGAIN)
    step(ended, "done", "outside", "0 findings")

    has_line(state(ended), "next: finish")


# the words that run the outside review keep an earlier change of course: it is next again after the stage


def test_an_interrupted_outside_review_goes_before_the_kept_step(after_plan):
    step(after_plan, "started", "outside")

    has_line(state(after_plan), "next: outside")


@pytest.mark.parametrize(
    "words",
    [
        [
            ("started", "outside"),
            ("next", "outside", "the user: go on"),
            ("started", "outside"),
            ("done", "outside", "0 findings"),
        ],
        [("skip", "outside", "the user: no")],
        [("skip", "review", "the user: no")],
    ],
    ids=["done", "skip", "skip of review"],
)
def test_the_kept_step_is_next_after_the_outside_review(after_plan, words):
    for line in words:
        step(after_plan, *line)

    out = state(after_plan)

    has_line(out, "next: plan")
    has(out, KEPT_PLAN)


@pytest.mark.parametrize("ends", [("outside", "plan"), ("plan", "outside")], ids=["after", "before"])
def test_a_kept_step_that_ended_does_not_come_back(after_plan, ends):
    for name in ends:
        step(after_plan, "done", name, "ended")

    has_line(state(after_plan), "next: finish")


def test_a_newer_change_of_course_replaces_the_kept_step(after_plan):
    step(after_plan, "next", "review", "the user: one more round")
    has_line(state(after_plan), "next: review")

    step(after_plan, "done", "review", "clean")

    has_line(state(after_plan), "next: finish")


def test_a_skip_of_review_drops_a_kept_review(ended):
    step(ended, "next", "review", "the user: review it all")
    step(ended, "next", "outside", AGAIN)
    step(ended, "skip", "review", NO_REVIEW)

    has_line(state(ended), "next: finish")


def test_a_code_fix_after_outside_brings_a_review_and_no_second_outside(reviewed):
    write_triage(reviewed.ctx, "full", "outside")
    commit(reviewed.app, "calc.go", "// the fix\n", "T-7: wip fix r2 #1")
    has_line(state(reviewed.workspace), "next: review")

    start_round(reviewed.workspace, "app")
    finish_round(reviewed.workspace, 3, "full")

    has_line(state(reviewed.workspace), "next: finish")


def test_a_task_past_finish_gets_no_outside_review(clean):
    step(clean, "done", "finish", "squashed")

    has_line(state(clean), "next: record")


def test_a_task_with_a_pr_gets_no_outside_review(clean):
    (ctx_of(clean) / "review/pr-9.threads.md").touch()

    has_line(state(clean), "next: finish")


def test_a_task_with_a_record_gets_no_outside_review(clean):
    (ctx_of(clean) / "record.md").write_text("# T-7: record\n")

    has_line(state(clean), "next: pr")


def review(workspace, mode, *repos):
    return script("review.sh", mode, workspace, ctx_of(workspace), "-", *(repos or ("app", "svc"))).stdout


def start(workspace, *repos):
    return review(workspace, "outside", *repos)


def traces(workspace, *repos):
    return review(workspace, "traces", *repos)


def close(workspace):
    return script("review.sh", "done", ctx_of(workspace), "outside").stdout


def review_file(workspace, name):
    return ctx_of(workspace) / "review" / name


def write_report(workspace, name):
    review_file(workspace, name).write_text("No findings.\n")


def write_heading(workspace, number, kind, text=""):
    append(review_file(workspace, "triage.md"), f"\n## 2026-12-22 1{number}:00 (round {number}, {kind})\n{text}")


@pytest.fixture(scope="session")
def ready_change(ready_calc, tmp_path_factory):
    folder = tmp_path_factory.mktemp("change")
    app = copy_of(ready_calc, folder)
    commit(app, "base.go", "package calc\n\nconst Base = 1\n", "main: base")
    git(app, "push", "-q", "origin", "main")
    git(app, "switch", "-q", "-c", "T-7")
    svc = shutil.copytree(app, app.parent / "svc")
    git(app, "branch", "-q", "-f", "main", "main~1")
    for number in (1, 2):
        commit(app, "step.go", f"// step {number}\n", f"T-7: wip build {number}")
        commit(svc, "page.go", f"// page {number}\n", f"T-7: wip build {number}")
    append(app / "calc.go", "// odd\n")
    (app / "refund.go").write_text("package calc\n\nconst Refund = 1\n")
    write_task(ctx_of(app.parent), ONE_PHASE)
    write_triage(ctx_of(app.parent), "full", row=KNOWN_ROW)
    return folder


@pytest.fixture
def change(ready_change, tmp_path):
    """The task T-7 in a project folder with the repos app and svc, after its one review round. app has a changed and
    a new file that are not committed, and its local main is older than the main of the remote."""
    return copy_two_repos(ready_change, tmp_path)


@pytest.fixture(scope="session")
def ready_started(ready_change, tmp_path_factory):
    folder = tmp_path_factory.mktemp("started")
    start(copy_two_repos(ready_change, folder))
    return folder


@pytest.fixture
def started(ready_started, tmp_path):
    """The task of change after the start of its outside review."""
    return copy_two_repos(ready_started, tmp_path)


@pytest.fixture
def linked(started, settings):
    """The started task with a repo and two symlinks to no file in svc, which a new start of the stage saw."""
    add_links(started / "svc", settings)
    start(started)
    return started


def add_links(repo, settings):
    (repo / "node_modules").symlink_to("/tmp")
    (repo / "broken").symlink_to("nowhere")
    git(repo, "init", "-q", "sub")
    configure(repo / "sub", settings)


def link(path, target):
    path.unlink()
    path.symlink_to(target)


def test_a_start_names_the_exact_change_of_each_repo(change):
    app, svc = change / "app", change / "svc"
    move_base(app, "foreign.go")

    out = start(change)

    has_line(out, "outside: round 2")
    has_line(out, f"app: {app}")
    has_line(out, f"  commits: {revision(app, 'HEAD~2')}...{revision(app)}")
    has_line(out, "  not committed, changed: calc.go")
    has_line(out, "  not committed, new: refund.go")
    has_line(out, f"svc: {svc}")
    has_line(out, f"  commits: {revision(svc, 'HEAD~2')}...{revision(svc)}")
    has_line(out, BOTH_REPORTS)
    has_line(git(app, "log", "--no-show-signature", "--no-color", "--format=%s", "origin/main"), "main: foreign.go")


def test_a_start_writes_no_diff_that_hides_the_first_review_round(started):
    assert not list(review_file(started, "").glob("*.diff"))


def test_a_start_lists_the_known_findings(started):
    has(review_file(started, "known.md").read_text(), "app/calc.go:3 (Add) — the sum is odd [low patch, r1 #1, leave]")


def test_a_start_goes_on_with_the_report_that_is_left(started):
    write_report(started, "outside-errors.md")

    out = start(started)

    has_line(out, "outside: round 2 goes on, the code did not change")
    has_line(out, ONE_REPORT)


def test_a_start_goes_on_with_the_same_symlinks_and_inner_repo(linked):
    write_report(linked, "outside-errors.md")

    out = start(linked)

    has_line(out, "outside: round 2 goes on, the code did not change")
    has_line(out, ONE_REPORT)


def test_a_change_after_the_start_starts_the_stage_again(started):
    write_report(started, "outside-errors.md")
    (started / "svc/probe.js").write_text("probe\n")

    out = start(started)

    has_line(out, "outside: round 2 starts again, the code changed after its start:")
    has_line(out, "  new: svc/probe.js")
    has_line(out, BOTH_REPORTS)
    assert not review_file(started, "outside-errors.md").exists()
    has_line(traces(started), "traces: none")


def test_a_start_with_no_change_ends_the_stage(started):
    write_report(started, "outside-errors.md")
    git(started / "svc", "switch", "-q", "--no-track", "-c", "T-7-same", "origin/main")

    has(start(started, "svc"), ", nothing changed against the base")

    assert not review_file(started, "outside.next").exists()
    assert not review_file(started, "outside-errors.md").exists()


def test_a_start_with_no_remote_says_that_the_base_may_be_stale(change, tmp_path):
    (tmp_path / "origin.git").rename(tmp_path / "away.git")

    out = start(change, "app")

    has_line(out, "app: FETCH FAILED: origin/main may be stale")
    has_line(out, f"app: {change / 'app'}")


def test_a_repo_with_no_merge_base_does_not_start_the_stage(change):
    git(change / "svc", "switch", "-q", "--orphan", "T-7-orphan")
    commit(change / "svc", "x.txt", "x\n", "T-7: orphan")

    out = start(change)

    has_line(out, "svc: NO MERGE BASE with origin/main")
    has_line(out, "outside: not started, a repo has no merge base")
    assert not review_file(change, "outside.next").exists()


def test_the_task_files_are_not_the_change_of_a_workspace_that_is_the_repo(calc):
    git(calc, "switch", "-q", "-c", "T-7")
    write_task(ctx_of(calc))
    (calc / "only.go").write_text("package calc\n")

    out = start(calc, ".")

    has_line(out, f".: {calc}")
    has_line(out, "  not committed, new: only.go")
    has_not(out, "new: context/")

    append(calc / "only.go")

    has_line(traces(calc, "."), "changed: only.go")


def test_there_are_no_traces_before_the_stage_starts(change):
    has_line(traces(change), "traces: no review/outside.next, the outside step has not started")


def test_a_repo_that_did_not_change_has_no_traces(started):
    has_line(traces(started), "traces: none")


def test_traces_name_each_file_that_changed(started, settings):
    (started / "app/base.go").unlink()
    append(started / "app/refund.go")
    (started / "svc/probe.js").write_text("probe\n")
    add_links(started / "svc", settings)

    out = traces(started)

    has_line(out, "changed: app/base.go")
    has_line(out, "changed: app/refund.go")
    has_line(out, "new: svc/probe.js")
    has_line(out, "new: svc/node_modules")
    has_line(out, "new: svc/broken")
    has_line(out, "new: svc/sub/")


def test_traces_name_a_new_commit_and_its_file(started):
    app = started / "app"
    before = revision(app)
    git(app, "commit", "-q", "-m", "T-7: calc", "calc.go")

    out = traces(started)

    has_line(out, f"app: HEAD was {before}, is {revision(app)}")
    has_line(out, "gone, or as in HEAD again: app/calc.go")


@pytest.mark.parametrize("repos", [("app", "svc"), ("app",)], ids=["each repo", "a repo that left the task"])
def test_traces_name_a_different_branch(started, repos):
    git(started / "svc", "switch", "-q", "-c", "other")

    has_line(traces(started, *repos), "svc: the branch was T-7, is other")


@pytest.mark.parametrize("name", ["new.txt", "broken"])
def test_traces_name_a_change_in_an_inner_repo(linked, name):
    if name == "broken":
        (linked / "svc/sub/broken").symlink_to("nowhere")
    else:
        (linked / "svc/sub/new.txt").write_text("new\n")

    has_line(traces(linked), "changed: svc/sub/")


def test_traces_name_a_symlink_with_a_different_target(linked):
    link(linked / "svc/node_modules", "/")
    link(linked / "svc/broken", "elsewhere")

    out = traces(linked)

    has_line(out, "changed: svc/node_modules")
    has_line(out, "changed: svc/broken")


def test_symlinks_and_an_inner_repo_are_no_work_for_a_review_round(change, settings):
    (change / "svc/probe.js").write_text("probe\n")
    before = review(change, "pending", "svc")
    has(before, "1 uncommitted file")

    add_links(change / "svc", settings)

    assert review(change, "pending", "svc") == before


def new_file(lib):
    append(lib / "new.txt")


def changed_file(lib):
    append(lib / "lib.txt")


def other_commit(lib):
    git(lib, "checkout", "-q", "HEAD~1")


@pytest.fixture(scope="session")
def ready_submodule(ready_calc, settings, tmp_path_factory):
    folder = tmp_path_factory.mktemp("submodule")
    app = copy_of(ready_calc, folder)
    git(folder, "init", "-q", "--bare", "-b", "main", "lib.git")
    git(folder, "clone", "-q", "lib.git", "lib")
    for number in (1, 2, 3):
        commit(folder / "lib", "lib.txt", f"{number}\n", f"lib: {number}")
    git(folder / "lib", "push", "-q", "origin", "main")
    # a relative address: the copy of the repo holds no path of this folder in a tracked file
    git(app, "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", "../lib.git", "lib")
    git(app, "commit", "-q", "-m", "main: lib")
    git(app, "push", "-q", "origin", "main")
    git(app, "switch", "-q", "-c", "T-7")
    commit(app, "x.txt", "x\n", "T-7: x")
    configure(app / "lib", settings)
    write_task(ctx_of(app.parent), ONE_PHASE)
    return folder


@pytest.fixture
def submodule(ready_submodule, tmp_path):
    """The task T-7 in a project folder whose repo app has the submodule lib."""
    app = copy_of(ready_submodule, tmp_path)
    git(app, "config", "submodule.lib.url", tmp_path / "lib.git")
    git(app / "lib", "remote", "set-url", "origin", tmp_path / "lib.git")
    return app.parent


def test_a_submodule_that_did_not_change_has_no_traces(submodule):
    start(submodule, "app")

    has_line(traces(submodule, "app"), "traces: none")


@pytest.mark.parametrize("change_it", [new_file, other_commit, changed_file])
def test_traces_name_a_submodule_that_changed(submodule, change_it):
    start(submodule, "app")
    change_it(submodule / "app/lib")

    has_line(traces(submodule, "app"), "changed: app/lib")


@pytest.mark.parametrize("change_it", [new_file, other_commit, changed_file])
def test_traces_name_a_submodule_that_changed_a_second_time(submodule, change_it):
    change_it(submodule / "app/lib")
    start(submodule, "app")
    change_it(submodule / "app/lib")

    has_line(traces(submodule, "app"), "changed: app/lib")


def test_a_commit_of_another_file_leaves_no_trace_of_an_earlier_change(submodule):
    app = submodule / "app"
    changed_file(app / "lib")
    (app / "x.txt").unlink()
    (app / "x.txt").mkdir()
    start(submodule, "app")
    (app / "y.txt").write_text("y\n")
    git(app, "add", "y.txt")
    git(app, "commit", "-q", "-m", "T-7: y", "--", "y.txt")

    out = traces(submodule, "app")

    has(out, "app: HEAD was ")
    has_not(out, "app/x.txt")
    has_not(out, "app/lib")


def test_pending_does_not_look_into_a_submodule(submodule, tmp_path):
    new_file(submodule / "app/lib")
    trace = tmp_path / "pending.trace"

    script("review.sh", "pending", submodule, ctx_of(submodule), "-", "app", env={"GIT_TRACE": str(trace)})

    has(trace.read_text(), "ls-files --others")
    has_not(trace.read_text(), "status --porcelain")


def test_done_warns_about_a_finding_with_no_row_and_closes_no_review_round(started):
    counts = "reviewers: review-pr errors not run, code-review xhigh 2\nnot run: review-pr errors: exit 1\n"
    write_heading(started, 2, "outside", counts + TABLE + NEW_ROW)
    review_file(started, "app.reviewed.next").touch()

    has(close(started), "done: the reviewers: line counts 2 finding(s) and the round's table has 1 row(s)")

    assert review_file(started, "app.reviewed.next").exists()
    assert not review_file(started, "outside.next").exists()


def test_done_counts_a_command_that_did_not_run_as_no_finding(started):
    write_heading(started, 2, "outside", "reviewers: review-pr errors not run, code-review xhigh not run\n")

    assert close(started) == ""


@pytest.fixture
def second_start(started):
    """The second outside review, round 3, after the first one ended."""
    write_heading(started, 2, "outside")
    close(started)
    start(started)
    return started


def test_a_second_outside_review_takes_no_old_report(started):
    write_heading(started, 2, "outside")
    for name in ("outside-errors.md", "outside-code-review.md"):
        write_report(started, name)
    close(started)

    has_line(start(started), BOTH_REPORTS)

    assert not review_file(started, "outside-errors.md").exists()
    assert not review_file(started, "outside-code-review.md").exists()


def test_the_heading_of_an_earlier_outside_review_does_not_close_the_start(second_start):
    write_report(second_start, "outside-errors.md")

    out = start(second_start)

    has_line(out, "outside: round 3 goes on, the code did not change")
    has_line(out, ONE_REPORT)


def test_the_heading_of_a_review_round_does_not_close_the_start(second_start):
    write_report(second_start, "outside-errors.md")
    write_heading(second_start, 3, "delta")

    out = start(second_start)

    has_line(out, "outside: round 4 goes on, the code did not change")
    has_line(out, ONE_REPORT)


# a stop between the heading and done: the reports of the start are not judged again
@pytest.mark.parametrize("rounds_before", [0, 1], ids=["the number of the start", "a higher number"])
def test_the_heading_of_the_stage_closes_its_start(second_start, rounds_before):
    if rounds_before:
        write_heading(second_start, 3, "delta")
    number = 3 + rounds_before
    write_heading(second_start, number, "outside")
    heading = f"## 2026-12-22 1{number}:00 (round {number}, outside)"

    assert start(second_start) == f"outside: this start is closed, triage.md has its heading: {heading}\n"


def test_changed_code_does_not_open_a_closed_start(second_start):
    write_heading(second_start, 3, "outside")
    append(second_start / "app/refund.go")

    has_line(
        start(second_start),
        "outside: this start is closed, triage.md has its heading: ## 2026-12-22 13:00 (round 3, outside)",
    )


def test_a_new_start_after_a_closed_one_runs_both_commands(second_start):
    for name in ("outside-errors.md", "outside-code-review.md"):
        write_report(second_start, name)
    write_heading(second_start, 3, "outside")
    close(second_start)

    out = start(second_start)

    has_line(out, "outside: round 4")
    has_line(out, BOTH_REPORTS)
