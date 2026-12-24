import os
import re
from datetime import datetime

import pytest

from helpers import (
    ROLLOUT_DUE,
    ctx_of,
    finish_round,
    git,
    has,
    has_line,
    has_not,
    move_base,
    revision,
    script,
    start_round,
    state,
    step,
    worktree_task,
    write_task,
    write_triage,
)

OPEN_TASKS = """## Phase 1: R1 the sum

- [ ] T001 [R1] test
- [ ] T002 [R1] fix

## Phase 2: R2 guard

- [ ] T003 [R2] test
"""
CALC_WITH_SUB = """package calc

func Add(a, b int) int {
	return a + b
}

func Sub(a, b int) int {
	return a - b
}
"""


def wip(task, text, label="fix r1 #1"):
    (task.app / "calc.go").write_text(text)
    return script("commit.sh", "wip", task.workspace, "T-7", label, "app", "app/calc.go", cwd=task.workspace).stdout


def tick(task, *names):
    path = task.ctx / "tasks.md"
    text = path.read_text()
    for name in names:
        text = text.replace(f"- [ ] {name}", f"- [X] {name}")
    path.write_text(text)


def write_finding(task, decision="", *later_rounds):
    cells = "app/calc.go:4 (Add) | edge cases | zero is special-cased \\| odd | medium | patch"
    row = f"| 1 | {cells} | {decision} | app/calc.go:4 | drop the branch |\n"
    write_triage(task.ctx, "full", *later_rounds, row=row)


def write_record(task):
    (task.ctx / "record.md").write_text("# T-7: record\n")
    return step(task.workspace, "mark", "app")


def write_proof(task, run, day):
    summary = task.ctx / "proofs" / run / "summary.md"
    summary.parent.mkdir(parents=True)
    summary.write_text("- **Result**: passed\n")
    set_day(summary, day)


def set_day(path, day):
    seconds = datetime(2026, 1, day).timestamp()
    os.utime(path, (seconds, seconds))


@pytest.fixture
def project(calc):
    """A project folder with a setup, and with one .env of its own and one in its repo."""
    folder = calc.parent
    (folder / ".claude").mkdir()
    (folder / ".claude/settings.json").write_text("{}\n")
    (folder / "CLAUDE.md").write_text("# project rules\n")
    (folder / ".env").write_text("ROOTKEY=1\n")
    (calc / ".env").write_text("KEY=1\n")
    return folder


@pytest.fixture
def task(calc):
    """The task T-7 with no spec, and its repo on its branch."""
    task = worktree_task(calc)
    write_task(task.ctx)
    return task


@pytest.fixture
def planned(calc):
    """The task T-7 with a plan of two open phases, and its repo on its branch."""
    task = worktree_task(calc)
    write_task(task.ctx, OPEN_TASKS)
    return task


@pytest.fixture
def started_round(planned):
    """The task T-7 with each phase done, one wip commit, and a first review round with no report."""
    tick(planned, "T001", "T002", "T003")
    wip(planned, CALC_WITH_SUB, "build 1")
    start_round(planned.workspace, "app")
    return planned


@pytest.fixture
def single(calc):
    """The task T-7 in a workspace that is its repo."""
    git(calc, "switch", "-q", "-c", "T-7")
    write_task(ctx_of(calc))
    return calc


def test_a_folder_with_no_task_shows_its_repo_and_its_setup(project):
    out = state(project)

    has_line(out, f"NO TASK: {project} has no context/<task>/task.md")
    has_line(out, "repo: app (branch main, default main, 0 changed files)")
    has_line(out, "setup: CLAUDE.md")
    has_not(out, "earlier plan:")


def test_a_folder_with_no_task_shows_its_earlier_plans(tmp_path):
    for name in ("a", "b"):
        (tmp_path / "specs" / name).mkdir(parents=True)
        (tmp_path / "specs" / name / "plan.md").touch()

    out = state(tmp_path)

    has_line(out, f"NO TASK: {tmp_path} has no context/<task>/task.md")
    has_line(out, "earlier plan: specs/a/plan.md")
    has_line(out, "earlier plan: specs/b/plan.md")


def plan_worktree(project, *more):
    return script("worktree.sh", "plan", f"launch={project}", f"repo={project}/app", "task=T-7", *more).stdout


def test_a_worktree_plan_names_its_folders_and_its_base(project, tmp_path):
    out = plan_worktree(project)

    has_line(out, f"feature={tmp_path}/worktree/proj/T-7")
    has_line(out, f"root={project}")
    has_line(out, "base=origin/main")
    has_line(out, "env files: project folder 1, main checkout 1")
    has_not(out, "STOP")


def test_a_worktree_plan_with_a_setting_that_has_no_value_takes_the_default_folder(project, tmp_path):
    out = plan_worktree(project, "dest=${user_config.worktree_root}")

    has_line(out, f"feature={tmp_path}/worktree/proj/T-7")


def test_a_worktree_plan_takes_the_folder_of_dest(project, tmp_path):
    out = plan_worktree(project, f"dest={tmp_path}/elsewhere")

    has_line(out, f"feature={tmp_path}/elsewhere/proj/T-7")


def test_a_worktree_plan_stops_at_a_branch_that_exists(project):
    git(project / "app", "branch", "T-7")

    has_line(plan_worktree(project), "STOP: branch T-7 exists in app")


def test_a_new_worktree_is_on_the_branch_of_the_task(project, tmp_path):
    worktree = tmp_path / "feature/app"
    words = (f"main={project}/app", f"worktree={worktree}", "branch=T-7", "base=origin/main")

    out = script("worktree.sh", "create", *words).stdout

    has_line(out, "## T-7...origin/main")
    assert (worktree / "calc.go").is_file()


def test_the_setup_of_a_worktree_copies_what_is_missing(project, tmp_path):
    feature = tmp_path / "feature"
    feature.mkdir()

    out = script("worktree.sh", "setup", f"root={project}", f"feature={feature}", f"main={project}/app").stdout

    for name in ("CLAUDE.md", ".claude/settings.json", ".env"):
        has_line(out, f"copied  {name}")
        assert (feature / name).read_text() == (project / name).read_text()


def test_the_setup_of_a_worktree_keeps_a_file_that_is_there(project, tmp_path):
    feature = tmp_path / "feature"
    feature.mkdir()
    (feature / "CLAUDE.md").write_text("# rules of the feature\n")

    out = script("worktree.sh", "setup", f"root={project}", f"feature={feature}", f"main={project}/app").stdout

    has_line(out, "kept    CLAUDE.md")
    assert (feature / "CLAUDE.md").read_text() == "# rules of the feature\n"


def test_a_worktree_gets_the_env_file_of_the_main_checkout(project, tmp_path):
    worktree = tmp_path / "feature/app"
    git(project / "app", "worktree", "add", "-q", "-b", "T-7", worktree)

    out = script("worktree.sh", "env", f"main={project}/app", f"worktree={worktree}", f"root={project}").stdout

    has_line(out, f"copied  .env (from {project}/app/.env)")
    has_not(out, "UNIGNORED")
    assert (worktree / ".env").read_text() == "KEY=1\n"


def test_a_new_task_is_next_spec(task):
    project = "/some/project"
    text = f"# T-7: Add returns the wrong sum\n\n- **Kind**: bug\n- **Branch**: T-7\n- **Project**: {project}\n"
    (task.ctx / "task.md").write_text(f"{text}\n## Task\n\nAdd(2, 2) gives 5.\n")

    out = state(task.app)

    has_line(out, f"workspace={task.workspace}")
    has_line(out, "task=T-7")
    has_line(out, "kind: bug")
    has_line(out, "repo: app (branch T-7, 0 changed files)")
    has_line(out, f"project folder: {project}")
    has_line(out, "next: spec")
    has_line(out, "Add(2, 2) gives 5.")


def test_a_started_step_with_no_end_is_interrupted(task):
    has_line(step(task.workspace, "started", "spec"), "state: T-7, next: spec")

    has(state(task.workspace), "interrupted: spec was started at")


def test_a_word_that_is_no_step_is_refused(task):
    has(step(task.workspace, "started", "nonsense", code=1), "not a step: nonsense")

    assert not (task.ctx / "log.md").exists()


def test_facts_end_stage_2_of_spec(task):
    (task.ctx / "facts.md").write_text("# Facts\n")

    has(state(task.workspace), "spec: stage 2 is done (facts.md)")


def test_a_spec_with_open_questions_stays_next(task):
    (task.ctx / "spec.md").write_text("# Spec: x\n**Status**: options: waiting for the user's answers\n")

    out = state(task.workspace)

    has(out, "spec: stage 3 is done")
    has_line(out, "next: spec")
    has_not(out, "--- end of task.md ---")


def test_plan_comes_after_a_checked_spec(task):
    step(task.workspace, "started", "spec")
    (task.ctx / "spec.md").write_text("# Spec: x\n**Status**: checked 2026-11-19\n")
    step(task.workspace, "done", "spec", "option B, checked")

    out = state(task.workspace)

    has_line(out, "next: plan")
    has_not(out, "interrupted:")
    has_not(out, "has: context/T-7/plan.md")


def test_an_open_phase_1_is_next_build_1(planned):
    out = state(planned.workspace)

    has_line(out, "next: build 1")
    has_line(out, "  Phase 1: R1 the sum: 0 of 2 done")
    has_line(out, "has: context/T-7/plan.md")


def test_phase_2_comes_after_phase_1(planned):
    tick(planned, "T001", "T002")

    has_line(state(planned.workspace), "next: build 2")


def test_a_build_with_no_end_stays_next(planned):
    step(planned.workspace, "started", "build 2")
    tick(planned, "T001", "T002", "T003")

    has_line(state(planned.workspace), "next: build 2")


def test_a_wip_commit_takes_only_the_files_of_its_call(planned):
    (planned.app / "notes.go").write_text("package calc\n")

    out = wip(planned, CALC_WITH_SUB, "build 1")

    has(out, "T-7: wip build 1")
    has(out, "?? notes.go")
    has_not(out, "signature")
    assert git(planned.app, "show", "--no-show-signature", "--format=", "--name-only", "HEAD") == "calc.go\n"


def test_review_comes_after_the_last_phase(planned):
    tick(planned, "T001", "T002", "T003")
    wip(planned, CALC_WITH_SUB, "build 1")
    (planned.app / "notes.go").write_text("package calc\n")

    out = state(planned.workspace)

    has_line(out, "  wip commits: 1")
    has_line(out, "repo: app (branch T-7, 1 changed files)")
    has_line(out, "next: review")


def test_the_first_round_is_full(planned):
    wip(planned, CALC_WITH_SUB, "build 1")
    review = planned.ctx / "review"
    review.mkdir()
    (review / "app.symbols").write_text("## Add\n")

    out = start_round(planned.workspace, "app")

    has_line(out, "round 1: full (first round)")
    has_line(out, ROLLOUT_DUE)
    assert not (review / "app.symbols").exists(), "a map of changed names that an earlier version left"
    has((review / "app.diff").read_text(), "+func Sub(a, b int) int {")
    assert (review / "app.reviewed.next").is_file()


def test_a_started_round_with_no_report_shows_it(started_round):
    out = state(started_round.workspace)

    has_line(out, "review: round 1 is started and its triage is not written; this round's reports: none")


def test_a_started_round_lists_its_reports(started_round):
    names = "simplicity.md conventions.md edge-cases.md verification-gaps.md spec-coverage.md rollout.md sweep.md"
    for name in names.split():
        (started_round.ctx / "review" / name).write_text("No findings.\n")

    out = state(started_round.workspace)

    has(out, f"this round's reports: {names}")
    has_line(out, ROLLOUT_DUE)


def test_a_finding_with_no_decision_is_next_fix(reviewed):
    write_finding(reviewed)

    out = state(reviewed.workspace)

    has_line(out, "next: fix")
    has(out, "r1 #1 [no decision] medium, patch: app/calc.go:4 (Add)")


def test_a_whole_row_shows_its_claim(reviewed):
    write_finding(reviewed)

    out = script("review.sh", "rows", reviewed.ctx, "r1", "1").stdout

    has(out, "claim: zero is special-cased | odd")


def test_a_decision_fix_now_waits_for_fix(reviewed):
    write_finding(reviewed)

    out = script("review.sh", "decide", reviewed.ctx, "fix now", "r1", "1").stdout

    has(out, "r1 #1 [fix now]")
    has(state(reviewed.workspace), "1 finding(s) decided fix now")


def test_a_failed_proof_closes_its_row(reviewed):
    write_finding(reviewed)
    decision = "did not hold 2026-11-24: TestAdd fails after the change"

    out = script("review.sh", "decide", reviewed.ctx, decision, "r1", "1").stdout

    has(out, "r1 #1 [did not hold 2026-11-24: TestAdd fails after the change]")
    has_not(script("review.sh", "rows", reviewed.ctx).stdout, "r1 #1")
    has_line(state(reviewed.workspace), "next: outside")


@pytest.mark.parametrize("decision", ["did not hold 2026-11-24: TestAdd fails", "fixed 2026-11-19 abc1234"])
def test_finish_comes_after_the_outside_review(reviewed, decision):
    write_finding(reviewed, decision, "outside")

    has_line(state(reviewed.workspace), "next: finish")


def test_a_commit_after_a_round_is_not_reviewed(reviewed):
    wip(reviewed, CALC_WITH_SUB)

    out = state(reviewed.workspace)

    has(out, "review: stale, not reviewed yet: app: 1 commit")
    has(out, "T-7: wip fix r1 #1)")
    has_line(out, "next: review")


def test_the_number_of_a_round_counts_the_outside_review(reviewed):
    write_triage(reviewed.ctx, "full", "outside")
    wip(reviewed, CALC_WITH_SUB)

    out = start_round(reviewed.workspace, "app")

    has(out, "round 3:")


def test_a_full_round_closes_the_delta_rounds(reviewed):
    write_triage(reviewed.ctx, "full", "outside", "delta")

    has_line(state(reviewed.workspace), "next: review full")


def test_a_review_that_waits_for_answers_stays_full(reviewed):
    write_triage(reviewed.ctx, "full", "outside", "delta")
    step(reviewed.workspace, "asks", "review")

    has_line(state(reviewed.workspace), "next: review full")


def test_a_dropped_full_round_gives_finish(reviewed):
    write_triage(reviewed.ctx, "full", "outside", "delta")
    step(reviewed.workspace, "skip", "review full", "the user: not needed")

    out = state(reviewed.workspace)

    has(out, "skip: review full — the user: not needed")
    has_line(out, "next: finish")


def test_a_commit_and_a_clean_round_do_not_bring_the_outside_review_back(reviewed):
    write_triage(reviewed.ctx, "full", "outside")
    wip(reviewed, CALC_WITH_SUB)
    start_round(reviewed.workspace, "app")
    finish_round(reviewed.workspace, 3, "delta")
    step(reviewed.workspace, "skip", "review full", "the user: not needed")

    has_line(state(reviewed.workspace), "next: finish")


def test_a_dropped_finish_gives_record(reviewed):
    write_triage(reviewed.ctx, "full", "outside")
    step(reviewed.workspace, "skip", "finish", "the user: no finish")

    has_line(state(reviewed.workspace), "next: record")


def test_pr_comes_after_the_record(reviewed):
    out = write_record(reviewed)

    assert re.match(r"app [0-9a-f]{40}\n", out), out
    has_line(state(reviewed.workspace), "next: pr")


def test_a_commit_after_the_record_makes_it_stale(reviewed):
    write_record(reviewed)
    wip(reviewed, CALC_WITH_SUB)
    step(reviewed.workspace, "skip", "review", "the user: no more review")

    out = state(reviewed.workspace)

    has_line(out, "record: stale, the change in app is not the one record.md describes")
    has_line(out, "next: record")


def test_a_squash_keeps_the_record(reviewed):
    wip(reviewed, CALC_WITH_SUB)
    step(reviewed.workspace, "skip", "review", "the user: no more review")
    write_record(reviewed)

    out = script("commit.sh", "squash", reviewed.workspace, "app", "T-7: fix the sum").stdout

    assert re.search(r"^app: [0-9a-f]+ T-7: fix the sum; before the squash: ", out, re.MULTILINE), out
    has_not(out, "signature")
    out = state(reviewed.workspace)
    has_line(out, "next: pr")
    has_not(out, "wip commits")


# a proof run makes no commit, so only the time of its summary.md shows that record.md does not list it
def test_a_proof_run_before_the_record_keeps_it(reviewed):
    write_record(reviewed)
    write_proof(reviewed, "2026-01-01_00-00-00", day=1)
    set_day(reviewed.ctx / "reports/record.at", day=2)

    has_line(state(reviewed.workspace), "next: pr")


def test_a_proof_run_after_the_record_makes_it_stale(reviewed):
    write_record(reviewed)
    write_proof(reviewed, "2026-01-01_00-00-00", day=1)
    set_day(reviewed.ctx / "reports/record.at", day=2)
    write_proof(reviewed, "2026-01-03_00-00-00", day=3)
    write_proof(reviewed, "notes", day=3)

    out = state(reviewed.workspace)

    line = "record: stale, record.md does not list these proof runs: proofs/2026-01-03_00-00-00"
    has_line(out, line)
    has_line(out, "next: record")


def test_a_new_mark_takes_in_the_proof_runs(reviewed):
    write_record(reviewed)
    set_day(reviewed.ctx / "reports/record.at", day=2)
    write_proof(reviewed, "2026-01-03_00-00-00", day=3)

    step(reviewed.workspace, "mark", "app")

    has_line(state(reviewed.workspace), "next: pr")


def test_a_pr_that_was_not_created_stays_next(reviewed):
    write_record(reviewed)
    step(reviewed.workspace, "done", "pr", "not created: the user said not now")

    out = state(reviewed.workspace)

    has_line(out, "next: pr")
    assert not re.search(r"^pr: ", out, re.MULTILINE), out


def test_comments_come_after_a_created_pr(reviewed):
    write_record(reviewed)
    step(reviewed.workspace, "done", "pr", "created #12 https://example.test/pr/12")

    out = state(reviewed.workspace)

    has(out, "pr: done — created #12")
    has_line(out, "next: comments")


def test_the_words_of_the_user_change_the_next_step(reviewed):
    write_record(reviewed)
    step(reviewed.workspace, "done", "pr", "created #12 https://example.test/pr/12")
    step(reviewed.workspace, "next", "plan", "the user: the decision changed")

    out = state(reviewed.workspace)

    has(out, "redirect: next is plan, not comments: the user: the decision changed")
    has_line(out, "next: plan")


def test_the_end_of_the_named_step_clears_the_change(reviewed):
    write_record(reviewed)
    step(reviewed.workspace, "done", "pr", "created #12 https://example.test/pr/12")
    step(reviewed.workspace, "next", "plan", "the user: the decision changed")
    step(reviewed.workspace, "done", "plan", "redone")

    out = state(reviewed.workspace)

    has_line(out, "next: comments")
    has_not(out, "redirect:")


def test_nothing_comes_after_a_merged_pr(reviewed):
    write_record(reviewed)
    step(reviewed.workspace, "done", "pr", "merged #12")

    has_line(state(reviewed.workspace), "next: none: the PR is merged")


def test_state_md_shows_each_step(reviewed):
    title = "# T-7: Add returns the wrong sum"
    (reviewed.ctx / "task.md").write_text(f"{title}\n\n- **Kind**: bug\n- **Branch**: T-7\n")
    write_record(reviewed)
    step(reviewed.workspace, "started", "spec")
    step(reviewed.workspace, "done", "spec", "option B, checked")
    step(reviewed.workspace, "started", "build 2")
    step(reviewed.workspace, "done", "build 2", "1 task, green")
    step(reviewed.workspace, "done", "pr", "merged #12")

    out = (reviewed.ctx / "state.md").read_text()

    has_line(out, title)
    has(out, "| spec | done | 1 |")
    has(out, "| build 2 | done |")
    has_line(out, "**Next**: none: the PR is merged")
    has_not(out, "| proof |")


def test_the_log_has_the_outcome_of_a_step(task):
    step(task.workspace, "done", "spec", "option B, checked")

    has((task.ctx / "log.md").read_text(), "spec: done — option B, checked")


def test_describe_shows_the_task_and_its_change(reviewed):
    wip(reviewed, CALC_WITH_SUB)

    out = script("describe.sh", reviewed.workspace, reviewed.ctx, "-", "app").stdout

    has_line(out, "=== task ===")
    has(out, "commit: ")
    has_not(out, "signature")
    has_line(out, "+func Sub(a, b int) int {")
    has_line(out, f"from={revision(reviewed.app, 'origin/main')}")


def test_show_prints_the_numbers_of_the_lines(calc):
    out = script("show.sh", calc / "calc.go", 3, 4).stdout

    has_line(out, "3: func Add(a, b int) int {")


def test_refs_shows_the_lines_of_each_citation(calc):
    (calc / "calc.go").write_text(CALC_WITH_SUB)
    text = calc.parent / "x.md"
    text.write_text("See `app/calc.go:3` and calc.go:7-8.\n")

    out = script("refs.sh", calc.parent, text).stdout

    has(out, ">3: func Add(a, b int) int {")
    has(out, "2 citations in 1 files, 0 paths not resolved")


def test_staleness_counts_the_commits_behind_the_base(calc):
    move_base(calc)
    git(calc, "fetch", "-q", "origin")

    has(script("staleness.sh", calc.parent).stdout, ", 1 behind origin/HEAD")


def test_staleness_prints_no_signature(reviewed):
    out = script("staleness.sh", reviewed.workspace).stdout

    has(out, "behind origin/HEAD")
    has_not(out, "signature")


# the name of a folder in ~/.claude/projects is its path with other characters


def write_memory(home, folder):
    index = home / ".claude/projects" / re.sub(r"[/_.]", "-", str(folder)) / "memory/MEMORY.md"
    index.parent.mkdir(parents=True)
    index.write_text("- [a note](a.md)\n")
    return index


def test_memory_finds_the_index_of_a_folder(tmp_path):
    folder = tmp_path / "my_app.v2"
    folder.mkdir()
    index = write_memory(tmp_path / "home", folder)

    out = script("memory.sh", folder, tmp_path / "none", env={"HOME": str(tmp_path / "home")}).stdout

    assert out == f"memory: {index}\n"


def test_memory_finds_the_index_of_the_main_checkout(calc, tmp_path):
    worktree = tmp_path / "feature/app"
    git(calc, "worktree", "add", "-q", "-b", "T-7", worktree)
    index = write_memory(tmp_path / "home", calc)

    out = script("memory.sh", worktree, env={"HOME": str(tmp_path / "home")}).stdout

    assert out == f"memory: {index}\n"


def test_memory_does_not_take_the_current_folder_for_a_missing_one(calc, tmp_path):
    write_memory(tmp_path / "home", calc)

    out = script("memory.sh", "", tmp_path / "none", cwd=calc, env={"HOME": str(tmp_path / "home")}).stdout

    has_not(out, "memory:")


# the workspace is the repo itself: context/ is inside it and is never the task's code


def test_a_repo_can_be_its_own_workspace(single):
    out = state(single)

    has_line(out, "repo: . (branch T-7, 0 changed files)")
    has_line(out, "kind: feature")


def test_a_wip_commit_leaves_the_files_of_the_task_out(single):
    (single / "calc.go").write_text(CALC_WITH_SUB)

    files = (".", "calc.go", "context/T-7/task.md")
    out = script("commit.sh", "wip", single, "T-7", "build 1", *files, cwd=single).stdout

    has_line(out, "ROOT: left out, not the task's code: context/T-7/task.md")
    has(out, "T-7: wip build 1")


def test_a_round_leaves_the_files_of_the_task_out(single):
    (single / "calc.go").write_text(CALC_WITH_SUB)

    has_line(start_round(single), "round 1: full (first round)")

    review = ctx_of(single) / "review"
    has((review / "ROOT.diff").read_text(), "+func Sub(a, b int) int {")
    has_not((review / "ROOT.diff").read_text() + (review / "ROOT.untracked").read_text(), "context/")


def test_a_proof_row_is_no_review_round(single):
    (single / "calc.go").write_text(CALC_WITH_SUB)
    row = "| 1 | calc.go:1 (Add) | proof run | R2 failed: the sum is wrong | high | patch | | seen 3 | fix Add |\n"
    write_triage(ctx_of(single), "proof", row=row)

    has_line(start_round(single), "round 2: full (first round)")


def test_a_full_round_that_the_user_asks_for_can_be_the_first(single):
    (single / "calc.go").write_text(CALC_WITH_SUB)

    has_line(start_round(single, kind="full"), "round 1: full (first round)")


@pytest.fixture
def two_tasks(single):
    write_task(single / "context/T-3")
    return single


def test_the_branch_picks_the_task(two_tasks):
    out = state(two_tasks)

    has_line(out, "task=T-7")
    has_line(out, "other tasks: T-3")


def test_a_named_task_can_have_no_repo(two_tasks):
    out = state(two_tasks, "t-3")

    has_line(out, "task=T-3")
    has(out, "NO REPO ON BRANCH T-3")


def test_the_number_of_a_task_is_enough(two_tasks):
    has_line(state(two_tasks, "3"), "task=T-3")


def test_no_branch_of_a_task_picks_none(two_tasks):
    git(two_tasks, "switch", "-q", "main")

    line = "T-3 (branch T-3, not checked out); T-7 (branch T-7, not checked out)"
    has_line(state(two_tasks), f"SEVERAL TASKS in {two_tasks}/context: {line}")
