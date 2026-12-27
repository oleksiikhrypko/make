import os
import re
from datetime import datetime
from subprocess import CalledProcessError

import pytest

from helpers import (
    GOOD,
    LATIN,
    ROLLOUT_DUE,
    TABLE,
    append,
    ask,
    changed,
    commit,
    ctx_of,
    finish_round,
    git,
    has,
    has_line,
    has_not,
    move_base,
    old_log,
    revision,
    row,
    script,
    start_round,
    state,
    step,
    worktree_task,
    write_answers,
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


# 120 bytes, so that a letter of 2, 3 or 4 bytes after it can end at the byte 6000
HEAD = f"{'# T-7: x':<79}\n- **Kind**: bug\n- **Branch**: T-7\n".ljust(119) + "\n"


def shown_task(out):
    """The text of task.md that the State block ends with."""
    return out.partition("--- context/T-7/task.md ---\n")[2].partition("\n--- end of task.md ---")[0]


@pytest.mark.parametrize("env", [{"LC_ALL": "en_US.UTF-8"}, LATIN], ids=["UTF-8", "not UTF-8"])
@pytest.mark.parametrize(
    "letter, before",
    [("я", 0), ("я", 1), ("€", 1), ("€", 2), ("😀", 3)],
    ids=["after a letter", "in a letter", "in 3 bytes", "in 3 bytes, later", "in 4 bytes"],
)
def test_a_long_russian_task_is_cut_between_two_letters(task, letter, before, env):
    text = HEAD + "x" * before + letter * 6000
    (task.ctx / "task.md").write_text(text)

    out = state(task.workspace, env=env)
    step_out = script("step.sh", "started", task.ctx, "spec", env=env).stdout
    preview_out = script("preview.sh", task.workspace, "T-7", env=env).stdout

    shown = shown_task(out)
    assert text.startswith(shown)
    assert 6000 - len(letter.encode()) < len(shown.encode()) <= 6000
    for printed in (out, step_out, preview_out):
        has_not(printed, "RE error")
        has_not(printed.lower(), "illegal byte")


@pytest.mark.parametrize("size", [5999, 6000])
def test_a_long_russian_task_that_fits_comes_whole(task, size):
    text = HEAD + "Счёт неверный.\n" * 100
    text += "x" * (size - len(text.encode()))
    (task.ctx / "task.md").write_text(text)

    assert shown_task(state(task.workspace)).rstrip("\n") == text


def test_a_started_step_with_no_end_is_interrupted(task):
    has_line(step(task.workspace, "started", "spec"), "state: T-7, next: spec")

    has(state(task.workspace), "interrupted: spec was started at")


def test_a_word_that_is_no_step_is_refused(task):
    has(step(task.workspace, "started", "nonsense", code=1), "not a step: nonsense")

    assert not (task.ctx / "log.md").exists()


@pytest.mark.parametrize("name", ["nonsense", "review full", ""], ids=["no step", "a step of 0.1.24", "no name"])
@pytest.mark.parametrize("verb", ["skip", "next", "wish", "stop", "agent"])
def test_a_change_of_course_refuses_a_word_that_is_no_step(task, verb, name):
    out = step(task.workspace, verb, name, "the user: not needed", code=1)

    has(out, f"not a step: {name or '(none)'};")
    assert not (task.ctx / "log.md").exists()


@pytest.mark.parametrize("verb", ["skip", "wish", "started", "done"])
def test_a_verb_with_no_line_to_drop_refuses_none(task, verb):
    has(step(task.workspace, verb, "none", "the user: not needed", code=1), "not a step: none;")


def test_the_agent_of_a_step_is_of_this_session_or_of_another(planned, monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "s1")
    step(planned.workspace, "started", "build 1")
    step(planned.workspace, "agent", "build 1", "a1b2")

    has_line(state(planned.workspace), "agent: build 1: a1b2, of this session")
    has_line(state(planned.workspace, env={"CLAUDE_CODE_SESSION_ID": "s2"}), "agent: build 1: a1b2, of another session")
    has_line(state(planned.workspace, env={"CLAUDE_CODE_SESSION_ID": None}), "agent: build 1: a1b2, of another session")


def test_the_agent_of_a_step_stays_while_the_step_asks(planned):
    step(planned.workspace, "started", "build 1")
    step(planned.workspace, "agent", "build 1", "a1b2")
    step(planned.workspace, "asks", "build 1")

    has(state(planned.workspace), "agent: build 1: a1b2, of ")


def test_a_new_agent_of_a_step_takes_the_place_of_the_old_one(planned):
    step(planned.workspace, "started", "build 1")
    step(planned.workspace, "agent", "build 1", "a1b2")
    step(planned.workspace, "agent", "build 1", "c3d4")

    out = state(planned.workspace)

    has(out, "agent: build 1: c3d4, of ")
    has_not(out, "a1b2")


@pytest.mark.parametrize("asks", [False, True], ids=["it works", "it asks"])
def test_the_agent_of_one_step_is_not_the_agent_of_the_next_one(reviewed, asks):
    step(reviewed.workspace, "started", "fix")
    step(reviewed.workspace, "agent", "fix", "a1b2")
    step(reviewed.workspace, "started", "proof")
    if asks:
        step(reviewed.workspace, "asks", "proof")
    has_not(state(reviewed.workspace), "agent:")

    step(reviewed.workspace, "agent", "proof", "c3d4")

    out = state(reviewed.workspace)
    has(out, "agent: proof: c3d4, of ")
    has_not(out, "agent: fix")


@pytest.mark.parametrize(
    "end",
    [
        [("done", "review", "clean")],
        [("asks", "review"), ("skip", "review", "the user: no")],
        [("agent", "review", "none")],
        [("started", "fix"), ("skip", "review", "the user: no")],
    ],
    ids=["done", "the drop of its question", "none", "a drop when a different step works"],
)
def test_the_agent_of_a_step_goes_with(reviewed, end):
    step(reviewed.workspace, "started", "review")
    step(reviewed.workspace, "agent", "review", "a1b2")

    for words in end:
        step(reviewed.workspace, *words)
    step(reviewed.workspace, "started", "review")

    has_not(state(reviewed.workspace), "agent:")


def test_a_step_that_ended_has_no_agent(planned):
    step(planned.workspace, "done", "build 1", "2 tasks, green")
    step(planned.workspace, "agent", "build 1", "a1b2")

    has_not(state(planned.workspace), "agent:")


def test_the_last_line_is_no_wish_no_stop_and_no_agent(planned):
    step(planned.workspace, "done", "build 1", "2 tasks, green")
    step(planned.workspace, "wish", "record", "no migration")
    step(planned.workspace, "stop", "review", "stop after the review")
    step(planned.workspace, "agent", "build 1", "a1b2")

    out = state(planned.workspace)

    assert re.search(r"^last: \S+ \S+ build 1: done — 2 tasks, green$", out, re.MULTILINE), out


def test_the_last_line_is_not_there_with_only_a_wish(task):
    step(task.workspace, "wish", "record", "no migration")

    has_not(state(task.workspace), "last:")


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


@pytest.mark.parametrize(
    "phase, ticked",
    [
        pytest.param("build 1", ["T001", "T002"], id="a phase in the middle"),
        pytest.param("build 2", ["T001", "T002", "T003"], id="the last phase"),
    ],
)
def test_a_build_with_no_end_stays_next(planned, phase, ticked):
    step(planned.workspace, "started", phase)
    tick(planned, *ticked)

    has_line(state(planned.workspace), f"next: {phase}")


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


def test_a_skip_of_review_also_drops_a_started_round(started_round):
    step(started_round.workspace, "skip", "review", "the user: stop the review")

    has_line(state(started_round.workspace), "next: finish")


def test_a_dropped_review_that_starts_again_goes_on_with_its_round(started_round):
    (started_round.ctx / "review/simplicity.md").write_text("No findings.\n")
    step(started_round.workspace, "skip", "review", "the user: stop the review")
    ask_again(started_round, "review")
    step(started_round.workspace, "started", "review")

    out = state(started_round.workspace)

    has_line(out, "review: round 1 is started and its triage is not written; this round's reports: simplicity.md")
    has_not(out, "skip: review")


@pytest.fixture
def breaks_ask(started_round):
    """The file with the user's request for breaks in the started round."""
    request = started_round.ctx / "review/breaks.ask"
    request.write_text('The user asks for breaks: "check the tests with breaks"\n')
    return request


@pytest.mark.parametrize("at_work", ["review", "fix"])
def test_a_skip_of_review_ends_the_request_for_breaks(started_round, breaks_ask, at_work):
    if at_work == "fix":
        step(started_round.workspace, "started", "fix")
        step(started_round.workspace, "agent", "fix", "a1")

    step(started_round.workspace, "skip", "review", "the user: stop the review")

    assert not breaks_ask.exists()


def let_the_round_end(task):
    """The user keeps the round at work, and wants no review after it."""
    step(task.workspace, "started", "review")
    step(task.workspace, "agent", "review", "a1")
    step(task.workspace, "skip", "review", "the user: let this round end, then no reviews")


def test_a_round_that_may_end_keeps_the_request_for_breaks_for_a_new_agent(started_round, breaks_ask):
    let_the_round_end(started_round)
    assert breaks_ask.exists()

    stop_agent(started_round, "review")

    assert breaks_ask.exists(), "the main session launches a failed step once more"


def test_one_more_review_while_the_dropped_one_works_keeps_the_request_for_breaks(started_round, breaks_ask):
    let_the_round_end(started_round)

    ask_again(started_round, "review")

    assert breaks_ask.exists()


def test_a_review_after_a_dropped_one_has_no_old_request_for_breaks(started_round, breaks_ask):
    let_the_round_end(started_round)
    stop_agent(started_round, "review")

    ask_again(started_round, "review")

    assert not breaks_ask.exists()


@pytest.mark.parametrize("verb, name", [("skip", "outside"), ("next", "review")])
def test_other_words_of_the_user_keep_the_request_for_breaks(started_round, breaks_ask, verb, name):
    step(started_round.workspace, verb, name, "the user: other words")

    assert breaks_ask.exists()


def lines_after(out, heading):
    """The list that step.sh prints under this heading."""
    found = re.search(rf"^{re.escape(heading)}\n((?:  .*\n)+)", out, flags=re.MULTILINE)
    return re.findall(r"^  (.*)$", found[1], flags=re.MULTILINE) if found else []


def drop_the_review(task):
    """The code that step.sh names, because no finished round reviewed it."""
    out = step(task.workspace, "skip", "review", "the user: skip the review")
    lines = lines_after(out, "No finished round reviewed this code:")
    assert bool(lines) == ("Tell the user now which commits nobody reviewed" in out), out
    return lines


def last_commit(repo):
    return f"{revision(repo)[:10]} {git(repo, 'log', '-1', '--no-show-signature', '--format=%s').strip()}"


def stop_a_round(task):
    """The user stops a review round before its triage."""
    step(task.workspace, "started", "review")
    step(task.workspace, "agent", "review", "a1")
    start_round(task.workspace, "app")
    stop_agent(task, "review")


def test_a_dropped_review_names_the_commits_of_the_round_that_the_user_stopped(reviewed):
    first = last_commit(reviewed.app)
    commit(reviewed.app, "calc.go", "// two\n", "T-7: wip fix r1 #1")
    second = last_commit(reviewed.app)
    commit(reviewed.app, "calc.go", "// three\n", "T-7: wip fix r1 #2")
    stop_a_round(reviewed)

    names = drop_the_review(reviewed)

    assert names == [f"app: {second}", f"app: {last_commit(reviewed.app)}"]
    assert first not in " ".join(names), "a finished round reviewed this one"


def test_a_dropped_review_with_no_finished_round_names_each_commit(started_round):
    assert drop_the_review(started_round) == [f"app: {last_commit(started_round.app)}"]


def test_a_dropped_review_names_the_files_that_are_not_committed(reviewed):
    append(reviewed.app / "calc.go", "// two\n")

    assert drop_the_review(reviewed) == ["app: calc.go (not committed)"]


def test_a_dropped_review_names_the_commits_after_the_base_of_the_task(started_round):
    git(started_round.app, "push", "-q", "origin", "HEAD:dev")
    append(started_round.ctx / "task.md", "- **Base**: origin/dev\n")
    commit(started_round.app, "calc.go", "// two\n", "T-7: wip fix r1 #1")

    assert drop_the_review(started_round) == [f"app: {last_commit(started_round.app)}"]


@pytest.mark.parametrize("name", ["calc_test.go", None], ids=["a commit of tests only", "nothing new"])
def test_a_dropped_review_with_no_new_code_names_nothing(reviewed, name):
    if name:
        commit(reviewed.app, name, "// more\n", "T-7: wip fix r1 #1")

    assert drop_the_review(reviewed) == []


def test_a_dropped_review_names_the_commits_of_each_repo(reviewed):
    svc = reviewed.workspace / "svc"
    git(reviewed.workspace, "clone", "-q", reviewed.workspace.parents[2] / "origin.git", svc)
    git(svc, "switch", "-q", "-c", "T-7")
    for repo in (reviewed.app, svc):
        commit(repo, "calc.go", "// two\n", "T-7: wip fix r1 #1")

    assert drop_the_review(reviewed) == [f"app: {last_commit(reviewed.app)}", f"svc: {last_commit(svc)}"]


def test_a_dropped_review_names_at_most_12_commits(reviewed):
    for number in range(14):
        commit(reviewed.app, "calc.go", f"// {number}\n", f"T-7: wip fix r1 #{number}")

    names = drop_the_review(reviewed)

    assert len(names) == 13
    assert names[-1] == "and 2 more"


def test_a_different_dropped_step_names_no_commit(reviewed):
    commit(reviewed.app, "calc.go", "// two\n", "T-7: wip fix r1 #1")

    has_not(step(reviewed.workspace, "skip", "outside", "the user: without it"), "nobody reviewed")


def test_a_round_that_the_user_stopped_and_dropped_does_not_come_again(reviewed):
    commit(reviewed.app, "calc.go", "// two\n", "T-7: wip fix r1 #1")
    stop_a_round(reviewed)
    drop_the_review(reviewed)

    out = state(reviewed.workspace)
    has_line(out, "next: finish")
    has_not(out, "interrupted:")
    has_not(out, "review: ")

    commit(reviewed.app, "calc.go", "// three\n", "T-7: wip fix r1 #2")
    has_line(state(reviewed.workspace), "next: finish")


@pytest.mark.parametrize("asks", [False, True], ids=["it ends", "it asks and ends"])
@pytest.mark.parametrize(
    "name, outcome, after",
    [
        ("review", "clean", "finish"),
        ("outside", "0 findings", "finish"),
        ("finish", "squashed", "record"),
        ("pr", "not created: the user opens it", "none: the PR is the user's to open (pr was skipped)"),
        ("comments", "0 threads", "none: the PR is open"),
    ],
    ids=["review", "outside", "finish", "pr", "comments"],
)
def test_a_step_that_the_user_drops_while_it_works_does_not_come_again(reviewed, name, outcome, after, asks):
    if name in ("pr", "comments"):
        write_record(reviewed)
    if name == "comments":
        open_a_pr(reviewed)
    step(reviewed.workspace, "started", name)

    step(reviewed.workspace, "skip", name, "the user: without it")
    if asks:
        ask_with_no_start(reviewed, name)
    step(reviewed.workspace, "done", name, outcome)

    out = state(reviewed.workspace)
    has(out, f"skip: {name} — the user: without it")
    has_line(out, f"next: {after}")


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


def start_a_round(task):
    """The start of a review round, after one more commit."""
    wip(task, (task.app / "calc.go").read_text() + "// one more line\n")
    start_round(task.workspace, "app")


def later_round(task, *rows):
    """A second review round with these findings."""
    start_a_round(task)
    finish_round(task.workspace, 2, "full", f"edge cases {len(rows)}", "".join(rows))


def test_a_later_round_with_each_row_put_off_ends_the_reviews(reviewed):
    wip(reviewed, CALC_WITH_SUB)
    has_line(state(reviewed.workspace), "next: review")

    later_round(reviewed, row(1, decision="later"))

    has_line(state(reviewed.workspace), "next: outside")

    finish_round(reviewed.workspace, 3, "outside")

    has_line(state(reviewed.workspace), "next: finish")


def test_the_state_shows_the_advice(reviewed):
    later_round(reviewed, row(1, run="normal: a sum of two numbers"), row(2, verdict="low"))
    advice = "advice: fix: a normal run meets: r2 #1"

    lines = state(reviewed.workspace).splitlines()

    count = "review: 0 finding(s) decided fix now and not fixed yet, 2 kept finding(s) without a decision"
    assert lines[lines.index(count) + 1] == advice
    step(reviewed.workspace, "state")
    has_line((reviewed.ctx / "state.md").read_text(), advice)


@pytest.mark.parametrize("name, after", [("calc_test.go", "outside"), ("calc.go", "review")], ids=["tests", "code"])
def test_a_stop_leads_to_the_tests_and_then_to_outside(reviewed, name, after):
    later_round(reviewed, row(1, run="rare: a sum of two zeros"), row(2, fix="Test only: the sum of zeros"))
    script("review.sh", "settle", reviewed.ctx, "stop")

    out = state(reviewed.workspace)
    has_line(out, "next: fix")
    has(out, "r2 #2 [fix now] medium, patch, test only")
    has_not(out, "r2 #1")
    has_not(out, "advice:")

    commit(reviewed.app, name, "// zeros\n", "T-7: wip fix r2 #2")
    script("review.sh", "decide", reviewed.ctx, "fixed 2026-12-02 abc1234", "r2", "2")

    has_line(state(reviewed.workspace), f"next: {after}")


def offer_live_check(task, answer="yes: the State block"):
    """The line of spec.md that says whether a person sees the change."""
    append(task.ctx / "spec.md", f"- **Live check**: {answer}\n")


def write_live_check(task, result="not run"):
    (task.ctx / "reports").mkdir(exist_ok=True)
    (task.ctx / "reports/live-check.md").write_text(f"# Live check: x\n\n- **Result**: {result}\n")


LIVE_CHECK = "live check: the State block"


@pytest.mark.parametrize("fixed, after", [(True, "review"), (False, "outside")], ids=["a code fix", "no code fix"])
def test_the_state_offers_a_live_check(reviewed, fixed, after):
    offer_live_check(reviewed)
    if fixed:
        write_finding(reviewed, "fixed 2026-12-02 abc1234")
        wip(reviewed, (reviewed.app / "calc.go").read_text() + "// one more line\n")

    out = state(reviewed.workspace)

    has_line(out, LIVE_CHECK)
    has_line(out, f"next: {after}")
    step(reviewed.workspace, "state")
    has_line((reviewed.ctx / "state.md").read_text(), LIVE_CHECK)


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(lambda task: None, id="no round"),
        pytest.param(lambda task: write_triage(task.ctx, "proof", row=row(1, decision="fixed")), id="a fixed proof"),
        pytest.param(lambda task: write_triage(task.ctx, "proof", row=row(1, decision="fix now")), id="a failed proof"),
        pytest.param(lambda task: write_triage(task.ctx, "outside"), id="the outside review"),
        pytest.param(lambda task: start_round(task.workspace, "app"), id="a started round"),
    ],
)
def test_no_live_check_before_the_first_review(planned, change):
    offer_live_check(planned)
    tick(planned, "T001", "T002", "T003")
    wip(planned, CALC_WITH_SUB, "build 1")
    change(planned)

    out = state(planned.workspace)

    has_line(out, "next: review")
    has_not(out, "live check:")


@pytest.mark.parametrize("answer", [None, "no: only the log has it"], ids=["no line", "no"])
def test_no_live_check_without_a_yes(reviewed, answer):
    if answer:
        offer_live_check(reviewed, answer)

    has_not(state(reviewed.workspace), "live check:")


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(write_finding, id="a row with no decision"),
        pytest.param(lambda task: write_finding(task, "fix now"), id="a row to fix"),
        pytest.param(lambda task: write_triage(task.ctx, "full", "full"), id="a second review"),
        pytest.param(lambda task: write_triage(task.ctx, "full", "outside"), id="the outside review"),
        pytest.param(lambda task: write_triage(task.ctx, "full", "outside", "full"), id="a review after outside"),
        pytest.param(lambda task: write_triage(task.ctx, "full", "outside", "full", "full"), id="two after outside"),
        pytest.param(start_a_round, id="a started round"),
        pytest.param(lambda task: step(task.workspace, "skip", "review", "the user: not needed"), id="a dropped review"),
        pytest.param(write_live_check, id="an earlier offer"),
    ],
)
def test_no_live_check_after(reviewed, change):
    offer_live_check(reviewed)
    has_line(state(reviewed.workspace), LIVE_CHECK)

    change(reviewed)

    has_not(state(reviewed.workspace), "live check:")


def test_an_offer_that_stopped_before_its_question_comes_again(reviewed):
    offer_live_check(reviewed)
    write_live_check(reviewed, "waiting for the user")

    has_line(state(reviewed.workspace), LIVE_CHECK)

    step(reviewed.workspace, "asks", "fix")

    out = state(reviewed.workspace)
    has(out, "asks: fix waits for the user's answers")
    has_not(out, "live check:")


def write_problem(task):
    """What a live check leaves when a step shows a wrong result."""
    write_live_check(task)
    rows = f"\n## 2026-12-02 10:00 (round 2, proof)\n{TABLE}{row(1, verdict='high', decision='fix now')}"
    append(task.ctx / "review/triage.md", rows)


def test_a_problem_of_the_live_check_is_fixed_before_the_next_review(reviewed):
    offer_live_check(reviewed)
    wip(reviewed, (reviewed.app / "calc.go").read_text() + "// one more line\n")
    write_problem(reviewed)

    out = state(reviewed.workspace)
    has_line(out, "next: fix")
    has_not(out, "live check:")

    script("review.sh", "decide", reviewed.ctx, "fixed 2026-12-02 abc1234", "r2", "1")

    out = state(reviewed.workspace)
    has_line(out, "next: review")
    has_not(out, "live check:")


def test_outside_comes_again_after_a_problem_of_its_live_check(reviewed):
    offer_live_check(reviewed)
    has_line(state(reviewed.workspace), "next: outside")

    step(reviewed.workspace, "started", "outside")
    write_problem(reviewed)
    step(reviewed.workspace, "done", "outside", "no outside review: live check: a wrong sum; new rows: r2 #1")
    has_line(state(reviewed.workspace), "next: fix")

    script("review.sh", "decide", reviewed.ctx, "fixed 2026-12-02 abc1234", "r2", "1")
    start_a_round(reviewed)
    finish_round(reviewed.workspace, 3, "full")

    has_line(state(reviewed.workspace), "next: outside")


@pytest.mark.parametrize(
    "lines, runs",
    [
        (["started", "done — 2 fixed", "done — 2 fixed; live check: not run"], 1),
        (["started", "done — 2 fixed", "started, to ask", "done — 2 fixed; live check: right"], 1),
        (["started, to ask", "done — 2 fixed"], 1),
        (["done — 2 fixed"], 1),
        (["started", "done — 2 fixed", "started", "done — 1 fixed"], 2),
        (["started", "started"], 2),
    ],
    ids=["a second outcome", "a question after the outcome", "only a question", "only an outcome", "two", "a stop"],
)
def test_the_state_counts_the_runs_of_a_step(reviewed, lines, runs):
    for line in lines:
        old_log(reviewed.ctx, f"fix: {line}")

    step(reviewed.workspace, "state")

    [cells] = re.findall(r"^\| fix \| (.*) \|$", (reviewed.ctx / "state.md").read_text(), flags=re.MULTILINE)
    assert cells.split(" | ")[1] == str(runs)


def test_the_number_of_a_round_counts_the_outside_review(reviewed):
    write_triage(reviewed.ctx, "full", "outside")
    wip(reviewed, CALC_WITH_SUB)

    out = start_round(reviewed.workspace, "app")

    has(out, "round 3:")


@pytest.mark.parametrize("earlier", [["full"], ["full", "delta", "full"]], ids=["one full round", "two full rounds"])
def test_a_full_round_closes_the_delta_rounds(reviewed, earlier):
    write_triage(reviewed.ctx, *earlier, "outside", "delta")

    out = state(reviewed.workspace)

    has(out, "review: the last round read only new commits")
    has_line(out, "next: review")


def test_an_old_request_for_the_closing_pass_gives_a_review(reviewed):
    old_log(reviewed.ctx, "next: review full — the user: all of it")

    has_line(state(reviewed.workspace), "next: review")


def test_a_skip_of_review_drops_an_old_request_for_the_closing_pass(reviewed):
    old_log(reviewed.ctx, "next: review full — the user: all of it")
    step(reviewed.workspace, "skip", "review", "the user: no review")

    has_not(state(reviewed.workspace), "redirect:")


def end_finish(task):
    step(task.workspace, "done", "finish", "squashed")


def open_a_pr(task):
    step(task.workspace, "done", "pr", "https://example.com/app/pull/12")


past_finish = pytest.mark.parametrize(
    "ends",
    [[end_finish], [write_record], [open_a_pr], [end_finish, write_record]],
    ids=["finish", "a record", "a PR", "finish and a record"],
)


@past_finish
def test_a_finished_task_of_an_earlier_version_gets_no_review(reviewed, ends):
    write_triage(reviewed.ctx, "full", "delta", "full", "delta")
    for end in ends:
        end(reviewed)

    has_not(state(reviewed.workspace), "next: review")


@past_finish
def test_a_finished_task_with_one_full_round_gets_a_review(reviewed, ends):
    write_triage(reviewed.ctx, "full", "delta")
    for end in ends:
        end(reviewed)

    out = state(reviewed.workspace)

    has(out, "review: the last round read only new commits")
    has_line(out, "next: review")


def test_a_dropped_full_round_gives_finish(reviewed):
    write_triage(reviewed.ctx, "full", "outside", "delta")
    old_log(reviewed.ctx, "skip: review full — the user: not needed")

    out = state(reviewed.workspace)

    has(out, "skip: review full — the user: not needed")
    has_line(out, "next: finish")


def test_a_commit_and_a_clean_round_do_not_bring_the_outside_review_back(reviewed):
    write_triage(reviewed.ctx, "full", "outside")
    wip(reviewed, CALC_WITH_SUB)
    start_round(reviewed.workspace, "app")
    finish_round(reviewed.workspace, 3, "full")

    has_line(state(reviewed.workspace), "next: finish")


def test_a_dropped_finish_gives_record(reviewed):
    write_triage(reviewed.ctx, "full", "outside")
    step(reviewed.workspace, "skip", "finish", "the user: no finish")

    has_line(state(reviewed.workspace), "next: record")


def test_pr_comes_after_the_record(reviewed):
    out = write_record(reviewed)

    assert re.match(r"app [0-9a-f]{40}\n", out), out
    has_line(state(reviewed.workspace), "next: pr")


@pytest.mark.parametrize(
    "before, after, found",
    [
        ([], [], "record"),
        ([("done", "pr", "created #12")], [], "record"),
        ([("done", "pr", "merged #12")], [], "record"),
        ([("skip", "record", "the user: not needed")], [], "record"),
        ([], [("skip", "record", "the user: not needed")], "pr"),
    ],
    ids=["no PR", "an open PR", "a merged PR", "asked for after a drop", "dropped at work"],
)
def test_a_record_that_stopped_before_its_description_comes_again(reviewed, before, after, found):
    for words in before:
        step(reviewed.workspace, *words)
    step(reviewed.workspace, "started", "record")
    (reviewed.ctx / "record.md").write_text("# T-7: record\n")
    for words in after:
        step(reviewed.workspace, *words)

    has_line(state(reviewed.workspace), f"next: {found}")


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


def change_in_words(task):
    step(task.workspace, "wish", "change", "a shorter text of the button")
    step(task.workspace, "started", "change")
    wip(task, CALC_WITH_SUB, "change")
    step(task.workspace, "done", "change", "one text")


def drop_the_comments(task):
    step(task.workspace, "skip", "comments", "the user: I answer them")


def start_the_comments(task):
    step(task.workspace, "started", "comments")


@pytest.mark.parametrize(
    "then, found",
    [
        ([], "comments"),
        ([change_in_words], "comments"),
        ([drop_the_comments], "none: the PR is open"),
        ([drop_the_comments, change_in_words], "review"),
        ([drop_the_comments, start_the_comments], "comments"),
        ([drop_the_comments, change_in_words, start_the_comments], "comments"),
    ],
    ids=["open", "a change", "dropped", "dropped and a change", "started again", "a change and started again"],
)
def test_an_open_round_of_comments_is_next_until_the_user_drops_it(reviewed, then, found):
    write_record(reviewed)
    open_a_pr(reviewed)
    (reviewed.ctx / "review/pr-12.threads.md").touch()
    (reviewed.ctx / "review/pr-12.seen.next").touch()
    for act in then:
        act(reviewed)

    out = state(reviewed.workspace)

    has_line(out, f"next: {found}")
    # proof and outside do not start while this line is there
    assert ("comments: a round on pr-12 is started" in out) == (found == "comments"), out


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


# without it, the main session takes the line for a stop
GOES_ON = " (not reached yet: the run goes on)"


def kept(task, line):
    """The lines of the State block that start with these words, with no time and no GOES_ON at the end."""
    lines = [text for text in state(task.workspace).splitlines() if text.startswith(line)]
    return [re.sub(r" \(\d{4}-\d\d-\d\d \d\d:\d\d\)$", "", text.removesuffix(GOES_ON)) for text in lines]


@pytest.mark.parametrize(
    "before, after, found",
    [
        ([], [], "review"),
        ([("skip", "review", "the user: no review")], [], "review"),
        ([], [("skip", "review", "the user: no review")], "finish"),
        ([], [("done", "review", "clean")], "outside"),
    ],
    ids=["asked for", "asked for after a drop", "dropped at work", "done"],
)
def test_a_review_that_stopped_before_its_files_comes_again(reviewed, before, after, found):
    for words in before:
        step(reviewed.workspace, *words)
    step(reviewed.workspace, "started", "review")
    for words in after:
        step(reviewed.workspace, *words)

    has_line(state(reviewed.workspace), f"next: {found}")


def test_a_wish_waits_for_the_end_of_its_step(planned):
    step(planned.workspace, "wish", "record", "say that there is no migration")
    step(planned.workspace, "wish", "record", "and\nname — the flag")
    step(planned.workspace, "started", "record")
    step(planned.workspace, "done", "review", "clean")

    wishes = ["wish: record — say that there is no migration", "wish: record — and name — the flag"]
    assert kept(planned, "wish:") == wishes
    text = (planned.ctx / "state.md").read_text()
    for wish in wishes:
        has(text, wish)
    assert re.search(r"no migration \(\d{4}-\d\d-\d\d \d\d:\d\d\)$", text, re.MULTILINE), text


def test_a_wish_for_the_step_at_work_waits_for_its_next_run(reviewed):
    step(reviewed.workspace, "wish", "review", "read the tests too")
    step(reviewed.workspace, "started", "review")
    step(reviewed.workspace, "wish", "review", "look at the lock next time")

    step(reviewed.workspace, "done", "review", "clean")
    assert kept(reviewed, "wish:") == ["wish: review — look at the lock next time"]

    step(reviewed.workspace, "started", "review")
    step(reviewed.workspace, "done", "review", "clean")
    assert kept(reviewed, "wish:") == []


def test_a_wish_between_two_outcomes_of_one_run_waits_for_the_next_run(reviewed):
    step(reviewed.workspace, "started", "fix")
    step(reviewed.workspace, "done", "fix", "2 fixed")
    step(reviewed.workspace, "wish", "fix", "short names")
    ask_with_no_start(reviewed, "fix")

    step(reviewed.workspace, "done", "fix", "2 fixed; live check: each step is right")

    assert kept(reviewed, "wish:") == ["wish: fix — short names"]


def test_a_new_start_of_a_step_knows_the_wishes(reviewed):
    step(reviewed.workspace, "started", "review")
    step(reviewed.workspace, "wish", "review", "look at the lock")

    step(reviewed.workspace, "started", "review")
    step(reviewed.workspace, "done", "review", "clean")

    assert kept(reviewed, "wish:") == []


@pytest.mark.parametrize("name, end", [("review", "skip"), ("change", "done"), ("change", "skip")])
def test_a_wish_at_work_ends_with(reviewed, name, end):
    step(reviewed.workspace, "started", name)
    step(reviewed.workspace, "wish", name, "no, leave it")

    step(reviewed.workspace, end, name, "x")

    assert kept(reviewed, "wish:") == []


@pytest.mark.parametrize("verb", ["done", "skip"])
def test_a_wish_goes_with_its_step(planned, verb):
    step(planned.workspace, "wish", "record", "no migration")
    step(planned.workspace, "wish", "review", "look at the lock")

    step(planned.workspace, verb, "record", "x")

    assert kept(planned, "wish:") == ["wish: review — look at the lock"]


def test_a_wish_with_no_words_is_refused(planned):
    has(step(planned.workspace, "wish", "record", code=1), "step.sh wish <ctx> <step> <text>")

    assert not (planned.ctx / "log.md").exists()


def test_a_wish_for_build_stays_to_the_end_of_the_last_phase(planned):
    step(planned.workspace, "wish", "build", "short names")
    tick(planned, "T001", "T002")
    step(planned.workspace, "done", "build 1", "green")
    assert kept(planned, "wish:") == ["wish: build — short names"]

    step(planned.workspace, "started", "build 2")
    tick(planned, "T003")
    assert kept(planned, "wish:") == ["wish: build — short names"]

    step(planned.workspace, "asks", "build 2")
    assert kept(planned, "wish:") == ["wish: build — short names"]

    step(planned.workspace, "done", "build 2", "green")
    assert kept(planned, "wish:") == []


@pytest.mark.parametrize("verb", ["started", "asks"])
def test_a_wish_for_build_with_no_open_phase_stays_out_of_the_state_while_a_later_step(planned, verb):
    build_all(planned, 2)

    step(planned.workspace, "wish", "build", "the new part in Go")
    step(planned.workspace, verb, "review")

    assert kept(planned, "wish:") == []


def plan_again(task):
    step(task.workspace, "started", "plan")
    with (task.ctx / "tasks.md").open("a") as tasks:
        tasks.write("\n## Phase 3: a new part\n\n- [ ] T004 test\n")
    step(task.workspace, "done", "plan", "a new phase")


@pytest.mark.parametrize("name", ["review", "outside", "finish", "record", "pr"])
def test_a_wish_for_build_that_all_phases_met_does_not_come_back(planned, name):
    step(planned.workspace, "wish", "build", "short names")
    tick(planned, "T001", "T002", "T003")
    step(planned.workspace, "done", "build 2", "green")
    step(planned.workspace, "started", name)
    step(planned.workspace, "wish", "build", "the new part in Go")

    plan_again(planned)

    has_line(state(planned.workspace), "next: build 3")
    assert kept(planned, "wish:") == ["wish: build — the new part in Go"]


def test_a_review_between_two_phases_keeps_the_wish_for_build(planned):
    step(planned.workspace, "wish", "build", "short names")
    tick(planned, "T001", "T002")
    step(planned.workspace, "done", "build 1", "green")
    step(planned.workspace, "started", "review")
    step(planned.workspace, "done", "review", "clean")
    assert kept(planned, "wish:") == ["wish: build — short names"]

    step(planned.workspace, "started", "build 2")
    plan_again(planned)

    assert kept(planned, "wish:") == ["wish: build — short names"]


def test_a_wish_for_build_waits_for_the_plan(task):
    step(task.workspace, "wish", "build", "short names")

    assert kept(task, "wish:") == ["wish: build — short names"]


def test_a_stop_after_a_step_holds_until_the_next_start(planned):
    step(planned.workspace, "stop", "plan", "stop after the plan")
    step(planned.workspace, "started", "plan")
    assert kept(planned, "stop") == ["stop after: plan — stop after the plan"]
    has((planned.ctx / "state.md").read_text(), "stop after: plan — stop after the plan")

    step(planned.workspace, "done", "plan", "checked")
    assert kept(planned, "stop") == ["stop now: plan is done — stop after the plan"]
    has((planned.ctx / "state.md").read_text(), "stop now: plan is done — stop after the plan")

    step(planned.workspace, "started", "build 1")
    assert kept(planned, "stop") == []


def test_a_stop_that_waits_says_that_the_run_goes_on(two_findings):
    step(two_findings.workspace, "stop", "fix", "stop after the fixes")
    fix_row(two_findings, 1)
    has_line(state(two_findings.workspace), f"stop after: fix — stop after the fixes{GOES_ON}")

    fix_row(two_findings, 2)
    has_line(state(two_findings.workspace), "stop now: fix is done — stop after the fixes")


def test_a_stop_after_a_step_that_the_user_drops_still_stops(reviewed):
    step(reviewed.workspace, "stop", "outside", "stop before finish")
    step(reviewed.workspace, "skip", "outside", "the user: not needed")

    assert kept(reviewed, "stop") == ["stop now: outside is dropped — stop before finish"]


def run_step(task, name):
    step(task.workspace, "started", name)
    step(task.workspace, "done", name, "x")


def test_a_stop_after_fix_holds_when_a_review_finds_nothing(reviewed):
    step(reviewed.workspace, "stop", "fix", "stop after the fixes")
    assert kept(reviewed, "stop") == ["stop after: fix — stop after the fixes"]

    run_step(reviewed, "review")
    has_line(state(reviewed.workspace), "next: outside")
    assert kept(reviewed, "stop") == ["stop now: fix did not run — stop after the fixes"]
    has((reviewed.ctx / "state.md").read_text(), "stop now: fix did not run — stop after the fixes")

    step(reviewed.workspace, "started", "outside")
    assert kept(reviewed, "stop") == []


def test_a_stop_after_fix_waits_for_the_fixes_of_the_outside_review(reviewed):
    step(reviewed.workspace, "stop", "fix", "stop after the fixes")

    step(reviewed.workspace, "started", "outside")
    assert kept(reviewed, "stop") == ["stop after: fix — stop after the fixes"]

    finish_round(reviewed.workspace, 2, "outside")
    step(reviewed.workspace, "done", "outside", "0 kept")
    has_line(state(reviewed.workspace), "next: finish")
    assert kept(reviewed, "stop") == ["stop now: fix did not run — stop after the fixes"]


def test_a_stop_after_fix_waits_for_the_comments_of_the_pr(reviewed):
    write_record(reviewed)
    step(reviewed.workspace, "started", "pr")
    step(reviewed.workspace, "stop", "fix", "stop after the fixes")

    open_a_pr(reviewed)
    has_line(state(reviewed.workspace), "next: comments")
    step(reviewed.workspace, "started", "comments")

    assert kept(reviewed, "stop") == ["stop after: fix — stop after the fixes"]


@pytest.mark.parametrize(
    "decision, by_files, named, line",
    [
        ("fixed 2026-12-02 abc1234", "outside", "review", "stop after: fix"),
        ("fix now", "fix", "finish", "stop now: fix did not run"),
    ],
    ids=["back to review", "past the fixes"],
)
def test_a_stop_after_fix_with_no_run_follows_the_step_that_the_user_named(reviewed, decision, by_files, named, line):
    step(reviewed.workspace, "stop", "fix", "stop after the fixes")
    step(reviewed.workspace, "started", "review")
    ask_again(reviewed, named)
    write_triage(reviewed.ctx, "full", "full", row=row(1, decision=decision))

    step(reviewed.workspace, "done", "review", "x")

    has(state(reviewed.workspace), f"redirect: next is {named}, not {by_files}: ")
    assert kept(reviewed, "stop") == [f"{line} — stop after the fixes"]


def test_a_stop_after_a_dropped_step_waits_for_an_earlier_step_that_the_user_named(reviewed):
    step(reviewed.workspace, "stop", "outside", "stop before finish")
    step(reviewed.workspace, "skip", "outside", "no commands")
    ask_again(reviewed, "review")
    has(state(reviewed.workspace), "redirect: next is review, not finish: ")
    assert kept(reviewed, "stop") == ["stop after: outside — stop before finish"]

    run_step(reviewed, "review")
    has_line(state(reviewed.workspace), "next: finish")
    assert kept(reviewed, "stop") == ["stop now: outside is dropped — stop before finish"]


def test_a_stop_after_fix_with_no_run_waits_while_a_step_works_before_the_named_one(reviewed):
    step(reviewed.workspace, "stop", "fix", "stop after the fixes")
    run_step(reviewed, "review")

    step(reviewed.workspace, "started", "proof")
    ask_again(reviewed, "finish")
    assert kept(reviewed, "stop") == ["stop after: fix — stop after the fixes"]

    step(reviewed.workspace, "done", "proof", "passed")
    has_line(state(reviewed.workspace), "next: finish")
    assert kept(reviewed, "stop") == ["stop now: fix did not run — stop after the fixes"]


@pytest.mark.parametrize("name", ["proof", "change"])
def test_a_step_beside_the_run_does_not_show_that_fix_did_not_run(reviewed, name):
    step(reviewed.workspace, "stop", "fix", "stop after the fixes")

    run_step(reviewed, name)

    has_line(state(reviewed.workspace), "next: outside")
    assert kept(reviewed, "stop") == ["stop after: fix — stop after the fixes"]


@pytest.mark.parametrize(
    "name, ready, after", [("record", [], "pr"), ("pr-check", [open_a_pr], "comments")], ids=["record", "pr-check"]
)
def test_a_step_after_finish_does_not_show_that_fix_did_not_run(reviewed, name, ready, after):
    write_record(reviewed)
    for prepare in ready:
        prepare(reviewed)
    step(reviewed.workspace, "started", name)
    step(reviewed.workspace, "stop", "fix", "stop after the fixes")

    step(reviewed.workspace, "done", name, "x")

    has_line(state(reviewed.workspace), f"next: {after}")
    assert kept(reviewed, "stop") == ["stop after: fix — stop after the fixes"]


def test_a_stop_after_fix_holds_when_the_comments_bring_no_fix(reviewed):
    write_record(reviewed)
    open_a_pr(reviewed)
    step(reviewed.workspace, "stop", "fix", "stop after the fixes")

    run_step(reviewed, "comments")

    has_line(state(reviewed.workspace), "next: comments")
    assert kept(reviewed, "stop") == ["stop now: fix did not run — stop after the fixes"]


def test_a_stop_after_a_step_with_no_run_waits_while_a_step_works_or_asks(reviewed):
    step(reviewed.workspace, "stop", "fix", "stop after the fixes")
    run_step(reviewed, "review")

    step(reviewed.workspace, "started", "proof")
    assert kept(reviewed, "stop") == ["stop after: fix — stop after the fixes"]
    step(reviewed.workspace, "done", "proof", "passed")
    assert kept(reviewed, "stop") == ["stop now: fix did not run — stop after the fixes"]

    ask_with_no_start(reviewed, "proof")
    assert kept(reviewed, "stop") == ["stop after: fix — stop after the fixes"]


def test_a_stop_after_a_step_that_ended_with_no_outcome_holds_for_its_next_run(reviewed):
    step(reviewed.workspace, "stop", "fix", "stop after the fixes")
    run_step(reviewed, "review")
    step(reviewed.workspace, "started", "fix")

    step(reviewed.workspace, "started", "outside")

    assert kept(reviewed, "stop") == ["stop after: fix — stop after the fixes"]


def test_a_stop_after_a_step_with_no_run_adds_no_line_where_the_run_ends(reviewed):
    write_record(reviewed)
    open_a_pr(reviewed)
    step(reviewed.workspace, "skip", "comments", "the user: no comments")
    step(reviewed.workspace, "stop", "fix", "stop after the fixes")

    run_step(reviewed, "review")

    has_line(state(reviewed.workspace), "next: none: the PR is open")
    assert kept(reviewed, "stop") == ["stop after: fix — stop after the fixes"]


def test_a_stop_after_plan_waits_for_it(planned):
    step(planned.workspace, "stop", "plan", "stop after the plan")

    run_step(planned, "spec")

    assert kept(planned, "stop") == ["stop after: plan — stop after the plan"]


STOP_OUTSIDE = ("stop", "outside", "stop before finish")


@pytest.mark.parametrize(
    "words, line",
    [
        ([STOP_OUTSIDE, ("skip", "review", "no review")], "outside did not run"),
        ([("skip", "review", "no review"), STOP_OUTSIDE], "outside did not run"),
        ([("skip", "outside", "no commands"), STOP_OUTSIDE], "outside is dropped"),
        ([STOP_OUTSIDE, ("started", "review"), ("skip", "review", "no review")], "outside did not run"),
        ([("started", "review"), ("skip", "review", "no review"), STOP_OUTSIDE], "outside did not run"),
    ],
    ids=[
        "stop, no review",
        "no review, stop",
        "no outside, stop",
        "stop, no review while it works",
        "no review while it works, stop",
    ],
)
def test_a_stop_after_outside_holds_when_outside_is_dropped(reviewed, words, line):
    for words_of_step in words:
        step(reviewed.workspace, *words_of_step)

    has_line(state(reviewed.workspace), "next: finish")
    assert kept(reviewed, "stop") == [f"stop now: {line} — stop before finish"]

    step(reviewed.workspace, "started", "finish")
    assert kept(reviewed, "stop") == []


STOP_FIX = ("stop", "fix", "stop after the fixes")


@pytest.mark.parametrize(
    "words",
    [
        [STOP_FIX, ("skip", "review", "no review")],
        [STOP_FIX, ("skip", "outside", "no commands")],
        [("started", "outside"), STOP_FIX, ("skip", "outside", "no commands")],
    ],
    ids=["no review", "no outside", "no outside while it works"],
)
def test_a_stop_after_fix_holds_when_the_last_review_is_dropped(reviewed, words):
    for words_of_step in words:
        step(reviewed.workspace, *words_of_step)

    has_line(state(reviewed.workspace), "next: finish")
    assert kept(reviewed, "stop") == ["stop now: fix did not run — stop after the fixes"]

    step(reviewed.workspace, "started", "finish")
    assert kept(reviewed, "stop") == []


@pytest.mark.parametrize(
    "name, dropped, after, line",
    [
        ("finish", ["finish"], "record", "finish is dropped"),
        ("outside", ["outside", "finish"], "record", "outside is dropped"),
        ("review", ["review", "finish"], "record", "review is dropped"),
        ("fix", ["outside", "finish"], "record", "fix did not run"),
        ("record", ["finish", "record"], "pr", "record is dropped"),
        ("finish", ["finish", "record"], "pr", "finish is dropped"),
    ],
    ids=[
        "finish, then record",
        "outside, then record",
        "review, then record",
        "fix, then record",
        "record, then pr",
        "finish, then pr",
    ],
)
def test_a_stop_holds_when_the_next_steps_are_dropped_too(reviewed, name, dropped, after, line):
    write_triage(reviewed.ctx, "full", "outside")
    step(reviewed.workspace, "stop", name, "then stop")

    for unwanted in dropped:
        step(reviewed.workspace, "skip", unwanted, "without it")
    has_line(state(reviewed.workspace), f"next: {after}")
    assert kept(reviewed, "stop") == [f"stop now: {line} — then stop"]

    step(reviewed.workspace, "started", after)
    assert kept(reviewed, "stop") == []


@pytest.mark.parametrize("name", ["finish", "record"])
def test_a_stop_after_a_dropped_step_holds_before_the_comments(reviewed, name):
    write_record(reviewed)
    open_a_pr(reviewed)

    step(reviewed.workspace, "stop", name, "then stop")
    step(reviewed.workspace, "skip", name, "without it")

    has_line(state(reviewed.workspace), "next: comments")
    assert kept(reviewed, "stop") == [f"stop now: {name} is dropped — then stop"]


def test_a_stop_after_fix_waits_for_an_open_finding_when_the_review_is_dropped(reviewed):
    write_triage(reviewed.ctx, "full", row=row(1, decision="fix now"))
    step(reviewed.workspace, *STOP_FIX)
    step(reviewed.workspace, "skip", "review", "no review")
    has_line(state(reviewed.workspace), "next: fix")
    assert kept(reviewed, "stop") == ["stop after: fix — stop after the fixes"]

    step(reviewed.workspace, "started", "fix")
    write_triage(reviewed.ctx, "full", row=row(1, decision="fixed 2026-12-02 abc1234"))
    step(reviewed.workspace, "done", "fix", "1 fixed")
    assert kept(reviewed, "stop") == ["stop now: fix is done — stop after the fixes"]


def test_a_stop_after_fix_waits_for_the_comments_when_the_review_is_dropped(reviewed):
    write_record(reviewed)
    open_a_pr(reviewed)
    step(reviewed.workspace, *STOP_FIX)
    step(reviewed.workspace, "skip", "review", "no review")
    has_line(state(reviewed.workspace), "next: comments")
    assert kept(reviewed, "stop") == ["stop after: fix — stop after the fixes"]

    step(reviewed.workspace, "started", "comments")
    append(reviewed.ctx / "review/triage.md", f"\n## 2026-12-02 10:00 (round 2, pr 12)\n{TABLE}{row(1, decision='fix now')}")
    step(reviewed.workspace, "done", "comments", "1 row for fix")
    has_line(state(reviewed.workspace), "next: fix")
    assert kept(reviewed, "stop") == ["stop after: fix — stop after the fixes"]


def test_a_stop_after_fix_waits_for_a_review_when_a_later_step_is_dropped(planned):
    tick(planned, "T001", "T002", "T003")
    step(planned.workspace, *STOP_FIX)

    for name in ("outside", "finish"):
        step(planned.workspace, "skip", name, "without it")
        has_line(state(planned.workspace), "next: review")
        assert kept(planned, "stop") == ["stop after: fix — stop after the fixes"]


@pytest.mark.parametrize("name", ["review", "outside", "finish", "record"])
def test_a_stop_after_a_dropped_step_waits_for_the_place_of_the_step(planned, name):
    step(planned.workspace, "started", "build 1")
    step(planned.workspace, "stop", name, "then stop")
    step(planned.workspace, "skip", name, "not needed")
    tick(planned, "T001", "T002")
    step(planned.workspace, "done", "build 1", "green")
    assert kept(planned, "stop") == [f"stop after: {name} — then stop"]

    step(planned.workspace, "started", "build 2")
    assert kept(planned, "stop") == [f"stop after: {name} — then stop"]


def test_a_stop_after_a_new_change_waits_for_it(reviewed):
    step(reviewed.workspace, "skip", "change", "the old words, taken back")
    wish_a_change(reviewed)
    step(reviewed.workspace, "stop", "change", "then stop")
    assert kept(reviewed, "stop") == ["stop after: change — then stop"]

    run_step(reviewed, "change")
    assert kept(reviewed, "stop") == ["stop now: change is done — then stop"]


def redirects(task):
    return re.findall(r"^redirect: next is (.*?), not .*?: (.*) \(", state(task.workspace), flags=re.MULTILINE)


def ask_again(task, name):
    step(task.workspace, "next", name, "the user: once more")


@pytest.mark.parametrize("name", ["review", "fix", "outside", "comments"])
def test_the_user_names_the_step_at_work_for_one_more_run(reviewed, name):
    step(reviewed.workspace, "started", name)
    ask_again(reviewed, name)

    step(reviewed.workspace, "done", name, "x")
    assert redirects(reviewed) == [(name, "the user: once more")]
    has_line(state(reviewed.workspace), f"next: {name}")

    step(reviewed.workspace, "started", name)
    step(reviewed.workspace, "done", name, "x")
    assert redirects(reviewed) == []


@pytest.mark.parametrize("words", [("done", "fix", "2 fixed; live check: not run"), ("asks", "fix")], ids=["done", "asks"])
@pytest.mark.parametrize("early", [True, False], ids=["at work", "after the first outcome"])
def test_one_more_run_outlives_the_live_check(reviewed, early, words):
    step(reviewed.workspace, "started", "fix")
    if early:
        ask_again(reviewed, "fix")
    step(reviewed.workspace, "done", "fix", "2 fixed")
    if not early:
        ask_again(reviewed, "fix")
    (reviewed.ctx / "questions.md").write_text(GOOD)

    step(reviewed.workspace, *words)
    step(reviewed.workspace, "done", "fix", "2 fixed; live check: each step is right")

    assert redirects(reviewed) == [("fix", "the user: once more")]


@pytest.mark.parametrize("restart", [False, True], ids=["the same agent", "a new agent, which reads only the newest line"])
def test_one_more_run_waits_behind_the_outside_review(reviewed, restart):
    step(reviewed.workspace, "started", "review")
    ask_again(reviewed, "review")
    step(reviewed.workspace, "next", "outside", "the user: and the outside review")

    if restart:
        step(reviewed.workspace, "started", "review")
    step(reviewed.workspace, "done", "review", "clean")
    assert redirects(reviewed) == [("outside", "the user: and the outside review")]
    step(reviewed.workspace, "started", "outside")
    step(reviewed.workspace, "done", "outside", "clean")

    assert redirects(reviewed) == [("review", "the user: once more")]


def test_one_more_run_outlives_a_drop_of_the_outside_review(reviewed):
    step(reviewed.workspace, "started", "review")
    ask_again(reviewed, "review")
    step(reviewed.workspace, "next", "outside", "the user: and the outside review")

    step(reviewed.workspace, "skip", "outside", "the user: no, without it")
    step(reviewed.workspace, "done", "review", "clean")
    assert redirects(reviewed) == [("review", "the user: once more")]

    run_step(reviewed, "review")
    assert redirects(reviewed) == []


def test_a_review_that_waited_behind_a_dropped_outside_review_runs_one_time(reviewed):
    ask_again(reviewed, "review")
    step(reviewed.workspace, "next", "outside", "the user: and the outside review")

    step(reviewed.workspace, "skip", "outside", "the user: no, without it")
    assert redirects(reviewed) == [("review", "the user: once more")]
    step(reviewed.workspace, "done", "review", "clean")

    assert redirects(reviewed) == []


@pytest.mark.parametrize("start", [True, False], ids=["a new start", "only an outcome"])
def test_a_step_that_the_user_named_before_its_start_runs_one_time(reviewed, start):
    ask_again(reviewed, "review")
    if start:
        step(reviewed.workspace, "started", "review")

    step(reviewed.workspace, "done", "review", "clean")

    assert redirects(reviewed) == []


def test_a_stopped_step_that_starts_again_knows_the_words(reviewed):
    step(reviewed.workspace, "started", "plan")
    step(reviewed.workspace, "next", "plan", "the user: smaller phases")

    step(reviewed.workspace, "started", "plan")
    step(reviewed.workspace, "done", "plan", "smaller phases")

    assert redirects(reviewed) == []


def test_a_drop_of_the_step_at_work_ends_one_more_run(reviewed):
    step(reviewed.workspace, "started", "review")
    ask_again(reviewed, "review")

    step(reviewed.workspace, "skip", "review", "the user: no review")

    assert redirects(reviewed) == []


RUNS_WITH_NO_WORK = [
    ("plan", "back to spec: the user wants B"),
    ("review", "no round: live check: a wrong sum; new rows: r2 #1"),
    ("outside", "no outside review: live check: a wrong sum; new rows: r2 #1"),
    ("review", "make:sweep: not run; the round stays open"),
    ("comments", "make:comments-check: not run; the round stays open"),
    ("pr", "not created: the user said not now"),
    ("pr", "not updated: the user said not now — #12 https://github.com/acme/calc/pull/12"),
]


@pytest.mark.parametrize("name, outcome", RUNS_WITH_NO_WORK)
def test_the_words_for_a_step_wait_when_another_step_goes_first(reviewed, name, outcome):
    words = [f"wish: {name} — small parts", f"stop after: {name} — then stop"]
    step(reviewed.workspace, "wish", name, "small parts")
    step(reviewed.workspace, "stop", name, "then stop")
    step(reviewed.workspace, "started", name)
    step(reviewed.workspace, "agent", name, "a1")

    step(reviewed.workspace, "done", name, outcome)
    assert kept(reviewed, "wish:") + kept(reviewed, "stop") == words
    has_line(state(reviewed.workspace, env=LATIN), words[1] + GOES_ON)
    step(reviewed.workspace, "started", "spec")
    step(reviewed.workspace, "done", "spec", "B")
    assert kept(reviewed, "wish:") + kept(reviewed, "stop") == words

    step(reviewed.workspace, "started", name)
    assert kept(reviewed, "agent:") == []
    step(reviewed.workspace, "done", name, "clean")
    assert kept(reviewed, "wish:") + kept(reviewed, "stop") == [f"stop now: {name} is done — then stop"]


@pytest.mark.parametrize("late", [False, True], ids=["before the start", "at work"])
@pytest.mark.parametrize("name, outcome", RUNS_WITH_NO_WORK[1:])
def test_the_words_that_started_a_step_wait_when_the_fix_goes_first(reviewed, name, outcome, late):
    lines = [("next", name, "again, and look at the lock"), ("started", name)]
    for line in reversed(lines) if late else lines:
        step(reviewed.workspace, *line)
    write_problem(reviewed)

    step(reviewed.workspace, "done", name, outcome)

    assert kept(reviewed, "wish:") == [f"wish: {name} — again, and look at the lock"]
    has_line(state(reviewed.workspace), "next: fix")
    has_not(state(reviewed.workspace), "redirect:")


def test_a_review_of_no_change_ends_the_words_for_it(reviewed):
    step(reviewed.workspace, "wish", "review", "look at the lock")
    step(reviewed.workspace, "stop", "review", "then stop")
    step(reviewed.workspace, "started", "review")

    step(reviewed.workspace, "done", "review", "no round: nothing changed against origin/main")

    assert kept(reviewed, "wish:") + kept(reviewed, "stop") == ["stop now: review is done — then stop"]


def test_a_stop_after_none_drops_each_stop(planned):
    step(planned.workspace, "stop", "plan", "stop after the plan")
    step(planned.workspace, "stop", "review", "and after the review")
    assert sorted(kept(planned, "stop")) == [
        "stop after: plan — stop after the plan",
        "stop after: review — and after the review",
    ]

    step(planned.workspace, "stop", "none", "go on")

    assert kept(planned, "stop") == []


def ask_with_no_start(task, name):
    """A question with no start line before it, such as the one of the live check, which comes after the done line."""
    (task.ctx / "questions.md").write_text(GOOD)
    step(task.workspace, "asks", name)
    has((task.ctx / "log.md").read_text(), f"{name}: started, to ask")


@pytest.mark.parametrize("restart", [False, True], ids=["the same agent", "a new agent after the question"])
def test_a_stop_after_a_step_outlives_the_question_after_its_end(reviewed, restart):
    step(reviewed.workspace, "stop", "fix", "stop after the fixes")
    step(reviewed.workspace, "started", "fix")
    step(reviewed.workspace, "done", "fix", "2 fixed")

    ask_with_no_start(reviewed, "fix")
    assert kept(reviewed, "stop") == ["stop after: fix — stop after the fixes"]

    if restart:
        step(reviewed.workspace, "started", "fix")
    step(reviewed.workspace, "done", "fix", "2 fixed; live check: each step is right")
    assert kept(reviewed, "stop") == ["stop now: fix is done — stop after the fixes"]


def test_a_new_run_of_the_same_step_ends_the_stop(reviewed):
    step(reviewed.workspace, "stop", "fix", "stop after the fixes")
    step(reviewed.workspace, "started", "fix")
    step(reviewed.workspace, "done", "fix", "2 fixed")

    step(reviewed.workspace, "started", "fix")
    step(reviewed.workspace, "done", "fix", "one more fixed")

    assert kept(reviewed, "stop") == []


@pytest.mark.parametrize(
    "name, before, line",
    [
        ("review", [], "stop after: review"),
        (
            "review",
            [("started", "review"), ("done", "review", "clean"), ("next", "review", "the user: once more")],
            "stop now: review is done",
        ),
        ("fix", [("started", "review"), ("done", "review", "clean")], "stop now: fix did not run"),
        ("change", [("skip", "change", "no, leave it")], "stop now: change is dropped"),
    ],
    ids=["before the step", "after its end", "after a review with no finding", "after its drop"],
)
def test_a_second_stop_after_a_step_waits_for_its_next_run(reviewed, name, before, line):
    step(reviewed.workspace, "stop", name, "then stop")
    for words in before:
        step(reviewed.workspace, *words)
    assert kept(reviewed, "stop") == [f"{line} — then stop"]

    step(reviewed.workspace, "stop", name, "stop after this one")
    assert kept(reviewed, "stop") == [f"stop after: {name} — stop after this one"]

    run_step(reviewed, name)
    assert kept(reviewed, "stop") == [f"stop now: {name} is done — stop after this one"]


WORDS_FOR_FIX = ["wish: fix — no new library", "stop after: fix — stop after the fixes"]


def give_words_for_fix(task):
    step(task.workspace, "wish", "fix", "no new library")
    step(task.workspace, *STOP_FIX)


def words_for_fix(task):
    return kept(task, "wish:") + kept(task, "stop")


def fix_row(task, number, start=True):
    """One run of fix, which fixes this row of the first round."""
    if start:
        step(task.workspace, "started", "fix")
    script("review.sh", "decide", task.ctx, "fixed 2026-12-02 abc1234", "r1", str(number))
    step(task.workspace, "done", "fix", f"r1 #{number} fixed")


@pytest.fixture(params=["fix now", ""], ids=["fix now", "no decision"])
def two_findings(request, reviewed):
    write_triage(reviewed.ctx, "full", row=row(1, decision="fix now") + row(2, decision=request.param))
    return reviewed


def test_the_words_for_fix_hold_until_no_finding_is_open(two_findings):
    give_words_for_fix(two_findings)

    fix_row(two_findings, 1)
    has_line(state(two_findings.workspace), "next: fix")
    assert words_for_fix(two_findings) == WORDS_FOR_FIX

    step(two_findings.workspace, "started", "fix")
    assert words_for_fix(two_findings) == WORDS_FOR_FIX

    fix_row(two_findings, 2, start=False)
    assert words_for_fix(two_findings) == ["stop now: fix is done — stop after the fixes"]

    step(two_findings.workspace, "started", "outside")
    assert words_for_fix(two_findings) == []


@pytest.mark.parametrize("name", ["change", "proof", "review"])
def test_a_step_between_two_fixes_keeps_the_words_for_fix(two_findings, name):
    give_words_for_fix(two_findings)
    fix_row(two_findings, 1)

    run_step(two_findings, name)
    assert words_for_fix(two_findings) == WORDS_FOR_FIX

    fix_row(two_findings, 2)
    assert words_for_fix(two_findings) == ["stop now: fix is done — stop after the fixes"]


def test_words_for_fix_that_come_at_work_hold_until_no_finding_is_open(two_findings):
    step(two_findings.workspace, "started", "fix")
    give_words_for_fix(two_findings)

    fix_row(two_findings, 1, start=False)
    assert words_for_fix(two_findings) == WORDS_FOR_FIX

    fix_row(two_findings, 2)
    assert words_for_fix(two_findings) == ["stop now: fix is done — stop after the fixes"]


def end_with_a_problem(task):
    """The second outcome of a run of fix, whose live check found a problem."""
    write_problem(task)
    step(task.workspace, "done", "fix", "2 fixed; live check: a wrong sum; new rows: r2 #1")
    has_line(state(task.workspace), "next: fix")


def fix_the_problem(task):
    step(task.workspace, "started", "fix")
    script("review.sh", "decide", task.ctx, "fixed 2026-12-02 abc1234", "r2", "1")
    step(task.workspace, "done", "fix", "1 fixed")


@pytest.mark.parametrize(
    "between",
    [
        [],
        ["started, to ask", "asks"],
        ["started, to ask", "asks", "started"],
        ["started, to ask", "started"],
    ],
    ids=["the agent finds it", "the user finds it", "a new agent takes the answer", "a new agent asks"],
)
def test_a_stop_after_fix_waits_for_the_problem_of_the_live_check(reviewed, between):
    give_words_for_fix(reviewed)
    run_step(reviewed, "fix")
    for line in between:
        old_log(reviewed.ctx, "asks: fix" if line == "asks" else f"fix: {line}")

    end_with_a_problem(reviewed)
    assert words_for_fix(reviewed) == WORDS_FOR_FIX

    fix_the_problem(reviewed)
    assert words_for_fix(reviewed) == ["stop now: fix is done — stop after the fixes"]


def test_words_for_fix_after_its_first_outcome_join_the_earlier_ones(reviewed):
    give_words_for_fix(reviewed)
    run_step(reviewed, "fix")
    step(reviewed.workspace, "wish", "fix", "short names")
    ask_with_no_start(reviewed, "fix")

    end_with_a_problem(reviewed)
    assert kept(reviewed, "wish:") == ["wish: fix — no new library", "wish: fix — short names"]

    fix_the_problem(reviewed)
    assert kept(reviewed, "wish:") == []


@pytest.mark.parametrize(
    "between",
    [
        [("started", "fix")],
        [("asks", "fix"), ("started", "review"), ("started", "fix")],
        [("skip", "fix", "no fixes")],
    ],
    ids=["a new run", "a later step in place of an answer", "a drop"],
)
def test_the_words_that_a_fix_met_do_not_come_back_after(reviewed, between):
    step(reviewed.workspace, "wish", "fix", "no new library")
    run_step(reviewed, "fix")
    for words in between:
        step(reviewed.workspace, *words)

    end_with_a_problem(reviewed)

    assert kept(reviewed, "wish:") == []


def test_the_words_for_a_dropped_fix_do_not_come_back_with_its_late_outcome(reviewed):
    step(reviewed.workspace, "wish", "fix", "no new library")
    step(reviewed.workspace, "started", "fix")
    step(reviewed.workspace, "skip", "fix", "no fixes")

    end_with_a_problem(reviewed)

    assert kept(reviewed, "wish:") == []


def test_the_words_that_all_fixes_met_do_not_come_back_with_a_new_finding(reviewed):
    write_triage(reviewed.ctx, "full", row=row(1, decision="fix now"))
    give_words_for_fix(reviewed)
    fix_row(reviewed, 1)

    step(reviewed.workspace, "started", "review")
    append(reviewed.ctx / "review/triage.md", f"\n## 2026-12-02 10:00 (round 2, full)\n{TABLE}{row(1, decision='fix now')}")
    step(reviewed.workspace, "done", "review", "1 kept")

    has_line(state(reviewed.workspace), "next: fix")
    assert words_for_fix(reviewed) == []


def test_the_words_that_name_a_finding_end_with_its_fix(two_findings):
    step(two_findings.workspace, "next", "fix", "r1 #1")

    fix_row(two_findings, 1)

    assert redirects(two_findings) == words_for_fix(two_findings) == []
    has_line(state(two_findings.workspace), "next: fix")


def test_a_fix_of_an_earlier_version_ends_the_words_for_it(two_findings):
    give_words_for_fix(two_findings)
    old_log(two_findings.ctx, "fix: done — 1 fixed")

    assert words_for_fix(two_findings) == ["stop now: fix is done — stop after the fixes"]


@pytest.mark.parametrize("name, outcome", [("review", "1 kept; open rows: 1"), ("fix", "1 fixed; open rows: 0")])
def test_an_outcome_that_only_looks_like_an_open_finding_ends_the_words(reviewed, name, outcome):
    step(reviewed.workspace, "wish", name, "no new library")
    step(reviewed.workspace, "stop", name, "then stop")
    step(reviewed.workspace, "started", name)

    step(reviewed.workspace, "done", name, outcome)

    assert words_for_fix(reviewed) == [f"stop now: {name} is done — then stop"]


def test_the_end_of_a_fix_says_how_many_findings_are_open(two_findings):
    fix_row(two_findings, 1)
    assert re.search(r"^last: .* fix: done — r1 #1 fixed; open rows: 1$", state(two_findings.workspace), re.MULTILINE)

    step(two_findings.workspace, "done", "proof", "passed")
    fix_row(two_findings, 2)

    log = (two_findings.ctx / "log.md").read_text()
    assert re.findall(r"(?:proof|fix): done — (.*)", log) == ["r1 #1 fixed; open rows: 1", "passed", "r1 #2 fixed"]


def test_a_stop_after_build_outlives_the_question_after_its_end(planned):
    step(planned.workspace, "stop", "build", "stop after the code")
    tick(planned, "T001", "T002", "T003")
    step(planned.workspace, "started", "build 2")
    step(planned.workspace, "done", "build 2", "green")

    ask_with_no_start(planned, "build 2")
    assert kept(planned, "stop") == ["stop after: build — stop after the code"]
    step(planned.workspace, "done", "build 2", "green")

    assert kept(planned, "stop") == ["stop now: build is done — stop after the code"]


def test_a_question_after_the_end_of_a_step_keeps_the_stop_of_a_dropped_one(reviewed):
    step(reviewed.workspace, "stop", "outside", "stop before finish")
    step(reviewed.workspace, "started", "fix")
    step(reviewed.workspace, "done", "fix", "2 fixed")
    step(reviewed.workspace, "skip", "outside", "the user: not needed")

    ask_with_no_start(reviewed, "fix")

    assert kept(reviewed, "stop") == ["stop now: outside is dropped — stop before finish"]


def test_a_question_of_the_next_step_ends_the_stop(reviewed):
    step(reviewed.workspace, "stop", "review", "stop after the review")
    step(reviewed.workspace, "started", "review")
    step(reviewed.workspace, "done", "review", "clean")

    ask_with_no_start(reviewed, "fix")

    assert kept(reviewed, "stop") == []


def test_a_stop_after_build_waits_for_the_last_phase(planned):
    step(planned.workspace, "stop", "build", "stop after the code")
    tick(planned, "T001", "T002")
    step(planned.workspace, "done", "build 1", "green")
    assert kept(planned, "stop") == ["stop after: build — stop after the code"]

    step(planned.workspace, "started", "build 2")
    tick(planned, "T003")
    assert kept(planned, "stop") == ["stop after: build — stop after the code"]

    step(planned.workspace, "done", "build 2", "green")
    assert kept(planned, "stop") == ["stop now: build is done — stop after the code"]

    step(planned.workspace, "started", "review")
    assert kept(planned, "stop") == []


def build_all(task, number):
    tick(task, "T001", "T002", "T003", "T004")
    step(task.workspace, "started", f"build {number}")
    step(task.workspace, "done", f"build {number}", "green")


@pytest.mark.parametrize("name", ["review", "outside", "finish", "record", "pr"])
def test_a_stop_after_build_that_was_reached_does_not_come_back(planned, name):
    step(planned.workspace, "stop", "build", "stop after the code")
    build_all(planned, 2)
    step(planned.workspace, "started", name)

    plan_again(planned)
    assert kept(planned, "stop") == []

    build_all(planned, 3)
    assert kept(planned, "stop") == []


@pytest.mark.parametrize("name", ["change", "proof", "review"])
def test_a_step_between_two_phases_keeps_the_stop_after_build(planned, name):
    step(planned.workspace, "stop", "build", "stop after the code")
    tick(planned, "T001", "T002")
    step(planned.workspace, "done", "build 1", "green")
    step(planned.workspace, "started", name)
    step(planned.workspace, "done", name, "x")
    assert kept(planned, "stop") == ["stop after: build — stop after the code"]

    build_all(planned, 2)

    assert kept(planned, "stop") == ["stop now: build is done — stop after the code"]


@pytest.mark.parametrize("later", [[], ["finish"]], ids=["before the plan", "before one more step"])
def test_new_words_for_build_after_the_last_phase_hold_for_a_new_one(planned, later):
    step(planned.workspace, "stop", "build", "stop after the code")
    build_all(planned, 2)
    step(planned.workspace, "started", "review")
    step(planned.workspace, "stop", "build", "stop after the new part")
    step(planned.workspace, "wish", "build", "the new part in Go")
    for name in later:
        step(planned.workspace, "started", name)

    plan_again(planned)

    words = ["wish: build — the new part in Go", "stop after: build — stop after the new part"]
    assert kept(planned, "wish:") + kept(planned, "stop") == words
    build_all(planned, 3)
    assert kept(planned, "stop") == ["stop now: build is done — stop after the new part"]


def test_a_stop_after_build_with_no_open_phase_stays_out_of_the_state(planned):
    build_all(planned, 2)
    step(planned.workspace, "stop", "build", "stop after the code")

    run_step(planned, "review")

    assert kept(planned, "stop") == []


def wish_a_change(task):
    step(task.workspace, "wish", "change", "a shorter text of the button")


def test_a_change_in_words_comes_between_build_and_review(planned):
    tick(planned, "T001", "T002", "T003")
    has_line(state(planned.workspace), "next: review")

    wish_a_change(planned)
    has_line(state(planned.workspace), "next: change")

    step(planned.workspace, "started", "change")
    step(planned.workspace, "done", "change", "one text")
    has_line(state(planned.workspace), "next: review")
    has((planned.ctx / "state.md").read_text(), "| change | done | 1 |")


def test_a_change_that_the_user_takes_back_runs_no_step(planned):
    tick(planned, "T001", "T002", "T003")
    wish_a_change(planned)

    step(planned.workspace, "skip", "change", "no, leave it")
    has_line(state(planned.workspace), "next: review")

    wish_a_change(planned)
    has_line(state(planned.workspace), "next: change")


def test_a_change_that_the_user_stops_and_takes_back_runs_no_step(reviewed):
    wish_a_change(reviewed)
    step(reviewed.workspace, "started", "change")
    step(reviewed.workspace, "agent", "change", "a1")
    step(reviewed.workspace, "agent", "change", "none")

    step(reviewed.workspace, "skip", "change", "no, leave it")

    has_line(state(reviewed.workspace), "next: outside")
    has_not(state(reviewed.workspace), "interrupted:")


def start_change(workspace):
    step(workspace, "wish", "change", "a shorter text of the button")
    step(workspace, "started", "change")


def left_in_the_code(workspace, name="change"):
    """The lines on the code that the drop of the step prints."""
    out = step(workspace, "skip", name, "no, leave it")
    lines = lines_after(out, "The change had started, and a part of it can still be in the code:")
    assert bool(lines) == ("ask whether to take it out" in out), out
    return lines


STOPPED = ("agent", "change", "none")


@pytest.mark.parametrize(
    "since",
    [
        [STOPPED],
        [("asks", "change")],
        [STOPPED, ("started", "change"), STOPPED],
        [STOPPED, ("started", "pr-check"), ("done", "pr-check", "green")],
    ],
    ids=["stopped", "asks", "started again", "a different step ran since"],
)
def test_a_started_change_that_the_user_takes_back_names_the_files_that_it_left(reviewed, since):
    start_change(reviewed.workspace)
    append(reviewed.app / "calc.go", "// half\n")
    (reviewed.app / "кнопка.go").write_text("package calc\n")
    for verb, *words in since:
        step(reviewed.workspace, verb, *words)

    assert left_in_the_code(reviewed.workspace) == ["app:  M calc.go", "app: ?? кнопка.go"]


def test_a_started_change_that_the_user_takes_back_names_its_commit(reviewed):
    start_change(reviewed.workspace)
    wip(reviewed, CALC_WITH_SUB, "change")

    commit_line = git(reviewed.app, "log", "-1", "--no-show-signature", "--format=%h %s").strip()
    assert commit_line.endswith(" T-7: wip change")
    assert left_in_the_code(reviewed.workspace) == [f"app: {commit_line}"]


@pytest.mark.parametrize("day, named", [("2026-11-30", 0), ("2026-12-02", 1)], ids=["before its start", "before a new agent"])
def test_a_started_change_that_the_user_takes_back_names_the_commits_since_its_first_start(reviewed, day, named):
    (reviewed.app / "calc.go").write_text(CALC_WITH_SUB)
    words = ("wip", reviewed.workspace, "T-7", "change", "app", "app/calc.go")
    has(script("commit.sh", *words, env={"GIT_COMMITTER_DATE": f"{day}T10:00:00"}).stdout, "T-7: wip change")
    old_log(reviewed.ctx, "change: started")
    step(reviewed.workspace, "started", "change")

    assert len(left_in_the_code(reviewed.workspace)) == named


def test_a_started_change_that_the_user_takes_back_names_no_file_of_the_task(single):
    write_task(single / "context/T-8", OPEN_TASKS)
    start_change(single)
    append(single / "calc.go", "// half\n")
    (single / "кнопка.go").write_text("package calc\n")

    assert left_in_the_code(single) == [".:  M calc.go", ".: ?? кнопка.go"]


@pytest.mark.parametrize("name", ["svc", "мой сервис"])
def test_a_started_change_that_the_user_takes_back_names_the_files_of_each_repo(single, name):
    svc = single / name
    git(single, "clone", "-q", git(single, "remote", "get-url", "origin").strip(), svc)
    git(svc, "switch", "-q", "-c", "T-7")
    start_change(single)
    for repo in (single, svc):
        append(repo / "calc.go", "// half\n")

    assert left_in_the_code(single) == [".:  M calc.go", f"{name}:  M calc.go"]


def test_a_started_change_that_the_user_takes_back_names_a_new_folder_in_one_line(reviewed):
    start_change(reviewed.workspace)
    folder = reviewed.app / "кнопки"
    folder.mkdir()
    for name in ("one.go", "two.go"):
        (folder / name).write_text("package calc\n")

    assert left_in_the_code(reviewed.workspace) == ["app: ?? кнопки/"]


def test_a_started_change_that_the_user_takes_back_names_at_most_12_files(reviewed):
    start_change(reviewed.workspace)
    for number in range(14):
        (reviewed.app / f"new{number:02}.go").write_text("package calc\n")

    *names, last = left_in_the_code(reviewed.workspace)

    assert names == [f"app: ?? new{number:02}.go" for number in range(12)]
    assert last == "and 2 more"


@pytest.mark.parametrize(
    "before, dropped",
    [
        ([], "change"),
        ([("started", "change"), ("done", "change", "one text")], "change"),
        ([("started", "change"), ("skip", "change", "no")], "change"),
        ([("started", "change"), ("done", "change", "one text"), ("wish", "change", "a new one")], "change"),
        ([("started", "review")], "review"),
        ([("started", "change"), STOPPED], "review"),
    ],
    ids=["it did not start", "it is done", "taken back before", "a new one waits", "a different step", "review, not change"],
)
def test_a_drop_with_no_half_change_names_no_file_of_the_user(reviewed, before, dropped):
    wish_a_change(reviewed)
    append(reviewed.app / "calc.go", "// of the user\n")
    for verb, *words in before:
        step(reviewed.workspace, verb, *words)

    assert left_in_the_code(reviewed.workspace, dropped) == []


def test_a_started_change_with_nothing_in_the_code_names_nothing(reviewed):
    start_change(reviewed.workspace)

    assert left_in_the_code(reviewed.workspace) == []


@pytest.mark.parametrize("name", ["review", "outside", "record", "pr", "comments"])
def test_a_change_in_words_comes_after_a_step_that_the_user_stops_and_drops(reviewed, name):
    step(reviewed.workspace, "started", name)
    step(reviewed.workspace, "skip", name, "the user: without it")

    wish_a_change(reviewed)

    has_line(state(reviewed.workspace), "next: change")
    has_not(state(reviewed.workspace), "interrupted:")


@pytest.mark.parametrize("at_work, dropped", [("finish", "finish"), ("fix", "review")], ids=["finish", "a different step"])
def test_a_change_in_words_waits_when_the_drop_does_not_end_the_step_at_work(reviewed, at_work, dropped):
    step(reviewed.workspace, "started", at_work)
    step(reviewed.workspace, "agent", at_work, "a1")
    step(reviewed.workspace, "skip", dropped, "the user: without it")

    wish_a_change(reviewed)

    has(state(reviewed.workspace), f"interrupted: {at_work} was started")
    has_not(state(reviewed.workspace), "next: change")


def drop_at_work(task, name):
    """The user lets the step end, and wants no more of it."""
    step(task.workspace, "started", name)
    step(task.workspace, "agent", name, "a1")
    step(task.workspace, "skip", name, "the user: let it end, then no more")


@pytest.mark.parametrize(
    "name, after",
    [
        ("review", "finish"),
        ("outside", "finish"),
        ("finish", "record"),
        ("record", "pr"),
        ("comments", "none: the PR is open"),
        ("change", "outside"),
    ],
)
def test_a_dropped_step_is_at_work_until_its_agent_ends(reviewed, name, after):
    """A second chat sees that the step works, and asks before it starts the next one."""
    if name in ("finish", "record"):
        step(reviewed.workspace, "skip", "outside", "no commands")
    if name == "record":
        step(reviewed.workspace, "skip", "finish", "no squash")
        write_record(reviewed)
    if name == "comments":
        write_record(reviewed)
        open_a_pr(reviewed)

    drop_at_work(reviewed, name)

    has(state(reviewed.workspace), f"agent: {name}: a1, of ")
    has_line(state(reviewed.workspace), f"next: {after}")
    assert interrupted(reviewed) == [name]

    step(reviewed.workspace, "done", name, "x")
    has_not(state(reviewed.workspace), "agent:")
    has_line(state(reviewed.workspace), f"next: {after}")
    assert interrupted(reviewed) == []


@pytest.mark.parametrize("name", ["review", "outside", "record", "comments", "change"])
def test_a_dropped_step_ends_when_its_agent_is_stopped_after_the_drop(reviewed, name):
    drop_at_work(reviewed, name)
    wish_a_change(reviewed)
    has_not(state(reviewed.workspace), "next: change")

    stop_agent(reviewed, name)

    assert interrupted(reviewed) == []
    has_line(state(reviewed.workspace), "next: change")


def test_the_end_of_another_agent_does_not_end_the_dropped_step(reviewed):
    step(reviewed.workspace, "skip", "outside", "no commands")
    drop_at_work(reviewed, "review")

    stop_agent(reviewed, "outside")

    assert interrupted(reviewed) == ["review"]


def test_a_change_in_words_waits_for_the_end_of_a_dropped_review(reviewed):
    drop_at_work(reviewed, "review")

    wish_a_change(reviewed)
    has_line(state(reviewed.workspace), "next: finish")

    step(reviewed.workspace, "done", "review", "clean")
    has_line(state(reviewed.workspace), "next: change")


def test_a_question_ends_with_the_drop_of_its_step(reviewed):
    step(reviewed.workspace, "started", "review")
    step(reviewed.workspace, "agent", "review", "a1")
    step(reviewed.workspace, "asks", "review")

    step(reviewed.workspace, "skip", "review", "the user: no review")

    out = state(reviewed.workspace)
    has_not(out, "asks:")
    has_not(out, "interrupted:")
    has_line(out, "next: finish")


def test_a_question_after_the_drop_waits_until_its_agent_is_stopped(reviewed):
    drop_at_work(reviewed, "review")
    ask_with_no_start(reviewed, "review")
    has(state(reviewed.workspace), "asks: review waits for")
    has_line(state(reviewed.workspace), "next: review")

    stop_agent(reviewed, "review")

    has_not(state(reviewed.workspace), "asks: review waits for")
    has_line(state(reviewed.workspace), "next: finish")


def test_a_stop_after_outside_waits_for_the_end_of_a_dropped_review(reviewed):
    step(reviewed.workspace, *STOP_OUTSIDE)

    drop_at_work(reviewed, "review")
    has(state(reviewed.workspace), "stop after: outside — stop before finish")

    step(reviewed.workspace, "done", "review", "clean")
    has_line(state(reviewed.workspace), "stop now: outside did not run — stop before finish")


OPENED = [("merge",), ("rebase",), ("rebase", "--apply")]
OPENED_IDS = ["a merge", "a rebase", "a rebase with patches"]
A_LATER_STEP = ["review", "fix", "outside", "record", "pr", "pr-check", "proof", "comments", "change"]


def open_a_conflict(task, how=("merge",)):
    """A merge or a rebase that stops: another developer changed the same line."""
    move_base(task.app.parents[3] / "proj/app", "calc.go", "// base\n")
    git(task.app, "fetch", "-q", "origin", "main")
    with pytest.raises(CalledProcessError):
        git(task.app, *how, "origin/main")


def stop_finish_in_a_conflict(task, how=("merge",)):
    step(task.workspace, "started", "finish")
    open_a_conflict(task, how)


def interrupted(task):
    return re.findall(r"^interrupted: (.*?) was started at ", state(task.workspace), flags=re.MULTILINE)


@pytest.mark.parametrize("how", OPENED, ids=OPENED_IDS)
def test_a_finish_with_an_open(reviewed, how):
    """The start of a different step does not end it."""
    stop_finish_in_a_conflict(reviewed, how)
    has_line(state(reviewed.workspace), "next: finish")
    assert interrupted(reviewed) == ["finish"]
    has_not(state(reviewed.workspace), "redirect:")

    step(reviewed.workspace, "started", "pr-check")

    has_line(state(reviewed.workspace), "next: finish")
    assert sorted(interrupted(reviewed)) == ["finish", "pr-check"]


@pytest.mark.parametrize("ended", [False, True], ids=["at work", "after its end"])
@pytest.mark.parametrize("name", A_LATER_STEP)
def test_a_finish_with_an_open_merge_comes_before(reviewed, name, ended):
    stop_finish_in_a_conflict(reviewed)
    step(reviewed.workspace, "started", name)
    if ended:
        step(reviewed.workspace, "done", name, "x")

    has_line(state(reviewed.workspace), "next: finish")
    assert sorted(interrupted(reviewed)) == sorted(["finish", *([] if ended else [name])])


@pytest.mark.parametrize("ended", [False, True], ids=["at work", "after its end"])
@pytest.mark.parametrize("name", ["fix", "pr", "pr-check", "proof"])
def test_a_change_in_words_waits_for_the_open_merge_of_a_finish(reviewed, name, ended):
    stop_finish_in_a_conflict(reviewed)
    step(reviewed.workspace, "started", name)
    if ended:
        step(reviewed.workspace, "done", name, "x")

    wish_a_change(reviewed)
    has_line(state(reviewed.workspace), "next: finish")

    git(reviewed.app, "merge", "--abort")
    run_step(reviewed, "finish")
    has_line(state(reviewed.workspace), "next: change")


def test_the_state_says_when_a_finish_with_an_open_merge_started(reviewed):
    old_log(reviewed.ctx, "finish: started")
    open_a_conflict(reviewed)

    step(reviewed.workspace, "started", "pr-check")

    has(state(reviewed.workspace), "interrupted: finish was started at 2026-12-01 10:00 and logged no outcome")


def test_a_dropped_finish_with_an_open_merge_stays_next(reviewed):
    stop_finish_in_a_conflict(reviewed)
    step(reviewed.workspace, "started", "pr-check")

    step(reviewed.workspace, "skip", "finish", "the user: no squash")

    has_line(state(reviewed.workspace), "next: finish")


def test_a_finish_with_an_open_merge_comes_before_a_new_phase(reviewed):
    stop_finish_in_a_conflict(reviewed)
    append(reviewed.ctx / "tasks.md", "\n## Phase 3: R3 the text\n\n- [ ] T003 [R3] test\n")
    step(reviewed.workspace, "done", "plan", "3 phases")
    has_line(state(reviewed.workspace), "next: finish")

    step(reviewed.workspace, "started", "build 3")
    has_line(state(reviewed.workspace), "next: finish")


def test_a_finish_with_an_open_merge_comes_before_an_open_round_of_comments(reviewed):
    stop_finish_in_a_conflict(reviewed)
    step(reviewed.workspace, "started", "comments")
    (reviewed.ctx / "review/pr-12.seen.next").touch()

    has_line(state(reviewed.workspace), "next: finish")


def test_a_finish_with_an_open_merge_in_the_second_repo_stays_next(reviewed):
    git(reviewed.workspace, "init", "-q", "-b", "T-7", "a-first")
    stop_finish_in_a_conflict(reviewed)

    step(reviewed.workspace, "started", "pr-check")

    has_line(state(reviewed.workspace), "next: finish")


@pytest.mark.parametrize("words, after", [(("asks", "outside"), "outside"), (("next", "spec", "redo"), "spec"), (("next", "plan", "redo"), "plan")])
def test_a_finish_with_an_open_merge_comes_after(reviewed, words, after):
    """A step that asks, and the words that go back to a step with no change of the code."""
    stop_finish_in_a_conflict(reviewed)
    step(reviewed.workspace, "started", "outside")

    step(reviewed.workspace, *words)

    has_line(state(reviewed.workspace), f"next: {after}")


def waits_for_finish(task):
    return re.findall(r"^redirect: (.*?) comes after finish: (.*) \(", state(task.workspace), flags=re.MULTILINE)


@pytest.mark.parametrize("name", ["build 2", *A_LATER_STEP])
def test_a_named_step_waits_for_the_open_merge_of_a_finish(reviewed, name):
    stop_finish_in_a_conflict(reviewed)

    ask_again(reviewed, name)
    has_line(state(reviewed.workspace), "next: finish")
    assert waits_for_finish(reviewed) == [(name, "the user: once more")]

    git(reviewed.app, "merge", "--abort")
    step(reviewed.workspace, "done", "finish", "x")
    has_line(state(reviewed.workspace), f"next: {name}")
    assert waits_for_finish(reviewed) == []


@pytest.mark.parametrize("how", OPENED[1:], ids=OPENED_IDS[1:])
def test_a_named_step_waits_for_the_open(reviewed, how):
    stop_finish_in_a_conflict(reviewed, how)

    ask_again(reviewed, "review")

    has_line(state(reviewed.workspace), "next: finish")
    assert waits_for_finish(reviewed) == [("review", "the user: once more")]


@pytest.mark.parametrize("asking", ["finish", "outside"])
def test_a_question_comes_before_a_named_step_that_waits_for_finish(reviewed, asking):
    stop_finish_in_a_conflict(reviewed)
    step(reviewed.workspace, "started", asking)
    step(reviewed.workspace, "asks", asking)

    ask_again(reviewed, "review")

    has_line(state(reviewed.workspace), f"next: {asking}")
    assert waits_for_finish(reviewed) == [("review", "the user: once more")]


def test_the_user_names_the_finish_with_an_open_merge(reviewed):
    stop_finish_in_a_conflict(reviewed)

    ask_again(reviewed, "finish")

    has_line(state(reviewed.workspace), "next: finish")
    assert waits_for_finish(reviewed) == []


@pytest.mark.parametrize("opened", [True, False], ids=["a merge of the user", "a finish with no merge"])
def test_a_named_step_does_not_wait_for(reviewed, opened):
    if opened:
        open_a_conflict(reviewed)
    else:
        step(reviewed.workspace, "started", "finish")

    ask_again(reviewed, "review")

    has_line(state(reviewed.workspace), "next: review")
    assert redirects(reviewed) == [("review", "the user: once more")]


def test_a_finish_with_an_open_merge_comes_after_a_spec_that_starts_again(reviewed):
    stop_finish_in_a_conflict(reviewed)
    (reviewed.ctx / "spec.md").write_text("# Spec: x\n**Status**: decided\n")

    step(reviewed.workspace, "started", "spec")

    has_line(state(reviewed.workspace), "next: spec")


def test_a_stopped_finish_with_no_open_merge_ends_with_the_start_of_a_different_step(reviewed):
    stop_finish_in_a_conflict(reviewed)
    git(reviewed.app, "merge", "--abort")

    step(reviewed.workspace, "started", "pr-check")

    has_line(state(reviewed.workspace), "next: outside")
    assert interrupted(reviewed) == ["pr-check"]


@pytest.mark.parametrize("before", [[], ["finish"]], ids=["no finish", "a finish that ended"])
def test_a_merge_that_finish_did_not_open_brings_no_finish(reviewed, before):
    for name in before:
        run_step(reviewed, name)
    open_a_conflict(reviewed)

    step(reviewed.workspace, "started", "proof")

    has_not(state(reviewed.workspace), "next: finish")
    assert interrupted(reviewed) == ["proof"]


def named_next(task, name, words):
    """What the log lost with this next line."""
    return re.findall(r"^replaced: (.*?) — (.*) \(", step(task.workspace, "next", name, words), flags=re.MULTILINE)


def test_a_new_named_step_says_which_one_it_replaces(reviewed):
    step(reviewed.workspace, "started", "review")
    assert named_next(reviewed, "proof", "prove it") == []

    assert named_next(reviewed, "pr-check", "check the CI") == [("proof", "prove it")]


@pytest.mark.parametrize("ended", [False, True], ids=["at work", "after its end"])
def test_a_new_named_step_replaces_one_more_run_of_a_step(reviewed, ended):
    step(reviewed.workspace, "started", "review")
    named_next(reviewed, "review", "once more")
    if ended:
        step(reviewed.workspace, "done", "review", "clean")

    assert named_next(reviewed, "proof", "prove it") == [("review", "once more")]


def test_a_new_named_step_replaces_a_stopped_one_that_another_step_passed(reviewed):
    named_next(reviewed, "proof", "prove it")
    step(reviewed.workspace, "started", "proof")
    step(reviewed.workspace, "started", "review")

    assert named_next(reviewed, "pr-check", "check the CI") == [("proof", "prove it")]


@pytest.mark.parametrize("words", [("started", "proof"), ("asks", "proof")], ids=["works", "asks"])
def test_a_new_named_step_replaces_no_step_whose_run_has_the_words(reviewed, words):
    named_next(reviewed, "proof", "prove it")
    step(reviewed.workspace, "started", "proof")
    step(reviewed.workspace, *words)

    assert named_next(reviewed, "pr-check", "check the CI") == []


def test_a_new_named_step_replaces_no_step_that_is_done(reviewed):
    named_next(reviewed, "proof", "prove it")
    run_step(reviewed, "proof")

    assert named_next(reviewed, "pr-check", "check the CI") == []


@pytest.mark.parametrize("again, lost", [("r1 #2", [("fix", "r1 #1")]), ("r1 #1", [])], ids=["other words", "the same words"])
def test_the_same_step_named_again_replaces_only_other_words(reviewed, again, lost):
    step(reviewed.workspace, "started", "review")
    named_next(reviewed, "fix", "r1 #1")

    assert named_next(reviewed, "fix", again) == lost


OUTSIDE_TOO = ("outside", "and the outside review")


@pytest.mark.parametrize(
    "name, words, lost",
    [
        ("comments", "the comments", [OUTSIDE_TOO, ("proof", "prove it")]),
        ("proof", "prove it", [OUTSIDE_TOO]),
        ("proof", "prove the sum", [OUTSIDE_TOO, ("proof", "prove it")]),
    ],
    ids=["a different step", "the step that waits", "the step that waits, other words"],
)
def test_a_new_named_step_also_replaces_the_step_that_waits_behind_the_outside_review(reviewed, name, words, lost):
    step(reviewed.workspace, "started", "review")
    named_next(reviewed, "proof", "prove it")
    assert named_next(reviewed, *OUTSIDE_TOO) == []

    assert named_next(reviewed, name, words) == lost


@pytest.mark.parametrize("known", [True, False], ids=["the run has the words behind it", "the words came after the start"])
def test_a_new_named_step_replaces_a_review_behind_the_outside_review_only_when_no_run_has_its_words(reviewed, known):
    if not known:
        step(reviewed.workspace, "started", "review")
    named_next(reviewed, "review", "once more")
    named_next(reviewed, *OUTSIDE_TOO)
    if known:
        step(reviewed.workspace, "started", "review")

    assert named_next(reviewed, "proof", "prove it") == [OUTSIDE_TOO, *([] if known else [("review", "once more")])]


@pytest.mark.parametrize("name", ["none", "outside"])
@pytest.mark.parametrize("waits", ["proof", "outside"])
def test_words_that_the_user_takes_back_or_that_wait_are_not_replaced(reviewed, waits, name):
    step(reviewed.workspace, "started", "review")
    named_next(reviewed, waits, "first")

    assert named_next(reviewed, name, "then") == []


def test_the_state_names_the_replaced_words_until_the_next_line_of_the_log(reviewed):
    named_next(reviewed, "proof", "prove it")
    named_next(reviewed, "pr-check", "check the CI")
    has(state(reviewed.workspace), "replaced: proof — prove it (")
    has((reviewed.ctx / "state.md").read_text(), "replaced: proof — prove it (")

    step(reviewed.workspace, "note", "the user knows")

    has_not(state(reviewed.workspace), "replaced:")


NAMED = [["review"], ["outside"], ["comments"], ["review", "outside"]]
NAMED_IDS = ["review", "outside", "comments", "review waits behind outside"]


def take_back(task):
    step(task.workspace, "next", "none", "no, one review is enough")


@pytest.mark.parametrize("names", NAMED, ids=NAMED_IDS)
@pytest.mark.parametrize("found, after", [(False, "outside"), (True, "fix")], ids=["clean", "an error is found"])
def test_a_named_step_that_the_user_takes_back_does_not_run(reviewed, names, found, after):
    step(reviewed.workspace, "started", "review")
    for name in names:
        ask_again(reviewed, name)

    take_back(reviewed)
    assert redirects(reviewed) == []

    if found:
        write_triage(reviewed.ctx, "full", "full", row=row(1, verdict="high", decision="fix now"))
    step(reviewed.workspace, "done", "review", "x")
    assert redirects(reviewed) == []
    has_line(state(reviewed.workspace), f"next: {after}")


@pytest.mark.parametrize("names", [[], *NAMED], ids=["no words", *NAMED_IDS])
def test_words_on_the_next_step_that_are_taken_back_between_two_steps_do_not_count(reviewed, names):
    for name in names:
        ask_again(reviewed, name)

    take_back(reviewed)

    assert redirects(reviewed) == []
    has_line(state(reviewed.workspace), "next: outside")


def test_a_fix_at_work_runs_one_time_when_the_words_on_the_next_step_are_taken_back(reviewed):
    write_triage(reviewed.ctx, "full", row=row(1, verdict="high", decision="fix now"))
    step(reviewed.workspace, "started", "fix")
    ask_again(reviewed, "outside")
    has(state(reviewed.workspace), "redirect: next is outside, not fix: ")

    take_back(reviewed)
    write_triage(reviewed.ctx, "full", row=row(1, verdict="high", decision="fixed 2026-12-02 abc1234"))
    step(reviewed.workspace, "done", "fix", "1 fixed")

    assert redirects(reviewed) == []
    has_not(state(reviewed.workspace), "next: fix")


def test_a_step_that_the_user_names_after_the_words_were_taken_back_runs(reviewed):
    step(reviewed.workspace, "started", "review")
    ask_again(reviewed, "review")
    take_back(reviewed)

    ask_again(reviewed, "review")
    step(reviewed.workspace, "done", "review", "x")

    assert redirects(reviewed) == [("review", "the user: once more")]


@pytest.mark.parametrize("since", [[], [OUTSIDE_TOO]], ids=["at once", "after the outside review"])
@pytest.mark.parametrize("names", [["proof"], ["proof", "outside"]], ids=["one step", "a step waits behind outside"])
def test_a_new_named_step_replaces_no_words_that_the_user_took_back(reviewed, names, since):
    step(reviewed.workspace, "started", "review")
    for name in names:
        named_next(reviewed, name, "first")
    take_back(reviewed)
    for name, words in since:
        named_next(reviewed, name, words)

    assert named_next(reviewed, "pr-check", "check the CI") == since


def test_a_change_in_words_comes_after_the_pr(reviewed):
    write_record(reviewed)
    step(reviewed.workspace, "done", "pr", "created #12 https://example.test/pr/12")
    wish_a_change(reviewed)
    has_line(state(reviewed.workspace), "next: change")

    step(reviewed.workspace, "done", "change", "nothing to change")
    has_line(state(reviewed.workspace), "next: comments")


@pytest.mark.parametrize("end", ["merged", "closed"])
def test_a_change_in_words_waits_when_the_pr_ends(reviewed, end):
    """The main session asks before this change: it gets no PR any more."""
    write_record(reviewed)
    wish_a_change(reviewed)

    step(reviewed.workspace, "done", "pr", f"{end} #12")
    has_line(state(reviewed.workspace), "next: change")
    has_line(state(reviewed.workspace), f"pr: done — {end} #12")

    step(reviewed.workspace, "skip", "change", "the user: a new task")
    has_line(state(reviewed.workspace), f"next: none: the PR is {end}")


def test_a_started_change_in_words_stays_next_when_the_pr_ends(reviewed):
    write_record(reviewed)
    step(reviewed.workspace, "done", "pr", "merged #12")

    step(reviewed.workspace, "started", "change")

    has_line(state(reviewed.workspace), "next: change")


def test_a_change_in_words_with_a_commit_gives_a_review(reviewed):
    write_record(reviewed)
    wish_a_change(reviewed)
    step(reviewed.workspace, "started", "change")
    wip(reviewed, CALC_WITH_SUB, "change")

    step(reviewed.workspace, "done", "change", "one function")

    has_line(state(reviewed.workspace), "next: review")


def test_a_started_change_in_words_with_no_end_stays_next(reviewed):
    step(reviewed.workspace, "started", "change")

    has_line(state(reviewed.workspace), "next: change")


@pytest.mark.parametrize(
    "words, after",
    [
        (("asks", "outside"), "outside"),
        (("next", "record", "the user: the record first"), "record"),
    ],
    ids=["a step that asks", "the words of the user"],
)
def test_a_change_in_words_comes_after(reviewed, words, after):
    wish_a_change(reviewed)
    step(reviewed.workspace, *words)

    has_line(state(reviewed.workspace), f"next: {after}")


def test_a_change_in_words_waits_for_a_finish_at_work(reviewed):
    step(reviewed.workspace, "started", "finish")
    step(reviewed.workspace, "agent", "finish", "a1")

    wish_a_change(reviewed)
    has_line(state(reviewed.workspace), "next: finish")

    stop_agent(reviewed, "finish")
    has_line(state(reviewed.workspace), "next: change")


@pytest.mark.parametrize(
    "lines, after",
    [
        ([], "finish"),
        ([("agent", "finish", "a1"), ("agent", "finish", "none")], "finish"),
        ([("agent", "finish", "none"), ("skip", "finish", "the user: no squash")], "record"),
    ],
    ids=["a task of an earlier version", "its agent ended", "dropped"],
)
def test_a_change_in_words_comes_before_a_stopped_finish(reviewed, lines, after):
    """A commit hook refused the squash, and the change repairs what the hook found."""
    step(reviewed.workspace, "skip", "outside", "no commands")
    step(reviewed.workspace, "started", "finish")
    for verb, *words in lines:
        step(reviewed.workspace, verb, *words)

    wish_a_change(reviewed)

    has(state(reviewed.workspace), "interrupted: finish was started")
    has_line(state(reviewed.workspace), "next: change")

    run_step(reviewed, "change")
    has_line(state(reviewed.workspace), f"next: {after}")


def test_a_stopped_finish_that_the_user_named_after_the_change_stays_before_it(reviewed):
    wish_a_change(reviewed)
    ask_again(reviewed, "finish")
    step(reviewed.workspace, "started", "finish")
    stop_agent(reviewed, "finish")

    assert redirects(reviewed) == [("finish", "the user: once more")]
    has_line(state(reviewed.workspace), "next: finish")


def test_a_change_in_words_waits_for_the_open_merge_of_a_stopped_finish(reviewed):
    stop_finish_in_a_conflict(reviewed)
    stop_agent(reviewed, "finish")

    wish_a_change(reviewed)
    has_line(state(reviewed.workspace), "next: finish")

    git(reviewed.app, "merge", "--abort")
    has_line(state(reviewed.workspace), "next: change")


CREATED = "created #12 https://example.test/pr/12"


@pytest.mark.parametrize("name, pr", [("pr", None), ("pr-check", CREATED), ("proof", None)], ids=["pr", "pr-check", "proof"])
def test_a_change_in_words_comes_before_an_interrupted(reviewed, name, pr):
    """The change can repair what stopped the step, and the step holds no merge, no rebase and no open phase."""
    write_record(reviewed)
    if pr:
        step(reviewed.workspace, "done", "pr", pr)
    step(reviewed.workspace, "started", name)
    has_not(state(reviewed.workspace), "next: change")

    wish_a_change(reviewed)

    has(state(reviewed.workspace), f"interrupted: {name} was started")
    has_line(state(reviewed.workspace), "next: change")


AFTER_THE_PR = [("pr", None), ("pr-check", CREATED), ("proof", None)]


def with_record(task, pr):
    write_record(task)
    if pr:
        step(task.workspace, "done", "pr", pr)


@pytest.mark.parametrize("name, pr", [*AFTER_THE_PR, ("finish", None)], ids=["pr", "pr-check", "proof", "finish"])
def test_a_new_change_in_words_comes_before_the_named_step_that_the_user_stopped(reviewed, name, pr):
    with_record(reviewed, pr)
    ask_again(reviewed, name)
    step(reviewed.workspace, "started", name)

    wish_a_change(reviewed)

    out = state(reviewed.workspace)
    has_line(out, "next: change")
    has(out, f"redirect: {name} comes after the change: the user: once more (")

    run_step(reviewed, "change")
    assert redirects(reviewed) == [(name, "the user: once more")]
    has_line(state(reviewed.workspace), f"next: {name}")


@pytest.mark.parametrize("words", [("started", "change"), ("asks", "change")], ids=["stopped", "asks"])
@pytest.mark.parametrize("newer, after", [("change", "change"), ("proof", "proof")])
def test_a_started_change_stays_before_the_named_step_only_when_it_is_the_newer_word(reviewed, words, newer, after):
    (reviewed.ctx / "questions.md").write_text(GOOD)
    if newer == "proof":
        wish_a_change(reviewed)
    ask_again(reviewed, "proof")
    if newer == "change":
        step(reviewed.workspace, "started", "proof")
        wish_a_change(reviewed)
    step(reviewed.workspace, "started", "change")

    step(reviewed.workspace, *words)

    has_line(state(reviewed.workspace), f"next: {after}")


def test_a_new_change_in_words_comes_before_a_stopped_step_that_waited_behind_the_outside_review(reviewed):
    ask_again(reviewed, "proof")
    wish_a_change(reviewed)
    step(reviewed.workspace, "next", "outside", "the user: and the outside review")
    run_step(reviewed, "outside")
    has_line(state(reviewed.workspace), "next: proof")

    step(reviewed.workspace, "started", "proof")

    has_line(state(reviewed.workspace), "next: change")


@pytest.mark.parametrize("name, pr", AFTER_THE_PR, ids=["pr", "pr-check", "proof"])
@pytest.mark.parametrize("again", [False, True], ids=["named after the change", "named again after the change"])
def test_a_stopped_step_that_the_user_named_after_the_change_stays_first(reviewed, name, pr, again):
    with_record(reviewed, pr)
    if again:
        ask_again(reviewed, name)
        step(reviewed.workspace, "started", name)
    wish_a_change(reviewed)

    ask_again(reviewed, name)
    step(reviewed.workspace, "started", name)

    assert redirects(reviewed) == [(name, "the user: once more")]
    has_line(state(reviewed.workspace), f"next: {name}")


def test_a_stopped_step_that_waited_behind_the_outside_review_stays_before_an_older_change(reviewed):
    wish_a_change(reviewed)
    ask_again(reviewed, "proof")
    step(reviewed.workspace, "next", "outside", "the user: and the outside review")
    run_step(reviewed, "outside")

    step(reviewed.workspace, "started", "proof")

    has_line(state(reviewed.workspace), "next: proof")


def ask_first(task, name, pr=None):
    """The step asked its question, as pr-check and proof always do before their work."""
    with_record(task, pr)
    (task.ctx / "questions.md").write_text(changed("# Questions: build 2", f"# Questions: {name}"))
    step(task.workspace, "started", name)
    step(task.workspace, "agent", name, "a1")
    step(task.workspace, "asks", name)


def give_answers(task, used=True):
    write_answers(task.ctx, q1="A", q2="A", q3="A", q4="A", q5="A")
    if used:
        ask("used", task.ctx)


def stop_agent(task, name):
    step(task.workspace, "agent", name, "none")


ENDS = {
    "stopped with no answer": lambda task, name: stop_agent(task, name),
    "stopped with its answers": lambda task, name: (give_answers(task, used=False), stop_agent(task, name)),
    "stopped at work": lambda task, name: (give_answers(task), stop_agent(task, name)),
    "at work, its chat closed": lambda task, name: give_answers(task),
    "a new agent stopped before it took the answers": lambda task, name: (
        give_answers(task, used=False),
        step(task.workspace, "started", name),
        stop_agent(task, name),
    ),
}


@pytest.mark.parametrize("name, pr", AFTER_THE_PR, ids=["pr", "pr-check", "proof"])
@pytest.mark.parametrize("end", ENDS.values(), ids=ENDS)
def test_a_change_in_words_comes_before_a_step_that_waits_for_no_answer_any_more(reviewed, name, pr, end):
    ask_first(reviewed, name, pr)
    end(reviewed, name)

    wish_a_change(reviewed)

    out = state(reviewed.workspace)
    has_line(out, "next: change")
    has(out, f"interrupted: {name} was started")
    has_not(out, "waits for the user's answers")
    has_not(out, "answers:")


@pytest.mark.parametrize("name, pr", AFTER_THE_PR, ids=["pr", "pr-check", "proof"])
def test_the_named_step_that_the_user_stopped_after_its_question_comes_after_the_change(reviewed, name, pr):
    ask_again(reviewed, name)
    ask_first(reviewed, name, pr)
    ENDS["stopped at work"](reviewed, name)

    wish_a_change(reviewed)

    out = state(reviewed.workspace)
    has_line(out, "next: change")
    has(out, f"redirect: {name} comes after the change: the user: once more (")

    run_step(reviewed, "change")
    assert redirects(reviewed) == [(name, "the user: once more")]


@pytest.mark.parametrize("answered", [False, True], ids=["no answer", "answers that it did not use"])
def test_a_change_in_words_waits_for_a_step_that_waits_for_its_answer(reviewed, answered):
    ask_first(reviewed, "proof")
    if answered:
        give_answers(reviewed, used=False)

    wish_a_change(reviewed)

    has(state(reviewed.workspace), "asks: proof waits for the user's answers")
    has_line(state(reviewed.workspace), "next: proof")


def test_a_change_in_words_waits_for_a_stopped_step_that_asks_again(reviewed):
    ask_first(reviewed, "proof")
    ENDS["stopped at work"](reviewed, "proof")

    ask_first(reviewed, "proof")
    wish_a_change(reviewed)

    has_line(state(reviewed.workspace), "next: proof")


def test_the_end_of_another_agent_does_not_stop_the_step_that_asks(reviewed):
    ask_first(reviewed, "proof")
    stop_agent(reviewed, "review")

    wish_a_change(reviewed)

    has_line(state(reviewed.workspace), "next: proof")


def test_a_stopped_step_that_asked_shows_its_question_again_with_no_change_before_it(reviewed):
    ask_first(reviewed, "proof")
    stop_agent(reviewed, "proof")

    has(state(reviewed.workspace), "asks: proof waits for the user's answers")
    has_line(state(reviewed.workspace), "next: proof")


def test_a_stopped_step_that_asked_stays_before_an_older_change(reviewed):
    wish_a_change(reviewed)
    ask_again(reviewed, "proof")
    ask_first(reviewed, "proof")
    stop_agent(reviewed, "proof")

    has(state(reviewed.workspace), "asks: proof waits for the user's answers")
    assert redirects(reviewed) == [("proof", "the user: once more")]


def test_a_stopped_step_that_asked_keeps_its_question_behind_another_named_step(reviewed):
    ask_first(reviewed, "proof")
    stop_agent(reviewed, "proof")
    ask_again(reviewed, "outside")

    wish_a_change(reviewed)

    has(state(reviewed.workspace), "asks: proof waits for the user's answers")
    has_line(state(reviewed.workspace), "next: outside")


@pytest.mark.parametrize("name", ["review", "fix", "outside", "finish", "record", "comments"])
def test_a_change_in_words_waits_for_a_step_of_the_run_that_asked(reviewed, name):
    ask_first(reviewed, name)
    ENDS["stopped at work"](reviewed, name)

    wish_a_change(reviewed)

    has_line(state(reviewed.workspace), f"next: {name}")


def test_the_state_says_when_a_step_that_asked_started(reviewed):
    append(reviewed.ctx / "log.md", "- 2026-12-01 10:00 proof: started\n- 2026-12-01 10:05 asks: proof\n")
    stop_agent(reviewed, "proof")

    wish_a_change(reviewed)

    has(state(reviewed.workspace), "interrupted: proof was started at 2026-12-01 10:00 ")


@pytest.mark.parametrize(
    "named, stopped",
    [
        *[(name, name) for name in ("review", "fix", "outside", "record", "comments")],
        ("outside", "proof"),
        ("outside", "pr"),
        ("proof", None),
    ],
)
def test_a_new_change_in_words_waits_for_the_named_step(reviewed, named, stopped):
    write_record(reviewed)
    ask_again(reviewed, named)
    if stopped:
        step(reviewed.workspace, "started", stopped)

    wish_a_change(reviewed)

    assert redirects(reviewed) == [(named, "the user: once more")]
    has_line(state(reviewed.workspace), f"next: {named}")


@pytest.mark.parametrize("name", ["review", "fix", "outside", "record", "comments"])
def test_a_change_in_words_waits_for_an_interrupted(reviewed, name):
    step(reviewed.workspace, "started", name)

    wish_a_change(reviewed)

    has_not(state(reviewed.workspace), "next: change")


def test_a_change_in_words_waits_for_an_interrupted_phase(planned):
    step(planned.workspace, "started", "build 1")

    wish_a_change(planned)

    has_line(state(planned.workspace), "next: build 1")


def test_a_change_in_words_waits_for_the_plan(task):
    wish_a_change(task)
    has_line(state(task.workspace), "next: spec")

    (task.ctx / "spec.md").write_text("# Spec: x\n**Status**: checked 2026-11-19\n")
    has_line(state(task.workspace), "next: plan")


def test_a_change_in_words_waits_for_a_spec_that_starts_again(planned):
    (planned.ctx / "spec.md").write_text("# Spec: x\n**Status**: decided\n")
    wish_a_change(planned)

    has_line(state(planned.workspace), "next: spec")


def test_nothing_comes_after_a_merged_pr(reviewed):
    write_record(reviewed)
    step(reviewed.workspace, "done", "pr", "merged #12")

    has_line(state(reviewed.workspace), "next: none: the PR is merged")


def test_a_call_leaves_the_unfinished_state_file_of_another_call(planned):
    unfinished = planned.ctx / "state.md.tmp"
    unfinished.mkdir()

    step(planned.workspace, "started", "build 1")

    has((planned.ctx / "state.md").read_text(), "| build 1 | started, not finished |")
    assert not list(unfinished.iterdir())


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
    for name in ("start", "change", "proof", "pr-check"):
        has_not(out, f"| {name} |")


def test_state_md_shows_the_start_step_when_the_log_has_it(task):
    run_step(task, "start")

    has((task.ctx / "state.md").read_text(), "| start | done | 1 |")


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


def test_describe_shows_the_wishes_and_not_the_agents(reviewed):
    step(reviewed.workspace, "wish", "record", "no migration")
    step(reviewed.workspace, "agent", "record", "a1b2")

    out = script("describe.sh", reviewed.workspace, reviewed.ctx, "-", "app").stdout

    has(out, "wish: record — no migration")
    has_not(out, "agent: record")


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
