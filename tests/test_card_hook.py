import json
import os

import pytest

from helpers import (
    GOOD,
    LATIN,
    QUESTIONS,
    SCHEME,
    ask,
    changed,
    ctx_of,
    form,
    has,
    links_to,
    script,
    write_answers,
    write_mark,
    write_options,
)


@pytest.fixture
def folder(tmp_path):
    """The folder of the task T-7, whose set of five questions waits."""
    folder = ctx_of(tmp_path)
    folder.mkdir(parents=True)
    (folder / "questions.md").write_text(GOOD)
    return folder


def end_turn(folder, message=None, session="s1", env=None, **fields):
    """The output of the card hook at the end of a turn. With no message, the turn ends with the scheme of the set."""
    event = {"hook_event_name": "Stop", "session_id": session, "last_assistant_message": message or SCHEME, **fields}
    variables = {"HOME": None, "CLAUDE_PROJECT_DIR": folder.parents[1], "CLAUDE_CODE_SESSION_ID": session, **(env or {})}
    return script("ask.sh", "hook", "card", env=variables, stdin=json.dumps(event, ensure_ascii=False)).stdout


def card_of(out):
    """The card that the hook asks for."""
    answer = json.loads(out)["hookSpecificOutput"]
    assert answer["hookEventName"] == "Stop"
    [card] = [line for line in answer["additionalContext"].splitlines() if line.startswith("{")]
    [question] = json.loads(card)["questions"]
    return question


def labels(question):
    return [option["label"] for option in question["options"]]


def test_the_hook_asks_for_the_card(folder):
    write_answers(folder, q1="B", q4="A")
    text = ask("chat", folder)

    question = card_of(end_turn(folder, f"The step waits.\n\n{text}"))

    has(question["question"], " 3: Shelf, Message, Full shelf?")
    assert labels(question) == ["Page with an explanation", "Wizard in the chat"]


def test_the_card_counts_a_permission_of_another_session(folder):
    write_answers(folder, session="s1", q1="B", q4="A")
    text = ask("chat", folder, session="s2")

    question = card_of(end_turn(folder, text, session="s2"))

    has(question["question"], " 4: Shelf, Message, Send, Full shelf?")


@pytest.mark.parametrize(
    "answers, first",
    [
        ({"q1": "A", "q2": "A", "q3": "A"}, "Explain it in the chat"),
        ({"q1": "A", "q2": "A"}, "Page with an explanation"),
    ],
    ids=["two permissions are open", "a question and two permissions are open"],
)
def test_the_card_offers_a_page_only_when_it_can_ask_a_question(folder, answers, first):
    (folder / "questions.md").write_text(changed("`Full shelf`", "`Full shelf` `permission`"))
    write_answers(folder, **answers)
    ask("chat", folder)

    assert labels(card_of(end_turn(folder))) == [first, "Wizard in the chat"]


def test_the_card_is_in_the_page_language(folder):
    (folder / "questions.md").write_text(changed("**Page language**: English", "**Page language**: Russian"))
    ask("chat", folder)

    question = card_of(end_turn(folder))

    has(question["question"], "Схема и вопросы выше. Как будете отвечать на 5: Days, ")
    assert labels(question) == ["Страница с объяснением", "Мастер в чате"]


def test_another_locale_gets_the_card_too(folder):
    text = SCHEME.replace("A reader books a book", "Читатель бронирует книгу")
    (folder / "questions.md").write_text(changed(SCHEME, text))
    ask("chat", folder)

    has(end_turn(folder, text, env=LATIN), "additionalContext")


@pytest.mark.parametrize(
    "message",
    [" ".join(SCHEME.split()), SCHEME.replace(" ", "  "), SCHEME.replace(" ", "\N{NO-BREAK SPACE}")],
    ids=["one line", "more spaces", "other spaces"],
)
def test_white_space_in_the_message_does_not_count(folder, message):
    ask("chat", folder)

    has(end_turn(folder, message), "additionalContext")


def test_a_blank_line_in_the_scheme_does_not_count(folder):
    (folder / "questions.md").write_text(changed(SCHEME, SCHEME.replace("✗", "\n✗")))
    ask("chat", folder)

    has(end_turn(folder), "additionalContext")


def test_a_short_set_with_no_scheme_gets_no_card(folder):
    (folder / "questions.md").write_text(form(QUESTIONS[:2], scheme=None))
    text = ask("chat", folder)

    assert end_turn(folder, text) == ""


def test_each_show_gets_its_card(folder):
    script("ask.sh", "keep", folder, "build 2", env={"CLAUDE_CODE_SESSION_ID": "s1"})
    ask("chat", folder)
    has(card_of(end_turn(folder))["question"], " 5: ")
    assert end_turn(folder) == ""

    (folder / "questions.md").write_text(changed("`Shelf`", "`Place`"))
    script("ask.sh", "keep", folder, "build 3", env={"CLAUDE_CODE_SESSION_ID": "s1"})
    has(card_of(end_turn(folder))["question"], "Place")
    assert end_turn(folder) == ""

    ask("chat", folder)
    has(card_of(end_turn(folder))["question"], "Place")


ONLY = {
    "one": ("5", {}, ["Only question 5"]),
    "two": ("4,5", {}, ["Only questions 4, 5"]),
    "one of two has an answer": ("4,5", {"q5": "A"}, ["Only question 4"]),
    "each one has an answer": ("5", {"q5": "A"}, []),
}


@pytest.mark.parametrize("only, answers, first", ONLY.values(), ids=ONLY)
def test_the_question_of_the_user_comes_first(folder, only, answers, first):
    write_answers(folder, **answers)
    ask("chat", folder, "--only", only)

    question = card_of(end_turn(folder))

    has(question["question"], f" {5 - len(answers)}: ")
    assert labels(question) == [*first, "Page with an explanation", "Wizard in the chat"]


@pytest.fixture
def newest(folder):
    """The folder of a second set of the same session, of a conversation with no task. The session showed it last."""
    newest = folder.parent / "show/shelf"
    newest.mkdir(parents=True)
    (newest / "questions.md").write_text(changed("`Shelf`", "`Place`"))
    ask("chat", folder)
    ask("chat", newest)
    os.utime(folder / "asking/session", (1, 1))
    return newest


def test_the_newest_set_of_a_session_gets_the_card(folder, newest):
    """A session can start in a folder of the workspace."""
    inner = folder.parents[1] / "app/src"
    inner.mkdir(parents=True)

    has(card_of(end_turn(folder, env={"CLAUDE_PROJECT_DIR": inner}))["question"], "Place")


NO_CARD = {
    "one open question": lambda folder: write_answers(folder, q1="A", q3="A", q4="A", q5="A"),
    "the page is chosen": lambda folder: write_mark(folder, "page", "chosen\n"),
    "it had its card": lambda folder: write_mark(folder, "card", ""),
    "another scheme": lambda folder: (folder / "questions.md").write_text(changed("puts it on", "takes it from")),
    "make cannot read it": lambda folder: (folder / "questions.md").write_bytes(b"\xff" + GOOD.encode()),
}


@pytest.mark.parametrize("change", NO_CARD.values(), ids=NO_CARD)
def test_an_older_set_gets_the_card_when_the_newest_one_needs_none(folder, newest, change):
    change(newest)

    has(card_of(end_turn(folder))["question"], " 5: Days, Shelf")


def test_each_set_gets_one_card(folder, newest):
    has(card_of(end_turn(folder))["question"], "Place")
    has(card_of(end_turn(folder))["question"], "Shelf")
    assert end_turn(folder) == ""


def test_the_card_comes_when_make_cannot_mark_it(folder):
    ask("chat", folder)
    (folder / "asking").chmod(0o555)
    try:
        has(end_turn(folder), "additionalContext")
    finally:
        (folder / "asking").chmod(0o755)


# the folder of the session and HOME, from the workspace of the set
HOMES = {
    "the session is in the home folder": (".", ".", True),
    "the session is in a folder of the home folder": ("app/src", ".", True),
    "the workspace is in the home folder": ("app/src", "..", True),
    "the set is above the home folder": ("home/app", "home", False),
    "the set is above the home folder, where the session is": ("home", "home", False),
}


@pytest.mark.parametrize("place, home, asks", HOMES.values(), ids=HOMES)
def test_the_hook_looks_up_to_the_home_folder_and_into_it(folder, place, home, asks):
    workspace = folder.parents[1]
    ask("chat", folder)

    out = end_turn(folder, env={"CLAUDE_PROJECT_DIR": workspace / place, "HOME": os.path.normpath(workspace / home)})

    assert ("additionalContext" in out) == asks


def no_python(folder):
    return {"PATH": str(links_to(folder.parents[1] / "bin", "bash", "dirname"))}


def write_old_form(folder):
    (folder / "questions.md").write_text(f"# Questions: plan\n\n```text\n{SCHEME}```\n\n1. Which currency? A or B\n")


SILENT = {
    "no scheme in the message": lambda folder: {"message": SCHEME.replace("a message", "a text")},
    "no last line of the scheme": lambda folder: {"message": SCHEME[: SCHEME.index("✗")]},
    "no message": lambda folder: {"last_assistant_message": None},
    "one open question": lambda folder: write_answers(folder, q1="A", q2="A", q3="A", q4="A"),
    "the page is chosen": lambda folder: write_mark(folder, "page", "chosen\n"),
    "the page is ready": lambda folder: write_mark(folder, "page", "3f2a91bc\n"),
    "its own continuation": lambda folder: end_turn(folder) and {"stop_hook_active": True},
    "a set of another session": lambda folder: {"session": "s2"},
    "no session id": lambda folder: write_mark(folder, "session", "\n") or {"session": ""},
    "no python3": lambda folder: {"env": no_python(folder)},
    "no set": lambda folder: (folder / "questions.md").unlink(),
    "a set of the old form": write_old_form,
}


@pytest.mark.parametrize("change", SILENT.values(), ids=SILENT)
def test_the_hook_is_silent(folder, change):
    ask("chat", folder)
    has(end_turn(folder), "additionalContext")
    ask("chat", folder)

    words = change(folder) or {}

    assert end_turn(folder, **words) == ""


@pytest.mark.parametrize(
    "values, asks",
    [
        ({"deadline": "2099-01-01 08:00"}, False),
        ({"deadline": "2020-01-01 08:00"}, True),
        ({"deadline": "2099-01-01 08:00", "auto": "false"}, True),
        ({"deadline": "2099-01-01 08:00", "decide": "recommendation"}, True),
        ({}, True),
    ],
    ids=["ahead", "over", "auto mode is off", "decide recommendation", "no deadline"],
)
def test_no_card_comes_before_the_deadline(folder, values, asks):
    write_options(folder.parents[1], **values)
    write_mark(folder, "step", "build 2\n")
    ask("chat", folder)

    assert ("additionalContext" in end_turn(folder)) == asks


@pytest.mark.parametrize("name", ["spec", "proof", "comments", "change"])
def test_a_deadline_holds_back_no_card_of_a_step_outside_the_run(folder, name):
    write_options(folder.parents[1], deadline="2099-01-01 08:00")
    write_mark(folder, "step", f"{name}\n")
    ask("chat", folder)

    has(end_turn(folder), "additionalContext")


def test_the_wait_hook_ends_with_a_set(folder):
    ask("chat", folder)

    env = {"CLAUDE_PROJECT_DIR": folder, "CLAUDE_CODE_SESSION_ID": "s1"}
    assert script("ask.sh", "hook", "wait", env=env).stdout == ""
