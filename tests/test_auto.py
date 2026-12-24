import pytest

from helpers import ctx_of, has, has_line, has_not, reviewed_rounds, state, step, write_options, write_task

STEPS = "plan opus high, build sonnet high, review opus high, fix opus high, record opus medium"
FOUR_ROUNDS = ("full", "delta", "delta", "delta")
# the round of the comments is not a review round
SIX_ROUNDS = (*FOUR_ROUNDS, "pr 12", "delta", "delta")
OUTSIDE = (*FOUR_ROUNDS, "pr 12", "outside")


def options_of(app):
    return (ctx_of(app) / "options").read_text()


def write_high_rounds(app, *kinds, decision="leave"):
    """Finished rounds of these kinds, with a diff; the first one has a high row with the decision and a fixed row."""
    rows = (
        f"| 1 | a.sh:1 (a) | edge cases | zero is special-cased \\| odd | high | patch | {decision} | a.sh:1 | y |\n"
        "| 2 | a.sh:2 (b) | edge cases | x | medium | patch | fixed 2026-11-22 abc1234 | a.sh:2 | y |\n"
    )
    reviewed_rounds(app, *kinds, row=rows)


def has_no_auto_line(out):
    has_not(out, "\nauto:")


@pytest.fixture
def planned(tmp_path):
    """The task T-7 with a plan of one open phase, in a workspace with no repo."""
    write_task(ctx_of(tmp_path), "## Phase 1: R1 auto\n\n- [ ] T001 [R1] test\n")
    return tmp_path


@pytest.fixture
def finished(built):
    """The task T-7 after its outside review and finish, with auto mode on."""
    write_high_rounds(built, *FOUR_ROUNDS, "full", "outside")
    write_options(built)
    step(built, "done", "finish", "squashed, nothing to rebase")
    return built


def test_auto_false_gives_the_state_block_of_a_task_with_no_options(planned):
    by_hand = state(planned)
    write_options(planned, auto="false")

    has_line(by_hand, "next: build 1")
    has_no_auto_line(by_hand)
    assert state(planned) == by_hand


@pytest.mark.parametrize(
    "values, line",
    [
        ({}, f"auto: on ({STEPS}, review rounds 4)"),
        (
            {
                "plan": "haiku low",
                "build": "fable xhigh",
                "review": "opus max",
                "fix": "sonnet medium",
                "record": "opus high",
            },
            "auto: on (plan haiku low, build fable xhigh, review opus max, fix sonnet medium, record opus high, "
            "review rounds 4)",
        ),
        (
            {"build": "opus high", "review": "opus xhigh", "fix": "opus xhigh"},
            "auto: on (plan opus high, build opus high, review opus xhigh, fix opus xhigh, record opus medium, "
            "review rounds 4)",
        ),
        ({"decide": "recommendation"}, f"auto: on ({STEPS}, review rounds 4, decide recommendation)"),
        ({"decide": "ask"}, f"auto: on ({STEPS}, review rounds 4)"),
    ],
    ids=["light set", "each model and effort", "heavy set", "decide recommendation", "decide ask"],
)
def test_the_auto_line_shows_the_valid_options(planned, values, line):
    write_options(planned, **values)

    out = state(planned)

    has_line(out, line)
    has_line(out, "next: build 1")
    has_not(out, "auto: stop:")


@pytest.mark.parametrize(
    "values, stop",
    [
        ({"plan": "gpt high"}, "auto: stop: options has a bad value: plan model gpt"),
        ({"build": "sonnet huge"}, "auto: stop: options has a bad value: build effort huge"),
        ({"fix": None}, "auto: stop: options has a bad value: fix model none"),
        ({"decide": "maybe"}, "auto: stop: options has a bad value: decide maybe"),
    ],
    ids=["model", "effort", "missing step", "decide"],
)
def test_a_bad_value_stops_auto_mode(planned, values, stop):
    write_options(planned, **values)

    has(state(planned), stop)


@pytest.mark.parametrize(
    "limit, shown",
    [("abc", "abc"), ("-1", "-1"), ("100", "100"), ("", "none"), (None, "none")],
    ids=["word", "negative", "100", "empty", "missing"],
)
def test_a_bad_limit_stops_auto_mode_and_does_not_ask(built, limit, shown):
    write_high_rounds(built, *FOUR_ROUNDS)
    write_options(built, review_rounds=limit)

    # a variable of the user's shell must not make the limit valid
    out = state(built, env={"valid": "1"})

    stop = "auto: stop: options has a bad value: review_rounds"
    has_line(out, f"{stop} {shown}; review_rounds is a whole number from 0 to 99")
    has_line(out, f"auto: on ({STEPS}, review rounds {shown})")
    has_not(out, "auto: ask:")


def test_auto_mode_runs_plan(planned):
    (ctx_of(planned) / "plan.md").unlink()
    write_options(planned)

    out = state(planned)

    has_line(out, f"auto: on ({STEPS}, review rounds 4)")
    has_line(out, "next: plan")
    has_not(out, "auto: stop:")


def test_auto_mode_does_not_run_spec(planned):
    (ctx_of(planned) / "spec.md").write_text("# Spec: x\n**Status**: options: waiting for the user's answers\n")
    write_options(planned)

    has(state(planned), "auto: stop: spec runs by hand")


def test_auto_mode_runs_fix(built):
    write_high_rounds(built, "full", "delta", "delta", decision="fix now")
    write_options(built)

    out = state(built)

    has_line(out, "next: fix")
    has_line(out, f"auto: on ({STEPS}, review rounds 4)")
    has_not(out, "auto: stop:")


def test_auto_mode_runs_finish_and_does_not_ask(built):
    write_high_rounds(built, *FOUR_ROUNDS, "full", "outside")
    write_options(built)

    out = state(built)

    has_line(out, "next: finish")
    has_line(out, f"auto: on ({STEPS}, review rounds 4)")
    has_not(out, "auto: stop:")
    has_not(out, "auto: ask:")


def test_auto_mode_runs_record_and_does_not_ask(finished):
    out = state(finished)

    has_line(out, "next: record")
    has_line(out, f"auto: on ({STEPS}, review rounds 4)")
    has_not(out, "auto: stop:")
    has_not(out, "auto: ask:")


def test_auto_mode_does_not_run_pr(finished):
    step(finished, "skip", "record", "the user: no record")
    write_options(finished)

    has(state(finished), "auto: stop: pr runs by hand")


def test_a_merged_pr_does_not_stop_auto_mode(finished):
    step(finished, "skip", "record", "the user: no record")
    step(finished, "done", "pr", "merged #12")
    write_options(finished)

    out = state(finished)

    has_line(out, "next: none: the PR is merged")
    has_line(out, f"auto: on ({STEPS}, review rounds 4)")
    has_not(out, "auto: stop:")


def test_a_limit_of_0_asks_before_the_first_round(built):
    write_options(built, review_rounds="0")

    out = state(built)

    has_line(out, "next: review")
    has(out, "auto: ask: 0 review rounds ran, and auto mode runs 0 without a question")


@pytest.mark.parametrize("limit, rounds", [("4", 3), ("6", 4), ("6", 5), ("07", 4), ("09", 8), ("99", 4)])
def test_auto_mode_does_not_ask_below_the_limit(built, limit, rounds):
    write_high_rounds(built, "full", *["delta"] * (rounds - 1))
    write_options(built, review_rounds=limit)

    out = state(built)

    has_line(out, "next: review full")
    has_line(out, f"auto: on ({STEPS}, review rounds {limit})")
    has_not(out, "auto: stop:")
    has_not(out, "auto: ask:")


@pytest.mark.parametrize(
    "limit, rounds, ask",
    [
        ("3", 3, "auto: ask: 3 review rounds ran, and auto mode runs 3 without a question"),
        ("4", 4, "auto: ask: 4 review rounds ran, and auto mode runs 4 without a question"),
        ("6", 7, "auto: ask: 7 review rounds ran, and auto mode runs 6 without a question"),
        ("08", 8, "auto: ask: 8 review rounds ran, and auto mode runs 08 without a question"),
    ],
)
def test_auto_mode_asks_from_the_limit_on(built, limit, rounds, ask):
    write_high_rounds(built, "full", *["delta"] * (rounds - 1))
    write_options(built, review_rounds=limit)

    out = state(built)

    has_line(out, "next: review full")
    has(out, ask)


def test_the_question_lists_the_review_rounds_and_not_the_comments(built):
    write_high_rounds(built, *SIX_ROUNDS)
    write_options(built, review_rounds="6")

    out = state(built)

    has(out, "auto: ask: 6 review rounds ran, and auto mode runs 6 without a question")
    has_line(out, "  round 1, full: high 1, medium 1, low 0")
    has_line(out, "  round 4, delta: high 0, medium 0, low 0")
    has_line(out, "  round 7, delta: high 0, medium 0, low 0")
    has_not(out, "round 5, pr 12")


def test_auto_mode_asks_before_a_review_with_no_diff(built):
    write_high_rounds(built, *FOUR_ROUNDS)
    (ctx_of(built) / "review/ROOT.diff").unlink()
    write_options(built)

    out = state(built)

    has_line(out, "next: review")
    has(out, "auto: ask: 4 review rounds ran")
    has_not(out, "auto: stop:")


@pytest.mark.parametrize("limit, kinds", [("4", FOUR_ROUNDS), ("0", FOUR_ROUNDS), ("6", SIX_ROUNDS)])
def test_a_started_round_does_not_ask(built, limit, kinds):
    write_high_rounds(built, *kinds)
    (ctx_of(built) / "review/ROOT.reviewed.next").touch()
    write_options(built, review_rounds=limit)

    out = state(built)

    has_line(out, "next: review")
    has_line(out, f"auto: on ({STEPS}, review rounds {limit})")
    has_not(out, "auto: ask:")


@pytest.mark.parametrize("later_rounds", [0, 3])
def test_the_count_starts_again_after_the_outside_review(built, later_rounds):
    write_high_rounds(built, *OUTSIDE, *["delta"] * later_rounds)
    (ctx_of(built) / "review/ROOT.diff").unlink()
    write_options(built)

    out = state(built)

    has_line(out, "next: review")
    has_line(out, f"auto: on ({STEPS}, review rounds 4)")
    has_not(out, "auto: ask:")


@pytest.mark.parametrize(
    "limit, later_rounds, ask",
    [
        (
            "0",
            0,
            "auto: ask: 0 review rounds ran after the outside review, and auto mode runs 0 without a question",
        ),
        (
            "4",
            4,
            "auto: ask: 4 review rounds ran after the outside review, and auto mode runs 4 without a question",
        ),
    ],
)
def test_auto_mode_asks_at_the_limit_after_the_outside_review(built, limit, later_rounds, ask):
    write_high_rounds(built, *OUTSIDE, *["delta"] * later_rounds)
    (ctx_of(built) / "review/ROOT.diff").unlink()
    write_options(built, review_rounds=limit)

    out = state(built)

    has(out, ask)
    has_line(out, "  round 6, outside: high 0, medium 0, low 0")


@pytest.mark.parametrize("limit", ["4", "0"])
def test_auto_false_does_not_ask_at_the_limit(built, limit):
    write_high_rounds(built, *FOUR_ROUNDS)
    write_options(built, auto="false", review_rounds=limit)

    out = state(built)

    has_line(out, "next: review full")
    has_no_auto_line(out)


@pytest.mark.parametrize(
    "words",
    [
        ("done", "build 1", "phase 1 built"),
        ("next", "record", "the user: record now"),
        ("skip", "review", "the user: no more review"),
    ],
    ids=lambda words: " ".join(words[:2]),
)
def test_a_step_before_the_end_of_record_keeps_auto_mode_on(built, words):
    write_options(built)
    before = options_of(built)

    step(built, *words)

    has((ctx_of(built) / "log.md").read_text(), words[2])
    assert options_of(built) == before


def test_the_end_of_record_turns_auto_mode_off_and_keeps_the_other_options(built):
    write_options(built, review_rounds="6")
    before = options_of(built)

    step(built, "done", "record", "record written")

    assert options_of(built) == before.replace("auto: true", "auto: false")
    out = state(built)
    has(out, "record: done — record written")
    has_no_auto_line(out)


def test_a_skip_of_record_turns_auto_mode_off(finished):
    before = options_of(finished)

    step(finished, "skip", "record", "the user: no record")

    assert options_of(finished) == before.replace("auto: true", "auto: false")
    out = state(finished)
    has_line(out, "next: pr")
    has_no_auto_line(out)


def test_the_end_of_record_changes_no_options_of_auto_false(built):
    write_options(built, auto="false")
    before = options_of(built)

    step(built, "done", "record", "record written")

    has(state(built), "record: done — record written")
    assert options_of(built) == before


def test_the_end_of_record_makes_no_options_file(built):
    step(built, "done", "record", "record written")

    has(state(built), "record: done — record written")
    assert not (ctx_of(built) / "options").exists()
