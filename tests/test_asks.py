import fcntl
import json
import os
import re
import shutil
import sys
import threading

import pytest

from helpers import (
    ONE_PHASE,
    SCRIPTS,
    STEPS_BY_HAND,
    STEPS_OF_THE_RUN,
    TABLE,
    append,
    ask,
    ctx_of,
    has,
    has_line,
    has_not,
    has_row,
    links_to,
    old_log,
    preview,
    programs,
    reviewed_rounds,
    script,
    state,
    step,
    until,
    write_mark,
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
    "words",
    [("started", "record"), ("done", "record", "recorded"), ("started", "fix"), ("skip", "record", "the user: no record")],
    ids=["started", "done", "started of another step", "skip"],
)
def test_an_answer_or_a_skip_clears_the_wait(recorded, words):
    step(recorded, "asks", "record")
    has(state(recorded), "asks: record waits for the user's answers")

    step(recorded, *words)

    has_not(state(recorded), "waits for the user's answers")


def test_an_old_skip_of_the_closing_pass_clears_the_wait_of_review(recorded):
    step(recorded, "asks", "review")

    old_log(ctx_of(recorded), "skip: review full — the user: no closing pass")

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


@pytest.mark.parametrize("name", STEPS_OF_THE_RUN)
def test_the_recommendation_answers_a_waiting_step_of_the_run(recorded, name):
    write_options(recorded, decide="recommendation")
    step(recorded, "asks", name)

    out = state(recorded)

    has_line(out, f"next: {name}")
    has_line(out, "who answers: recommendation")


@pytest.mark.parametrize("name", STEPS_BY_HAND)
def test_the_user_answers_a_waiting_step_outside_the_run(recorded, name):
    write_options(recorded, decide="recommendation")
    step(recorded, "asks", name)

    out = state(recorded)

    has_line(out, f"next: {name}")
    has_line(out, "who answers: the user")


def test_who_answers_names_the_waiting_step_and_not_the_next_one(recorded):
    write_options(recorded, decide="recommendation")
    step(recorded, "asks", "spec")
    step(recorded, "next", "review", "the user: a review now")

    out = state(recorded)

    has_line(out, "next: review")
    has_line(out, "who answers: the user")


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


@pytest.mark.parametrize("name", ["proof", "pr-check"])
def test_the_preview_of_a_step_on_the_words_of_the_user_is_its_row_of_the_step_table(published, name):
    write_options(published)
    step(published, "asks", name)

    has_row(preview(published), name)


# a failed check is a row under a heading that is no review round


@pytest.mark.parametrize("kind", ["finish", "proof", "outside"])
def test_a_failed_check_is_to_fix(built, kind):
    write_failed_check(built, kind)

    has_line(state(built), "next: fix")


@pytest.mark.parametrize("kind", ["finish", "proof", "outside"])
def test_the_heading_of_a_failed_check_is_no_review_round(built, kind):
    write_failed_check(built, kind)
    script("review.sh", "decide", ctx_of(built), "leave", "r3", "1")

    has_line(state(built), "next: review")


# the set of a step that waits: questions.md, its copies in questions/, its answers and its marks in asking/

NOW = ["72 hours", "each branch chooses", "3 days", "one branch", "it goes back", "no limit"]


def set_of(*texts, name="build 2"):
    """The set of a step with a question for each of these texts: what holds now."""
    parts = [f"# Questions: {name}\n\n**Page language**: English\n"]
    for number, now in enumerate(texts, 1):
        parts.append(
            f"## {number}. What do we do?\n\n`Topic {number}` Now {now}.\n\n"
            "### A. A change \u2714\n\nIt is new.\n\n```text\n# Questions: not the step\n## 9. Not a question\n### A. Not an option\n```\n\n"
            "### B. As now\n\nNothing changes.\n"
        )
    return "\n".join([*parts, f"## {len(texts) + 1}. What else?\n"])


ASKED_AGAIN = json.loads((SCRIPTS.parent / "skills/show/words.json").read_text(encoding="utf-8"))["en"]["asked_again"]


def write_set(app, *texts, name="build 2"):
    (ctx_of(app) / "questions.md").write_text(set_of(*texts, name=name))


def asks(app, name="build 2", env=None, code=0):
    env = {"CLAUDE_CODE_SESSION_ID": "s1", **(env or {})}
    return script("step.sh", "asks", ctx_of(app), name, env=env, code=code).stdout


def answer(app, text, *words, session="s1"):
    return ask("answer", ctx_of(app), *words, session=session, stdin=text)


def answers(app):
    return (ctx_of(app) / "answers.md").read_text()


def copies(app):
    return sorted((ctx_of(app) / "questions").iterdir(), key=lambda path: path.stem)


def that_count(app):
    """The numbers of the saved answers that can still count."""
    return re.findall(r"^- (\d) \([0-9a-f]{8}\): ", answers(app), flags=re.MULTILINE)


def asked_in_chat(app, session="s1"):
    """The numbers of the open questions and of the last item, as the user sees them."""
    return re.findall(r"^(\d)\. ", ask("chat", ctx_of(app), session=session), flags=re.MULTILINE)


@pytest.fixture
def asked(recorded):
    """The recorded task, where build 2 waits for the answers to six questions."""
    write_set(recorded, *NOW)
    asks(recorded)
    return recorded


def test_asks_keeps_a_copy_of_the_set(asked):
    [copy] = copies(asked)

    assert re.fullmatch(r"\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d-build-2\.md", copy.name)
    assert copy.read_text() == set_of(*NOW)
    assert (ctx_of(asked) / "asking/session").read_text() == "s1\n"
    assert (ctx_of(asked) / "asking/step").read_text() == "build 2\n"


def test_the_same_set_makes_no_second_copy_of_the_set(asked):
    answer(asked, "1: A\n2: B\ncomment: quick")
    before = answers(asked)

    out = asks(asked)

    assert len(copies(asked)) == 1
    assert answers(asked) == before
    has_not(out, "dropped")


def test_the_set_of_the_next_step_gets_its_own_copy_of_the_set(asked):
    write_set(asked, "no page")
    asks(asked, "review")

    assert [copy.name[20:] for copy in copies(asked)] == ["build-2.md", "review.md"]


def test_a_clock_that_goes_back_with_the_time_zone_keeps_the_order_of_the_sets(built):
    write_set(built, "one", "two")
    asks(built, env={"TZ": "Asia/Tokyo"})
    write_set(built, "one", "another")
    asks(built, env={"TZ": "America/New_York"})

    kept = answer(built, "2: A").partition("set: ")[2].strip()
    out = asks(built, env={"TZ": "America/New_York"})

    assert [copy.read_text() for copy in copies(built)] == [set_of("one", "two"), set_of("one", "another")]
    assert kept == str(copies(built)[-1])
    has_not(out, "dropped")
    has(state(built), "answers: 1 of 2 ")


def test_two_sets_of_one_second_make_two_files_with_a_copy_of_the_set(built, tmp_path):
    env = programs(tmp_path / "clock", date="echo 2026-12-24_10-00-00")
    for text in ("one", "two", "two"):
        write_set(built, text)
        script("ask.sh", "keep", ctx_of(built), "build 2", env=env)

    found = {copy.name: copy.read_text() for copy in copies(built)}

    assert found == {
        "2026-12-24_10-00-00-build-2.md": set_of("one"),
        "2026-12-24_10-00-00-build-2-2.md": set_of("two"),
    }


def test_a_set_with_no_step_gets_a_copy_of_the_set(tmp_path):
    (tmp_path / "questions.md").write_text(set_of("one"))

    script("ask.sh", "keep", tmp_path)

    [copy] = (tmp_path / "questions").iterdir()
    assert re.fullmatch(r"[\d_-]{19}\.md", copy.name)
    assert not (tmp_path / "asking/step").exists()


def test_keep_needs_a_set(tmp_path):
    has(script("ask.sh", "keep", tmp_path, code=1).stdout, f"no questions.md in {tmp_path}")


@pytest.mark.parametrize(
    "texts, page, session, stays",
    [
        (["new"], "3f2a91bc", "s1", False),
        (NOW, "3f2a91bc", "s2", True),
        (NOW, "chosen", "s1", True),
        (NOW, "chosen", "s2", False),
    ],
    ids=["a new set", "the same set", "the same set, unfinished", "unfinished, another session"],
)
def test_a_new_set_gets_its_own_card_and_page(asked, texts, page, session, stays):
    asking = ctx_of(asked) / "asking"
    others = {"card", "explain", "opened", "silent", "parts.json"}
    for name in others:
        (asking / name).touch()
    (asking / "page").write_text(f"{page}\n")
    write_set(asked, *texts)

    asks(asked, env={"CLAUDE_CODE_SESSION_ID": session})

    assert (asking / "page").exists() == stays
    assert {name for name in others if (asking / name).exists()} == (others if texts == NOW else set())


@pytest.mark.parametrize("now", ["nobody chooses", "eachbranch chooses"], ids=["other words", "a blank less"])
def test_a_rewritten_question_loses_only_its_answer(asked, now):
    answer(asked, "1: A\n2: only the big shelf\nand the small one\n3: B\ncomment: quick")
    before = answers(asked)
    write_set(asked, NOW[0], now, *NOW[2:])

    out = asks(asked)

    has(out, "dropped: question 2 ")
    has(out, "only the big shelf\n  > and the small one\n")
    has_not(out, "question 1")
    own = [line for line in before.splitlines(True) if line.startswith("- 2 ") or "shelf" in line or "small" in line]
    assert answers(asked) == "".join(line for line in before.splitlines(True) if line not in own)


@pytest.mark.parametrize("mark", ["", " `permission`"], ids=["no permission", "a permission"])
def test_a_question_that_is_gone_loses_its_answer(recorded, mark):
    (ctx_of(recorded) / "questions.md").write_text(set_of(*NOW).replace("`Topic 6`", f"`Topic 6`{mark}"))
    asks(recorded)
    answer(recorded, "4: A\n6: B")
    write_set(recorded, *NOW[:4])

    out = asks(recorded)

    has(out, "dropped: question 6 is not in the set now")
    has(answers(recorded), "\n- 4 (")
    has_not(answers(recorded), "\n- 6 (")


def test_an_answer_that_comes_while_another_one_is_dropped_stays(asked, tmp_path):
    answer(asked, "1: A\n2: B")
    write_set(asked, NOW[0], "nobody chooses", *NOW[2:])
    filtered, saved = tmp_path / "filtered", tmp_path / "saved"
    # the filter ends after the save, or after a second when the save waits for it
    wait = f'n=0; while [ ! -e "{saved}" ] && [ "$n" -lt 10 ]; do sleep 0.1; n=$((n + 1)); done'
    env = programs(tmp_path / "slow", awk=f'"{shutil.which("awk")}" "$@"; touch "{filtered}"; {wait}')
    keep = ("ask.sh", "keep", ctx_of(asked), "build 2")
    dropping = threading.Thread(target=script, args=keep, kwargs={"env": env})
    dropping.start()
    assert until(filtered.exists)

    answer(asked, "3: B\ncomment: quick")
    saved.touch()
    dropping.join()

    assert re.findall(r"^- (\d) ", answers(asked), flags=re.MULTILINE) == ["1", "3"]
    has(answers(asked), "\n  > quick\n")


# str.split of python3, which makes the mark of a question, splits at each of these
SPACES = "".join(filter(str.isspace, map(chr, range(sys.maxunicode))))


@pytest.mark.parametrize(
    "text, other",
    [
        ("Now each branch chooses.", "Now each\n  branch \t chooses."),
        ("\n", "\r\n"),
        ("It is new.\n\n", "It is new.\n \t\n"),
        ("It is new.\n\n", "It is new.\n\n\n"),
        ("\u2714\n\n", "\u2714\n"),
        ("Nothing changes.\n\n", "Nothing changes.\n\n\n"),
        ("```text\n", "```text\n\n"),
        ("each branch", f"each{SPACES}branch"),
        ("## 2. ", "## 2.\u00a0"),
    ],
    ids=[
        "a broken line",
        "CRLF",
        "blanks in a blank line",
        "one more blank line",
        "one blank line less",
        "a blank line at the end",
        "a blank line in a code block",
        "each space of python3",
        "a no-break space in the heading",
    ],
)
def test_other_white_space_is_no_rewritten_question(asked, text, other):
    answer(asked, "1: A\n2: B")
    path = ctx_of(asked) / "questions.md"
    path.write_text(path.read_text().replace(text, other))

    has_not(asks(asked), "dropped")

    has(script("ask.sh", "chat", ctx_of(asked)).stdout, "\n3. ")
    has(state(asked), "answers: 2 of 6 ")


def test_the_used_answers_and_the_comment_of_an_earlier_set_go_with_no_word(asked):
    answer(asked, "1: A\n2: B\n3: A\ncomment: quick")
    script("ask.sh", "used", ctx_of(asked))
    write_set(asked, NOW[0], "nobody chooses")

    out = asks(asked, "review")

    has_not(out, "dropped")
    has(answers(asked), "\n- 1 (")
    for gone in ("\n- 2 (", "\n- 3 (", "quick", "- used:"):
        has_not(answers(asked), gone)


@pytest.mark.parametrize("now", [NOW[1], "nobody chooses"], ids=["the same text", "another text"])
@pytest.mark.parametrize("then", ["used", "waits", "ended"])
def test_a_new_set_asks_each_permission_again(recorded, now, then):
    def ask_for(now):
        text = set_of(NOW[0], now, *NOW[2:]).replace("`Topic 2`", "`Topic 2` `permission`")
        (ctx_of(recorded) / "questions.md").write_text(text)
        return asks(recorded, "pr")

    ask_for(NOW[1])
    answer(recorded, "1: A\n2: A")
    if then == "used":
        script("ask.sh", "used", ctx_of(recorded))
    if then == "ended":
        step(recorded, "started", "pr")

    out = ask_for(now)

    assert that_count(recorded) == ["1"]
    line = "dropped: question 2 is a permission, which counts only in the call that gave it, so its answer does not count: A"
    assert (line in out, "\n- 2 (does not count): A \u2014 the user\n" in answers(recorded)) == (then != "used",) * 2


@pytest.mark.parametrize("ends", ["used", "done"])
def test_a_permission_that_a_step_used_is_open_before_the_next_set(recorded, ends):
    (ctx_of(recorded) / "questions.md").write_text(set_of(*NOW).replace("`Topic 2`", "`Topic 2` `permission`"))
    asks(recorded, "pr")
    answer(recorded, "1: A\n2: A\n3: A\ncomment: quick")
    script("ask.sh", "used", ctx_of(recorded)) if ends == "used" else step(recorded, "done", "pr", "created #3")

    assert asked_in_chat(recorded) == ["2", "4", "5", "6", "7"]

    has_line(answer(recorded, "3: B\ncomment: slow"), "open: 2, 4, 5, 6")
    has_not(answers(recorded), "quick")
    asks(recorded, "pr")
    assert asked_in_chat(recorded) == ["2", "4", "5", "6", "7"]


@pytest.fixture
def no_new_answers(recorded):
    """A set with a permission at question 2, whose answers.md cannot change: a folder has the place of the new text."""
    (ctx_of(recorded) / "questions.md").write_text(set_of(*NOW).replace("`Topic 2`", "`Topic 2` `permission`"))
    asks(recorded, "pr")
    answer(recorded, "1: A\n2: A\n3: only the big shelf")
    (ctx_of(recorded) / "answers.md.tmp").mkdir()
    return recorded


@pytest.mark.parametrize("events", [["used"], ["used", "done"]], ids=["the same stop", "a later stop"])
def test_a_used_permission_that_cannot_go_holds_the_set_back(no_new_answers, events):
    ctx = ctx_of(no_new_answers)
    script("ask.sh", "used", ctx)
    if "done" in events:
        step(no_new_answers, "done", "pr", "created #3")
    (ctx / "asking/session").unlink(missing_ok=True)

    out = asks(no_new_answers, "pr", code=1)

    has(out, f"{ctx}/answers.md did not change")
    has(state(no_new_answers), "interrupted: pr was started")
    has_not(state(no_new_answers), "asks: pr waits")
    assert not (ctx / "asking/session").exists()
    (ctx / "answers.md.tmp").rmdir()
    asks(no_new_answers, "pr")
    has_not(answers(no_new_answers), "\n- 2 (")


def test_a_dropped_answer_is_named_when_the_set_comes_after_a_failure(no_new_answers):
    path = ctx_of(no_new_answers) / "questions.md"
    path.write_text(path.read_text().replace(NOW[2], "nobody knows"))
    asks(no_new_answers, "pr", code=1)
    assert len(copies(no_new_answers)) == 1
    (ctx_of(no_new_answers) / "answers.md.tmp").rmdir()

    has(asks(no_new_answers, "pr"), "dropped: question 3 is not the same now, so its answer does not count: own words")

    assert len(copies(no_new_answers)) == 2
    assert that_count(no_new_answers) == ["1"]


def stops_at(folder, program, words, action):
    """An environment where the call of this program with these words does the action, and does not run."""
    stopped = f'case "$*" in {words}) {action} ;; esac; exec "{shutil.which(program)}" "$@"'
    return programs(folder / "stops", **{program: stopped})


THE_END_OF_THE_SESSION = "kill -9 0"
# where asks stops: the program, its words, what happens there, the exit code, and the run that names a dropped answer
STOPS_OF_ASKS = {
    "no folder": ("mkdir", "*/questions*", "exit 1", 1, "second"),
    "killed before the drop": ("mkdir", "*/questions*", THE_END_OF_THE_SESSION, -9, "second"),
    "a part of the copy": ("cp", "*", 'head -c 400 "$1" > "$2"; exit 1', 1, "second"),
    "killed at a part of the copy": ("cp", "*", f'head -c 400 "$1" > "$2"; {THE_END_OF_THE_SESSION}', -9, "second"),
    "no new answers.md": ("mv", "*answers.md.tmp*", "exit 1", 1, "second"),
    "killed before the new answers.md": ("mv", "*answers.md.tmp*", THE_END_OF_THE_SESSION, -9, "second"),
    "the old marks stay": ("rm", "*asking/card*", "exit 1", 1, "first"),
    "killed before the old marks go": ("rm", "*asking/card*", THE_END_OF_THE_SESSION, -9, "first"),
    "no mark of the session": ("mv", "*session.new*", "exit 1", 1, "first"),
    "killed before the mark of the session": ("mv", "*session.new*", THE_END_OF_THE_SESSION, -9, "first"),
}
# what happened to the answers 1, 2, which is a permission, and 3 before the second set, and what it asks
BEFORE_THE_STOP = {
    "used": (["used"], "24567"),
    "used at an earlier stop": (["used", "done"], "1234567"),
    "not used": ([], "234567"),
}


@pytest.mark.parametrize("program, words, action, code, names", STOPS_OF_ASKS.values(), ids=STOPS_OF_ASKS)
@pytest.mark.parametrize("events, asked", BEFORE_THE_STOP.values(), ids=BEFORE_THE_STOP)
def test_the_next_call_ends_the_work_of_asks_that_stopped(
    recorded, tmp_path, events, asked, program, words, action, code, names
):
    """Question 4 has another text in the second set, so that the set gets a copy. So has question 3, when nobody used its
    answer."""
    path = ctx_of(recorded) / "questions.md"
    path.write_text(set_of(*NOW).replace("`Topic 2`", "`Topic 2` `permission`"))
    asks(recorded, "pr")
    answer(recorded, "1: A\n2: A\n3: only the big shelf\ncomment: quick")
    if "used" in events:
        script("ask.sh", "used", ctx_of(recorded))
    if "done" in events:
        step(recorded, "done", "pr", "created #3")
    changed = [NOW[3]] if events else [NOW[2], NOW[3]]
    for now in changed:
        path.write_text(path.read_text().replace(now, f"not {now}"))

    outs = {"first": asks(recorded, "pr", env=stops_at(tmp_path, program, words, action), code=code)}

    has(state(recorded), "interrupted: pr was started")
    has_not(state(recorded), "asks: pr waits")
    step(recorded, "started", "pr")
    outs["second"] = asks(recorded, "pr")
    assert "".join(asked_in_chat(recorded)) == asked
    assert ("dropped: question 3 " in outs[names], "quick" in answers(recorded)) == (not events, not events)
    assert [copy.read_text() for copy in copies(recorded)][1:] == [path.read_text()]


def test_the_page_of_an_earlier_set_goes_after_asks_that_stopped(asked, tmp_path):
    write_mark(ctx_of(asked), "page")
    write_set(asked, "new")

    asks(asked, env=stops_at(tmp_path, "rm", "*asking/card*", THE_END_OF_THE_SESSION), code=-9)
    asks(asked)

    assert not (ctx_of(asked) / "asking/page").exists()


@pytest.mark.parametrize(
    "events, starts",
    [
        ([("started", "build 2")], False),
        ([("started", "build 2"), ("note", "review: started"), ("next", "plan", "again")], False),
        (
            [("started", "build 2"), ("wish", "record", "x"), ("stop", "review", "x"), ("agent", "build 2", "a1b2")],
            False,
        ),
        ([("started", "build 2"), ("asks", "build 2")], True),
        ([("started", "build 20")], True),
        ([], True),
    ],
    ids=["it started", "a line of no step after it", "a wish, a stop and an agent after it", "it asked before", "another step", "with no start"],
)
def test_a_step_that_asks_has_a_start_before_its_wait_in_the_log(recorded, events, starts):
    write_set(recorded, *NOW)
    for words in [("note", "before"), *events]:
        step(recorded, *words)
    log = ctx_of(recorded) / "log.md"
    before = log.read_text()

    asks(recorded)

    lines = [line[19:] for line in log.read_text().removeprefix(before).splitlines()]
    assert lines == ["build 2: started, to ask"] * starts + ["asks: build 2"]


def test_a_second_try_to_ask_writes_no_second_start(built):
    write_set(built, *NOW)
    (ctx_of(built) / "questions").touch()

    asks(built, code=1)
    asks(built, code=1)

    assert (ctx_of(built) / "log.md").read_text().count("build 2: started") == 1


@pytest.mark.parametrize(
    "events, runs",
    [
        ([("started", "pr"), ("asks", "pr"), ("asks", "pr")], 1),
        ([("started", "pr"), ("skip", "comments", "no"), ("asks", "pr")], 1),
        ([("asks", "pr")], 1),
        ([("started", "pr"), ("done", "pr", "not created"), ("asks", "pr")], 1),
        ([("started", "pr"), ("started", "pr")], 2),
    ],
    ids=["two sets", "another step dropped", "with no start", "after its end", "it died"],
)
def test_state_md_counts_a_run_that_asks_one_time(recorded, events, runs):
    write_set(recorded, *NOW)
    for words in [*events, ("done", "pr", "created #3")]:
        step(recorded, *words)

    has((ctx_of(recorded) / "state.md").read_text(), f"| pr | done | {runs} |")


def test_describe_shows_the_wait_and_not_the_start_before_it(asked):
    step(asked, "started", "record")

    out = script("describe.sh", asked, ctx_of(asked), "-").stdout

    has(out, "asks: build 2")
    has_not(out, ": started")


def test_a_set_that_gets_no_copy_does_not_wait(built):
    write_set(built, *NOW)
    (ctx_of(built) / "questions").touch()

    asks(built, code=1)

    assert not (ctx_of(built) / "asking/session").exists()


@pytest.mark.parametrize("mark", ["", " `permission`"], ids=["no permission", "a permission"])
@pytest.mark.parametrize("first", [NOW[0], "nobody chooses"], ids=["the same set", "a rewritten question"])
def test_a_later_stop_asks_again_what_a_step_used(recorded, first, mark):
    def ask_for(now):
        text = set_of(now, *NOW[1:]).replace("`Topic 1`", f"`Topic 1`{mark}")
        (ctx_of(recorded) / "questions.md").write_text(text)
        return asks(recorded, "finish")

    ask_for(NOW[0])
    answer(recorded, "1: A\n2: B\n3: A\n4: A\n5: A\n6: A\ncomment: quick")
    script("ask.sh", "used", ctx_of(recorded))
    step(recorded, "done", "finish", "squashed")
    step(recorded, "started", "finish")

    has_not(ask_for(first), "dropped")

    has_not(state(recorded), "\nanswers:")
    has_not(answers(recorded), "quick")
    assert asked_in_chat(recorded) == ["1", "2", "3", "4", "5", "6", "7"]


# what happens between two questions of one step, and the answers that the second one still has. The user answers question
# 1, question 2, which has another text in the second set, and question 3, which is a permission
STOPS = {
    "answers used": "1",
    "started answers used": "1",
    "answers started used": "1",
    "answers used started": "1",
    "started answers used asks started used": "1",
    "started answers used started": "",
    "answers used started started": "",
    "answers used done": "",
    "started answers used done started": "",
    "answers used started-fix": "",
    "started answers used started-fix started": "",
    "answers": "1",
    "started answers": "1",
    "answers started started": "1",
    "answers started-fix started": "1",
    "answers done-fix": "1",
    "answers started-fix done-fix started": "1",
    "answers done": "",
    "answers done started": "",
    "started answers done": "",
    "answers started done": "",
    "answers started-fix started done": "",
}


@pytest.mark.parametrize("events, left", STOPS.items(), ids=STOPS)
def test_a_used_answer_holds_until_its_stop_ends(recorded, events, left):
    def ask_for(now):
        text = set_of(NOW[0], now, *NOW[2:]).replace("`Topic 3`", "`Topic 3` `permission`")
        (ctx_of(recorded) / "questions.md").write_text(text)
        return asks(recorded, "proof")

    actions = {
        "asks": lambda: ask_for(NOW[1]),
        "answers": lambda: answer(recorded, "1: A\n2: B\n3: A\ncomment: quick"),
        "used": lambda: script("ask.sh", "used", ctx_of(recorded)),
        "started": lambda: step(recorded, "started", "proof"),
        "done": lambda: step(recorded, "done", "proof", "proved"),
        "started-fix": lambda: step(recorded, "started", "fix"),
        "done-fix": lambda: step(recorded, "done", "fix", "fixed"),
    }
    for event in ["asks", *events.split()]:
        actions[event]()

    out = ask_for("nobody chooses")

    assert "".join(that_count(recorded)) == left
    waits = not {"used", "done"} & set(events.split())
    assert ("quick" in answers(recorded), "dropped: question 2 " in out, "dropped: question 3 " in out) == (waits,) * 3


def test_a_look_at_the_set_after_the_wait_keeps_no_used_answer(asked):
    answer(asked, "rest: recommended")
    script("ask.sh", "used", ctx_of(asked))
    step(asked, "done", "build 2", "built")
    script("ask.sh", "chat", ctx_of(asked))

    asks(asked)

    assert asked_in_chat(asked) == ["1", "2", "3", "4", "5", "6", "7"]


@pytest.mark.parametrize("used", [False, True], ids=["with no word of the step", "used"])
def test_a_later_stop_asks_again_for_the_permission_of_a_step_that_is_done(recorded, used):
    (ctx_of(recorded) / "questions.md").write_text(set_of(*NOW).replace("`Topic 1`", "`Topic 1` `permission`"))
    asks(recorded, "pr")
    answer(recorded, "1: A\nrest: recommended")
    if used:
        script("ask.sh", "used", ctx_of(recorded))

    step(recorded, "done", "pr", "created #3")

    has_not(state(recorded), "\nanswers:")
    assert answers(recorded).count("- used:") == 1
    asks(recorded, "pr")
    assert asked_in_chat(recorded) == ["1", "2", "3", "4", "5", "6", "7"]


def permission_set(kind, now="3 commits"):
    """A set with a permission: question 1 alone, or question 2 beside four other questions."""
    texts, number = ([now], 1) if kind == "alone" else (["one", now, "three", "four", "five"], 2)
    return set_of(*texts, name="pr").replace(f"`Topic {number}`", f"`Topic {number}` `permission`")


# what happens after pr asks for a permission in the session s1, which session looks then, and if the yes counts there.
# "yes s2" is the yes in the session s2
YES_COUNTS = {
    "nothing more": (["yes s1"], "s1", True),
    "a second chat": (["yes s1", "chat s1"], "s1", True),
    "the words of a call, before the start": (["yes s2", "started"], "s2", True),
    "the words of a call, after the start": (["started", "yes s2"], "s2", True),
    "the same session, before the start": (["yes s1", "started"], "s1", True),
    "a yes with no wait": (["started", "started", "yes s1"], "s1", True),
    "no session id": (["yes "], "", True),
}
YES_FALLS = {
    "a new session": (["yes s1"], "s2", False),
    "a new session, started": (["yes s1", "started"], "s2", False),
    "a new session, started two times": (["yes s1", "started", "started"], "s2", False),
    "started two times": (["yes s1", "started", "started"], "s1", False),
    "another step starts": (["yes s1", "started-fix"], "s1", False),
    "another step ran": (["yes s1", "started-fix", "done-fix"], "s1", False),
    "another step ended": (["yes s1", "done-fix"], "s1", False),
    "another step ran, a new session": (["yes s1", "started-fix", "done-fix"], "s2", False),
    "another step starts, no session id": (["yes ", "started-fix"], "", False),
    "asks again": (["yes s1", "asks s1"], "s1", False),
    "asks again two times": (["yes s1", "asks s1", "asks s1"], "s1", False),
    "asks again, a new session": (["yes s1", "asks s2"], "s2", False),
    "starts and asks again, a new session": (["yes s1", "started", "asks s2"], "s2", False),
    "asks another text": (["yes s1", "asks-other s1"], "s1", False),
    "asks another text, a new session": (["yes s1", "asks-other s2"], "s2", False),
    "after a new session gave another answer": (["yes s1", "comment s2"], "s1", False),
    "in a new session that gave another answer": (["yes s1", "comment s2"], "s2", False),
}


@pytest.mark.parametrize("kind", ["alone", "beside"])
@pytest.mark.parametrize(
    "events, session, counts", [*YES_COUNTS.values(), *YES_FALLS.values()], ids=[*YES_COUNTS, *YES_FALLS]
)
def test_a_permission_counts_only_for_the_call_that_gave_it(recorded, events, session, counts, kind):
    ctx = ctx_of(recorded)

    def asks_for(session, now="3 commits"):
        (ctx / "questions.md").write_text(permission_set(kind, now))
        asks(recorded, "pr", env={"CLAUDE_CODE_SESSION_ID": session})

    actions = {
        "yes": lambda session: answer(recorded, "1: A" if kind == "alone" else "1: A\n2: A", session=session),
        "comment": lambda session: answer(recorded, "comment: quick", session=session),
        "chat": lambda session: ask("chat", ctx, session=session),
        "asks": asks_for,
        "asks-other": lambda session: asks_for(session, "4 commits"),
        "started": lambda _: step(recorded, "started", "pr"),
        "started-fix": lambda _: step(recorded, "started", "fix"),
        "done-fix": lambda _: step(recorded, "done", "fix", "fixed"),
    }
    for event in ["asks s1", *events]:
        name, _, by = event.partition(" ")
        actions[name](by)

    chat = ask("chat", ctx, session=session)
    cards = ask("cards", ctx, session=session)

    number, others = ("1", "2") if kind == "alone" else ("2", "3456")
    assert re.findall(r'"question": "(\d)\. ', cards) == [*[number] * (not counts), *others]
    assert cards.count(ASKED_AGAIN) == (not counts)
    if kind == "beside" and not counts:
        has(chat, f"{number}. What do we do? Now {'4' if 'asks-other' in str(events) else '3'} commits. {ASKED_AGAIN}\n")
    if kind == "alone" and counts:
        has(chat, "Each question has an answer")
        has(chat, "Question 1 is a permission")
    assert kind == "alone" or "1" in that_count(recorded)


def test_a_permission_that_becomes_a_choice_loses_its_answer(recorded):
    (ctx_of(recorded) / "questions.md").write_text(permission_set("beside"))
    asks(recorded, "pr")
    answer(recorded, "1: A\n2: A")

    (ctx_of(recorded) / "questions.md").write_text(permission_set("beside").replace(" `permission`", ""))
    out = asks(recorded, "pr")

    has(out, "dropped: question 2 is not the same now")
    assert re.findall(r"^- (\d) ", answers(recorded), re.M) == ["1"]
    has(state(recorded), "\nanswers: 1 of 5 questions have an answer: ")


def test_the_state_does_not_count_a_permission_as_an_answer(recorded):
    (ctx_of(recorded) / "questions.md").write_text(permission_set("beside"))
    asks(recorded, "pr")

    answer(recorded, "2: A")
    has_not(state(recorded), "\nanswers:")

    answer(recorded, "1: A\n3: A")
    has(state(recorded), "\nanswers: 2 of 5 questions have an answer: ")


# the text of question 2 before its first option, and if python3 reads a permission there. The shell must read the same
LABELS = {
    "in the first line": ("`Topic 2` `permission` Now", True),
    "in two lines": ("`Topic 2`\n  `permission` Now", True),
    "after a code block": ("```text\n`x` `y`\n```\n\n`Topic 2` `permission` Now", True),
    "after a quote": ("> a note\n\n`Topic 2` `permission` Now", True),
    "in the text": ("`Topic 2` Now the mark is `Send` `permission`, and", False),
    "in a code block": ("```text\n`Topic 2` `permission`\n```\n\n`Topic 2` Now", False),
    "in a longer code block": ("````text\n```\n`Topic 2` `permission`\n```\n````\n\n`Topic 2` Now", False),
    "in a code block with another mark": ("~~~text\n```\n`Topic 2` `permission`\n~~~\n\n`Topic 2` Now", False),
    "after another text": ("Look: `Topic 2` `permission` Now", False),
}


@pytest.mark.parametrize("label, permits", LABELS.values(), ids=LABELS)
def test_each_script_finds_the_same_permission(recorded, label, permits):
    text = set_of(*NOW, name="pr").replace("`Topic 2` Now", label)
    text = text.replace("Nothing changes.", "The mark is `Send` `permission`.")
    (ctx_of(recorded) / "questions.md").write_text(text)
    asks(recorded, "pr")
    answer(recorded, "2: A\n3: A")

    has(state(recorded), f"\nanswers: {1 if permits else 2} of 6 ")
    assert asked_in_chat(recorded, session="s2") == ["1", *["2"] * permits, "4", "5", "6", "7"]
    asks(recorded, "pr")
    assert that_count(recorded) == [*["2"] * (not permits), "3"]


def test_a_later_stop_takes_the_answers_that_no_step_used(asked):
    answer(asked, "1: A\n2: B\n3: B\ncomment: quick")
    step(asked, "started", "build 2")
    write_set(asked, NOW[0], "nobody chooses", *NOW[2:])

    out = asks(asked)

    has(out, "dropped: question 2 ")
    has(answers(asked), "quick")
    assert asked_in_chat(asked) == ["2", "4", "5", "6", "7"]


@pytest.mark.parametrize(
    "text, line",
    [
        ("1: A\n2: B\n3: B\n4: own words", "answers: 4 of 6 questions have an answer: context/T-7/answers.md"),
        (
            "rest: recommended",
            "answers: each question has an answer, and no step used them yet: context/T-7/answers.md",
        ),
        ("comment: quick", "answers: 0 of 6 questions have an answer: context/T-7/answers.md"),
    ],
    ids=["4 of 6", "all", "a comment"],
)
def test_the_state_names_the_saved_answers(asked, text, line):
    has_not(state(asked), "\nanswers:")

    answer(asked, text)

    has_line(state(asked), line)
    step(asked, "started", "build 2")
    has_line(state(asked), line)
    has_line((ctx_of(asked) / "state.md").read_text(), line)


def test_the_state_names_no_saved_answers_that_a_step_used(asked):
    answer(asked, "rest: recommended")

    script("ask.sh", "used", ctx_of(asked))

    has_not(state(asked), "\nanswers:")


def test_the_state_names_the_saved_answers_that_came_after_the_used_ones(asked):
    answer(asked, "1: A")
    script("ask.sh", "used", ctx_of(asked))
    answer(asked, "2: A")

    has(state(asked), "answers: 2 of 6 ")


# what started after the stop. The first start of the step that asked keeps its mark, and each other one removes all marks
STARTS = {
    "it waits": [],
    "it started again": ["it"],
    "it started two times": ["it", "it"],
    "another step started": ["fix"],
}


@pytest.mark.parametrize("starts", STARTS.values(), ids=STARTS)
def test_the_state_names_no_saved_answers_of_a_dropped_step(recorded, starts):
    write_set(recorded, *NOW)
    asks(recorded, "record")
    answer(recorded, "1: A")
    for name in starts:
        step(recorded, "started", "record" if name == "it" else name)

    step(recorded, "skip", "record", "the user: drop it")

    has_not(state(recorded), "\nanswers:")


@pytest.mark.parametrize("starts", STARTS.values(), ids=STARTS)
@pytest.mark.parametrize(
    "words",
    [("skip", "review", "the user: no more review"), ("next", "record", "again"), ("next", "plan", "again")],
    ids=["skip of another step", "next", "next of another step"],
)
def test_the_state_names_the_saved_answers_of_a_step_that_stays(recorded, words, starts):
    write_set(recorded, *NOW, name="record")
    asks(recorded, "review")
    asks(recorded, "record")
    answer(recorded, "1: A")
    for name in starts:
        step(recorded, "started", "record" if name == "it" else name)

    step(recorded, *words)

    assert ("\nanswers: 1 of 6 " in state(recorded)) == ("fix" not in starts)
    has_not(answers(recorded), "- used:")
    asks(recorded, "record")
    assert asked_in_chat(recorded) == ["2", "3", "4", "5", "6", "7"]


# the lines of the log after a step asked and got a part of its answers. The version 0.1.23 marks no answers as used
NOBODY_WAITS = {
    "another step ran": ["fix: started", "fix: done \u2014 fixed"],
    "another step runs": ["fix: started"],
    "the step ended in the earlier version": ["record: started", "record: done \u2014 recorded"],
}


@pytest.mark.parametrize("lines", NOBODY_WAITS.values(), ids=NOBODY_WAITS)
def test_the_state_names_no_saved_answers_when_their_step_does_not_wait(recorded, lines):
    write_set(recorded, *NOW, name="record")
    asks(recorded, "record")
    answer(recorded, "1: A")

    append(ctx_of(recorded) / "log.md", "".join(f"- 2026-12-25 10:00 {line}\n" for line in lines))

    has_not(state(recorded), "\nanswers:")
    asks(recorded, "record")
    has(state(recorded), "\nanswers: 1 of 6 ")


def test_the_state_names_no_saved_answers_of_a_set_with_no_heading(recorded):
    write_set(recorded, *NOW, name="record")
    asks(recorded, "record")
    answer(recorded, "1: A")
    text = (ctx_of(recorded) / "questions.md").read_text()
    (ctx_of(recorded) / "questions.md").write_text(re.sub(r"# Questions: .*\n", "", text))
    step(recorded, "started", "fix")
    step(recorded, "done", "fix", "fixed")

    has_not(state(recorded), "\nanswers:")


@pytest.mark.parametrize("name", ["review", "review full"])
def test_the_state_names_the_saved_answers_of_a_step_that_stopped_before_it_asked(recorded, name):
    write_set(recorded, *NOW, name=name)
    asks(recorded, "review")
    answer(recorded, "1: A")
    (ctx_of(recorded) / "answers.md.tmp").mkdir()
    write_set(recorded, "nobody knows", *NOW[1:], name=name)
    asks(recorded, "review", code=1)

    out = state(recorded)

    has(out, "interrupted: review was started")
    has(out, "\nanswers: 1 of 6 ")


def test_a_later_stop_asks_again_what_the_user_answered_to_a_dropped_step(recorded):
    (ctx_of(recorded) / "questions.md").write_text(set_of(*NOW).replace("`Topic 2`", "`Topic 2` `permission`"))
    asks(recorded, "pr")
    answer(recorded, "1: A\n2: A")
    step(recorded, "skip", "pr", "the user: no PR")

    asks(recorded, "pr")

    assert asked_in_chat(recorded) == ["1", "2", "3", "4", "5", "6", "7"]


@pytest.mark.parametrize("verb", ["skip", "done"])
@pytest.mark.parametrize("end", ["", "\n"], ids=["no newline at the end", "a newline at the end"])
@pytest.mark.parametrize("words", ["1: A", "1: A\ncomment: quick"], ids=["an answer", "an answer and a comment"])
def test_an_ended_step_with_no_python_leaves_no_saved_answers(recorded, tmp_path, words, end, verb):
    env = {"PATH": str(links_to(tmp_path / "needed", *NEEDED.split()))}
    write_set(recorded, *NOW)
    asks(recorded, "record", env=env)
    answer(recorded, words)
    (ctx_of(recorded) / "answers.md").write_text(answers(recorded).rstrip("\n") + end)
    has(state(recorded), "answers: 1 of 6 ")

    script("step.sh", verb, ctx_of(recorded), "record", "the user: no record", env=env)

    assert re.search(r"^- used: ", answers(recorded), flags=re.MULTILINE)
    has_not(state(recorded), "\nanswers:")
    asks(recorded, "record", env=env)
    assert "".join(asked_in_chat(recorded)) == "1234567"
    has_not(answers(recorded), "quick")


# the marks of the card and of the page. With an old one, the next session explains again, or gets no card
OF_THE_PAGE = ["card", "page", "again", "explain", "opened", "silent", "parts.json"]
STAY = {"step", "session", "permits", *OF_THE_PAGE}


@pytest.mark.parametrize(
    "words, left",
    [
        (("started", "record"), {"step", "started", "permits"}),
        (("done", "record", "recorded"), set()),
        (("started", "fix"), set()),
        (("skip", "record", "the user: no record"), set()),
        (("skip", "review", "the user: no more review"), STAY),
        (("next", "plan", "the user: plan again"), STAY),
        (("note", "a note"), STAY),
    ],
    ids=["started", "done", "started of another step", "skip", "another skip", "next", "note"],
)
def test_the_end_of_a_wait_removes_its_marks(recorded, words, left):
    write_set(recorded, *NOW)
    asks(recorded, "record")
    for name in ["permits", *OF_THE_PAGE]:
        write_mark(ctx_of(recorded), name)
    assert (ctx_of(recorded) / "asking/session").exists()

    step(recorded, *words)

    assert {path.name for path in ctx_of(recorded).glob("asking/*")} == left
    assert not (ctx_of(recorded) / "answers.md").exists()
    has(state(recorded), "asks:") if "session" in left else has_not(state(recorded), "asks:")


NEEDED = (
    "bash dirname basename sed date awk grep tail head paste cat mv mkdir cp cmp rm ls sort git stat tr wc cut cksum "
    "find mktemp touch"
)


def test_asks_with_no_python_says_that_there_is_no_page(asked, tmp_path):
    answer(asked, "1: A\n2: B\n3: B")
    write_set(asked, NOW[0], "nobody chooses", *NOW[2:])

    out = asks(asked, env={"PATH": str(links_to(tmp_path / "needed", *NEEDED.split()))})

    has_line(out, "no page: no python3")
    has(out, "dropped: question 2 ")
    assert len(copies(asked)) == 2
    assert re.findall(r"^- (\d) ", answers(asked), flags=re.MULTILINE) == ["1", "3"]


@pytest.fixture
def no_tools(tmp_path):
    """The environment of a Mac with no developer tools. Its python3 opens an install window."""
    if sys.platform != "darwin":
        pytest.skip("only macOS has the python3 that opens an install window")
    stub = programs(tmp_path / "stub", **{"xcode-select": "exit 2"})["PATH"].split(":")[0]
    return {"PATH": f"{stub}:/usr/bin:/bin:{os.path.dirname(shutil.which('git'))}"}


def test_asks_with_no_python_of_a_mac_says_that_there_are_no_developer_tools(recorded, no_tools):
    write_set(recorded, *NOW)

    has_line(asks(recorded, env=no_tools), "no page: no developer tools")


def test_asks_starts_no_python_of_a_mac_for_the_saved_answers(asked, no_tools):
    answer(asked, "1: A")
    place = os.open(ctx_of(asked), os.O_RDONLY)
    # a python3 that asks starts for the answers waits for this lock
    fcntl.flock(place, fcntl.LOCK_EX)
    asking = threading.Thread(target=asks, args=(asked,), kwargs={"env": no_tools})
    asking.start()
    asking.join(10)
    waits = asking.is_alive()
    os.close(place)
    asking.join()

    assert not waits
    has(answers(asked), "\n- 1 (")


# guards for an older version of the plugin, which reads the same files


def test_the_line_of_a_wait_keeps_its_form_with_a_set(asked):
    last = (ctx_of(asked) / "log.md").read_text().splitlines()[-1]

    assert re.fullmatch(r"- \d{4}-\d\d-\d\d \d\d:\d\d asks: build 2", last)
    has_line(state(asked), "next: build 2")


def test_a_spec_that_waits_with_its_options_is_next(tmp_path):
    write_task(ctx_of(tmp_path))
    set_status(tmp_path, "options")
    step(tmp_path, "started", "spec")
    step(tmp_path, "asks", "spec")

    has_line(state(tmp_path), "next: spec")
