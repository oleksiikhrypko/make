import fcntl
import json
import os
import re
import stat
import subprocess
import sys
import termios
import threading

import pytest

from helpers import (
    GOOD,
    LAST,
    LATIN,
    OLD_FORMS,
    QUESTIONS,
    SCHEME,
    SCRIPTS,
    STEPS_BY_HAND,
    STEPS_OF_THE_RUN,
    ask,
    changed,
    ctx_of,
    form,
    has,
    has_line,
    has_not,
    links_to,
    mark_of,
    programs,
    write_answers,
    write_mark,
    write_options,
)


def with_scheme(*lines):
    return form(QUESTIONS, scheme="".join(f"{line}\n" for line in lines))


def with_box(*lines):
    return changed("The book waits.\n", "The book waits.\n\n```text\n" + "\n".join(lines) + "\n```\n")


@pytest.fixture
def folder(tmp_path):
    """The folder of the task T-7 with a good set of five questions."""
    folder = ctx_of(tmp_path)
    folder.mkdir(parents=True)
    (folder / "questions.md").write_text(GOOD)
    return folder


STEPS = SCHEME.splitlines()
BROKEN = {
    "a finding with no content": (changed("Now each branch", "See r4 #1. Now each branch"), "question 2: ", "r4 #1"),
    "a requirement": (changed("Nothing changes", "It breaks R13"), "question 2: ", "R13"),
    "a pull request": (changed("Nothing changes", "As PR 12"), "question 2: ", "PR 12"),
    "a line of a file": (changed("(cart.py:12)", "in cart.py:12"), "question 3: ", "cart.py:12"),
    "a reference between pairs of brackets": (
        changed("Nothing changes.", "Nothing changes (a finding (r4 #1) of the review), as PR 12 says (r4 #2)."),
        "question 2: ",
        "PR 12 stands outside",
    ),
    "a reference in brackets with no end": (changed("Nothing changes.", "No change (of PR 12."), "question 2: ", "PR 12"),
    "a reference in the scheme": (changed("gets a message ", "gets R13 "), "scheme: ", "R13"),
    "a question that starts with a bracket": (changed("What does", "(r4 #1) What does"), "question 3: ", "bracket"),
    "a text that starts with a bracket": (changed("Now each branch", "(r4 #1) Now each"), "question 2: ", "bracket"),
    "an answer that starts with a bracket": (
        changed("Nothing changes.", "(r4 #1) Nothing changes."),
        "question 2: ",
        "bracket",
    ),
    "a label that starts with a bracket": (changed("A. One shelf", "A. (r4 #1) One shelf"), "question 2: ", "bracket"),
    "two steps": (with_scheme(STEPS[0], STEPS[3]), "scheme: ", "2 steps"),
    "eight steps": (with_scheme(*STEPS[:3], *["→ The book waits"] * 4, STEPS[3]), "scheme: ", "8 steps"),
    "a line of 76 characters": (with_scheme(*STEPS[:3], "✗ " + "x" * 74), "scheme: ", "76 characters"),
    "no broken step": (changed("✗", "→"), "scheme: ", "✗"),
    "two broken steps": (changed("→ The reader gets", "✗ The reader gets"), "scheme: ", "✗"),
    "a step with no mark": (changed("→ The reader gets", "The reader gets"), "scheme: ", "line 3"),
    "a step with a number": (changed("→ The reader gets", "→ 3. The reader gets"), "scheme: ", "line 3"),
    "a name with _": (changed("gets a message ", "gets made_from "), "scheme: ", "made_from"),
    "a name such as madeFrom": (changed("gets a message ", "gets madeFrom "), "scheme: ", "madeFrom"),
    "a function": (changed("gets a message ", "gets send() "), "scheme: ", "send()"),
    "a file name": (changed("gets a message ", "gets cart.py "), "scheme: ", "cart.py"),
    "a mark for no question": (changed("← question 3", "← question 9"), "scheme: ", "question 9"),
    "a mark for the last item": (changed("← question 3", "← question 6"), "scheme: ", "question 6"),
    "four questions with no scheme": (form(QUESTIONS[:4], scheme=None), "scheme: ", "4 questions"),
    "no last item": (form(QUESTIONS, last=None), "question 6: ", "last item"),
    "a last item with another number": (changed(f"## 6. {LAST}", f"## 8. {LAST}"), "question 8: ", "6"),
    "a number that is there two times": (
        changed("← question 3", "", changed("## 3. ", "## 2. ")),
        "question 2: ",
        "number",
    ),
    "no tab label": (changed("`Shelf` ", ""), "question 2: ", "tab label"),
    "a tab label of 13": (changed("`Shelf`", "`ShelfShelfABC`"), "question 2: ", "13 characters"),
    "one option": (
        changed("### B. As now\n\nNothing changes.\n\n", ""),
        "question 2: ",
        "1 option",
    ),
    "five options": (
        changed("Nothing changes.\n", "Nothing changes.\n" + "".join(f"\n### {x}. New\n\nText.\n" for x in "CDE")),
        "question 2: ",
        "5 options",
    ),
    "a letter that is there two times": (changed("### B. The number", "### A. The number"), "question 3: ", "letter A"),
    "an option with no text": (changed("Nothing changes.\n", ""), "question 2: ", "option B"),
    "two recommended options": (changed("### B. The number of days", "### B. The number ✔"), "question 3: ", "✔"),
    "no recommended option": (changed("### A. The last day ✔", "### A. The last day"), "question 3: ", "✔"),
    "a box of 13 lines": (with_box(*["x"] * 13), "question 5: ", "13 lines"),
    "a box line of 46 characters": (with_box("x" * 46), "question 5: ", "46 characters"),
    "no page language": (changed("**Page language**: English\n", ""), "language: ", "Page language"),
}


@pytest.mark.parametrize("text, place, problem", BROKEN.values(), ids=BROKEN)
def test_check_names_each_broken_rule(folder, text, place, problem):
    (folder / "questions.md").write_text(text)

    [line] = ask("check", folder, code=1).splitlines()

    assert line.startswith(place)
    has(line, problem)


@pytest.mark.parametrize(
    "explanation, names",
    [
        ("<!-- part: decide -->\n<p>x</p>\n", ["intro", "where"]),
        ("<!-- part: intro -->\n\n<!-- part: where -->\n<p>x</p>\n", ["intro"]),
        ("<!-- part: intro -->\n<p>x</p>\n", ["where"]),
        ("<!-- part: intro -->\n<p>x</p>\n<!-- part: where -->\n\n", ["where"]),
    ],
    ids=["no intro and no where", "an empty intro", "no where", "an empty where"],
)
def test_check_names_a_broken_rule_of_the_page(folder, explanation, names):
    (folder / "explain.html").write_text(explanation)

    assert ask("check", folder, code=1) == "".join(f"page: explain.html has no part {name}\n" for name in names)


def test_check_names_each_problem_of_a_set(folder):
    (folder / "questions.md").write_text(changed("✗", "→", changed("`Shelf` ", "")))

    places = [line.split(": ")[0] for line in ask("check", folder, code=1).splitlines()]

    assert places == ["scheme", "question 2"]


SILENT = {
    "five questions with a scheme": GOOD,
    "the limits": changed(
        "`Shelf`",
        "`ShelfShelfAB`",
        with_box(*["x" * 45] * 12).replace(
            SCHEME, "".join(["The start\n", *["→ The book waits\n"] * 5, "✗ " + "x" * 73 + "\n"])
        ),
    ),
    "a fork": form(QUESTIONS, scheme=SCHEME + "  ├─ in time: the reader takes the book\n  └─ late: no booking\n"),
    "a set with no process": with_scheme(
        "A librarian changes the limit            ← question 1",
        "→ The app reads it from three places",
        "  ├─ the paper list: 5",
        "  ├─ the settings: 3                     ← question 2",
        "  └─ the table: 10                       ← question 4",
        "✗ The values differ, and the table wins  ← question 3",
        "→ The app works with 10",
    ),
    "names of products": changed("in the app", "on an iPhone, by GitHub and macOS"),
    "a host with its port": changed("Nothing changes", "The run changes db.local:5432"),
    "two questions with no scheme": form(QUESTIONS[:2], scheme=None),
    "three questions with no scheme": form(QUESTIONS[:3], scheme=None),
    "a reference in two pairs of brackets": changed(
        "Nothing changes.", "Nothing changes (a finding (r4 #1) of the review, PR 12)."
    ),
    "a mark of a check with a variation selector": changed("The last day ✔", "The last day ✔\ufe0f"),
}


@pytest.mark.parametrize("text", SILENT.values(), ids=SILENT)
def test_check_is_silent_on_a_good_set(folder, text):
    (folder / "questions.md").write_text(text)

    assert ask("check", folder) == ""


def test_check_is_silent_on_a_good_explanation(folder):
    (folder / "explain.html").write_text("<!-- part: intro -->\n<p>x</p>\n<!-- part: where -->\n<p>y</p>\n")

    assert ask("check", folder) == ""


def test_check_needs_a_set(tmp_path):
    has(ask("check", tmp_path, code=1), f"no questions.md in {tmp_path}")


def test_chat_prints_the_open_questions(folder):
    write_answers(folder, q1="B", q3="A")

    first, _, text = ask("chat", folder).partition("\n\n")

    has(first, "End the turn")
    assert text == (
        f"```text\n{SCHEME}```\n\n"
        "2. Which shelf holds the book? Now each branch chooses.\n"
        "   A: One shelf for all (recommended) · B: As now\n\n"
        "4. Do we send the text to all branches? Now one branch has it.\n"
        "   A: Yes, all (recommended) · B: No, one\n\n"
        "5. What if the shelf is full? Now the book goes back.\n"
        "   A: A second shelf (recommended) · B: As now\n\n"
        f"6. {LAST}\n"
    )


def test_chat_asks_a_rewritten_question_again(folder):
    write_answers(folder, q2="A", q3="A")
    (folder / "questions.md").write_text(changed("Now each branch chooses", "Now nobody chooses"))

    out = ask("chat", folder)

    has(out, "\n2. Which shelf holds the book? Now nobody chooses.\n")
    has_not(out, "\n3. ")


@pytest.mark.parametrize(
    "text, answers",
    [
        (form(QUESTIONS[:2], scheme=None), {}),
        (form(QUESTIONS[:3], scheme=None), {}),
        (GOOD, {"q1": "A", "q2": "A", "q3": "A", "q4": "A"}),
    ],
    ids=["two questions with no scheme", "three questions with no scheme", "one open question of five"],
)
def test_chat_sends_a_short_set_to_the_cards(folder, text, answers):
    (folder / "questions.md").write_text(text)
    write_answers(folder, **answers)

    [line] = ask("chat", folder).splitlines()

    assert line.endswith(f'ask.sh cards "{folder}"')


def test_the_cards_of_a_short_set_keep_the_question_of_the_user(folder):
    (folder / "questions.md").write_text(form(QUESTIONS[:2], scheme=None))

    [line] = ask("chat", folder, "--only", "2").splitlines()

    assert line.endswith("--only 2")


@pytest.mark.parametrize("page", ["chosen\n", "3f2a91bc\n"], ids=["chosen", "finished"])
def test_chat_sends_no_set_with_a_page_to_the_cards(folder, page):
    """An open card holds back the wake when the page sends its answers."""
    (folder / "questions.md").write_text(form(QUESTIONS[:2], scheme=None))
    ask("chat", folder)
    write_mark(folder, "page", page)

    out = ask("chat", folder)

    has(out.splitlines()[0], "End the turn")
    has(out, "\n2. Which shelf holds the book?")


def test_chat_with_no_open_question_names_the_answers(folder):
    write_answers(folder, q1="A", q2="A", q3="A", q4="A", q5="A")

    [line] = ask("chat", folder).splitlines()

    has(line, f"{folder}/answers.md")


@pytest.mark.parametrize(
    "session, page, numbers",
    [("s1", "chosen", "12356"), ("s1", "17", "12356"), ("s2", "chosen", "46"), ("s2", "17", "123456")],
    ids=["the same session", "a finished page", "another session", "another session, a finished page"],
)
def test_chat_shows_the_questions_that_the_page_asks_again(folder, session, page, numbers):
    """Question 4 is a permission: the page does not ask it, and the yes of the first session does not count in another
    one."""
    write_answers(folder, q1="A", q2="A", q3="A", q4="A", q5="A")
    ask("chat", folder)
    ask("choose", folder)
    write_mark(folder, "page", f"{page}\n")

    out = ask("chat", folder, session=session)

    assert "".join(re.findall(r'"question": "(\d)\. ', ask("cards", folder, session=session))) == numbers
    assert ("\n2. Which shelf holds the book?" in out) == ("2" in numbers)
    assert ("\n4. Do we send the text to all branches?" in out) == (numbers == "123456")


@pytest.mark.parametrize("words, letters", [([], "BAABA"), (["--by", "agent"], "ABBBB")], ids=["the user", "the agent"])
def test_the_rest_by_the_recommendation_counts_when_the_page_asks_again(folder, words, letters):
    write_answers(folder, q1="A", q2="B", q3="B", q4="B", q5="B")
    ask("chat", folder)
    ask("choose", folder)

    ask("answer", folder, *words, stdin="rest: recommended\n")

    saved = (folder / "answers.md").read_text()
    assert "".join(re.findall(r"^- \d \(\w+\): (\w) — ", saved, flags=re.MULTILINE)) == letters


def test_chat_registers_the_session(folder):
    write_mark(folder, "card")

    ask("chat", folder, session="s2")

    assert (folder / "asking/session").read_text() == "s2\n"
    assert not (folder / "asking/card").exists()


@pytest.mark.parametrize("verb", ["chat", "keep"])
def test_a_reader_never_finds_a_session_that_is_half_written(folder, verb):
    ask("chat", folder, session="s1")

    with open(folder / "asking/session") as before:
        ask(verb, folder, session="s2")

        assert before.read() == "s1\n"
    assert (folder / "asking/session").read_text() == "s2\n"


@pytest.mark.parametrize(
    "page, session, stays",
    [("chosen\n", "s2", False), ("chosen\n", "s1", True), ("3f2a91bc\n", "s2", True), ("3f2a91bc\n", "s1", True)],
    ids=["unfinished, another session", "unfinished, the same", "finished, another session", "finished, the same"],
)
def test_an_unfinished_page_of_another_session_is_not_chosen(folder, page, session, stays):
    ask("chat", folder, session="s1")
    write_mark(folder, "page", page)

    ask("chat", folder, session=session)

    assert (folder / "asking/page").exists() == stays


def test_a_page_belongs_to_the_session_that_chose_it(folder):
    ask("chat", folder, session="s1")

    ask("choose", folder, session="s2")
    ask("chat", folder, session="s2")

    assert (folder / "asking/session").read_text() == "s2\n"
    assert (folder / "asking/page").read_text() == "chosen\n"


@pytest.mark.parametrize("page, there", [("3f2a91bc\n", True), ("chosen\n", False)], ids=["finished", "unfinished"])
def test_chat_ends_with_the_line_of_a_finished_page(folder, page, there):
    write_mark(folder, "page", page)
    (folder / "questions.html").touch()

    out = ask("chat", folder)

    assert out.endswith(f"{folder}/questions.html\n") == there


@pytest.mark.parametrize("text", [GOOD, form(QUESTIONS[:2], scheme=None)], ids=["five questions", "a short set"])
def test_chat_ends_with_the_deadline(folder, tmp_path, text):
    """An open card holds back the wake at the deadline, so a short set also stands in the chat."""
    (folder / "questions.md").write_text(text)
    write_mark(folder, "step", "build 2\n")
    write_options(tmp_path, deadline="2099-01-01 08:00")

    lines = ask("chat", folder).splitlines()

    has(lines[0], "End the turn")
    has(lines[-1], "2099-01-01 08:00")
    for way in ("wizard", "page", "1A"):
        has(lines[-1], way)


def test_chat_with_a_deadline_offers_no_page_for_a_permission(folder, tmp_path):
    """The agent gives no permission, also after the deadline."""
    write_answers(folder, q1="A", q2="A", q3="A", q5="A")
    write_mark(folder, "step", "build 2\n")
    write_options(tmp_path, deadline="2099-01-01 08:00")

    line = ask("chat", folder).splitlines()[-1]

    for words in ("wizard", "explain", "1A", "cannot answer for you", "2099-01-01 08:00"):
        has(line, words)
    has_not(line, "page")
    has_not(line, "by the recommendation")


@pytest.mark.parametrize(
    "name, counts",
    [*((name, True) for name in STEPS_OF_THE_RUN), *((name, False) for name in STEPS_BY_HAND), ("", False)],
)
def test_a_deadline_counts_only_for_a_step_of_the_run(folder, tmp_path, name, counts):
    write_options(tmp_path, deadline="2099-01-01 08:00")
    ask("keep", folder, *filter(None, [name]))

    assert ("2099-01-01 08:00" in ask("chat", folder)) == counts


def test_chat_with_a_deadline_that_is_over_is_as_with_none(folder, tmp_path):
    write_mark(folder, "step", "build 2\n")
    with_none = ask("chat", folder)
    write_options(tmp_path, deadline="2020-01-01 08:00")

    assert ask("chat", folder) == with_none


def test_chat_names_a_request_for_an_explanation(folder):
    write_mark(folder, "explain", "question 2\nwhat is a shelf?\n")

    first = ask("chat", folder).splitlines()[0]

    has(first, "question 2 what is a shelf?")


def test_chat_names_no_request_when_only_a_permission_is_open(folder):
    write_mark(folder, "page", "3f2a91bc\n")
    write_mark(folder, "explain", "question 2\nwhat is a shelf?\n")
    write_answers(folder, q1="A", q2="A", q3="A", q5="A")

    first = ask("chat", folder).splitlines()[0]

    has(first, "End the turn")


ALL = {"q1": "A", "q2": "A", "q3": "A", "q4": "A", "q5": "A"}
ONLY_THE_PERMISSION = {name: answer for name, answer in ALL.items() if name != "q4"}
NOT_READY, END = "The user chose the page, and it is not ready", "End the turn"
# what stands in asking/, the saved answers, the session of the next chat, and the start of its first line
FIRST_LINES = {
    "chosen": ({"page": "chosen"}, {}, "s1", NOT_READY),
    "chosen, one answer came": ({"page": "chosen"}, {"q1": "A"}, "s1", NOT_READY),
    "chosen again after the last answer": ({"page": "chosen", "again": ""}, ALL, "s1", NOT_READY),
    "chosen, and a permission is open": ({"page": "chosen"}, ONLY_THE_PERMISSION, "s1", END),
    "chosen, and nothing is open": ({"page": "chosen"}, ALL, "s1", "Each question has an answer"),
    "chosen, and a request to explain": (
        {"page": "chosen", "explain": "question 2\n"},
        {},
        "s1",
        "The user did not understand",
    ),
    "chosen in another session": ({"page": "chosen"}, {}, "s2", END),
    "finished": ({"page": "17"}, {}, "s1", END),
}


@pytest.mark.parametrize("marks, answers, session, start", FIRST_LINES.values(), ids=FIRST_LINES)
def test_the_first_line_of_chat_names_a_page_that_is_not_ready(folder, marks, answers, session, start):
    """The user can close the conversation before the page is ready. Then nothing else says that they wait for it."""
    write_answers(folder, **answers)
    ask("chat", folder)
    for name, text in marks.items():
        write_mark(folder, name, f"{text}\n")

    line = ask("chat", folder, session=session).splitlines()[0]

    assert line.startswith(start)


def test_only_the_first_line_of_chat_names_a_page_that_is_not_ready(folder, tmp_path):
    write_mark(folder, "step", "build 2\n")
    write_options(tmp_path, deadline="2099-01-01 08:00")
    before = ask("chat", folder).split("\n", 1)
    ask("choose", folder)

    after = ask("chat", folder).split("\n", 1)

    assert after[1] == before[1]
    has(after[0], "is not ready")
    has(after[0], before[0])


def test_chat_keeps_the_question_of_the_user(folder):
    out = ask("chat", folder, "--only", "5")
    has(out, "\n1. ")
    assert (folder / "asking/only").read_text() == "5\n"

    ask("chat", folder)

    assert not (folder / "asking/only").exists()


TWO_PERMISSIONS = changed("`Full shelf`", "`Full shelf` `permission`")
PAGE, IN_CHAT = "A page is needed", "Explain it in the chat"
# the page asks no permission
LAST_CARDS = {
    "a question and two permissions are open": ({"q1": "A", "q2": "A"}, [], PAGE),
    "two permissions are open": ({"q1": "A", "q2": "A", "q3": "A"}, [], IN_CHAT),
    "each question has an answer": ({"q1": "A", "q2": "A", "q3": "A", "q4": "A", "q5": "A"}, [], PAGE),
    "the user answers a question and a permission": ({}, ["--only", "3,4"], PAGE),
    "the user answers only a permission": ({}, ["--only", "4"], IN_CHAT),
}


@pytest.mark.parametrize("answers, only, offer", LAST_CARDS.values(), ids=LAST_CARDS)
def test_the_last_card_offers_a_page_only_when_it_can_ask_a_question_of_the_cards(folder, answers, only, offer):
    (folder / "questions.md").write_text(TWO_PERMISSIONS if len(answers) < 5 else GOOD)
    write_answers(folder, **answers)

    last = json.loads(ask("cards", folder, *only))[-1]["questions"][-1]

    assert [option["label"] for option in last["options"]] == ["Nothing, go on", offer]


def test_a_number_that_is_no_question_is_refused(folder):
    has(ask("cards", folder, "--only", "6", code=1), "6")


@pytest.fixture
def session():
    """The process of a session, in a terminal or with none, and the environment that it gives to its commands."""
    opened = []

    def start(terminal, entrypoint="claude-vscode"):
        main, side = os.openpty()
        own = {"stdin": side, "preexec_fn": lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0)} if terminal else {}
        opened.append((subprocess.Popen(["sleep", "60"], start_new_session=True, **own), main, side))
        return {"CLAUDE_CODE_ENTRYPOINT": entrypoint, "CLAUDE_PID": str(opened[-1][0].pid)}

    yield start
    for process, *ends in opened:
        process.kill()
        process.wait()
        for end in ends:
            os.close(end)


def test_cards_are_calls_of_four(folder, session):
    calls = json.loads(ask("cards", folder, env=session(terminal=False)))

    assert [[card["header"] for card in call["questions"]] for call in calls] == [
        ["Days", "Shelf", "Message", "Send"],
        ["Full shelf", "More"],
    ]
    first, last = calls[0]["questions"][0], calls[1]["questions"][1]
    assert first["question"] == "1. How do we count three days? Now it is 72 hours, and a closed day counts too."
    assert first["options"] == [
        {
            "label": "B: Working days (recommended)",
            "description": "The reader gets three open days. The check must read a calendar.",
            "preview": "Fri → Sat 1 → Mon 2 → Tue 3\n\nRisk: a wrong calendar",
        },
        {"label": "A: Four days in a row", "description": "One number changes. A book stays one day longer."},
    ]
    assert last["question"] == f"6. {LAST}"
    assert len(last["options"]) == 2


TERMINALS = {
    "a terminal": lambda session, tmp_path: session(terminal=True, entrypoint="cli"),
    "a terminal that VS Code opened": lambda session, tmp_path: session(terminal=True),
    "no entry point": lambda session, tmp_path: session(terminal=True, entrypoint=None),
    "another program with no terminal": lambda session, tmp_path: session(terminal=False, entrypoint="sdk-py"),
    "no process": lambda session, tmp_path: {**session(terminal=False), "CLAUDE_PID": None},
    "a process that is gone": lambda session, tmp_path: {**session(terminal=False), "CLAUDE_PID": "999999999"},
    "a computer with no ps": lambda session, tmp_path: {
        **session(terminal=False),
        "PATH": str(links_to(tmp_path / "programs", "dirname", "python3")),
    },
    "a ps that does not end": lambda session, tmp_path: {
        **session(terminal=False),
        **programs(tmp_path / "programs", ps="exec sleep 60"),
    },
}


@pytest.mark.parametrize("env", TERMINALS.values(), ids=TERMINALS)
def test_a_card_in_a_terminal_has_the_box_in_the_description(folder, tmp_path, session, env):
    """Claude Code refuses there a card whose option has a preview. When make cannot know the place, the card has none."""
    calls = json.loads(ask("cards", folder, env=env(session, tmp_path)))

    options = [option for call in calls for card in call["questions"] for option in card["options"]]
    assert {key for option in options for key in option} == {"label", "description"}
    assert [option["description"] for option in options[:2]] == [
        "The reader gets three open days. The check must read a calendar. "
        "Fri → Sat 1 → Mon 2 → Tue 3. Risk: a wrong calendar.",
        "One number changes. A book stays one day longer.",
    ]


IN_ONE_TEXT = {
    "arrows and an empty line": (
        ["Приём в пятницу в 15:00", "→ среда, 15:00: «Придёте?»", "", "Риск: два сообщения мешают", "Изменить потом: легко"],
        "Приём в пятницу в 15:00 → среда, 15:00: «Придёте?». Риск: два сообщения мешают. Изменить потом: легко.",
    ),
    "a fork": (
        ["The booking ends", "  ├─ the reader came", "  └─ nobody came", "Risk: no"],
        "The booking ends ├─ the reader came └─ nobody came. Risk: no.",
    ),
    "lines with an end mark": (
        ["Who waits?", "Nobody!", "Monday:", "two books,", "one map."],
        "Who waits? Nobody! Monday: two books, one map.",
    ),
    "an arrow at the start": (["→ a message", "✗ no answer"], "→ a message. ✗ no answer."),
    "columns": (["Friday    4", "Monday    3"], "Friday 4. Monday 3."),
}


@pytest.mark.parametrize("box, text", IN_ONE_TEXT.values(), ids=IN_ONE_TEXT)
def test_the_box_becomes_one_text(folder, session, box, text):
    (folder / "questions.md").write_text(with_box(*box).replace("The book waits.\n", "The book waits\n"))

    calls = json.loads(ask("cards", folder, "--only", "5", env=session(terminal=True)))

    assert calls[0]["questions"][0]["options"][0]["description"] == f"The book waits. {text}"


NO_OPTION = "### C. No option\n\nText.\n\n## 9. No question\n\n"
CODE_BLOCKS = {
    "a block in a longer one": f"````markdown\n```text\nx\n```\n{NO_OPTION}````",
    "a mark of the other kind in a block": f"~~~text\n```\n{NO_OPTION}~~~",
    "a mark with a word in a block": f"```text\n```text\n{NO_OPTION}```",
    "a longer mark at the end": f"```text\n{NO_OPTION}````",
    "marks with spaces": f"  ```text\n{NO_OPTION}  ```  ",
}


@pytest.mark.parametrize("block", CODE_BLOCKS.values(), ids=CODE_BLOCKS)
def test_cards_have_no_option_and_no_question_of_a_code_block(folder, block):
    (folder / "questions.md").write_text(changed("Nothing changes.\n", f"Nothing changes.\n\n{block}\n"))

    cards = [card for call in json.loads(ask("cards", folder)) for card in call["questions"]]

    assert [card["question"].split(".")[0] for card in cards] == ["1", "2", "3", "4", "5", "6"]
    assert [option["label"] for option in cards[1]["options"]] == ["A: One shelf for all (recommended)", "B: As now"]


def test_cards_leave_out_the_answered_questions(folder):
    write_answers(folder, q1="A", q2="A", q4="B")

    [call] = json.loads(ask("cards", folder))

    assert [card["question"].split(".")[0] for card in call["questions"]] == ["3", "5", "6"]


def test_cards_of_one_question(folder):
    [call] = json.loads(ask("cards", folder, "--only", "5"))

    assert [card["question"].split(".")[0] for card in call["questions"]] == ["5", "6"]


GERMAN = {"recommended": "empfohlen", "more": "Mehr", "nothing": "Nichts, weiter", "page": "Eine Seite"}


def test_the_fixed_words_follow_the_page_language(folder):
    out = {}
    for language, last in [("Russian", "Что ещё учесть?"), ("English", LAST)]:
        (folder / "questions.md").write_text(form(QUESTIONS, language=language, last=last))
        out[language] = ask("chat", folder) + json.loads(ask("cards", folder))[1]["questions"][1]["options"][0]["label"]

    has(out["Russian"], "A: One shelf for all (рекомендую)")
    has(out["Russian"], "6. Что ещё учесть?\n")
    has(out["Russian"], "Ничего, продолжайте")
    has(out["English"], "A: One shelf for all (recommended)")
    has(out["English"], "Nothing, go on")


def form_of(word):
    """One text, or the texts for the numbers, which need `other`, and the names in braces."""
    texts = {"text": word} if isinstance(word, str) else word
    return {"text", "other"} & texts.keys(), {tuple(sorted(re.findall(r"{\w+}", text))) for text in texts.values()}


def test_each_language_of_make_has_the_words_of_the_english_one():
    built_in = json.loads((SCRIPTS.parent / "skills/show/words.json").read_text(encoding="utf-8"))

    forms = {
        language: {key: form_of(word) for key, word in words.items() if key != "names"}
        for language, words in built_in.items()
    }

    assert forms == dict.fromkeys(built_in, forms["en"])


def test_the_fixed_words_of_another_language_come_from_the_agent(folder):
    (folder / "questions.md").write_text(form(QUESTIONS, language="German"))

    [line] = ask("chat", folder).splitlines()
    refused = ask("cards", folder, code=1)
    words = json.loads(line[line.index("{") :])
    words["German"].update(GERMAN)
    write_mark(folder, "words.json", json.dumps(words))

    has(line, "asking/words.json")
    has(refused, "asking/words.json")
    has(ask("chat", folder), "A: One shelf for all (empfohlen)")


def write_german(folder, change):
    """The words of asking/words.json as the agent wrote them, with this change."""
    (folder / "questions.md").write_text(form(QUESTIONS, language="German"))
    order = ask("chat", folder)
    words = json.loads(order[order.index("{") :])
    write_mark(folder, "words.json", change(words["German"], words))


def with_words(**changed):
    return lambda german, words: german.update(changed) or json.dumps(words)


WRONG_WORDS = {
    "a word is not there": (lambda german, words: german.pop("then") and json.dumps(words), "this form: then"),
    "a number in place of a word": (with_words(next=5), "this form: next"),
    "a text in place of the forms": (with_words(yours="{count} Antworten", asked="Fragen"), "this form: asked, yours"),
    "forms with no form for all numbers": (with_words(yours={"one": "eine Antwort"}), "this form: yours"),
    "a form that is no text": (with_words(yours={"one": 1, "other": "Antworten"}), "this form: yours"),
    "the words of another language": (lambda german, words: json.dumps({"French": german}), "this form: recommended, asked_again, more"),
    "broken JSON": (lambda german, words: json.dumps(words)[:-1], "another form: Expecting ',' delimiter: line 1 "),
    "a list": (lambda german, words: json.dumps([words]), "another form: "),
    "a text in place of the words": (lambda german, words: json.dumps({"German": "Wörter"}), "another form: "),
}


@pytest.mark.parametrize("change, why", WRONG_WORDS.values(), ids=WRONG_WORDS)
def test_wrong_fixed_words_of_the_agent_are_named(folder, change, why):
    write_german(folder, change)

    order, reason = ask("chat", folder).splitlines()

    has(order, "asking/words.json")
    has(reason, why)


def test_a_language_with_one_form_for_all_numbers_needs_no_other_one(folder):
    write_german(folder, with_words(yours={"other": "{count} Antworten"}))

    has(ask("chat", folder), "1. How do we count")


def test_the_words_of_another_set_are_not_the_words_of_this_language(folder):
    (folder / "questions.md").write_text(form(QUESTIONS, language="German"))
    write_mark(folder, "words.json", json.dumps({"French": {"recommended": "conseillé"}}))

    has(ask("chat", folder), "asking/words.json")


@pytest.mark.parametrize("text", OLD_FORMS.values(), ids=OLD_FORMS)
def test_chat_names_a_set_of_the_old_form(folder, text):
    (folder / "questions.md").write_text(text)

    [line] = ask("chat", folder).splitlines()

    has(line, "new form")
    has(ask("check", folder, code=1), "new form")


OTHER_VERBS = {
    "the cards": ("cards", None),
    "the recommendation": ("answer", "rest: recommended\n"),
    "an answer": ("answer", "1: A\n"),
    "a comment": ("answer", "comment: a note\n"),
    "the page": ("build", None),
}


@pytest.mark.parametrize("text", OLD_FORMS.values(), ids=OLD_FORMS)
@pytest.mark.parametrize("verb, words", OTHER_VERBS.values(), ids=OTHER_VERBS)
def test_a_set_of_the_old_form_gets_no_card_no_answer_and_no_page(folder, text, verb, words):
    (folder / "questions.md").write_text(text)
    parts = {"decide": "<p>x</p>", "intro": "<p>x</p>", "where": "<pre class='scheme'>x</pre>"}
    (folder / "explain.html").write_text("".join(f"<!-- part: {name} -->\n{part}\n" for name, part in parts.items()))
    ask("keep", folder)

    has(ask(verb, folder, stdin=words, code=1), "new form")

    assert not (folder / "answers.md").exists()
    assert not (folder / "questions.html").exists()


def test_answers_are_saved_word_for_word(folder):
    lines = "2: B is too far\nrest: is fine\ncomment: again"
    comment = f'Also "the $HOME shelf"\n  2: is no answer here\n{lines}\n\n`rm -rf` and \\n stay'

    first = ask("answer", folder, stdin="1: A\n3: until Tuesday,\nor \"$5\"\n")
    out = ask("answer", folder, stdin=f"rest: recommended\ncomment: {comment}\n")

    has_line(first, "open: 2, 4, 5")
    has_line(out, "open: 4")
    assert (folder / "answers.md").read_text() == (
        "# Answers\n\n"
        f"- 1 ({mark_of(1)}): A — the user\n"
        f"- 2 ({mark_of(2)}): A — by the recommendation\n"
        f"- 3 ({mark_of(3)}): own words — the user\n"
        "  > until Tuesday,\n"
        '  > or "$5"\n'
        f"- 5 ({mark_of(5)}): A — by the recommendation\n"
        "- comment — the user\n"
        '  > Also "the $HOME shelf"\n'
        "  >   2: is no answer here\n"
        "  > 2: B is too far\n"
        "  > rest: is fine\n"
        "  > comment: again\n"
        "  > \n"
        "  > `rm -rf` and \\n stay\n"
    )


# the last card shows the comment with the number of the last item
BY_ITS_NUMBER = {
    "all the text after it": (
        GOOD,
        '1: A\n6: mail them,\n\n2: B\nrest: is fine\nrest: recommended by you\n  rest: recommended\n6: "$5"',
        [
            "- 1 ({}): A — the user",
            "- comment — the user",
            "  > mail them,",
            "  > ",
            "  > 2: B",
            "  > rest: is fine",
            "  > rest: recommended by you",
            "  >   rest: recommended",
            '  > 6: "$5"',
        ],
    ),
    "after own words of the question before it": (
        GOOD,
        "1: A\n5: a third shelf\n6: mail them",
        [
            "- 1 ({}): A — the user",
            "- 5 ({}): own words — the user",
            "  > a third shelf",
            "- comment — the user",
            "  > mail them",
        ],
    ),
    "a shorter set, where a question of the long one has this number": (
        form(QUESTIONS[:2]),
        "1: A\n3: mail them",
        ["- 1 ({}): A — the user", "- comment — the user", "  > mail them"],
    ),
    "after the rest": (
        form(QUESTIONS[:1]),
        "rest: recommended\n2: mail them",
        ["- 1 ({}): B — by the recommendation", "- comment — the user", "  > mail them"],
    ),
    "with no text": (GOOD, "1: A\n6:", ["- 1 ({}): A — the user"]),
    "before the rest": (
        form(QUESTIONS[:2]),
        "1: A\n3: mail them\nrest: recommended",
        [
            "- 1 ({}): A — the user",
            "- 2 ({}): A — by the recommendation",
            "- comment — the user",
            "  > mail them",
        ],
    ),
    "with more lines before the rest": (
        form(QUESTIONS[:1]),
        "2: mail them,\n\n1: is no answer here\n\nrest: recommended \n",
        [
            "- 1 ({}): B — by the recommendation",
            "- comment — the user",
            "  > mail them,",
            "  > ",
            "  > 1: is no answer here",
        ],
    ),
    "with no text before the rest": (
        form(QUESTIONS[:1]),
        "2:\nrest: recommended",
        ["- 1 ({}): B — by the recommendation"],
    ),
    "before the rest and one more answer": (
        form(QUESTIONS[:2]),
        "3: mail them\nrest: recommended\n1: A",
        [
            "- 1 ({}): A — the user",
            "- 2 ({}): A — by the recommendation",
            "- comment — the user",
            "  > mail them",
        ],
    ),
    "in the text after the word comment": (
        GOOD,
        "1: A\ncomment: mail them\n6: and call them\nrest: recommended",
        [
            "- 1 ({}): A — the user",
            "- comment — the user",
            "  > mail them",
            "  > 6: and call them",
            "  > rest: recommended",
        ],
    ),
}


@pytest.mark.parametrize("text, words, lines", BY_ITS_NUMBER.values(), ids=BY_ITS_NUMBER)
def test_the_number_of_the_last_item_is_the_comment(folder, text, words, lines):
    (folder / "questions.md").write_text(text)

    ask("answer", folder, stdin=words)

    marked = [line.format(mark_of(int(line[2]))) if line[2].isdigit() else line for line in lines]
    assert (folder / "answers.md").read_text() == "\n".join(["# Answers", "", *marked, ""])


def test_a_line_that_starts_with_spaces_belongs_to_the_words_before_it(folder):
    has_line(ask("answer", folder, stdin="1: A\n2: two shelves\n  1: and a third one"), "open: 3, 4, 5")

    has((folder / "answers.md").read_text(), "own words — the user\n  > two shelves\n  >   1: and a third one\n")


def test_another_locale_changes_no_letter(folder):
    (folder / "questions.md").write_text(form(QUESTIONS, language="Russian", last="Что ещё учесть?"))

    has(ask("chat", folder, env=LATIN), "\n6. Что ещё учесть?\n")
    ask("answer", folder, stdin="comment: ещё одна полка\n", env=LATIN)

    has((folder / "answers.md").read_text(), "\n  > ещё одна полка\n")


def test_a_second_comment_adds_to_the_first(folder):
    for comment in ("one", "two", "two"):
        ask("answer", folder, stdin=f"comment:\n{comment}\n")

    assert (folder / "answers.md").read_text() == "# Answers\n\n- comment — the user\n  > one\n  > two\n"


def test_a_new_answer_takes_the_place_of_the_old_one(folder):
    ask("answer", folder, stdin="1: my own\nwords")
    ask("answer", folder, stdin="1: b")

    assert (folder / "answers.md").read_text() == f"# Answers\n\n- 1 ({mark_of(1)}): B — the user\n"


def test_an_empty_line_can_stand_before_the_first_answer(folder):
    has_line(ask("answer", folder, stdin="\n1: A\n"), "open: 2, 3, 4, 5")


def test_an_answer_names_the_kept_set(folder):
    ask("keep", folder)
    [kept] = (folder / "questions").iterdir()

    has_line(ask("answer", folder, stdin="1: A"), f"set: {kept}")


@pytest.mark.parametrize(
    "text, problem",
    [
        ("1: A\n2: C", "question 2: "),
        ("1: A\n2:", "question 2: "),
        ("1: A\n7: A", "question 7: "),
        ("1: A\nrest: as you like", "rest: "),
        ("rest: recommended\nand more", "rest: "),
        ("yes\n1: A", "yes"),
        ("", "no answer"),
        ("1: A\n2: two shelves\n1: and a third one", "question 1: it is there two times"),
        ("rest: recommended\n1: A\nrest: recommended", "rest: it is there two times"),
        ("1: A\n6: mail them\ncomment: and call them", "question 6: it is the comment"),
        ("6: mail them\nrest: recommended\ncomment: and call them", "question 6: it is the comment"),
        ("rest: recommended\n6: mail them\nrest: recommended", "rest: it is there two times"),
        ("6: mail them\nrest: recommended\n6: and call them", "question 6: it is there two times"),
        ("6: mail them\nrest: recommended\nand call them", "rest: "),
        ("6:", "no answer"),
    ],
    ids=[
        "a letter",
        "no text",
        "a number",
        "the rest",
        "a line after the rest",
        "no number",
        "nothing",
        "a question two times",
        "the rest two times",
        "the comment by its number and by its word",
        "the comment by its number and by its word after the rest",
        "the rest before and after the number of the comment",
        "the number of the comment two times",
        "a line after the rest that ends the comment",
        "a comment with no text",
    ],
)
def test_an_unknown_letter_saves_nothing(folder, text, problem):
    has(ask("answer", folder, stdin=text, code=1), problem)

    assert not (folder / "answers.md").exists()


def test_the_agent_gives_no_permission(folder):
    out = ask("answer", folder, "--by", "agent", stdin="4: A", code=1)
    ask("answer", folder, "--by", "agent", stdin="1: B\nrest: recommended")

    has(out, "question 4: ")
    saved = [f"- {number} ({mark_of(number)}): {letter} — the agent" for number, letter in zip([1, 2, 3, 5], "BAAA")]
    assert (folder / "answers.md").read_text().splitlines()[2:] == saved


@pytest.mark.parametrize("again", [False, True], ids=["a set that waits", "a page that asks again"])
def test_an_answer_of_the_user_stays_when_the_agent_answers(folder, again):
    ask("chat", folder)
    ask("answer", folder, stdin="1: B\n3: until Tuesday\n4: B\nrest: recommended")
    before = (folder / "answers.md").read_text()
    if again:
        ask("choose", folder)
    assert (folder / "asking/again").exists() == again

    out = ask("answer", folder, "--by", "agent", stdin="1: A\n2: B\n3: A")

    assert (folder / "answers.md").read_text() == before
    has_line(out, "not saved, because the user answered: 1, 2, 3")


def test_the_agent_answers_what_the_user_left_open(folder):
    write_answers(folder, q1="B", q2="A")
    text = (folder / "answers.md").read_text()
    (folder / "answers.md").write_text(text.replace(mark_of(2), "00000000"))

    first = ask("answer", folder, "--by", "agent", stdin="2: A\n3: A")
    second = ask("answer", folder, "--by", "agent", stdin="3: B")

    has_not(first + second, "not saved")
    assert (folder / "answers.md").read_text().splitlines()[2:] == [
        f"- 1 ({mark_of(1)}): B — the user",
        f"- 2 ({mark_of(2)}): A — the agent",
        f"- 3 ({mark_of(3)}): B — the agent",
    ]


CLOSED = {"address": "http://127.0.0.1:1/secret", "state": "closed", "version": "17", "saved": {"1": {"choice": "B"}}}
ACCEPTED = {"state": "accepted", "version": "17"}


@pytest.mark.parametrize(
    "words, page",
    [("1: A", CLOSED), ("comment: a note", CLOSED), ("rest: recommended", ACCEPTED)],
    ids=["a question is open", "only a comment", "only a permission is open"],
)
def test_the_last_answer_of_the_page_changes_the_file_of_a_closed_session(folder, words, page):
    """An older answer in the file would come back with the page. The page asks no permission."""
    path = folder / "questions.live.js"
    path.write_text(f"makeLive({json.dumps(CLOSED)});\n")
    path.chmod(0o600)

    has(ask("answer", folder, stdin=words, session="s2"), "open: ")

    assert path.read_text() == f"makeLive({json.dumps(page)});\n"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_the_page_of_a_closed_session_says_that_the_agent_answered(folder):
    """It is not accepted: the page keeps the choices that the user did not send, and its text to copy has them."""
    path = folder / "questions.live.js"
    path.write_text(f"makeLive({json.dumps(CLOSED)});\n")

    has(ask("answer", folder, "--by", "agent", stdin="rest: recommended"), "open: 4")

    assert path.read_text() == f"makeLive({json.dumps({'state': 'decided', 'version': '17'})});\n"


def test_the_answers_of_a_set_with_no_page_make_no_file_for_a_page(folder):
    ask("answer", folder, stdin="rest: recommended")

    assert not list(folder.glob("*.live.js"))


def test_two_programs_can_write_the_file_of_a_page_at_the_same_time(folder):
    """An answer in the chat comes while the program of the page can still run."""
    write = """import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import questions
for number in range(500): questions.write_side_file(Path(sys.argv[2]), {"version": number})"""
    command = [sys.executable, "-I", "-B", "-c", write, SCRIPTS, folder / "questions.live.js"]

    writers = [subprocess.Popen(command, stderr=subprocess.PIPE, text=True) for _ in range(2)]

    assert [writer.communicate()[1] for writer in writers] == ["", ""]
    assert [path.name for path in folder.glob("*.live.js*")] == ["questions.live.js"]


@pytest.mark.parametrize("steps, there", [(["build 2"], True), ([], False)], ids=["a step", "a conversation"])
def test_used_answers_end_the_wait_of_a_conversation(folder, steps, there):
    ask("keep", folder, *steps)
    ask("answer", folder, stdin="1: A")

    ask("used", folder)

    assert (folder / "asking").exists() == there
    assert (folder / "asking/step").exists() == there
    assert not (folder / "asking/session").exists()
    last = (folder / "answers.md").read_text().splitlines()[-1]
    assert re.fullmatch(r"- used: \d{4}-\d\d-\d\d \d\d:\d\d", last)


def test_used_needs_answers(folder):
    has(ask("used", folder, code=1), "no answers.md")


def taken(folder, **options):
    """What used prints for the user, with no line for the agent."""
    first, _, lines = ask("used", folder, **options).partition("\n")
    has(first, "message that ends a turn")
    return [line for line in lines.splitlines() if not line.startswith("The comment: ")]


def test_used_prints_each_answer_and_the_comment(folder):
    ask("keep", folder, "build 2")
    words = "1: A\n3: until Tuesday,\n  not later\n4: A\nrest: recommended\ncomment: a note\nof two lines"
    ask("answer", folder, stdin=words)

    assert taken(folder) == [
        "1. How do we count three days? — A: Four days in a row — the user",
        "2. Which shelf holds the book? — A: One shelf for all — by the recommendation",
        "3. What does the message say? — own words — the user",
        "  > until Tuesday,",
        "  >   not later",
        "4. Do we send the text to all branches? — A: Yes, all — the user",
        "5. What if the shelf is full? — A: A second shelf — by the recommendation",
        "  > a note",
        "  > of two lines",
    ]


FIRST_TAKEN = "1. How do we count three days? — B: Working days — the user"


def test_used_prints_an_answer_of_the_agent_and_no_open_question(folder):
    ask("answer", folder, "--by", "agent", stdin="1: B")

    assert taken(folder) == [FIRST_TAKEN.replace("the user", "the agent")]


def test_used_says_where_a_step_agent_puts_the_lines(folder):
    """The user does not read the message of a step agent, and the main session looks for this mark."""
    ask("answer", folder, stdin="1: B")

    has(ask("used", folder).partition("\n")[0], "`For the user:`")


def test_used_prints_a_comment_with_no_answer(folder):
    ask("answer", folder, stdin="comment: a note")

    out = ask("used", folder)

    has(out, "\nThe comment: ")
    has(out, "\n  > a note\n")


def test_used_prints_no_permission_of_an_earlier_session(folder):
    ask("answer", folder, stdin="1: B\n4: A")

    assert taken(folder, session="s2") == [FIRST_TAKEN]


@pytest.mark.parametrize("text", [GOOD.replace("Now it is 72 hours", "Now it is a day"), None], ids=["changed", "away"])
def test_used_prints_the_answers_to_the_set_that_the_user_saw(folder, text):
    ask("keep", folder, "build 2")
    ask("answer", folder, stdin="1: B")
    (folder / "questions.md").unlink()
    if text:
        (folder / "questions.md").write_text(text)

    assert taken(folder) == [FIRST_TAKEN]


def test_used_with_no_set_only_ends_the_wait(folder):
    ask("answer", folder, stdin="1: B")
    (folder / "questions.md").unlink()

    assert ask("used", folder) == ""

    has((folder / "answers.md").read_text(), "\n- used: ")


def test_used_prints_its_lines_one_time_for_the_same_answers(folder):
    ask("answer", folder, stdin="1: B\ncomment: a note")
    assert taken(folder) == [FIRST_TAKEN, "  > a note"]

    assert ask("used", folder) == ""

    ask("answer", folder, stdin="2: B")
    assert taken(folder) == [FIRST_TAKEN, "2. Which shelf holds the book? — B: As now — the user"]


@pytest.mark.parametrize(
    "verb, text, line", [("answer", "3: A", "- 3 ("), ("used", None, "- used: ")], ids=["answer", "used"]
)
def test_a_writer_waits_for_another_one_and_keeps_its_answer(folder, verb, text, line):
    write_answers(folder, q1="A")
    place = os.open(folder, os.O_RDONLY)
    # shared, so that a writer that takes only a shared lock does not wait, and fails here
    fcntl.flock(place, fcntl.LOCK_SH)
    writer = threading.Thread(target=ask, args=(verb, folder), kwargs={"stdin": text})
    writer.start()
    writer.join(1)
    waits = writer.is_alive()

    write_answers(folder, q1="A", q2="B")
    os.close(place)
    writer.join()

    assert waits
    saved = (folder / "answers.md").read_text()
    has(saved, f"\n- 2 ({mark_of(2)}): B — the user\n")
    has(saved, f"\n{line}")


def test_a_verb_with_no_python_says_why(folder):
    env = {"PATH": str(links_to(folder / "bin", "bash", "dirname"))}

    has_line(ask("check", folder, env=env, code=1), "no python3")


@pytest.mark.skipif(sys.platform != "darwin", reason="only macOS has the python3 that opens an install window")
def test_a_mac_with_no_developer_tools_starts_no_python(folder):
    stub = programs(folder / "bin", **{"xcode-select": "exit 2"})["PATH"].split(":")[0]

    has_line(ask("check", folder, env={"PATH": f"{stub}:/usr/bin:/bin"}, code=1), "no developer tools")
