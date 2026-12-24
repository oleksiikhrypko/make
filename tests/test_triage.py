import pytest

from helpers import ctx_of, has, has_line, has_not, history, review, row, script, state, step, write_rounds


IN_WORK = {"round 7, delta": [row(1, decision="fix now", claim="the finding in work")]}
LOW_ROWS = [
    row(1, verdict="low", route="patch"),
    row(2, verdict="low", route="plan"),
    row(3, verdict="low", route="defer"),
    row(4, verdict="low", route="intent"),
]
EACH_ROW = {
    "round 1, full": [
        *LOW_ROWS,
        row(5, verdict="medium"),
        row(6, verdict="high", route="plan"),
        row(7, verdict="low", decision="leave"),
    ],
    "round 2, pr 12": [row(1, verdict="low")],
}
FARE = {
    "round 1, full": [
        row(
            1,
            place="api/rates.py:4 (`fare`)",
            route="plan",
            decision="fixed 2026-12-01 aaa1111",
            claim="the toll at the start is not counted",
        ),
        row(2, place="api/rates.py:9 (Rates.get)", decision="fixed 2026-12-01 bbb2222"),
        row(4, place="api/tolls.py:3 (fare)", decision="fixed 2026-12-01 ddd4444", claim="the toll file rounds down"),
        row(5, place="api/rates.py:5 (fare)", verdict="low", decision="fixed 2026-12-01 eee5555"),
    ],
    "round 2, delta": [
        row(1, place="api/rates.py:6 (`fare`, `into_zone`)", route="plan", decision="fixed 2026-12-02 abc2222"),
        row(2, place="api/rates.py:7 (fare)", verdict="high", decision="fixed 2026-12-02 abc2222"),
    ],
    "round 3, delta": [
        row(
            1,
            place="api/rates.py:6 (`fare`, `into_zone`)",
            decision="fix now",
            claim="a ride with only a start zone pays two tolls",
        ),
    ],
}
PUT_OFF = "  put off or left by an answer: ask before a fix closes it"


def triage_of(app):
    return ctx_of(app) / "review/triage.md"


@pytest.mark.parametrize("kind", ["full", "delta", "outside"])
def test_low_decides_the_low_rows_of_a_review_round_by_their_route(built, kind):
    write_rounds(ctx_of(built), {f"round 1, {kind}": LOW_ROWS})

    out = review(built, "low")

    has(out, "r1 #1 [fix now] low, patch")
    has(out, "r1 #2 [fix now] low, plan")
    has(out, "r1 #3 [later] low, defer")
    has(out, "to decide: r1 #4 [no decision] low, intent")


def test_low_leaves_each_other_row(built):
    write_rounds(ctx_of(built), EACH_ROW)

    out = review(built, "low")

    has(out, "r1 #1 [fix now]")
    has_not(out, "r1 #5")
    has_not(out, "r1 #6")
    has_not(out, "r1 #7")
    has_not(out, "r2 #1")
    has(review(built, "rows", "r1", "7"), "decision: leave")


def test_low_reads_only_the_exact_verdict(built):
    write_rounds(ctx_of(built), {"round 1, delta": [row(1, verdict="low"), row(2, verdict="low?")]})

    out = review(built, "low")

    has(out, "r1 #1 [fix now] low, patch")
    has_not(out, "r1 #2")


def test_low_logs_a_note_for_each_decision(built):
    write_rounds(ctx_of(built), EACH_ROW)

    review(built, "low")

    log = (ctx_of(built) / "log.md").read_text()
    has(log, "note: no question: r1 #1 low patch: fix now")
    has(log, "note: no question: r1 #2 low plan: fix now")
    has(log, "note: no question: r1 #3 low defer: later — route defer, the review step wrote it to deferred.md")
    has_not(log, "r1 #4")
    has_not(log, "r1 #5")
    has_not(log, "r2 #1")


def test_rows_lists_the_open_rows_after_low(built):
    write_rounds(ctx_of(built), EACH_ROW)
    review(built, "low")

    out = review(built, "rows")

    has(out, "r1 #1 [fix now]")
    has_not(out, "r1 #3")
    has(out, "r1 #4 [no decision]")
    has(out, "r1 #5 [no decision]")
    has(out, "r1 #6 [no decision]")
    has(out, "r2 #1 [no decision]")


def test_rows_names_each_row_that_needs_only_a_test(built):
    no_fix_cell = "| 4 | api/rates.py:6 (fare) | sweep | the fee is lost | medium | patch | fix now | x |\n"
    rows = [
        row(1, claim="no test at midnight", decision="fix now", fix="Test only: the toll at midnight"),
        row(2, claim="no test at noon", decision="fix now", fix="Round the toll. Test only: the toll at noon"),
        row(3, claim="no test at dawn", fix="Test only: the toll at dawn"),
        no_fix_cell,
    ]
    write_rounds(ctx_of(built), {"round 1, full": rows})

    out = review(built, "rows")

    has_line(out, "r1 #1 [fix now] medium, patch, test only: api/rates.py:6 (fare): no test at midnight")
    has_line(out, "r1 #2 [fix now] medium, patch: api/rates.py:6 (fare): no test at noon")
    has_line(out, "r1 #3 [no decision] medium, patch, test only: api/rates.py:6 (fare): no test at dawn")
    has_line(out, "r1 #4 [fix now] medium, patch: api/rates.py:6 (fare): the fee is lost")


def test_a_row_that_needs_only_a_test_keeps_the_start_of_a_low_row(built):
    rows = [
        row(1, decision="fix now", fix="Test only: the toll at midnight"),
        row(2, verdict="low", decision="fix now", claim="a wrong word"),
        row(3, verdict="low", decision="fix now", fix="Test only: the toll at noon"),
    ]
    write_rounds(ctx_of(built), {"round 1, full": rows})

    out = review(built, "rows")

    has_line(out, "r1 #2 [fix now] low, patch: api/rates.py:6 (fare): a wrong word")
    has(out, "r1 #3 [fix now] low, patch")


def test_a_second_low_changes_nothing(built):
    write_rounds(ctx_of(built), EACH_ROW)
    review(built, "low")
    before = triage_of(built).read_text()

    review(built, "low")

    assert triage_of(built).read_text() == before
    assert (ctx_of(built) / "log.md").read_text().count(" note: no question: ") == 3


def test_low_with_no_low_row_changes_nothing(built):
    write_rounds(ctx_of(built), {"round 1, full": [row(1, verdict="medium"), row(2, verdict="high", route="intent")]})
    before = triage_of(built).read_text()

    has_line(review(built, "low"), "low: no low row of a review round without a decision")
    assert triage_of(built).read_text() == before


def test_low_leaves_an_intent_row_to_the_agent(built):
    write_rounds(ctx_of(built), {"round 1, full": [row(1, verdict="low", route="intent")]})
    before = triage_of(built).read_text()

    out = review(built, "low")

    has(out, "to decide: r1 #1 [no decision] low, intent")
    has_not(out, "low: no low row")
    assert triage_of(built).read_text() == before


def test_the_state_block_counts_the_open_rows_after_low(built):
    write_rounds(ctx_of(built), EACH_ROW)
    review(built, "low")

    has(
        state(built),
        "review: 2 finding(s) decided fix now and not fixed yet, 4 kept finding(s) without a decision",
    )


def test_a_round_of_only_low_rows_leaves_nothing_to_ask(built):
    write_rounds(ctx_of(built), {"round 1, full": [row(1, verdict="low"), row(2, verdict="low")]})
    review(built, "low")

    has(
        state(built),
        "review: 2 finding(s) decided fix now and not fixed yet, 0 kept finding(s) without a decision",
    )


def test_low_keeps_the_number_of_open_rows(built):
    write_rounds(ctx_of(built), {"round 1, full": [row(1, verdict="low"), row(2, verdict="high")]})
    has(state(built), "review: 0 finding(s) decided fix now and not fixed yet, 2 kept finding(s) without a decision")

    review(built, "low")
    has(state(built), "review: 1 finding(s) decided fix now and not fixed yet, 1 kept finding(s) without a decision")


def test_a_fix_lowers_the_number_of_open_rows(built):
    write_rounds(ctx_of(built), {"round 1, full": [row(1, decision="fix now"), row(2)]})
    has(state(built), "review: 1 finding(s) decided fix now and not fixed yet, 1 kept finding(s) without a decision")

    review(built, "decide", "fixed 2026-11-23 abc1234", "r1", "1")

    has(state(built), "review: 0 finding(s) decided fix now and not fixed yet, 1 kept finding(s) without a decision")


def test_fixcell_writes_the_way_of_the_fix_and_keeps_the_decision(built):
    write_rounds(ctx_of(built), {"round 1, full": [row(4, verdict="low", route="intent", decision="fix now")]})

    has_line(review(built, "fixcell", "the agent's way", "r1", "4"), "  fix: the agent's way")

    out = review(built, "rows", "r1", "4")
    has_line(out, "  fix: the agent's way")
    has(out, "decision: fix now")


@pytest.mark.parametrize("line_break", ["\n", "\r\n", "\r"], ids=["lf", "crlf", "cr"])
@pytest.mark.parametrize(
    "mode, start, line",
    [
        ("fixcell", "Defect: noon", "  fix: Defect: noon 0, not 1"),
        ("decide", "fixed 2026-12-07", "  verdict: medium | route: patch | decision: fixed 2026-12-07 0, not 1"),
    ],
    ids=["fixcell", "decide"],
)
def test_a_text_of_two_lines_stays_in_its_row(built, mode, start, line, line_break):
    write_rounds(ctx_of(built), {"round 1, full": [row(1, decision="fix now"), row(2)]})

    review(built, mode, f"{start}{line_break}0, not 1", "r1", "1")

    has_line(review(built, "rows", "r1", "1"), line)
    has(review(built, "rows", "r1", "2"), "r1 #2, ")


def test_a_dropped_row_that_is_fixed_keeps_the_count(built):
    dropped = row(2, verdict="low", route="drop")
    write_rounds(ctx_of(built), {"round 1, full": [row(1, decision="fix now"), dropped, row(3)]})
    count = "review: 1 finding(s) decided fix now and not fixed yet, 1 kept finding(s) without a decision"
    has(state(built), count)

    has(review(built, "decide", "fixed 2026-12-07 9876fed", "r1", "2"), "r1 #2 [fixed 2026-12-07 9876fed]")

    has(state(built), count)


@pytest.mark.parametrize(
    "mode, words, line",
    [
        ("history", ["-"], "history: no row r9 #1 in review/triage.md"),
        ("rows", [], "rows: no row r9 #1 in review/triage.md"),
        ("decide", ["leave"], "decide: no row r9 #1 in review/triage.md"),
        ("fixcell", ["a way"], "fixcell: no row r9 #1 in review/triage.md"),
    ],
    ids=["history", "rows", "decide", "fixcell"],
)
def test_a_row_that_does_not_exist_is_named(built, mode, words, line):
    write_rounds(ctx_of(built), IN_WORK)

    has_line(review(built, mode, *words, "r9", "1"), line)


@pytest.mark.parametrize(
    "mode, words, line",
    [("low", [], "low: no review/triage.md"), ("history", ["-", "r1", "1"], "history: no review/triage.md")],
    ids=["low", "history"],
)
def test_a_task_with_no_triage_is_named(built, mode, words, line):
    has_line(review(built, mode, *words), line)


def test_history_with_no_row_prints_its_usage(built):
    write_rounds(ctx_of(built), IN_WORK)

    has(history(built), "usage: review.sh history")


def test_the_usage_of_review_names_history():
    has(script("review.sh").stdout, "history <ctx> <place|-> r<round> <#>...")


def test_history_lists_the_other_findings_on_the_function(built):
    write_rounds(ctx_of(built), FARE)

    out = history(built, "r3", "1")

    has_line(
        out,
        "r1 #1 [fixed 2026-12-01 aaa1111] medium, plan: api/rates.py:4 (`fare`): the toll at the start is not counted",
    )
    has(out, "r1 #5 [fixed 2026-12-01 eee5555] low, patch")
    has_not(out, "the toll file rounds down")
    has_not(out, "Rates.get")
    has_not(out, "a ride with only a start zone")


def test_history_reads_a_method_by_its_type_or_with_no_type(built):
    write_rounds(
        ctx_of(built),
        {
            "round 1, full": [
                row(
                    2,
                    place="api/rates.py:9 (Rates.get)",
                    decision="fixed 2026-12-01 bbb2222",
                    claim="an empty key \\| a blank key is read",
                ),
                row(
                    3,
                    place="api/rates.py:12 (Tolls.get)",
                    decision="fixed 2026-12-01 ccc3333",
                    claim="a toll key is not checked",
                ),
            ],
            "round 2, delta": [row(3, place="api/rates.py:14 (get)", decision="fixed 2026-12-02")],
            "round 7, pr 12": [row(2, place="api/rates.py:9 (the key check)", decision="fix now")],
        },
    )

    out = history(built, "r7", "2", place="api/rates.py:9 (Rates.get)")

    has_not(out, "no function name in the place")
    has_line(
        out,
        "r1 #2 [fixed 2026-12-01 bbb2222] medium, patch: api/rates.py:9 (Rates.get): "
        "an empty key | a blank key is read",
    )
    has(out, "r2 #3 [fixed 2026-12-02] medium, patch: api/rates.py:14 (get)")
    has_not(out, "a toll key is not checked")
    has_line(out, "patches: api/rates.py (Rates.get): 2 (bbb2222, r2 #3 with no commit)")


def test_history_reads_whole_names_of_files_and_functions(built):
    write_rounds(
        ctx_of(built),
        {
            "round 4, delta": [
                row(10, place="api/rates.py:20 (close)", verdict="high", decision="fixed 2026-12-04 1234abc"),
                row(
                    12,
                    place="api/rates.py:21 (reclose)",
                    decision="fixed 2026-12-04 2345abc",
                    claim="a second call fails",
                ),
                row(
                    13,
                    place="api/old_rates.py:20 (close)",
                    decision="fixed 2026-12-04 3456abc",
                    claim="the old file stays open",
                ),
            ],
            **IN_WORK,
        },
    )

    out = history(built, "r7", "1", place="rates.py:20 (close)")

    has_line(out, "patches: rates.py (close): 1 (1234abc)")
    has_not(out, "a second call fails")
    has_not(out, "the old file stays open")


@pytest.mark.parametrize(
    "place, claims",
    [
        ("tolls.py:5 (merge)", ["the two merges differ", "the merge drops a toll"]),
        ("api/rates.py:8 (merge)", ["the two merges differ", "the merge keeps a double toll"]),
        (
            "api/rates.py:8, tolls.py:5 (merge)",
            ["the two merges differ", "the merge drops a toll", "the merge keeps a double toll"],
        ),
    ],
    ids=["the second file", "the first file", "both files"],
)
def test_history_reads_a_place_with_two_files(built, place, claims):
    rows = [
        row(7, place="api/rates.py:8, tolls.py:5 (merge)", claim="the two merges differ", decision="leave"),
        row(8, place="api/tolls.py:5 (merge)", claim="the merge drops a toll", decision="leave"),
        row(14, place="api/rates.py:8 (merge)", claim="the merge keeps a double toll", decision="leave"),
    ]
    write_rounds(ctx_of(built), {"round 4, delta": rows, **IN_WORK})

    out = history(built, "r7", "1", place=place)

    has(out, "r4 #7 [leave] medium, patch")
    every = ["the two merges differ", "the merge drops a toll", "the merge keeps a double toll"]
    assert [claim for claim in every if claim in out] == claims, out


@pytest.mark.parametrize(
    "name, patches",
    [
        ("read_file", "patches: api/rates.py (read_file): 1 (4567abc)"),
        ("parse", "patches: api/rates.py (parse): 1 (4567abc)"),
        ("dump", "patches: api/rates.py (dump): 1 (4567abc)"),
    ],
    ids=["after the word and", "after a semicolon", "after a plus"],
)
def test_history_reads_each_name_of_a_place(built, name, patches):
    place = "api/rates.py:40 (open_file and read_file; parse + dump)"
    rounds = {"round 4, delta": [row(15, place=place, decision="fixed 2026-12-04 4567abc")], **IN_WORK}
    write_rounds(ctx_of(built), rounds)

    has_line(history(built, "r7", "1", place=f"api/rates.py:40 ({name})"), patches)


@pytest.mark.parametrize(
    "place, other, patches",
    [
        ("app/(admin)/page.tsx:9", "app/(shop)/page.tsx:5", "patches: app/(admin)/page.tsx (load_page): 0"),
        ("app/(shop)/page.tsx:7", "app/(shop)/page.tsx:5", "patches: app/(shop)/page.tsx (load_page): 1 (aaa1111)"),
        ("app/b/cart(new).ts:5", "app/b/list(old).ts:5", "patches: app/b/cart(new).ts (load_page): 0"),
        ("app/photo/page.tsx:5", "app/feed/(.)photo/page.tsx:5", "patches: app/photo/page.tsx (load_page): 0"),
        ("app/photo/page.tsx:5", "app/feed/(..)(..)photo/page.tsx:5", "patches: app/photo/page.tsx (load_page): 0"),
        (
            "app/feed/(..)(..)photo/page.tsx:9",
            "app/feed/(..)(..)photo/page.tsx:5",
            "patches: app/feed/(..)(..)photo/page.tsx (load_page): 1 (aaa1111)",
        ),
    ],
    ids=["other folder", "same folder", "file name", "(.) folder", "(..)(..) folder", "same (..)(..) folder"],
)
def test_history_reads_a_path_with_brackets(built, place, other, patches):
    fixed = row(1, place=f"{other} (load_page)", decision="fixed 2026-12-01 aaa1111", claim="the shop page is empty")
    write_rounds(ctx_of(built), {"round 1, full": [fixed, row(2, place=f"{place} (load_page)", decision="fix now")]})

    out = history(built, "r1", "2")

    has_line(out, patches)
    assert ("the shop page is empty" in out) == ("aaa1111" in patches), out


def test_history_with_no_other_finding_says_so(built):
    write_rounds(
        ctx_of(built),
        {
            "round 7, pr 12": [
                row(2, place="api/rates.py:9 (the key check)", decision="fix now"),
                row(3, place="api/tolls.py:5 (the sum)", decision="fix now"),
                row(4, place="api/rates.py:30 (load)", decision="fix now"),
            ]
        },
    )

    out = history(built, "r7", "4")

    has_line(out, "history: no other finding on this function")
    has_line(out, "patches: api/rates.py (load): 0")
    has_line(out, "history: no readable function name, same file: r7 #2")


def test_history_names_the_findings_on_the_file_with_no_readable_name(built):
    write_rounds(
        ctx_of(built),
        {
            "round 1, full": [
                row(1, place="rates.py:5 (the key check)", decision="later"),
                row(2, place="api/tolls.py:3 (the sum)", decision="later"),
                row(3, decision="fix now"),
                row(4, place="api/rates.py:8 (mode day, a ride that is closed)", decision="fixed 2026-12-01 aaa1111"),
            ]
        },
    )

    has_line(history(built, "r1", "3"), "history: no readable function name, same file: r1 #1, r1 #4")


def test_history_names_no_unreadable_finding_of_a_different_file(built):
    unreadable = row(2, place="api/rates.py:9 (the key check)", decision="fix now")
    in_work = row(3, place="api/tolls.py:5 (merge)", decision="fix now")
    write_rounds(ctx_of(built), {"round 7, pr 12": [unreadable, in_work]})

    out = history(built, "r7", "3")

    has_line(out, "history: no other finding on this function")
    has_not(out, "no readable function name")


@pytest.mark.parametrize(
    "number, cell, place, line",
    [
        (
            2,
            "api/rates.py:9 (the key check)",
            "-",
            "history: r7 #2: no function name in the place: api/rates.py:9 (the key check)",
        ),
        (5, "pr 12", "-", "history: r7 #5: no function name in the place: pr 12"),
        (5, "pr 12", "load", "history: r7 #5: no function name in the place: load"),
        (
            2,
            "api/rates.py:9 (the key check)",
            "api/rates.py:9 ((*Rates).get)",
            "history: r7 #2: no function name in the place: api/rates.py:9 ((*Rates).get)",
        ),
        (7, "pr 12 (fare)", "-", "history: r7 #7: no file:line in the place: pr 12 (fare)"),
    ],
    ids=["words", "general comment", "name with no brackets", "Go method", "no file"],
)
def test_history_says_how_to_give_a_place_that_it_cannot_read(built, number, cell, place, line):
    write_rounds(ctx_of(built), {"round 7, pr 12": [row(number, place=cell, decision="fix now")]})

    out = history(built, "r7", number, place=place)

    has_line(out, line)
    has_line(
        out,
        "history: give the place with its function, a method as Store.Get: "
        'review.sh history <ctx> "<file>:<line> (<name>, <name>)" r<round> <#>',
    )
    has_not(out, "patches:")


def test_history_of_two_findings_reads_the_readable_place(built):
    unreadable = row(2, place="api/rates.py:9 (the key check)", decision="fix now")
    fixed = row(1, decision="fixed 2026-12-01 aaa1111")
    write_rounds(ctx_of(built), {"round 1, full": [fixed], "round 7, delta": [*IN_WORK["round 7, delta"], unreadable]})

    out = history(built, "r7", "2", "1")

    has(out, "history: r7 #2: no function name")
    has_line(out, "patches: api/rates.py (fare): 1 (aaa1111)")


@pytest.mark.parametrize(
    "cells, lines",
    [
        (
            {
                "place": "api/rates.py:6 (fare, the comment at :5)",
                "claim": "a ride with no zone before it pays 0",
                "verdict": "low",
                "route": "drop",
                "evidence": "Dropped: such a ride is rare",
            },
            [
                "r4 #2 [no decision] low, drop: api/rates.py:6 (fare, the comment at :5): "
                "a ride with no zone before it pays 0",
                "  reason: Dropped: such a ride is rare",
            ],
        ),
        (
            {
                "verdict": "maybe-false (medium if true)",
                "route": "defer",
                "evidence": "no caller gives a negative toll",
            },
            [
                "r4 #2 [no decision] maybe-false (medium if true), defer: api/rates.py:6 (fare): x",
                "  reason: no caller gives a negative toll",
            ],
        ),
    ],
    ids=["dropped", "maybe-false"],
)
def test_history_gives_the_reason_of_a_rejected_finding(built, cells, lines):
    write_rounds(ctx_of(built), {"round 4, delta": [row(2, **cells)], **IN_WORK})

    out = history(built, "r7", "1")

    for line in lines:
        has_line(out, line)
    has_not(out, "ask before a fix closes it")


@pytest.mark.parametrize(
    "cells, line",
    [
        ({"route": "plan", "decision": "fixed 2026-12-04 fed4444"}, "r4 #1 [fixed 2026-12-04 fed4444] medium, plan"),
        ({"decision": "fix now"}, "r4 #1 [fix now] medium, patch"),
        ({"verdict": "high"}, "r4 #1 [no decision] high, patch"),
        ({"route": "intent"}, "r4 #1 [no decision] medium, intent"),
        ({"route": "defer"}, "r4 #1 [no decision] medium, defer"),
    ],
    ids=["fixed", "fix now", "open patch", "open intent", "open defer"],
)
def test_history_gives_no_reason_for_a_finding_that_is_not_rejected(built, cells, line):
    write_rounds(ctx_of(built), {"round 4, delta": [row(1, **cells)], **IN_WORK})

    out = history(built, "r7", "1")

    has_line(out, f"{line}: api/rates.py:6 (fare): x")
    has_not(out, "  reason:")


@pytest.mark.parametrize(
    "verdict, route, decision, notes, line",
    [
        ("medium", "defer", "later", [], PUT_OFF),
        ("low", "intent", "leave", [], PUT_OFF),
        (
            "low",
            "defer",
            "later",
            ["defer: later — route defer, the review step wrote it to deferred.md"],
            "  decided by auto mode: route defer, the review step wrote it to deferred.md",
        ),
        (
            "low",
            "intent",
            "leave",
            ["intent: leave — the field name has the unit"],
            "  decided by auto mode: the field name has the unit",
        ),
        (
            "low",
            "intent",
            "leave",
            ["intent: leave — the field name has the unit", "intent: did not hold — TestUnit"],
            PUT_OFF,
        ),
        (
            "low",
            "intent",
            "leave",
            [
                "intent: leave — the field name has the unit",
                "intent: did not hold — TestUnit",
                "intent: leave — the unit is in the docs",
            ],
            "  decided by auto mode: the unit is in the docs",
        ),
        ("low", "defer", "leave", ["defer: later — route defer, the review step wrote it to deferred.md"], PUT_OFF),
    ],
    ids=[
        "the user put off a medium row",
        "the user left a low row",
        "auto mode put off a low row",
        "auto mode left a low row",
        "a newer note",
        "the last note",
        "an answer after auto mode",
    ],
)
def test_history_says_who_put_a_finding_off(built, verdict, route, decision, notes, line):
    put_off = row(6, verdict=verdict, route=route, decision=decision, evidence="the zone is an open question")
    write_rounds(ctx_of(built), {"round 4, delta": [put_off], **IN_WORK})
    for note in notes:
        step(built, "note", f"no question: r4 #6 low {note}")

    out = history(built, "r7", "1")

    has_line(out, "  reason: the zone is an open question")
    has_line(out, line)
    assert out.count("decided by auto mode") + out.count("put off or left by an answer") == 1


def test_history_prints_long_claims_and_reasons_whole(built):
    words = "word " * 60
    rows = [
        row(number, claim=f"{words}end {number}", evidence=f"{words}stop {number}", decision="leave")
        for number in range(1, 28)
    ]
    write_rounds(ctx_of(built), {"round 1, full": rows, **IN_WORK})

    out = history(built, "r7", "1")

    for number in range(1, 28):
        has_line(out, f"r1 #{number} [leave] medium, patch: api/rates.py:6 (fare): {words}end {number}")
        has_line(out, f"  reason: {words}stop {number}")


def test_patches_count_each_commit_one_time_for_each_name(built):
    write_rounds(ctx_of(built), FARE)

    out = history(built, "r3", "1")

    has_line(out, "patches: api/rates.py (fare): 2 (aaa1111, abc2222)")
    has_line(out, "patches: api/rates.py (into_zone): 1 (abc2222)")


def test_patches_count_no_open_finding_and_no_carried_copy(built):
    carried = {"evidence": "carried: api/rates.py:4", "claim": "the toll at the start is not counted"}
    write_rounds(
        ctx_of(built),
        {
            **FARE,
            "round 3, delta": [row(1, decision="fixed 2026-12-03 0123abc")],
            "round 4, delta": [
                row(1, decision="fixed 2026-12-04 fed4444"),
                row(8, place="api/rates.py:4 (`fare`)", route="plan", decision="fixed 2026-12-04", **carried),
            ],
            "round 7, pr 12": [
                row(1, decision="fix now"),
                row(6, verdict="high", claim="the short branch is free too"),
            ],
        },
    )
    patches = "patches: api/rates.py (fare): 4 (aaa1111, abc2222, 0123abc, fed4444)"

    one = history(built, "r7", "1")
    both = history(built, "r7", "1", "6")

    has_line(one, patches)
    has_line(
        one,
        "r4 #8 [fixed 2026-12-04] medium, plan: api/rates.py:4 (`fare`): "
        "the toll at the start is not counted (carried)",
    )
    has(one, "r7 #6 [no decision] high, patch")
    has_line(both, patches)
    has_not(both, "the short branch is free too")


def test_patches_count_a_fix_with_words_in_place_of_the_commit(built):
    no_commit = "fixed 2026-12-04, no commit: the task folder is in no repo"
    maybe_false = row(18, verdict="maybe-false (medium if true)", decision="fixed 2026-12-04 6789abc")
    write_rounds(
        ctx_of(built),
        {
            "round 4, delta": [row(16, decision=no_commit), row(17, decision=no_commit), maybe_false],
            **IN_WORK,
        },
    )

    has_line(
        history(built, "r7", "1"),
        "patches: api/rates.py (fare): 2 (r4 #16 with no commit, r4 #17 with no commit)",
    )


def test_patches_do_not_count_a_carried_copy_that_is_open_again(built):
    claim = "the toll is not counted"
    place = "api/rates.py:4 (fare)"
    write_rounds(
        ctx_of(built),
        {
            "round 1, full": [row(1, place=place, claim=claim, decision="fixed 2026-12-01 aaa1111")],
            "round 2, delta": [
                row(1, place=place, claim=claim, decision="fix now", evidence="carried: api/rates.py:4"),
                row(2, decision="fix now"),
            ],
        },
    )

    out = history(built, "r2", "2")

    has_line(out, "r1 #1 [fixed 2026-12-01 aaa1111] medium, patch: api/rates.py:4 (fare): the toll is not counted")
    has_line(out, "r2 #1 [fix now] medium, patch: api/rates.py:4 (fare): the toll is not counted (carried)")
    has_line(out, "patches: api/rates.py (fare): 1 (aaa1111)")


def test_a_carried_copy_with_no_first_row_is_a_finding(built):
    carried = {"place": "api/rates.py:20 (load)", "claim": "the file is read two times", "decision": "leave"}
    rows = [
        row(3, **carried, evidence="carried from the task T-20, r1 #4"),
        row(4, place="api/rates.py:21 (load)", decision="fix now"),
    ]
    write_rounds(ctx_of(built), {"round 2, delta": rows})

    out = history(built, "r2", "4")

    has_line(out, "r2 #3 [leave] medium, patch: api/rates.py:20 (load): the file is read two times (carried)")
    has_line(out, "  reason: carried from the task T-20, r1 #4")
    has_line(out, PUT_OFF)
    has_not(out, "no other finding on this function")


@pytest.mark.parametrize(
    "rows, place",
    [(["2", "5"], "-"), (["2"], "api/rates.py:4, api/tolls.py:3 (fare)")],
    ids=["two findings in work", "a place with two files"],
)
def test_patches_of_one_name_in_two_files_are_counted_for_each_file(built, rows, place):
    write_rounds(
        ctx_of(built),
        {
            "round 1, full": [
                row(1, place="api/rates.py:4 (fare)", decision="fixed 2026-12-01 aaa1111"),
                row(2, place="api/tolls.py:3 (fare)", decision="fixed 2026-12-01 bbb2222"),
            ],
            "round 2, delta": [
                row(2, decision="fix now"),
                row(5, place="api/tolls.py:5 (fare)", decision="fix now"),
            ],
        },
    )

    out = history(built, "r2", *rows, place=place)

    has_line(out, "patches: api/rates.py (fare): 1 (aaa1111)")
    has_line(out, "patches: api/tolls.py (fare): 1 (bbb2222)")


def test_two_lines_of_one_file_are_one_function(built):
    write_rounds(ctx_of(built), IN_WORK)

    out = history(built, "r7", "1", place="api/rates.py:4, api/rates.py:7 (fare)")

    assert out.count("patches:") == 1
