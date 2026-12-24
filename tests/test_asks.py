import pytest

from helpers import (
    ONE_PHASE,
    TABLE,
    append,
    ctx_of,
    has,
    has_line,
    has_not,
    has_row,
    preview,
    reviewed_rounds,
    script,
    state,
    step,
    write_options,
    write_task,
)

PR = "https://example.test/pr/3"


def set_status(app, status):
    (ctx_of(app) / "spec.md").write_text(f"# Spec: x\n**Status**: {status}\n")


def write_failed_check(app, kind):
    """A full round, a delta round, and a heading of this kind with one open row."""
    reviewed_rounds(app, "full", "delta")
    row = "| 1 | a.sh:1 (t) | the check | it failed | high | patch | | a.sh:1 | fix t |\n"
    append(ctx_of(app) / "review/triage.md", f"\n## 2026-12-12 12:00 (round 3, {kind})\n{TABLE}{row}")


@pytest.fixture
def recorded(built):
    """The task T-7 with one review round and its record, and with no log, as an earlier version left it."""
    reviewed_rounds(built, "full")
    (ctx_of(built) / "record.md").write_text("# T-7: record\n")
    return built


@pytest.fixture
def published(recorded):
    step(recorded, "done", "pr", f"created #3 {PR}")
    return recorded


@pytest.fixture
def commented(recorded):
    """The recorded task after a comments round on a PR that only the fetched threads name."""
    step(recorded, "done", "record", "recorded")
    (ctx_of(recorded) / "review/pr-12.threads.md").touch()
    step(recorded, "done", "comments", "round 2: pr 12")
    return recorded


@pytest.fixture
def decided(tmp_path):
    """The task T-7 with an open phase, and with a new decision that no check agent read."""
    write_task(ctx_of(tmp_path), ONE_PHASE.replace("[X]", "[ ]"))
    set_status(tmp_path, "decided, not checked")
    step(tmp_path, "started", "spec")
    return tmp_path


def test_a_waiting_step_is_next_and_not_interrupted(recorded):
    has_line(state(recorded), "next: pr")
    step(recorded, "started", "record")
    step(recorded, "asks", "record")

    out = state(recorded)

    has(out, "asks: record waits for the user's answers: context/T-7/questions.md (asked at ")
    has_line(out, "next: record")
    has_not(out, "interrupted:")


def test_a_wait_is_one_line_of_the_log(recorded):
    step(recorded, "asks", "record")

    log = (ctx_of(recorded) / "log.md").read_text()

    assert [line.endswith(" asks: record") for line in log.splitlines()].count(True) == 1, log


def test_state_md_shows_the_wait(recorded):
    step(recorded, "asks", "record")

    has((ctx_of(recorded) / "state.md").read_text(), "asks: record waits for the user's answers")


def test_a_word_that_is_no_step_cannot_wait(recorded):
    has(step(recorded, "asks", "nonsense", code=1), "not a step: nonsense")

    assert not (ctx_of(recorded) / "log.md").exists()


@pytest.mark.parametrize(
    "words",
    [
        ("note", "a note"),
        ("next", "plan", "the user: plan again"),
        ("skip", "review", "the user: no more review"),
    ],
    ids=["note", "next", "skip of another step"],
)
def test_a_line_that_is_no_answer_keeps_the_wait(recorded, words):
    step(recorded, "asks", "record")
    step(recorded, *words)

    has(state(recorded), "asks: record waits")


def test_the_words_of_the_user_win_over_the_wait(recorded):
    step(recorded, "asks", "record")
    step(recorded, "next", "plan", "the user: plan again")

    out = state(recorded)

    has(out, "redirect: next is plan, not record: the user: plan again")
    has_line(out, "next: plan")


@pytest.mark.parametrize(
    "waiting, words",
    [
        ("record", ("started", "record")),
        ("record", ("done", "record", "recorded")),
        ("record", ("started", "fix")),
        ("record", ("skip", "record", "the user: no record")),
        ("review", ("skip", "review full", "the user: no closing pass")),
    ],
    ids=["started", "done", "started of another step", "skip", "skip of review full"],
)
def test_an_answer_or_a_skip_clears_the_wait(recorded, waiting, words):
    step(recorded, "asks", waiting)
    has(state(recorded), f"asks: {waiting} waits for the user's answers")

    step(recorded, *words)

    has_not(state(recorded), "waits for the user's answers")


def test_the_next_step_comes_after_a_skip_of_the_waiting_step(recorded):
    step(recorded, "asks", "record")
    step(recorded, "skip", "record", "the user: no record")

    has_line(state(recorded), "next: pr")


@pytest.mark.parametrize("words", [("started", "record"), ("done", "record", "recorded")], ids=["started", "done"])
def test_a_step_can_wait_again(recorded, words):
    step(recorded, "asks", "record")
    step(recorded, *words)
    step(recorded, "asks", "record")

    has(state(recorded), "asks: record waits")


@pytest.mark.parametrize("name", ["plan", "fix", "record"])
def test_auto_mode_runs_a_waiting_step(recorded, name):
    write_options(recorded)
    step(recorded, "asks", name)

    out = state(recorded)

    has_line(out, f"next: {name}")
    has(out, "auto: on (")
    has_not(out, "auto: stop:")


def test_auto_mode_does_not_run_a_waiting_proof(recorded):
    write_options(recorded)
    step(recorded, "asks", "proof")

    out = state(recorded)

    has_line(out, "next: proof")
    has(out, "auto: stop: proof runs by hand; auto mode runs plan, build, review, fix, outside, finish and record")


def test_a_checked_spec_that_waits_is_next(tmp_path):
    write_task(ctx_of(tmp_path))
    set_status(tmp_path, "checked 2026-11-25")
    step(tmp_path, "started", "spec")
    step(tmp_path, "asks", "spec")

    out = state(tmp_path)

    has(out, "asks: spec waits for the user's answers")
    has_line(out, "next: spec")
    has_not(out, "interrupted:")


def test_a_decided_spec_that_waits_holds_the_plan_back(decided):
    step(decided, "asks", "spec")

    out = state(decided)

    has(out, "spec: stage 4 is done")
    has_line(out, "next: spec")


def test_an_answer_call_that_stopped_keeps_spec_next(decided):
    step(decided, "asks", "spec")
    step(decided, "started", "spec")

    out = state(decided)

    has_not(out, "waits for the user's answers")
    has_line(out, "next: spec")


def test_a_spec_waits_after_a_changed_decision(decided):
    step(decided, "next", "plan", "redo: spec.md changed")
    step(decided, "asks", "spec")

    out = state(decided)

    has(out, "asks: spec waits for the user's answers")
    has(out, "redirect: next is plan")


def test_an_answer_call_that_stopped_after_a_changed_decision_keeps_the_spec_line(decided):
    step(decided, "next", "plan", "redo: spec.md changed")
    step(decided, "asks", "spec")
    step(decided, "started", "spec")

    out = state(decided)

    has(out, "spec: stage 4 is done")
    has(out, "interrupted: spec")
    has_line(out, "next: plan")


def test_a_new_task_can_start_with_the_comments(tmp_path):
    write_task(ctx_of(tmp_path))
    step(tmp_path, "next", "comments", "the user: the PR's comments")

    out = state(tmp_path)

    has(out, "redirect: next is comments, not spec")
    has_line(out, "next: comments")


def test_spec_comes_after_the_comments_of_a_new_task(tmp_path):
    write_task(ctx_of(tmp_path))
    step(tmp_path, "next", "comments", "the user: the PR's comments")
    step(tmp_path, "started", "comments")
    step(tmp_path, "done", "comments", "2 comments analyzed")

    out = state(tmp_path)

    has_line(out, "next: spec")
    has_not(out, "redirect:")


def test_comments_come_after_the_pr_of_a_task_with_no_finish(published):
    has_line(state(published), "next: comments")


def test_a_new_record_gives_the_pr_again(published):
    step(published, "done", "record", "updated")

    has_line(state(published), "next: pr")


@pytest.mark.parametrize(
    "outcome", [f"updated #3 {PR}", f"not updated: the user said not now — #3 {PR}"], ids=["updated", "not now"]
)
def test_comments_come_after_the_offer_to_update_the_pr(published, outcome):
    step(published, "done", "record", "updated")
    step(published, "done", "pr", outcome)

    has_line(state(published), "next: comments")


def test_comments_of_fetched_threads_stay_next(commented):
    has_line(state(commented), "next: comments")


def test_a_new_record_gives_the_pr_of_the_fetched_threads(commented):
    step(commented, "done", "record", "updated")

    has_line(state(commented), "next: pr")


def test_comments_come_after_an_update_of_the_pr_of_the_fetched_threads(commented):
    step(commented, "done", "record", "updated")
    step(commented, "done", "pr", "updated #12 https://example.test/pr/12")

    has_line(state(commented), "next: comments")


def test_the_state_block_shows_a_kept_answer_about_plugins(built):
    out = state(built)
    has_line(out, "task=T-7")
    has_not(out, "plugins:")

    append(ctx_of(built) / "task.md", "- **Plugins**: pr-review-toolkit: no (2026-12-22)\n")

    has_line(state(built), "plugins: pr-review-toolkit: no (2026-12-22)")


@pytest.mark.parametrize("name", ["pr-check", "proof"])
def test_a_started_step_of_the_users_words_is_interrupted(published, name):
    has_not(step(published, "started", name), "not a step")

    has(state(published), f"interrupted: {name} was started")


@pytest.mark.parametrize("name", ["pr-check", "proof"])
def test_the_end_of_a_step_of_the_users_words_keeps_the_next_step(published, name):
    step(published, "started", name)
    step(published, "done", name, "passed")

    has_line(state(published), "next: comments")
    has((ctx_of(published) / "state.md").read_text(), f"| {name} | done |")


def test_a_waiting_proof_is_next_until_its_end(published):
    step(published, "asks", "proof")
    has_line(state(published), "next: proof")

    step(published, "done", "proof", "not run: the user said no")

    has_line(state(published), "next: comments")


def test_the_preview_of_a_proof_is_its_row_of_the_step_table(published):
    step(published, "asks", "proof")

    has_row(preview(published), "proof")


# a failed check is a row under a heading that is no review round


@pytest.mark.parametrize("kind", ["finish", "proof", "outside"])
def test_a_failed_check_is_to_fix(built, kind):
    write_failed_check(built, kind)

    has_line(state(built), "next: fix")


@pytest.mark.parametrize("kind", ["finish", "proof", "outside"])
def test_the_heading_of_a_failed_check_is_no_review_round(built, kind):
    write_failed_check(built, kind)
    script("review.sh", "decide", ctx_of(built), "leave", "r3", "1")

    has_line(state(built), "next: review full")
