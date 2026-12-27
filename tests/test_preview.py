import pytest

from helpers import (
    ONE_PHASE,
    append,
    begin,
    commit,
    ctx_of,
    git,
    has,
    has_line,
    has_not,
    has_row,
    preview,
    reviewed_rounds,
    row,
    script,
    state,
    step,
    table_row,
    write_options,
    write_rounds,
    write_task,
    write_triage,
)

DONE_TASKS = """## Phase 1: R1 one

- [X] T001 [R1] Test in calc_test.go

## Phase 2: R1 two

- [X] T004 [R1] Test in calc_test.go
"""
OPEN_TASKS = """- [ ] T005 [R1] Test in calc_test.go: the sum
- [ ] T006 [R1] Change calc.go
- [ ] T007 [R1] Change notes.go
"""
NEXT_PHASE = "\n## Phase 3: R1 three\n\n- [ ] T008 [R1] Change later.go\n"
PR = "https://example.test/pr"
MR = "https://example.test/mr"
NO_COMMIT = "no commit with code waits for review"
SAME_DEFECT = "fix can add the rows that the same defect caused"
PR_LINE = "pr: this session, it asks you before the push and the PR"
ASKS_FIRST = "fix asks first which rows to fix now, later or leave"
RUN_TO_RECORD = """plan: opus high
build: sonnet high
review: opus high
fix: opus high
outside: opus high (the values of review)
finish: opus medium (the values of record)
record: opus medium"""
RUN_OF_COMMENTS = f"""comments: opus high (the values of review)
fix: opus high
review: opus high
finish: opus medium (the values of record)
record: opus medium
{PR_LINE}
review rounds without a question: 4
the questions of comments: you answer them; of the steps after it: you answer them
"""


def write_tasks(app, open_tasks):
    (ctx_of(app) / "tasks.md").write_text(f"# Tasks\n\n{DONE_TASKS}{open_tasks}")


def open_tasks(count):
    return "".join(f"- [ ] T0{n:02} [R1] Change file{n:02}.go\n" for n in range(5, 5 + count))


def fix_row(number, claim, verdict="low", route="patch", decision="fix now", fix="fix it"):
    return row(number, f"calc.go:{number} (Add)", claim, verdict, route, decision, f"calc.go:{number}", fix)


def marked_row(number, claim, verdict="medium", **cells):
    return fix_row(number, claim, verdict, fix=f"Test only: {claim}", **cells)


def write_rows(app, *rows, kinds=("delta",)):
    reviewed_rounds(app, *kinds, row="".join(rows))


def three_rows(*decisions):
    first, second, third = decisions
    return (
        fix_row(1, "one", decision=first, fix="fix one"),
        fix_row(2, "two", verdict="high", route="plan", decision=second, fix="fix two"),
        fix_row(3, "three", route="plan", decision=third, fix="fix three"),
    )


def snapshot(app):
    """Each file and folder of the workspace, and the state of its repo."""
    paths = [path for path in app.rglob("*") if ".git" not in path.relative_to(app).parts]
    files = {path: path.read_bytes() if path.is_file() else None for path in paths}
    return files, git(app, "status", "--porcelain", "--untracked-files=all")


@pytest.fixture
def building(tmp_path):
    """The task T-7 with three open tasks in its phase 2 of 2, in a workspace with no repo."""
    write_task(ctx_of(tmp_path), DONE_TASKS + OPEN_TASKS)
    return tmp_path


@pytest.fixture
def branched(calc):
    """The task T-7 with each phase done and no commit, in a repo on its branch."""
    begin(calc)
    return calc


@pytest.fixture
def coded(branched):
    """The branched task with four commits of code and one of tests only."""
    for number in range(1, 5):
        commit(branched, "calc.go", f"// {number}\n", f"T-7: code {number}")
    commit(branched, "extra_test.go", "package calc\n", "T-7: tests")
    return branched


@pytest.fixture
def round_1(coded):
    """The coded task after one full round, which reviewed none of the commits."""
    write_triage(ctx_of(coded), "full")
    for name in ("ROOT.diff", "ROOT.reviewed"):
        (ctx_of(coded) / "review" / name).touch()
    return coded


def test_a_task_that_does_not_exist_has_no_preview(building):
    has(script("preview.sh", building, "nosuch").stdout, "NO SUCH TASK: nosuch")


def test_a_build_shows_the_open_tasks_of_its_phase(building):
    write_tasks(building, OPEN_TASKS + NEXT_PHASE)
    has_line(state(building), "next: build 2")

    out = preview(building)

    has_line(out, "- [ ] T005 [R1] Test in calc_test.go: the sum")
    has_line(out, "- [ ] T006 [R1] Change calc.go")
    has_line(out, "- [ ] T007 [R1] Change notes.go")
    has_not(out, "T004")
    has_not(out, "T008")


@pytest.mark.parametrize("count, others", [(14, "and 3 more"), (13, "and 2 more")])
def test_more_than_12_open_tasks_are_cut_to_12_lines(building, count, others):
    write_tasks(building, open_tasks(count))

    out = preview(building)

    has_line(out, "- [ ] T005 [R1] Change file05.go")
    has_line(out, "- [ ] T015 [R1] Change file15.go")
    has_line(out, others)
    has_not(out, "T016")
    has_not(out, "T004")
    assert len(out.splitlines()) == 12, out


def test_12_open_tasks_are_all_shown(building):
    write_tasks(building, open_tasks(12))

    out = preview(building)

    has_line(out, "- [ ] T016 [R1] Change file16.go")
    has_not(out, "more")


def test_an_interrupted_build_with_no_open_task_is_its_row(building):
    write_tasks(building, "")
    step(building, "started", "build 2")
    has_line(state(building), "next: build 2")

    has_row(preview(building), "build <N>", "build 2")


def test_the_words_of_the_user_win_over_an_interrupted_build(building):
    step(building, "started", "build 2")
    step(building, "next", "plan", "the test")
    out = state(building)
    has(out, "interrupted: build 2 was started")
    has_line(out, "next: plan")

    out = preview(building)

    has_row(out, "plan")
    has_not(out, "T005")


def test_open_tasks_keep_the_build_next_after_the_words_of_the_user(building):
    step(building, "started", "build 2")
    step(building, "next", "plan", "the test")
    step(building, "done", "plan", "the test")

    has_line(state(building), "next: build 2")


def test_a_run_shows_each_step_from_the_next_one(building):
    write_options(building, review="opus xhigh")

    out = preview(building)

    has_line(out, "build: sonnet high")
    has_line(out, "review: opus xhigh")
    has_line(out, "fix: opus high")
    has_line(out, "outside: opus xhigh (the values of review)")
    has_line(out, "finish: opus medium (the values of record)")
    has_line(out, "record: opus medium")
    has_line(out, PR_LINE)
    has_line(out, "review rounds without a question: 4")
    has_not(out, "plan: ")
    has_not(out, "T005")


@pytest.mark.parametrize(
    "words, run",
    [
        (
            [("next", "spec", "the test")],
            f"spec: opus max\n{RUN_TO_RECORD}\n{PR_LINE}\nreview rounds without a question: 4\n"
            "the questions of spec: you answer them; of the steps after it: you answer them\n",
        ),
        ([("next", "pr", "the test")], f"{PR_LINE}\n"),
        ([("next", "comments", "the test")], RUN_OF_COMMENTS),
        ([("started", "build 2"), ("next", "comments", "the test")], RUN_OF_COMMENTS),
    ],
    ids=["spec", "pr", "comments", "comments after an interrupted build"],
)
def test_a_run_starts_also_at_spec_pr_and_comments(building, words, run):
    for line in words:
        step(building, *line)
    write_options(building)

    assert preview(building) == run


@pytest.mark.parametrize("values", [{}, {"plan": "gpt high"}], ids=["all settings", "a bad value"])
def test_the_preview_of_a_change_in_words_is_its_row_of_the_step_table(building, values):
    write_options(building, **values)
    step(building, "wish", "change", "a shorter text")

    out = preview(building)

    has_row(out, "change")
    has_not(out, "review rounds without a question")


def test_only_the_line_of_spec_gives_the_row_of_spec(building):
    step(building, "next", "spec", "the test")
    (ctx_of(building) / "options").write_text("spec: opus max\n")

    out = preview(building)

    has_row(out, "spec")
    has_not(out, "spec: opus max")
    has_not(out, "review rounds without a question")


@pytest.mark.parametrize(
    "first, values, line",
    [
        ("build 2", {}, "the questions of the steps: you answer them"),
        (
            "build 2",
            {"decide": "recommendation"},
            "the questions of the steps: the answers come by the recommendation",
        ),
        (
            "build 2",
            {"decide": "ask", "deadline": "2099-01-01 08:00"},
            "the questions of the steps: you answer them until 2099-01-01 08:00, then the answers come by the "
            "recommendation",
        ),
        (
            "build 2",
            {"decide": "ask", "deadline": "2020-01-01 08:00"},
            "the questions of the steps: the answers come by the recommendation",
        ),
        (
            "spec",
            {"decide": "recommendation"},
            "the questions of spec: you answer them; of the steps after it: the answers come by the recommendation",
        ),
    ],
    ids=["no decide line", "recommendation", "before the deadline", "after the deadline", "from spec"],
)
def test_a_run_says_who_answers_the_questions(building, first, values, line):
    step(building, "next", first, "the test")
    write_options(building, **values)

    has_line(preview(building), line)


@pytest.mark.parametrize("auto", [None, "true", "false"])
def test_a_bad_value_shows_the_next_step(building, auto):
    """An options file of an earlier version has the line auto."""
    write_options(building, plan="gpt high", auto=auto)

    out = preview(building)

    has(out, "T005")
    has_not(out, "build: ")
    has_not(out, "review rounds without a question")


def test_a_fix_shows_all_the_low_rows_to_fix_now(built):
    write_rows(built, *three_rows("fix now", "fix now", "fix now"))
    has_line(state(built), "next: fix")

    out = preview(built)

    has_line(out, "r1 #1 [fix now] low, patch: calc.go:1 (Add): one — fix: fix one")
    has_line(out, "r1 #3 [fix now] low, plan: calc.go:3 (Add): three — fix: fix three")
    has_not(out, "r1 #2")


def rows_of_a_round(done):
    """5 simple, 13 low, 2 plan-changing and 4 missing-test findings; the first ones are fixed."""
    kinds = [("medium", "patch", "fix it")] * 5 + [("low", "patch", "fix it")] * 13 + [("medium", "plan", "fix it")] * 2
    kinds += [("medium", "patch", "Test only: it")] * 3 + [("low", "patch", "Test only: it")]
    return [
        fix_row(number, "x", verdict, route, "fixed 2026-12-01 abc1234" if number <= done else "fix now", fix)
        for number, (verdict, route, fix) in enumerate(kinds, 1)
    ]


def test_a_round_takes_four_fix_sessions(built):
    write_rows(built, *rows_of_a_round(done=0))
    out = preview(built)
    has_line(out, "r1 #1 [fix now] medium, patch: calc.go:1 (Add): x — fix: fix it")
    has_line(out, "r1 #6 [fix now] low, patch: calc.go:6 (Add): x — fix: fix it")
    has_line(out, "and 7 more")
    assert len(out.splitlines()) == 12, out

    for number in (19, 20):
        write_rows(built, *rows_of_a_round(done=number - 1))
        line = f"r1 #{number} [fix now] medium, plan: calc.go:{number} (Add): x — fix: fix it"
        assert preview(built) == f"{line}\n{SAME_DEFECT}\n"

    write_rows(built, *rows_of_a_round(done=20))
    out = preview(built)
    has_line(out, "r1 #24 [fix now] low, patch, test only: calc.go:24 (Add): x — fix: Test only: it")
    assert [line[:6] for line in out.splitlines()] == ["r1 #21", "r1 #22", "r1 #23", "r1 #24"]


@pytest.mark.parametrize("verdict", ["medium", "low"])
def test_a_row_that_asks_first_is_fixed_alone(built, verdict):
    asks = fix_row(1, "one", verdict, fix="Defect: 0: a panic, not an error. Ask before the fix")
    write_rows(built, asks, fix_row(2, "two", "medium"))
    assert preview(built) == "r1 #2 [fix now] medium, patch: calc.go:2 (Add): two — fix: fix it\n"

    write_rows(built, asks)
    has_line(preview(built), SAME_DEFECT)


def test_a_simple_row_of_the_comments_is_fixed_alone(built):
    comment = fix_row(1, "thread one", "medium", fix="A: answer the thread")
    write_rounds(ctx_of(built), {"round 1, full": [fix_row(1, "one", "high")], "round 2, pr 12": [comment]})
    assert preview(built) == "r1 #1 [fix now] high, patch: calc.go:1 (Add): one — fix: fix it\n"

    write_rounds(ctx_of(built), {"round 1, full": [], "round 2, pr 12": [comment]})
    has_line(preview(built), SAME_DEFECT)


def test_a_fix_cell_is_cut_after_120_characters(built):
    write_rows(built, fix_row(1, "one", fix="x" * 120 + "y"), fix_row(2, "two", fix="x" * 120))

    out = preview(built)

    has_line(out, f"r1 #1 [fix now] low, patch: calc.go:1 (Add): one — fix: {'x' * 120}...")
    has_line(out, f"r1 #2 [fix now] low, patch: calc.go:2 (Add): two — fix: {'x' * 120}")


def test_a_fix_with_no_low_row_shows_the_first_row_to_fix_now(built):
    write_rows(built, *three_rows("leave", "fix now", "leave"))

    out = preview(built)

    has_line(out, "r1 #2 [fix now] high, plan: calc.go:2 (Add): two — fix: fix two")
    has_line(out, SAME_DEFECT)


def test_a_fix_shows_only_the_first_of_two_rows_that_each_take_a_fix(built):
    write_rows(built, marked_row(1, "one"), fix_row(2, "two", "high", "plan"), fix_row(3, "three", "high", "plan"))

    out = preview(built)

    assert out == f"r1 #2 [fix now] high, plan: calc.go:2 (Add): two — fix: fix it\n{SAME_DEFECT}\n"


@pytest.mark.parametrize(
    "others, first",
    [
        ([], "r1 #1"),
        ([fix_row(2, "two", "high", "plan")], "r1 #2"),
        ([fix_row(2, "two", "high", "plan", fix="x" * 119 + "— tail")], "r1 #2"),
    ],
    ids=["alone", "other row", "other row cut in a character"],
)
def test_a_cut_in_a_character_keeps_the_marked_row_after_the_others(built, others, first):
    marked = fix_row(1, "one", "medium", fix="Test only: " + "x" * 108 + "— tail")
    write_rows(built, marked, *others)

    out = script("preview.sh", built, "T-7", env={"LC_ALL": "en_US.UTF-8"}).stdout

    has(out, f"{first} [fix now] ")
    assert (SAME_DEFECT in out) == bool(others)


def test_the_rows_that_need_only_a_test_are_fixed_together(built):
    rounds = {"round 1, full": [marked_row(1, "one")], "round 2, delta": [marked_row(1, "two", "high")]}
    write_rounds(ctx_of(built), rounds)

    out = preview(built)

    has_line(out, "r1 #1 [fix now] medium, patch, test only: calc.go:1 (Add): one — fix: Test only: one")
    has_line(out, "r2 #1 [fix now] high, patch, test only: calc.go:1 (Add): two — fix: Test only: two")
    has_not(out, SAME_DEFECT)


@pytest.mark.parametrize(
    "others",
    [[], [fix_row(2, "two", "high", decision="")], [marked_row(2, "two", decision="")]],
    ids=["alone", "undecided row", "undecided marked row"],
)
def test_one_row_that_needs_only_a_test_is_a_batch(built, others):
    write_rows(built, marked_row(1, "one"), *others)

    out = preview(built)

    assert out == "r1 #1 [fix now] medium, patch, test only: calc.go:1 (Add): one — fix: Test only: one\n"


@pytest.mark.parametrize("claim", ["the preview shows [fix now] rows", "each [fix now] low, line"])
def test_a_claim_with_the_words_of_a_decision_does_not_hold_the_batch(built, claim):
    write_rows(built, marked_row(1, "one"), fix_row(2, claim, "medium", decision=""))

    out = preview(built)

    assert out == "r1 #1 [fix now] medium, patch, test only: calc.go:1 (Add): one — fix: Test only: one\n"


def test_the_low_rows_come_before_the_rows_that_need_only_a_test(built):
    rows = [marked_row(1, "one"), fix_row(2, "two", "high", "plan"), fix_row(3, "three")]
    write_rows(built, *rows)

    out = preview(built)

    assert out == "r1 #3 [fix now] low, patch: calc.go:3 (Add): three — fix: fix it\n"


@pytest.mark.parametrize(
    "kind, other, line",
    [
        ("delta", fix_row(1, "two", "high", "plan"), "high, plan: calc.go:1 (Add): two — fix: fix it"),
        (
            "delta",
            marked_row(1, "two", route="plan"),
            "medium, plan, test only: calc.go:1 (Add): two — fix: Test only: two",
        ),
        ("pr 12", marked_row(1, "two"), "medium, patch, test only: calc.go:1 (Add): two — fix: Test only: two"),
    ],
    ids=["no mark", "route plan", "a comment"],
)
def test_each_other_row_comes_before_the_rows_that_need_only_a_test(built, kind, other, line):
    write_rounds(ctx_of(built), {"round 1, full": [marked_row(1, "one")], f"round 2, {kind}": [other]})

    out = preview(built)

    assert out == f"r2 #1 [fix now] {line}\n{SAME_DEFECT}\n"


@pytest.mark.parametrize("kind", ["pr 12", "mr 12"])
def test_a_low_row_of_the_comments_is_fixed_alone(built, kind):
    write_rows(built, fix_row(1, "thread one", fix="A: answer the thread"), kinds=(kind,))

    out = preview(built)

    has_line(out, "r1 #1 [fix now] low, patch: calc.go:1 (Add): thread one — fix: A: answer the thread")
    has_line(out, SAME_DEFECT)


def test_rows_with_no_decision_are_shown_before_the_question(built):
    write_rows(built, *three_rows("", "", ""))

    out = preview(built)

    has_line(out, "r1 #1 [no decision] low, patch: calc.go:1 (Add): one")
    has_line(out, "r1 #2 [no decision] high, plan: calc.go:2 (Add): two")
    has_line(out, "r1 #3 [no decision] low, plan: calc.go:3 (Add): three")
    has_line(out, ASKS_FIRST)
    has_not(out, "— fix:")


def test_a_marked_row_with_no_decision_is_shown_before_the_question(built):
    write_rows(built, marked_row(1, "one", decision=""))

    out = preview(built)

    assert out == f"r1 #1 [no decision] medium, patch, test only: calc.go:1 (Add): one\n{ASKS_FIRST}\n"


def test_the_preview_shows_the_advice_before_the_question(built):
    write_rounds(ctx_of(built), {"round 1, full": [], "round 2, full": [fix_row(1, "one", decision="")]})

    out = preview(built)

    has_line(out, "r2 #1 [no decision] low, patch: calc.go:1 (Add): one")
    assert out.splitlines()[-1] == "advice: stop: only low findings and missing tests"
    has_not(out, ASKS_FIRST)


def test_the_note_is_one_of_the_12_lines(built):
    write_rows(built, *(fix_row(number, f"row {number}", decision="") for number in range(1, 13)))

    out = preview(built)

    has_line(out, "r1 #10 [no decision] low, patch: calc.go:10 (Add): row 10")
    has_not(out, "r1 #11 [")
    has_line(out, "and 2 more")
    assert out.splitlines()[-1] == ASKS_FIRST, out
    assert len(out.splitlines()) == 12, out


def test_a_fix_with_no_open_row_is_its_row(built):
    step(built, "next", "fix", "the test")

    has_row(preview(built), "fix")


@pytest.fixture
def interrupted_fix(built):
    """The task T-7 after its outside review, with an interrupted fix and no open row."""
    write_rows(built, *three_rows("leave", "leave", "leave"), kinds=("full", "outside"))
    step(built, "started", "fix")
    return built


def test_finish_comes_after_an_interrupted_fix_with_no_open_row(interrupted_fix):
    out = state(interrupted_fix)
    has(out, "interrupted: fix was started")
    has_line(out, "next: finish")

    out = preview(interrupted_fix)

    has_row(out, "finish")
    has_not(out, "fix asks first")
    has_not(out, f"fix: {table_row('fix')[0]}")


def test_a_run_from_finish_has_no_row_of_the_step_table(interrupted_fix):
    write_options(interrupted_fix)

    out = preview(interrupted_fix)

    has_line(out, "finish: opus medium (the values of record)")
    has_not(out, "stops for you:")


def test_the_first_round_reads_the_whole_change(branched):
    has_line(state(branched), "next: review")

    out = preview(branched)

    has_line(out, "round 1: the whole change, 6 reviewers, and the rollout reviewer when code changed")
    has_line(out, NO_COMMIT)
    has_not(out, "last fetch")


def test_a_proof_before_the_first_round_takes_only_its_number(branched):
    write_triage(ctx_of(branched), "proof", row=fix_row(1, "R2 failed: the sum is wrong", verdict="high", decision=""))
    has_line(state(branched), "next: review")

    out = preview(branched)

    has_line(out, "round 2: the whole change, 6 reviewers, and the rollout reviewer when code changed")


def test_a_review_shows_the_commits_with_code(coded):
    out = preview(coded)

    has(out, "ROOT: 4 commits (")
    has(out, "T-7: code 3, and 1 more)")
    has_not(out, "T-7: code 4")
    has_not(out, "T-7: tests")
    has_line(out, "the commits are as the base was at the last fetch")


def test_a_review_shows_the_commits_after_the_base_of_the_task(coded):
    base = git(coded, "log", "-n", "1", "--format=%H", "--grep=T-7: code 2").strip()
    append(ctx_of(coded) / "task.md", f"- **Base**: {base}\n")

    out = preview(coded)

    has(out, "ROOT: 2 commits (")
    has_not(out, "T-7: code 1")


@pytest.mark.parametrize(
    "files, line",
    [
        (
            [],
            "round 2: the whole change, 3 reviewers, and the rollout reviewer when code changed",
        ),
        (
            ["rollout.done"],
            "round 2: the whole change, 3 reviewers, and the rollout reviewer when the new commits show a sign",
        ),
        (
            ["rollout.done", "rollout.ask"],
            "round 2: the whole change, 3 reviewers, and the rollout reviewer",
        ),
    ],
    ids=["no round had it", "a round had it", "the user asked for it"],
)
def test_a_later_round_says_when_the_rollout_reviewer_runs(round_1, files, line):
    for name in files:
        (ctx_of(round_1) / "review" / name).write_text("x\n")

    has_line(preview(round_1), line)


def test_a_started_round_goes_on(round_1):
    commits = git(round_1, "log", "--format=c %H - r2 %s", "origin/main..HEAD")
    (ctx_of(round_1) / "review/ROOT.reviewed.next").write_text(commits)
    has(state(round_1), "review: round 2 is started and its triage is not written")

    out = preview(round_1)

    has_line(out, "round 2 is started and its triage is not written; this round's reports: none")
    has_not(out, "the whole change")
    has_not(out, NO_COMMIT)


def test_a_started_round_starts_again_after_new_code(round_1):
    (ctx_of(round_1) / "review/ROOT.reviewed.next").touch()
    has(state(round_1), "review: a round was started and the code changed after it")

    out = preview(round_1)

    has_line(out, "a round was started and the code changed after it: the round starts again")
    has_not(out, "ROOT: ")


@pytest.fixture
def full_again(round_1):
    """The task after round 1 with the rollout reviewer, and the user asked for the whole change again."""
    (ctx_of(round_1) / "review/rollout.done").write_text("x\n")
    step(round_1, "next", "review", "the user: the whole change")
    return round_1


def test_a_second_full_round_has_3_reviewers(full_again):
    out = preview(full_again)

    has_line(
        out,
        "round 2: the whole change, 3 reviewers, and the rollout reviewer when the new commits show a sign",
    )
    has_not(out, "stops for you:")


def test_a_run_from_a_second_full_round_starts_at_review(full_again):
    write_options(full_again, review="opus xhigh")

    out = preview(full_again)

    has_line(out, "review: opus xhigh")
    has_not(out, "build: ")


def test_a_record_of_one_repo_has_one_description(branched):
    step(branched, "next", "record", "the test")

    out = preview(branched)

    has_line(out, "record.md: the outcome of the task")
    has_line(out, "description.md: the PR description")
    has_line(out, "record fetches the base first")


def test_a_record_of_two_repos_has_a_description_for_each(calc):
    proj = calc.parent
    git(proj, "clone", "-q", proj.parent / "origin.git", "lib")
    for repo in (calc, proj / "lib"):
        git(repo, "switch", "-q", "-c", "T-7")
    write_task(ctx_of(proj), ONE_PHASE)
    step(proj, "next", "record", "the test")

    out = preview(proj)

    has_line(out, "description.app.md: the PR description of app")
    has_line(out, "description.lib.md: the PR description of lib")
    has_not(out, "description.md:")


def test_a_spec_is_its_row(building):
    step(building, "next", "spec", "the test")

    has_row(preview(building), "spec")


def test_a_line_of_task_md_is_no_line_of_the_state(tmp_path):
    write_task(ctx_of(tmp_path))
    append(ctx_of(tmp_path) / "task.md", "settings: ask before spec: spec none\n")
    write_options(tmp_path)
    has(state(tmp_path), "--- end of task.md ---")

    out = preview(tmp_path)

    has_line(out, "spec: opus max")
    has_line(out, PR_LINE)
    has_not(out, "stops for you:")


@pytest.mark.parametrize(
    "outcome, line",
    [
        (f"created #12 {PR}/12", "the PR: #12"),
        (f"created !12 {MR}/12", "the PR: !12"),
        (f"created #12 {PR}/12, created !13 {MR}/13", "the PR: #12 !13"),
    ],
    ids=["pr", "mr", "both"],
)
def test_the_comments_name_the_pr(built, outcome, line):
    step(built, "done", "pr", outcome)
    step(built, "next", "comments", "the test")

    out = preview(built)

    has_row(out, "comments")
    has_line(out, line)
    assert len(out.splitlines()) == 3, out


@pytest.mark.parametrize(
    "threads, line",
    [(["pr-12"], "the PR: pr-12"), (["mr-12"], "the PR: mr-12"), (["mr-12", "pr-13"], "the PR: mr-12 pr-13")],
    ids=["pr", "mr", "both"],
)
def test_the_comments_name_the_pr_of_the_fetched_threads(built, threads, line):
    (ctx_of(built) / "review").mkdir()
    for name in threads:
        (ctx_of(built) / f"review/{name}.threads.md").touch()
    step(built, "next", "comments", "the test")
    has_line(state(built), f"pr: {','.join(threads)} (from the fetched threads)")

    has_line(preview(built), line)


def test_a_merged_pr_has_no_preview(built):
    step(built, "done", "pr", f"created #12 {PR}/12")
    step(built, "done", "pr", "merged #12")
    for name in ("review", "finish", "record"):
        step(built, "skip", name, "the test")
    has_line(state(built), "next: none: the PR is merged")

    out = preview(built)

    has_line(out, "no preview for none: the PR is merged")
    has_not(out, "the PR:")


def test_the_preview_of_a_fix_writes_nothing(branched):
    write_rows(branched, *three_rows("fix now", "fix now", "fix now"))
    before = snapshot(branched)

    has(preview(branched), "r1 #1 [fix now]")

    assert snapshot(branched) == before


def test_the_preview_of_a_review_writes_nothing(coded):
    before = snapshot(coded)

    has(preview(coded), "ROOT: 4 commits (")

    assert snapshot(coded) == before
    assert not (ctx_of(coded) / "review").exists()
