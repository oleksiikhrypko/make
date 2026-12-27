from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from helpers import (
    append,
    commit,
    ctx_of,
    has,
    has_line,
    has_not,
    links_to,
    review,
    reviewed_rounds,
    row,
    script,
    state,
    step,
    write_options,
    write_rounds,
    write_task,
)

STEPS = "plan opus high, build sonnet high, review opus high, fix opus high, record opus medium"
SETTINGS = f"settings: spec opus max, {STEPS}, review rounds 4"
NO_VALUES = "plan none, build none, review none, fix none, record none, review_rounds none"
DEADLINE = "2099-01-01 08:00"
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


@pytest.fixture
def planned(tmp_path):
    """The task T-7 with a plan of one open phase, in a workspace with no repo."""
    write_task(ctx_of(tmp_path), "## Phase 1: R1 auto\n\n- [ ] T001 [R1] test\n")
    return tmp_path


@pytest.fixture
def finished(built):
    """The task T-7 after its outside review and finish, with its settings."""
    at_record(built)
    write_options(built)
    return built


def test_auto_false_asks_again_and_shows_the_old_values(built):
    write_high_rounds(built, *FOUR_ROUNDS)
    write_options(built, auto="false", decide="recommendation")

    out = state(built)

    has_line(out, f"{SETTINGS}, decide recommendation")
    has_line(out, f"settings: ask before the run: {STEPS}, review_rounds 4")
    has_line(out, "who answers: the user")
    has_not(out, "limit:")


@pytest.mark.parametrize(
    "values, line",
    [
        ({}, SETTINGS),
        (
            {
                "plan": "haiku low",
                "build": "fable xhigh",
                "review": "opus max",
                "fix": "sonnet medium",
                "record": "opus high",
            },
            "settings: spec opus max, plan haiku low, build fable xhigh, review opus max, fix sonnet medium, "
            "record opus high, review rounds 4",
        ),
        (
            {"build": "opus high", "review": "opus xhigh", "fix": "opus xhigh"},
            "settings: spec opus max, plan opus high, build opus high, review opus xhigh, fix opus xhigh, "
            "record opus medium, review rounds 4",
        ),
        ({"decide": "recommendation"}, f"{SETTINGS}, decide recommendation"),
        ({"decide": "ask"}, SETTINGS),
        ({"decide": "ask", "deadline": "2099-01-01 08:00"}, f"{SETTINGS}, deadline 2099-01-01 08:00"),
        (
            {"decide": "ask", "deadline": "2020-01-01 08:00"},
            f"{SETTINGS}, decide recommendation, the deadline 2020-01-01 08:00 is over",
        ),
        ({"deadline": "2099-01-01 08:00:30"}, f"{SETTINGS}, deadline 2099-01-01 08:00:30"),
        ({"decide": "recommendation", "deadline": "2099-01-01 08:00"}, f"{SETTINGS}, decide recommendation"),
        ({"auto": "true"}, SETTINGS),
        ({"spec": None}, f"settings: spec none, {STEPS}, review rounds 4"),
    ],
    ids=[
        "light set",
        "each model and effort",
        "heavy set",
        "decide recommendation",
        "decide ask",
        "a deadline ahead",
        "a deadline that is over",
        "a deadline with seconds",
        "decide recommendation and a deadline",
        "a file of an earlier version",
        "no value of spec",
    ],
)
def test_the_settings_line_shows_the_values(planned, values, line):
    write_options(planned, **values)

    out = state(planned)

    has_line(out, line)
    has_line(out, "next: build 1")
    has_not(out, "settings: ask")


@pytest.mark.parametrize("zone", ["Asia/Tokyo", "America/Los_Angeles"])
@pytest.mark.parametrize(
    "minutes, flag",
    [
        (-30, "decide recommendation, the deadline {deadline} is over"),
        (0, "decide recommendation, the deadline {deadline} is over"),
        (30, "deadline {deadline}"),
    ],
    ids=["over", "this minute", "ahead"],
)
def test_a_deadline_of_today_is_over_by_the_clock_of_the_user(planned, zone, minutes, flag):
    """The session wakes in the minute of the deadline, and the State block must say the same."""
    deadline = f"{datetime.now(ZoneInfo(zone)) + timedelta(minutes=minutes):%Y-%m-%d %H:%M}"
    write_options(planned, deadline=deadline)

    out = state(planned, env={"TZ": zone})

    has_line(out, f"{SETTINGS}, {flag.format(deadline=deadline)}")


@pytest.mark.parametrize(
    "values, asked",
    [
        ({"plan": "gpt high"}, "plan gpt high"),
        ({"build": "sonnet huge"}, "build sonnet huge"),
        ({"review": "opus maximum"}, "review opus maximum"),
        ({"fix": None}, "fix none"),
        ({"decide": "maybe"}, "decide maybe"),
        ({"deadline": "25:00"}, "deadline 25:00"),
        ({"deadline": "2026-13-01 08:00"}, "deadline 2026-13-01 08:00"),
        ({"deadline": "08:00"}, "deadline 08:00"),
        (
            {"review": "opus", "record": "haiku max high", "decide": "maybe"},
            "review opus, record haiku max high, decide maybe",
        ),
        (dict.fromkeys(["plan", "build", "review", "fix", "record", "review_rounds"]), NO_VALUES),
        (None, NO_VALUES),
    ],
    ids=[
        "model",
        "effort",
        "a word that is almost an effort",
        "missing step",
        "decide",
        "deadline hour",
        "deadline month",
        "deadline with no date",
        "three values",
        "only the line of spec",
        "no options",
    ],
)
def test_a_missing_or_bad_value_is_asked(planned, values, asked):
    if values is not None:
        write_options(planned, **values)

    out = state(planned)

    has_line(out, f"settings: ask before the run: {asked}")
    has_not(out, "settings: ask before spec")


@pytest.fixture
def unspecified(tmp_path):
    """The task T-7 with no spec.md."""
    write_task(ctx_of(tmp_path))
    return tmp_path


@pytest.mark.parametrize(
    "values, asked",
    [({"spec": None}, "none"), ({"spec": "opus maximum"}, "opus maximum"), (None, "none")],
    ids=["no line of spec", "bad", "no options"],
)
def test_the_value_of_spec_is_asked_before_spec(unspecified, values, asked):
    if values is not None:
        write_options(unspecified, **values)

    out = state(unspecified)

    has_line(out, f"settings: ask before spec: spec {asked}")
    assert ("settings: spec" in out) == ("who answers:" in out) == (values is not None)


def test_a_value_of_spec_is_not_asked_before_spec(unspecified):
    write_options(unspecified)

    out = state(unspecified)

    has_line(out, "next: spec")
    has_not(out, "settings: ask")


def test_the_value_of_spec_is_asked_before_spec_runs_again(planned):
    write_options(planned, spec=None)
    step(planned, "next", "spec", "the user: a new decision")

    has_line(state(planned), "settings: ask before spec: spec none")


@pytest.mark.parametrize("ahead", [timedelta(minutes=-1), timedelta(hours=2)], ids=["a minute ago", "in two hours"])
def test_the_deadline_is_the_next_time_of_the_clock(planned, ahead):
    write_options(planned, deadline="2020-01-01 08:00")
    before = options_of(planned)
    clock = f"{datetime.now() + ahead:%H:%M}"

    now = datetime.now()
    step(planned, "deadline", clock)

    [deadline] = [line for line in options_of(planned).splitlines() if line.startswith("deadline: ")]
    when = datetime.strptime(deadline, "deadline: %Y-%m-%d %H:%M")
    assert f"{when:%H:%M}" == clock
    assert now < when <= now + timedelta(days=1, minutes=1)
    assert options_of(planned) == before.replace("deadline: 2020-01-01 08:00", deadline)


def test_a_deadline_gives_the_questions_to_the_user_until_that_time(built):
    at_build(built)
    write_options(built, **RECOMMENDATION)
    has_line(state(built), "who answers: recommendation")

    step(built, "deadline", f"{datetime.now() + timedelta(hours=2):%H:%M}")

    [deadline] = [line for line in options_of(built).splitlines() if line.startswith("deadline: ")]
    has_line(state(built), f"who answers: the user until {deadline.removeprefix('deadline: ')}, then recommendation")


@pytest.mark.parametrize(
    "last",
    ["decide: ask", "decide: recommendation", "review_rounds: 4", "deadline: 2020-01-01 08:00"],
    ids=["ask", "recommendation", "a different value", "an old deadline"],
)
def test_a_deadline_counts_when_the_last_line_of_the_options_has_no_newline(built, last):
    at_build(built)
    write_options(built)
    path = ctx_of(built) / "options"
    path.write_text(options_of(built).replace(f"{last}\n", "") + last)

    step(built, "deadline", f"{datetime.now() + timedelta(hours=2):%H:%M}")

    [deadline] = [line for line in options_of(built).splitlines() if line.startswith("deadline: ")]
    has_line(state(built), f"who answers: the user until {deadline.removeprefix('deadline: ')}, then recommendation")
    has_not(state(built), "settings: ask")


def no_python(folder):
    return {"PATH": str(links_to(folder / "bin", "bash", "dirname", "date", "sed", "head", "cat"))}


@pytest.mark.parametrize(
    "clock, env, problem",
    [
        ("25:00", None, "not a time: 25:00"),
        ("8", None, "not a time: 8"),
        ("08:00", no_python, "no python3"),
    ],
    ids=["25:00", "8", "no python3"],
)
def test_a_deadline_that_step_cannot_set_changes_nothing(planned, clock, env, problem):
    write_options(planned, deadline="2099-01-01 08:00")
    before = options_of(planned)

    out = script("step.sh", "deadline", ctx_of(planned), clock, env=env and env(planned), code=1).stdout

    has(out, problem)
    assert options_of(planned) == before


def test_a_deadline_with_no_options_makes_no_file(planned):
    before = sorted(ctx_of(planned).iterdir())

    has(step(planned, "deadline", "08:00", code=1), f"no options in {ctx_of(planned)}")

    assert sorted(ctx_of(planned).iterdir()) == before


@pytest.mark.parametrize(
    "limit, shown",
    [("abc", "abc"), ("-1", "-1"), ("100", "100"), ("", "none"), (None, "none")],
    ids=["word", "negative", "100", "empty", "missing"],
)
def test_a_bad_limit_is_asked_and_is_no_limit(built, limit, shown):
    write_high_rounds(built, *FOUR_ROUNDS)
    write_options(built, review_rounds=limit)

    # a variable of the user's shell must not make the limit valid
    out = state(built, env={"valid": "1"})

    has_line(out, f"settings: ask before the run: review_rounds {shown}")
    has_line(out, f"settings: spec opus max, {STEPS}, review rounds {shown}")
    has_not(out, "limit:")


def at_spec(app):
    (ctx_of(app) / "spec.md").write_text("# Spec: x\n**Status**: options: waiting for the user's answers\n")


def at_plan(app):
    (ctx_of(app) / "plan.md").unlink()


def at_build(app):
    append(ctx_of(app) / "tasks.md", "\n## Phase 2: R2 x\n\n- [ ] T002 [R2] test\n")


def at_review(app):
    """The review is next in a task with each phase done."""


def at_fix(app):
    write_high_rounds(app, "full", "delta", "delta", decision="fix now")


def at_outside(app):
    write_high_rounds(app, "full")


def at_finish(app):
    write_high_rounds(app, *FOUR_ROUNDS, "full", "outside")


def at_record(app):
    at_finish(app)
    step(app, "done", "finish", "squashed, nothing to rebase")


def at_pr(app):
    at_record(app)
    step(app, "skip", "record", "the user: no record")


def at_comments(app):
    at_pr(app)
    step(app, "done", "pr", "created #12 https://example.com/pull/12")


def at_merged(app):
    at_pr(app)
    step(app, "done", "pr", "merged #12")


def redirected(name):
    def at_step(app):
        step(app, "next", name, "the user: now")

    return at_step


RECOMMENDATION = {"decide": "recommendation"}
AHEAD = {"deadline": DEADLINE}


@pytest.mark.parametrize(
    "place, following, values, who",
    [
        (at_plan, "plan", RECOMMENDATION, "recommendation"),
        (at_build, "build 2", RECOMMENDATION, "recommendation"),
        (at_review, "review", RECOMMENDATION, "recommendation"),
        (at_fix, "fix", RECOMMENDATION, "recommendation"),
        (at_outside, "outside", RECOMMENDATION, "recommendation"),
        (at_finish, "finish", RECOMMENDATION, "recommendation"),
        (at_record, "record", RECOMMENDATION, "recommendation"),
        (at_spec, "spec", RECOMMENDATION, "the user"),
        (at_pr, "pr", RECOMMENDATION, "the user"),
        (at_comments, "comments", RECOMMENDATION, "the user"),
        (at_merged, "none: the PR is merged", RECOMMENDATION, "the user"),
        (redirected("proof"), "proof", RECOMMENDATION, "the user"),
        (redirected("pr-check"), "pr-check", RECOMMENDATION, "the user"),
        (redirected("start"), "start", RECOMMENDATION, "the user"),
        (redirected("change"), "change", RECOMMENDATION, "the user"),
        (at_build, "build 2", {}, "the user"),
        (at_build, "build 2", AHEAD, "the user until 2099-01-01 08:00, then recommendation"),
        (at_build, "build 2", {"deadline": "2020-01-01 08:00"}, "recommendation"),
        (at_spec, "spec", AHEAD, "the user"),
        (at_build, "build 2", {**RECOMMENDATION, "review": "opus maximum"}, "the user"),
        (at_build, "build 2", {**AHEAD, "fix": None}, "the user"),
    ],
)
def test_who_answers_a_step(built, place, following, values, who):
    place(built)
    write_options(built, **values)

    out = state(built)

    has_line(out, f"next: {following}")
    has_line(out, f"who answers: {who}")
    has_not(out, "limit:")


def test_a_limit_of_0_asks_before_the_first_round(built):
    write_options(built, review_rounds="0")

    out = state(built)

    has_line(out, "next: review")
    has(out, "limit: 0 review rounds ran, and the settings allow 0 without a question")


@pytest.mark.parametrize("limit, rounds", [("4", 3), ("6", 4), ("6", 5), ("07", 4), ("09", 8), ("99", 4)])
def test_no_question_comes_below_the_limit(built, limit, rounds):
    write_high_rounds(built, "full", *["delta"] * (rounds - 1))
    write_options(built, review_rounds=limit)

    out = state(built)

    has_line(out, "next: review")
    has_line(out, f"settings: spec opus max, {STEPS}, review rounds {limit}")
    has_not(out, "settings: ask")
    has_not(out, "limit:")


@pytest.mark.parametrize(
    "limit, rounds, ask",
    [
        ("3", 3, "limit: 3 review rounds ran, and the settings allow 3 without a question"),
        ("4", 4, "limit: 4 review rounds ran, and the settings allow 4 without a question"),
        ("6", 7, "limit: 7 review rounds ran, and the settings allow 6 without a question"),
        ("08", 8, "limit: 8 review rounds ran, and the settings allow 08 without a question"),
    ],
)
def test_a_question_comes_from_the_limit_on(built, limit, rounds, ask):
    write_high_rounds(built, "full", *["delta"] * (rounds - 1))
    write_options(built, review_rounds=limit)

    out = state(built)

    has_line(out, "next: review")
    has(out, ask)


def test_the_limit_asks_also_after_record(reviewed):
    app = reviewed.workspace
    write_rounds(reviewed.ctx, {"round 1, full": [], "round 2, full": []})
    (reviewed.ctx / "record.md").write_text("# T-7: record\n")
    write_options(app, review_rounds="2")
    step(app, "done", "record", "record written")
    commit(reviewed.app, "calc.go", "// a change after record\n", "T-7: more")

    out = state(app)

    has_line(out, "next: review")
    has(out, "limit: 2 review rounds ran, and the settings allow 2 without a question; ask the user before one more")


NORMAL = row(1, run="normal: a ride at noon")
RARE = row(1, run="rare: a ride of zero km")
OLD = row(1, verdict="high", route="defer", run="normal: a ride at noon")
BEFORE_THE_FIXES = "ask the user before the fixes: fix and one more round, or stop"


@pytest.mark.parametrize("decide", ["ask", "recommendation"])
@pytest.mark.parametrize(
    "limit, rounds, ran",
    [
        ("2", {"round 1, full": [], "round 2, full": [NORMAL]}, "2 review rounds ran, and the settings allow 2"),
        (
            "0",
            {"round 1, full": [], "round 2, outside": [NORMAL]},
            "0 review rounds ran after the outside review, and the settings allow 0",
        ),
    ],
    ids=["review", "outside"],
)
def test_the_limit_asks_before_the_fixes(built, limit, rounds, ran, decide):
    write_rounds(ctx_of(built), rounds)
    write_options(built, review_rounds=limit, decide=decide)

    out = state(built)

    has_line(out, "next: fix")
    has_line(out, f"limit: {ran} without a question; {BEFORE_THE_FIXES}")
    has_line(out, f"  {list(rounds)[1]}: high 0, medium 1, low 0")


@pytest.mark.parametrize(
    "limit, rounds, decision",
    [
        ("2", {"round 1, full": [], "round 2, full": [RARE]}, None),
        ("2", {"round 1, full": [], "round 2, full": [OLD]}, None),
        ("3", {"round 1, full": [], "round 2, full": [NORMAL]}, None),
        ("2", {"round 1, full": [], "round 2, full": [NORMAL]}, "fix"),
        ("1", {"round 1, full": [NORMAL]}, None),
    ],
    ids=["the advice is stop", "an old defect", "below the limit", "decided", "the first review"],
)
def test_no_question_comes_before_the_fixes(built, limit, rounds, decision):
    write_rounds(ctx_of(built), rounds)
    write_options(built, review_rounds=limit)
    if decision:
        review(built, "settle", decision)

    out = state(built)

    has_line(out, "next: fix")
    has_not(out, "limit:")


def test_the_limit_asks_for_no_round_after_a_dropped_review(built):
    write_rounds(ctx_of(built), {"round 1, full": [], "round 2, full": [NORMAL]})
    write_options(built, review_rounds="2")
    has(state(built), BEFORE_THE_FIXES)

    step(built, "skip", "review", "the user: no more review")

    out = state(built)
    has_line(out, "next: fix")
    has(out, "advice: fix: ")
    has_not(out, "limit:")


@pytest.mark.parametrize(
    "limit, kind, decision, asks",
    [
        ("2", "full", "fix", False),
        ("0", "full", "fix", False),
        ("0", "outside", "fix", False),
        ("2", "full", "stop", True),
    ],
)
def test_a_decision_to_fix_needs_no_second_question(reviewed, limit, kind, decision, asks):
    app = reviewed.workspace
    write_rounds(reviewed.ctx, {"round 1, full": [], f"round 2, {kind}": [NORMAL]})
    write_options(app, review_rounds=limit)
    review(app, "settle", decision)
    review(app, "decide", "fixed 2026-12-02 abc1234", "r2", "1")
    commit(reviewed.app, "calc.go", "// fixed\n", "T-7: wip fix r2 #1")

    out = state(app)

    has_line(out, "next: review")
    if asks:
        has(out, "limit: 2 review rounds ran, and the settings allow 2 without a question; ask the user before one more")
    else:
        has_not(out, "limit:")


def test_a_decision_to_fix_covers_one_round(reviewed):
    app = reviewed.workspace
    write_rounds(reviewed.ctx, {"round 1, full": [], "round 2, full": [NORMAL]})
    review(app, "settle", "fix")
    review(app, "decide", "fixed 2026-12-02 abc1234", "r2", "1")
    append(reviewed.ctx / "review/triage.md", "\n## 2026-12-02 10:00 (round 3, full)\n")
    write_options(app, review_rounds="2")
    commit(reviewed.app, "calc.go", "// fixed\n", "T-7: a conflict in finish")

    out = state(app)

    has_line(out, "next: review")
    has(out, "limit: 3 review rounds ran, and the settings allow 2 without a question; ask the user before one more")


def test_the_question_lists_the_review_rounds_and_not_the_comments(built):
    write_high_rounds(built, *SIX_ROUNDS)
    write_options(built, review_rounds="6")

    out = state(built)

    has(out, "limit: 6 review rounds ran, and the settings allow 6 without a question")
    has_line(out, "  round 1, full: high 1, medium 1, low 0")
    has_line(out, "  round 4, delta: high 0, medium 0, low 0")
    has_line(out, "  round 7, delta: high 0, medium 0, low 0")
    has_not(out, "round 5, pr 12")


def test_the_limit_asks_before_a_review_with_no_diff(built):
    write_high_rounds(built, *FOUR_ROUNDS)
    (ctx_of(built) / "review/ROOT.diff").unlink()
    write_options(built)

    out = state(built)

    has_line(out, "next: review")
    has(out, "limit: 4 review rounds ran")
    has_not(out, "settings: ask")


@pytest.mark.parametrize("limit, kinds", [("4", FOUR_ROUNDS), ("0", FOUR_ROUNDS), ("6", SIX_ROUNDS)])
def test_a_started_round_does_not_ask(built, limit, kinds):
    write_high_rounds(built, *kinds)
    (ctx_of(built) / "review/ROOT.reviewed.next").touch()
    write_options(built, review_rounds=limit)

    out = state(built)

    has_line(out, "next: review")
    has_line(out, f"settings: spec opus max, {STEPS}, review rounds {limit}")
    has_not(out, "limit:")


@pytest.mark.parametrize("later_rounds", [0, 3])
def test_the_count_starts_again_after_the_outside_review(built, later_rounds):
    write_high_rounds(built, *OUTSIDE, *["delta"] * later_rounds)
    (ctx_of(built) / "review/ROOT.diff").unlink()
    write_options(built)

    out = state(built)

    has_line(out, "next: review")
    has_line(out, SETTINGS)
    has_not(out, "limit:")


@pytest.mark.parametrize(
    "limit, later_rounds, ask",
    [
        (
            "0",
            0,
            "limit: 0 review rounds ran after the outside review, and the settings allow 0 without a question",
        ),
        (
            "4",
            4,
            "limit: 4 review rounds ran after the outside review, and the settings allow 4 without a question",
        ),
    ],
)
def test_the_limit_asks_after_the_outside_review(built, limit, later_rounds, ask):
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

    has_line(out, "next: review")
    has_not(out, "limit:")


@pytest.mark.parametrize(
    "words",
    [
        ("done", "build 1", "phase 1 built"),
        ("next", "record", "the user: record now"),
        ("skip", "review", "the user: no more review"),
        ("started", "record"),
    ],
    ids=lambda words: " ".join(words[:2]),
)
def test_a_step_before_the_end_of_record_keeps_who_answers(built, words):
    write_options(built, decide="recommendation", deadline=DEADLINE)
    before = options_of(built)

    step(built, *words)

    has((ctx_of(built) / "log.md").read_text(), words[-1])
    assert options_of(built) == before


def end_record(app):
    """The end of record, which wrote its file."""
    (ctx_of(app) / "record.md").write_text("# Record\n")
    step(app, "done", "record", "record written")


def answered_by_the_user(options):
    """The options with each value kept, but the user answers and no deadline and no old auto: true stays."""
    lines = [line for line in options.splitlines(keepends=True) if not line.startswith(("deadline:", "auto:"))]
    return "".join(lines).replace("decide: recommendation", "decide: ask")


@pytest.mark.parametrize("auto", [None, "true"], ids=["no line auto", "a file of an earlier version"])
def test_the_end_of_record_gives_the_questions_to_the_user_and_keeps_the_other_options(finished, auto):
    write_options(finished, auto=auto, review_rounds="6", decide="recommendation", deadline=DEADLINE)
    before = options_of(finished)

    end_record(finished)

    has(options_of(finished), "decide: ask\n")
    assert options_of(finished) == answered_by_the_user(before)
    out = state(finished)
    has(out, "record: done — record written")
    has_line(out, f"settings: spec opus max, {STEPS}, review rounds 6")


@pytest.mark.parametrize(
    "words, after, outcome",
    [
        (("wish", "change", "rename the flag"), "change", "left as it is"),
        (("next", "review", "review the change again"), "review", "clean"),
    ],
    ids=["a change in words", "a review again"],
)
def test_a_step_that_the_user_asks_for_during_record_keeps_who_answers_to_its_end(finished, words, after, outcome):
    write_options(finished, decide="recommendation", deadline=DEADLINE)
    before = options_of(finished)

    step(finished, "started", "record")
    step(finished, *words)
    end_record(finished)
    has_line(state(finished), f"next: {after}")
    assert options_of(finished) == before

    step(finished, "started", after)
    step(finished, "done", after, outcome)
    has_line(state(finished), "next: pr")
    assert options_of(finished) == answered_by_the_user(before)


CREATED = ("done", "pr", "created #12 https://example.test/pr/12")


@pytest.mark.parametrize(
    "earlier, after",
    [
        ([], "pr"),
        ([CREATED], "comments"),
        ([CREATED, ("skip", "comments", "the user: no comments")], "none: the PR is open"),
        ([("skip", "pr", "the user: no PR")], "none: the PR is the user's to open (pr was skipped)"),
    ],
    ids=["pr", "comments", "none, the PR is open", "none, no PR"],
)
def test_a_skip_of_record_as_the_last_step_gives_the_questions_to_the_user(finished, earlier, after):
    for words in earlier:
        step(finished, *words)
    has_line(state(finished), "next: record")
    write_options(finished, auto="true", decide="recommendation", deadline=DEADLINE)
    before = options_of(finished)

    step(finished, "skip", "record", "the user: no record")

    has(options_of(finished), "decide: ask\n")
    assert options_of(finished) == answered_by_the_user(before)
    has_line(state(finished), f"next: {after}")


@pytest.mark.parametrize(
    "words, after",
    [
        (None, "pr"),
        (("skip", "pr", "the user: no PR"), "none: the PR is the user's to open (pr was skipped)"),
        (("done", "pr", "created #12 https://example.test/pr/12"), "comments"),
    ],
    ids=["pr", "none", "comments"],
)
@pytest.mark.parametrize(
    "last",
    [("done", "finish", "squashed, nothing to rebase"), ("skip", "finish", "the user: no squash")],
    ids=["finish ends", "finish is dropped"],
)
def test_an_early_skip_of_record_keeps_the_options_to_the_end_of_the_run(planned, words, after, last):
    write_options(planned, auto="true", decide="recommendation")
    before = options_of(planned)

    step(planned, "skip", "record", "the user: no record")
    has_line(state(planned), "next: build 1")
    assert options_of(planned) == before

    tasks = ctx_of(planned) / "tasks.md"
    tasks.write_text(tasks.read_text().replace("- [ ]", "- [X]"))
    step(planned, "done", "build 1", "phase 1 built")
    step(planned, "skip", "review", "the user: no review")
    if words:
        step(planned, *words)
    has_line(state(planned), "next: finish")
    assert options_of(planned) == before

    step(planned, *last)
    has_line(state(planned), f"next: {after}")
    assert options_of(planned) == answered_by_the_user(before)


def test_a_step_after_the_end_of_record_keeps_the_new_words_of_the_user(finished):
    end_record(finished)
    write_options(finished, decide="recommendation")
    before = options_of(finished)

    step(finished, "done", "pr", "created #12 https://example.test/pr/12")

    has_line(state(finished), "next: comments")
    assert options_of(finished) == before


def test_a_start_after_a_dropped_record_keeps_the_new_words_of_the_user(finished):
    step(finished, "skip", "record", "the user: no record")
    write_options(finished, decide="recommendation")
    before = options_of(finished)

    step(finished, "started", "pr")

    has_line(state(finished), "next: pr")
    assert options_of(finished) == before


@pytest.mark.parametrize(
    "steps",
    [
        [("done", "pr", "created #12 https://example.test/pr/12")],
        [("skip", "pr", "the user: no PR")],
        [("done", "change", "nothing to change")],
        [("started", "finish"), ("done", "finish", "squashed, nothing to rebase")],
    ],
    ids=["done pr", "skip pr", "done change", "a second finish"],
)
def test_a_dropped_record_gives_the_questions_to_the_user_only_one_time(finished, steps):
    write_options(finished, decide="recommendation")
    step(finished, "skip", "record", "the user: no record")
    has(options_of(finished), "decide: ask\n")
    write_options(finished, decide="recommendation", deadline=DEADLINE)
    before = options_of(finished)

    for words in steps:
        step(finished, *words)

    has((ctx_of(finished) / "log.md").read_text(), words[-1])
    assert options_of(finished) == before


def test_a_record_that_ends_after_its_drop_gives_the_questions_to_the_user_only_one_time(finished):
    step(finished, "started", "record")
    step(finished, "skip", "record", "the user: no record")
    end_record(finished)
    has_line(state(finished), "next: pr")
    write_options(finished, decide="recommendation")
    before = options_of(finished)

    step(finished, "done", "pr", "created #12 https://example.test/pr/12")

    assert options_of(finished) == before


def test_a_new_drop_of_record_gives_the_questions_to_the_user_again(finished):
    step(finished, "skip", "record", "the user: no record")
    write_options(finished, decide="recommendation")
    end_record(finished)
    has(options_of(finished), "decide: ask\n")
    write_options(finished, decide="recommendation", deadline=DEADLINE)
    before = options_of(finished)

    step(finished, "skip", "record", "the user: no record")

    has_line(state(finished), "next: pr")
    assert options_of(finished) == answered_by_the_user(before)


def test_the_end_of_record_changes_no_options_of_auto_false(finished):
    write_options(finished, auto="false")
    before = options_of(finished)

    end_record(finished)

    has_line(state(finished), "next: pr")
    assert options_of(finished) == before


def test_the_end_of_record_makes_no_options_file(built):
    at_record(built)

    end_record(built)

    has_line(state(built), "next: pr")
    assert not (ctx_of(built) / "options").exists()
