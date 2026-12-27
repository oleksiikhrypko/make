import fcntl
import json
import os
import shutil
import signal
import socket
import stat
import struct
import subprocess
import threading
import time

import pytest

from helpers import (
    GOOD,
    LATIN,
    OLD_FORMS,
    QUESTION_4,
    QUESTION_5,
    QUESTIONS,
    SCHEME,
    SCRIPTS,
    USER_FOLDER,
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
    script,
    until,
    write_answers,
    write_mark,
    write_options,
)

RULE = "skills/task/showing.md"
CLOCK = "%Y-%m-%d %H:%M:%S"
# the form of the deadline that step.sh writes
MINUTE = "%Y-%m-%d %H:%M"
# the page does not ask question 4, which is a permission
ON_PAGE = (1, 2, 3, 5)
EXPLANATION = "".join(f"<!-- part: {name} -->\n<p>x</p>\n" for name in ("decide", "intro", "where"))


def is_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def finish_page(folder, session="s1", **env):
    """The set with a finished page, as the session shows it at the end of the turn."""
    (folder / "explain.html").write_text(EXPLANATION)
    ask("choose", folder, session=session)
    ask("build", folder, session=session)
    return ask("ready", folder, session=session, env={"VSCODE_PID": None, "TERM_PROGRAM": None, **env})


def make_set(folder, text=GOOD, session="s1"):
    folder.mkdir(parents=True)
    (folder / "questions.md").write_text(text)
    ask("keep", folder, *([] if folder.parent.name == "show" else ["build 2"]), session=session)
    return folder


@pytest.fixture
def asked(tmp_path):
    """The folder of the task T-7, whose set of five questions waits with no page."""
    return make_set(ctx_of(tmp_path))


@pytest.fixture
def folder(asked):
    """The folder of the task T-7, whose set waits with a finished page."""
    finish_page(asked)
    return asked


def pressed(comment="", marks=None, **answers):
    """What the page sends: q1="A" is a letter, q2="two shelves" are own words, and the others are untouched."""
    found = []
    for number in ON_PAGE:
        answer = answers.get(f"q{number}")
        given = {} if answer is None else {"letter": answer} if len(answer) == 1 else {"own": answer}
        found.append({"number": number, "mark": mark_of(number), **given})
    return {"answers": found, "comment": comment}


def test_a_post_saves_the_answers_and_wakes(folder, start):
    hook = start(folder)
    hook.live()
    assert stat.S_IMODE((folder / "questions.live.js").stat().st_mode) == 0o600

    status, reply = hook.post("answers", pressed("a note\nof two lines", q1="A", q2="two shelves\n3: no answer"))

    assert (status, reply) == (200, {"not_saved": []})
    message = hook.end(2)
    for word in ("T-7", "build 2", f"{folder}/answers.md", "does this conversation know the task T-7?", RULE):
        has(message, word)
    has(message, "in English: the answers are saved, and the user types `/make:task` to go on.")
    has_not(message, "question 2")
    assert (folder / "answers.md").read_text() == (
        "# Answers\n\n"
        f"- 1 ({mark_of(1)}): A — the user\n"
        f"- 2 ({mark_of(2)}): own words — the user\n  > two shelves\n  > 3: no answer\n"
        f"- 3 ({mark_of(3)}): A — by the recommendation\n"
        f"- 5 ({mark_of(5)}): A — by the recommendation\n"
        "- comment — the user\n  > a note\n  > of two lines\n"
    )
    assert hook.side_file()["state"] == "accepted"
    assert start(folder).end(0) == ""


def test_an_answer_to_a_rewritten_question_is_not_saved(folder, start):
    hook = start(folder)
    hook.live()
    (folder / "questions.md").write_text(changed("Now each branch chooses", "Now nobody chooses"))

    status, reply = hook.post("answers", pressed(q1="A", q2="B"))

    assert (status, reply) == (200, {"not_saved": [2]})
    message = hook.end(2)
    has(message, "question 2")
    has(message, "in English: the answers are saved, ")
    saved = (folder / "answers.md").read_text()
    has(saved, "\n- 1 (")
    has_not(saved, "\n- 2 (")
    assert hook.side_file()["state"] == "works"


GONE = {
    "a question is gone": (QUESTION_5, "", 5),
    "the chosen option is gone": ("### B. As now\n\nNothing changes.\n", "", 2),
    "a question becomes a permission": ("`Full shelf`", "`Full shelf` `permission`", 5),
}


@pytest.mark.parametrize("old, new, number", GONE.values(), ids=GONE)
def test_a_press_after_a_change_of_the_set_saves_the_other_answers(folder, start, old, new, number):
    """The agent changed questions.md, and the user did not see the new set yet."""
    hook = start(folder)
    hook.live()
    (folder / "questions.md").write_text(changed(old, new))

    status, reply = hook.post("answers", pressed("a note", q1="A", q2="B", q5="B"))

    assert (status, reply) == (200, {"not_saved": [number]})
    has(hook.end(2), f"Not saved, because the text changed after the page came: question {number}.")
    saved = (folder / "answers.md").read_text()
    others = {1: "A — the user", 2: "B — the user", 3: "A — by the recommendation", 5: "B — the user"}
    for other in others.keys() - {number}:
        has(saved, f"- {other} ({mark_of(other)}): {others[other]}\n")
    has(saved, "- comment — the user\n  > a note\n")
    has_not(saved, f"\n- {number} (")


@pytest.mark.parametrize(
    "answers", [{"q1": "A", "q2": "B", "q3": "A", "q5": "B"}, {}], ids=["own answers", "the recommendation"]
)
def test_a_press_with_only_one_kind_of_answers_saves_them(folder, start, answers):
    hook = start(folder)
    hook.live()

    hook.post("answers", pressed(**answers))

    has(hook.end(2), "in English: the answers are saved, ")
    assert (folder / "answers.md").read_text().count("\n- ") == 4


# the agent wrote each question in other words, and the user did not see the new set yet
REWRITTEN = [f"{question}\nOne more line.\n" for question in QUESTIONS]


@pytest.mark.parametrize("comment", ["", "a note"], ids=["no comment", "only a comment"])
def test_a_press_that_saves_no_answer_says_that_the_questions_wait(folder, start, comment):
    hook = start(folder)
    hook.live()
    (folder / "questions.md").write_text(form(REWRITTEN))

    status, reply = hook.post("answers", pressed(comment, q1="A"))

    assert (status, reply) == (200, {"not_saved": [1, 2, 3, 5]})
    message = hook.end(2)
    has(message, "Not saved, because the text changed after the page came: questions 1, 2, 3, 5.")
    has(message, "in English: the questions still wait, and the user types `/make:task` to go on.")
    saved = (folder / "answers.md").read_text()
    assert saved == "# Answers\n\n" + ("- comment — the user\n  > a note\n" if comment else "")


@pytest.mark.parametrize(
    "others, not_saved",
    [(QUESTIONS[1:], [1]), (REWRITTEN[1:], [1, 2, 3, 5])],
    ids=["the others are saved", "the others changed"],
)
def test_a_post_does_not_change_an_answer_of_the_chat(folder, start, others, not_saved):
    hook = start(folder)
    hook.live()
    ask("answer", folder, stdin="1: B\n")
    (folder / "questions.md").write_text(form([QUESTIONS[0], *others]))

    status, reply = hook.post("answers", pressed(q1="A"))

    assert (status, reply) == (200, {"not_saved": not_saved})
    message = hook.end(2)
    has(message, "Not saved, because an earlier answer is there: question 1.")
    has(message, "in English: the answers are saved, ")
    has((folder / "answers.md").read_text(), f"- 1 ({mark_of(1)}): B — the user\n")


def test_an_answer_of_the_chat_that_comes_during_a_press_stays(folder, start):
    hook = start(folder)
    hook.live()
    place = os.open(folder, os.O_RDONLY)
    fcntl.flock(place, fcntl.LOCK_EX)
    press = threading.Thread(target=hook.post, args=("answers", pressed(q1="A")))
    press.start()
    time.sleep(1)
    write_answers(folder, q1="B")
    os.close(place)

    press.join()

    hook.end(2)
    has((folder / "answers.md").read_text(), f"- 1 ({mark_of(1)}): B — the user\n")


def test_a_press_that_cannot_save_does_not_block_the_chat(folder, start):
    hook = start(folder)
    hook.live()
    # a folder in the place of the new text of answers.md
    (folder / "answers.md.new").mkdir()
    with pytest.raises(ConnectionResetError):
        hook.post("answers", pressed(q1="A"))
    (folder / "answers.md.new").rmdir()
    assert hook.runs()

    ask("answer", folder, stdin="1: B")

    has((folder / "answers.md").read_text(), f"- 1 ({mark_of(1)}): B — the user\n")
    hook.post("answers", pressed(q2="A"))
    assert hook.end(2).startswith("make, task T-7, ")


def test_a_page_that_closes_its_connection_does_not_change_the_message(folder, start):
    hook = start(folder)
    place, secret = hook.live()["address"].removeprefix("http://").split("/")
    with socket.create_connection(place.split(":")) as page:
        page.sendall(f"POST /{secret}/answers HTTP/1.1\r\nHost: {place}\r\nContent-Length: 99\r\n\r\n".encode())
        time.sleep(0.5)
        # it closes at once, and the program cannot read the other bytes
        page.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))

    hook.post("answers", pressed(q1="A"))

    assert hook.end(2).startswith("make, task T-7, ")


def stop_the_words_for_the_page(hook):
    """A folder in the place of the new text of the side file: the program cannot write it from now on."""
    (hook.folder / f"questions.live.js.{hook.pid()}.new").mkdir()


def test_the_answers_wake_one_time_when_the_page_cannot_hear_it(folder, start):
    hook = start(folder)
    hook.live()
    stop_the_words_for_the_page(hook)

    assert hook.post("answers", pressed(q1="B")) == (200, {"not_saved": []})

    has(hook.end(2), f"The answers are in {folder}/answers.md.")
    has((folder / "answers.md").read_text(), f"- 1 ({mark_of(1)}): B — the user\n")
    assert start(folder).end(0) == ""


def test_a_request_to_explain_wakes_when_the_page_cannot_hear_it(folder, start):
    hook = start(folder)
    hook.live()
    stop_the_words_for_the_page(hook)

    assert hook.post("explain", {"question": 2, "words": ""}) == (200, {})

    has(hook.end(2), "the user pressed `Not clear?` on the page, for question 2: with no words")


def test_the_deadline_wakes_when_the_page_cannot_hear_it(folder, start):
    deadline(folder, 3)
    hook = start(folder)
    hook.live()
    stop_the_words_for_the_page(hook)

    has(hook.end(2), "the deadline ")


def test_the_end_of_the_session_is_quiet_when_the_page_cannot_hear_it(folder, start):
    hook = start(folder)
    hook.live()
    stop_the_words_for_the_page(hook)

    end_the_program(hook)

    assert hook.end(0) == ""


GOOD_BODY = json.dumps(pressed(q1="A")).encode()
WRONG = {
    "no secret": (lambda address: {"address": address.rpartition("/")[0]}, GOOD_BODY, 403),
    "a wrong secret": (lambda address: {"address": address.rpartition("/")[0] + "/" + "0" * 32}, GOOD_BODY, 403),
    "another host": (lambda address: {"headers": {"Host": "example.com"}}, GOOD_BODY, 403),
    "a body over 200 KB": (lambda address: {}, json.dumps(pressed("x" * 200_001)).encode(), 413),
    "no JSON": (lambda address: {}, b"1: A", 400),
    "another form": (lambda address: {}, b'{"answers": [1]}', 400),
    "no such letter": (lambda address: {}, json.dumps(pressed(q1="D")).encode(), 400),
    "a permission": (
        lambda address: {},
        json.dumps({"answers": [{"number": 4, "mark": mark_of(4), "letter": "A"}], "comment": ""}).encode(),
        400,
    ),
    "an answer of another form": (lambda address: {}, b'{"answers": [1], "comment": ""}', 400),
    "a number that is a text": (
        lambda address: {},
        b'{"answers": [{"number": "1", "mark": "x", "letter": "A"}], "comment": ""}',
        400,
    ),
    "own words that are no text": (
        lambda address: {},
        json.dumps({"answers": [{"number": 1, "mark": mark_of(1), "own": 1}], "comment": ""}).encode(),
        400,
    ),
    "half of a letter": (lambda address: {}, b'{"answers": [], "comment": "\\ud800"}', 400),
}


@pytest.mark.parametrize("words, body, expected", WRONG.values(), ids=WRONG)
def test_a_wrong_request_changes_nothing(folder, start, words, body, expected):
    hook = start(folder)
    address = hook.live()["address"]

    status, _ = hook.post("answers", body, **words(address))

    assert status == expected
    assert not (folder / "answers.md").exists()
    assert hook.state()["answered"] == {}
    assert hook.post("answers", pressed())[0] == 200


@pytest.mark.skipif(not shutil.which("lsof"), reason="no lsof")
def test_the_program_listens_on_this_computer_only(folder, start):
    hook = start(folder)
    port = hook.live()["address"].split("/")[2].partition(":")[2]

    listens = ["lsof", "-nP", "-a", "-p", str(hook.pid()), "-iTCP", "-sTCP:LISTEN", "-Fn"]
    out = subprocess.run(listens, capture_output=True, text=True).stdout

    assert [line for line in out.splitlines() if line.startswith("n")] == [f"n127.0.0.1:{port}"]


NO_MAKE_TASK = "`/make:task` did not run for this task in it"


@pytest.mark.parametrize(
    "wake, tells",
    [("answers", "what the user chose, in words, each answer that is not saved"), ("deadline", "that the deadline is over")],
)
def test_a_wake_that_moves_the_step_says_what_a_session_with_no_make_task_does(folder, start, wake, tells):
    """A typed /make:show shows the questions of a step in a session that knows no rule of the step."""
    hook = start(folder)
    hook.live()

    if wake == "answers":
        hook.post("answers", pressed(q1="A"))
    else:
        deadline(folder, 2)

    [line] = [line for line in hook.end(2).splitlines() if NO_MAKE_TASK in line]
    has(line, f"in English, {tells}, and that the user types `/make:task` to go on.")


def test_a_deadline_in_an_error_says_what_a_session_with_no_make_task_does(folder, trouble):
    deadline(folder, 3)
    hook, _ = trouble(True, not_utf8("questions.md"))

    message = hook.end(2)

    has(message, "make cannot see what is still open.")
    has(message, NO_MAKE_TASK)


def test_a_session_with_no_make_task_explains_again(folder, start):
    hook = start(folder)
    hook.live()

    hook.post("explain", {"question": 2, "words": ""})

    has_not(hook.end(2), NO_MAKE_TASK)


def test_a_press_that_saves_no_answer_moves_no_step(folder, start):
    hook = start(folder)
    hook.live()
    (folder / "questions.md").write_text(form(REWRITTEN))

    hook.post("answers", pressed(q1="A"))

    has_not(hook.end(2), NO_MAKE_TASK)


@pytest.mark.parametrize("number, about", [(2, "question 2"), (None, "the page")], ids=["a question", "the page"])
def test_a_request_to_explain_wakes(folder, start, number, about):
    hook = start(folder)
    hook.live()
    for wrong in (9, 4):
        assert hook.post("explain", {"question": wrong, "words": ""})[0] == 400

    status, _ = hook.post("explain", {"question": number, "words": "what is\na shelf?"})

    assert status == 200
    message = hook.end(2)
    for word in ("T-7", f"for {about}: what is a shelf?", RULE):
        has(message, word)
    has(message, "in English: the questions still wait, and the user types `/make:task` to go on.")
    assert (folder / "asking/explain").read_text() == f"{about}\nwhat is\na shelf?\n"
    assert hook.side_file()["state"] == "works"
    assert not (folder / "answers.md").exists()

    again = start(folder)
    again.live()
    assert again.state()["explains"]


def test_a_finished_page_ends_the_request_to_explain(folder, start):
    hook = start(folder)
    hook.live()
    hook.post("explain", {"question": 2, "words": "what is a shelf?"})
    hook.end(2)
    again = start(folder)
    again.live()

    finish_page(folder)

    assert not (folder / "asking/explain").exists()
    assert not again.state()["explains"]


def test_the_wake_in_another_locale_has_the_words_of_the_user(folder, start):
    hook = start(folder, **LATIN)
    hook.live()

    hook.post("explain", {"question": 2, "words": "что такое полка?"})

    has(hook.end(2), "что такое полка?")
    assert not (SCRIPTS / "__pycache__").exists()


def test_a_new_page_has_a_newer_version(folder, start):
    hook = start(folder)
    before = hook.live()["version"]

    finish_page(folder)

    assert until(lambda: hook.side_file()["version"] > before)
    assert hook.state()["answered"] == {}


def kill_the_parent(hook):
    os.kill(hook.shell.pid, signal.SIGKILL)


def end_the_program(hook):
    os.kill(hook.pid(), signal.SIGTERM)


@pytest.mark.parametrize("end", [kill_the_parent, end_the_program])
def test_the_end_of_the_session_ends_the_program(folder, start, end):
    hook = start(folder)
    hook.live()
    pid = hook.pid()

    end(hook)

    assert until(lambda: not is_alive(pid), 5)
    assert hook.side_file()["state"] == "closed"
    assert not (folder / "answers.md").exists()


def test_two_sets_of_one_session_both_wait(folder, start):
    other = make_set(folder.parent / "show/shelf")
    finish_page(other)
    os.utime(folder / "asking/session", (1, 1))

    first = start(other)
    first.live()
    second = start(folder)
    second.live()

    assert start(folder).end(0) == ""
    assert first.runs() and second.runs()


def test_the_last_session_that_asked_gets_the_answer(folder, start):
    first = start(folder)
    before = first.live()["address"]
    ask("chat", folder, session="s2")

    second = start(folder, session="s2")

    second.live(after=before)
    assert first.end(0) == ""
    assert second.post("answers", pressed())[0] == 200
    has(second.end(2), "T-7")


def test_a_session_takes_the_page_from_a_program_that_is_slow(folder, start, tmp_path):
    first = start(folder, **IN_VSCODE, **programs(tmp_path / "slow", code=f"touch {tmp_path}/asked; sleep 9"))
    before = first.live()["address"]
    assert until((tmp_path / "asked").exists)
    ask("chat", folder, session="s2")

    second = start(folder, session="s2")

    address = second.live(after=before)["address"]
    assert first.runs()
    assert first.end(0) == ""
    assert second.side_file()["address"] == address
    assert second.runs()


def test_a_session_takes_the_page_from_a_program_that_is_stopped(folder, start):
    """Ctrl-Z in a terminal can stop Claude Code with its programs, and a stopped program does not leave."""
    first = start(folder)
    before = first.live()["address"]
    pid = first.pid()
    os.kill(pid, signal.SIGSTOP)
    ask("chat", folder, session="s2")

    second = start(folder, session="s2")

    second.live(after=before)
    os.kill(pid, signal.SIGCONT)
    assert first.end(0) == ""
    assert second.post("answers", pressed())[0] == 200
    has(second.end(2), "answers.md")


# the program with calls that fail while a file with the name of the error is in the folder of the test
FAULTS = """
import fcntl, os, pathlib, runpy, socketserver, sys

def fails(error, call, when=lambda *words: True):
    def run(*words, **more):
        if os.path.exists(f"{TESTS}/{error}") and when(*words):
            raise OSError(1, error)
        return call(*words, **more)
    return run

socketserver.TCPServer.server_bind = fails("no port", socketserver.TCPServer.server_bind)
fcntl.flock = fails("no locks", fcntl.flock)
os.open = fails("full disk", os.open, lambda path, flags, *_: flags & os.O_CREAT)
pathlib.Path.write_text = fails("full disk", pathlib.Path.write_text)
del sys.argv[0]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


@pytest.fixture
def start_faulty(tmp_path, start, code):
    """Starts the hook with calls that can fail."""
    program = tmp_path / "faults.py"
    program.write_text(f"TESTS = {str(tmp_path)!r}\n{FAULTS}")
    # the first four words are the flags of python3
    text = f'shift 4; exec "{shutil.which("python3")}" -I -B -X utf8 "{program}" "$@"'
    path = programs(tmp_path / "faulty", python3=text)["PATH"].split(":")[0]
    return lambda folder, **env: start(folder, **{"PATH": f"{path}:{code[0]['PATH']}", **env})


def fault(error):
    def start_of_the_error(folder):
        # the folder of the test, from context/T-7
        gate = folder.parents[1] / error
        gate.touch()
        return gate.unlink

    return start_of_the_error


def not_utf8(name):
    def start_of_the_error(folder):
        path = folder / name
        text = path.read_bytes() if path.exists() else b""
        path.write_bytes(b"\xff" + text)
        return lambda: path.write_bytes(text)

    return start_of_the_error


def closed(folder):
    folder.chmod(0o555)
    return lambda: folder.chmod(0o755)


def away(folder):
    (folder / "questions.md").rename(folder / "away.md")
    return lambda: (folder / "away.md").rename(folder / "questions.md")


def a_folder_as(name):
    """A folder in the place of a file that the program writes."""

    def start_of_the_error(folder):
        (folder / "asking" / name).mkdir()
        return (folder / "asking" / name).rmdir

    return start_of_the_error


# the start of the error, and the words of its reason. An error in the text of a set also ends a wait that goes on
IN_THE_SET = {
    "questions.md is not UTF-8": (not_utf8("questions.md"), "UnicodeDecodeError"),
    "answers.md is not UTF-8": (not_utf8("answers.md"), "UnicodeDecodeError"),
    "the options are not UTF-8": (not_utf8("options"), "UnicodeDecodeError"),
}
AT_THE_START = {
    **IN_THE_SET,
    "the folder of the page is closed": (closed, "Permission denied"),
    "no port is free": (fault("no port"), "no port"),
    "the disk has no locks": (fault("no locks"), "no locks"),
    "the lock is no file": (a_folder_as("lock"), "Is a directory"),
    "the tab has no mark": (a_folder_as("opened.new"), "opened.new"),
}
LATER = {**IN_THE_SET, "questions.md is away": (away, "no set of questions in ")}
TROUBLES = {
    **{f"{name}, at the start": (True, *trouble) for name, trouble in AT_THE_START.items()},
    **{f"{name}, later": (False, *trouble) for name, trouble in LATER.items()},
}


@pytest.fixture
def trouble(folder, start_faulty):
    """Starts the program with an error, at its start or while the page is open. Gives the program and the end of the
    error."""
    ends = []

    def run(at_the_start, begin, **env):
        if at_the_start:
            ends.append(begin(folder))
            return start_faulty(folder, **env), ends[0]
        hook = start_faulty(folder, **env)
        hook.live()
        ends.append(begin(folder))
        return hook, ends[0]

    yield run
    # pytest cannot delete a closed folder
    folder.chmod(0o755)


def takes_answers(hook, after=None):
    hook.live(after)
    assert hook.post("answers", pressed())[0] == 200
    has(hook.end(2), "answers.md")


@pytest.mark.parametrize("at_the_start, begin, why", TROUBLES.values(), ids=TROUBLES)
def test_an_error_that_passes_wakes_nobody(trouble, at_the_start, begin, why):
    hook, end = trouble(at_the_start, begin)
    time.sleep(2.5)
    assert hook.runs()

    end()

    time.sleep(1.5)
    takes_answers(hook)


@pytest.mark.parametrize("at_the_start, begin, why", TROUBLES.values(), ids=TROUBLES)
def test_an_error_that_stays_wakes_one_time(folder, start_faulty, trouble, at_the_start, begin, why):
    hook, end = trouble(at_the_start, begin, MAKE_SILENT_SECONDS="2")

    message = hook.end(2)

    for word in ("T-7", "build 2", "make cannot wait for the answers.", "The reason: ", why, RULE):
        has(message, word)
    has(message, "the questions still wait, and the user types `/make:task`")
    left = hook.side_file() or {}
    again = start_faulty(folder, MAKE_SILENT_SECONDS="1")
    time.sleep(4)
    assert again.runs() or again.end(0) == ""
    end()
    takes_answers(again if again.runs() else start_faulty(folder), after=left.get("address"))


def test_an_error_wakes_nobody_for_half_a_minute(trouble):
    hook, _ = trouble(True, fault("no port"))

    time.sleep(12)

    assert hook.runs()


def test_the_page_of_a_program_that_was_killed_gets_the_new_address(folder, start, trouble):
    """The file of the killed program still says that it waits."""
    first = start(folder)
    before = first.live()["address"]
    os.kill(first.pid(), signal.SIGKILL)
    first.shell.wait()
    hook, end = trouble(True, closed)
    time.sleep(2)

    end()

    hook.live(after=before)


# at the deadline, make cannot say which questions are open
UNKNOWN = {name: row for name, row in TROUBLES.items() if name.endswith("later")} | {
    "questions.md is not UTF-8, at the start": TROUBLES["questions.md is not UTF-8, at the start"],
    "the lock is no file, at the start": TROUBLES["the lock is no file, at the start"],
}


@pytest.mark.parametrize("at_the_start, begin, why", UNKNOWN.values(), ids=UNKNOWN)
def test_an_error_that_stays_wakes_at_the_deadline(folder, start_faulty, trouble, at_the_start, begin, why):
    deadline(folder, 4)
    hook, _ = trouble(at_the_start, begin)

    message = hook.end(2)

    for word in ("the deadline ", " is over.", "The reason: ", why, RULE):
        has(message, word)
    again = start_faulty(folder, MAKE_SILENT_SECONDS="1")
    time.sleep(4)
    assert again.runs() or again.end(0) == ""


@pytest.mark.parametrize("begin", [closed, fault("no port")], ids=["the folder of the page is closed", "no port is free"])
def test_the_deadline_wakes_with_no_program_for_the_page(folder, trouble, begin):
    deadline(folder, 4)
    hook, _ = trouble(True, begin)

    has(hook.end(2), "Still open: questions 1, 2, 3, 4, 5.")


@pytest.mark.parametrize("name", ["questions.md", "answers.md"])
def test_the_deadline_wakes_after_the_wake_of_an_error(folder, start_faulty, trouble, name):
    deadline(folder, 7)
    hook, _ = trouble(True, not_utf8(name), MAKE_SILENT_SECONDS="1")
    has(hook.end(2), "make cannot wait for the answers.")

    message = start_faulty(folder, MAKE_SILENT_SECONDS="1").end(2)

    has(message, "the deadline ")
    has(message, "UnicodeDecodeError")


def test_an_error_that_comes_back_wakes_again(folder, start_faulty, trouble):
    begin = not_utf8("questions.md")
    hook, end = trouble(True, begin, MAKE_SILENT_SECONDS="1")
    hook.end(2)
    end()
    hook = start_faulty(folder, MAKE_SILENT_SECONDS="1")
    hook.live()

    begin(folder)

    has(hook.end(2), "make cannot wait for the answers.")


def test_an_error_that_stays_wakes_again_when_ready_says_again_that_the_page_opens(folder, start_faulty, trouble):
    hook, _ = trouble(True, fault("no port"), MAKE_SILENT_SECONDS="1")
    hook.end(2)
    hook = start_faulty(folder, MAKE_SILENT_SECONDS="1")
    time.sleep(2)
    assert hook.runs()

    ask("ready", folder)

    has(hook.end(2), "make cannot wait for the answers.")


@pytest.mark.parametrize("seconds, words", [(None, "make cannot wait for the answers."), (4, "the deadline ")])
def test_a_full_disk_wakes_one_time(folder, start_faulty, trouble, seconds, words):
    """make can write no mark for this wake."""
    if seconds:
        deadline(folder, seconds)
    hook, end = trouble(True, fault("full disk"), **({} if seconds else {"MAKE_SILENT_SECONDS": "2"}))

    has(hook.end(2), words)

    assert start_faulty(folder, MAKE_SILENT_SECONDS="1").end(0) == ""
    end()
    ask("chat", folder)
    start_faulty(folder).live()


def test_the_deadline_wakes_one_time_when_make_cannot_mark_it(asked, start):
    (asked / "asking/over.new").mkdir()
    deadline(asked, 3)

    has(start(asked).end(2), "the deadline ")

    assert start(asked).end(0) == ""


def test_a_program_with_no_lock_ends_after_the_wake(folder, start_faulty, trouble):
    """Else each end of a turn adds one more program."""
    hook, _ = trouble(True, a_folder_as("lock"), MAKE_SILENT_SECONDS="1")
    hook.end(2)

    assert start_faulty(folder).end(0) == ""


def test_a_program_that_can_mark_nothing_wakes_nobody(folder, start):
    """The wake would come again at each end of a turn."""
    (folder / "asking").chmod(0o555)
    try:
        hook = start(folder, MAKE_SILENT_SECONDS="1")
        assert hook.end(0) == ""
    finally:
        (folder / "asking").chmod(0o755)


def test_a_set_with_an_error_does_not_hold_back_another_one(folder, start):
    other = make_set(folder.parent / "show/shelf")
    finish_page(other)
    os.utime(other / "asking/session", (1, 1))
    not_utf8("questions.md")(folder)

    start(other).live()

    has(start(folder, MAKE_SILENT_SECONDS="1").end(2), f"task {folder.name}, step build 2: make cannot wait")


def test_two_tasks_do_not_mix(folder, start):
    other = make_set(folder.with_name("T-8"), session="s2")
    finish_page(other, session="s2")
    first, second = start(folder), start(other, session="s2")
    first.live()
    second.live()

    second.post("answers", pressed(q1="A"))

    has(second.end(2), "T-8")
    assert first.runs()
    assert not (folder / "answers.md").exists()


def test_answers_in_the_chat_end_the_wait(folder, start):
    hook = start(folder)
    hook.live()

    ask("answer", folder, stdin="1: A\nrest: recommended\n")

    assert hook.end(0) == ""
    assert hook.side_file()["state"] == "accepted"


def test_a_part_of_the_answers_in_the_chat_is_on_the_page(folder, start):
    hook = start(folder)
    hook.live()

    ask("answer", folder, stdin="1: A\n3: until Tuesday\n")

    assert hook.state()["answered"] == {"1": "A", "3": ""}
    time.sleep(1.5)
    assert hook.runs()


def test_a_new_set_ends_the_wait_of_the_session(folder, start):
    hook = start(folder)
    hook.live()
    (folder / "questions.md").write_text(changed("Now each branch chooses", "Now nobody chooses"))

    ask("keep", folder, "build 2")

    assert hook.end(0) == ""
    assert hook.side_file()["state"] == "works"


@pytest.mark.parametrize("finished", [True, False], ids=["with a page", "with a deadline"])
def test_a_task_that_goes_away_ends_the_wait(asked, start, finished):
    if finished:
        finish_page(asked)
    else:
        deadline(asked, 3600)
    hook = start(asked)
    time.sleep(1.5)
    assert hook.runs()

    # a deletion in one step: the program can write a file into a folder that is half deleted
    asked.rename(asked.with_name("gone"))

    assert hook.end(0) == ""


def test_a_set_that_is_not_there_for_a_moment_keeps_the_wait(folder, start):
    hook = start(folder)
    hook.live()
    (folder / "questions.md").rename(folder / "away.md")
    time.sleep(2)

    (folder / "away.md").rename(folder / "questions.md")

    assert hook.post("answers", pressed())[0] == 200
    has(hook.end(2), "answers.md")


def test_a_set_of_a_session_with_no_task_waits(tmp_path, start):
    talk = make_set(tmp_path / "context/show/shelf")
    finish_page(talk)
    hook = start(talk)
    hook.live()
    assert (talk / "index.live.js").is_file()

    hook.post("answers", pressed(q1="A"))

    message = hook.end(2)
    assert message.startswith(f"make, the questions in {talk}: ")
    for word in (f"{talk}/answers.md", "does this conversation know the subject of these questions?", RULE):
        has(message, word)
    has(message, f"in English: the answers are saved, and they are in {talk}.")
    # a conversation has no step, so it goes on with the answers
    has_not(message, "/make:task")


def test_a_request_to_explain_of_a_session_with_no_task_wakes(tmp_path, start):
    talk = make_set(tmp_path / "context/show/shelf")
    finish_page(talk)
    hook = start(talk)
    hook.live()

    hook.post("explain", {"question": 2, "words": ""})

    has(hook.end(2), f"in English: the questions still wait, and they are in {talk}.")


def test_a_set_with_no_page_language_wakes(tmp_path, start):
    folder = make_set(ctx_of(tmp_path), changed("**Page language**: English\n", ""))
    finish_page(folder)
    hook = start(folder)
    hook.live()

    hook.post("answers", pressed(q1="A"))

    has(hook.end(2), "in the language of the user: the answers are saved, and the user types `/make:task`")


def test_the_last_answer_after_a_session_with_no_task_is_on_its_page(tmp_path, start):
    talk = make_set(tmp_path / "context/show/shelf")
    finish_page(talk)
    hook = start(talk)
    hook.live()
    end_the_program(hook)
    hook.end(0)
    assert hook.side_file()["state"] == "closed"

    ask("answer", talk, stdin="rest: recommended\n", session="s2")

    assert hook.side_file()["state"] == "accepted"
    assert [path.name for path in talk.glob("*.live.js")] == ["index.live.js"]


IN_VSCODE = {"VSCODE_PID": "1"}


def test_the_page_opens_one_time(folder, start, code):
    page = f"{folder}/questions.html"
    hook = start(folder, **IN_VSCODE)
    hook.live()
    assert until(lambda: code[1]() == [page])

    hook.post("explain", {"question": None, "words": ""})
    hook.end(2)
    again = start(folder, **IN_VSCODE)
    again.live()
    time.sleep(4)

    assert again.runs()
    assert code[1]() == [page]


FINISHED_AGAIN = {"another explanation": ("build", "ready"), "the same page": ("ready",)}


@pytest.fixture(params=FINISHED_AGAIN.values(), ids=FINISHED_AGAIN)
def finish_again(request, folder):
    """Finishes the page again: with another explanation, or as it is."""
    return lambda: [ask(verb, folder) for verb in request.param]


@pytest.fixture(params=["the program goes on", "a new program"])
def shown(request, folder, start, code):
    """Opens the page in a tab that asks for the state. Then gives the program that waits from now on."""
    hook = start(folder, **IN_VSCODE, MAKE_SILENT_SECONDS="3")
    hook.live()
    assert until(lambda: len(code[1]()) == 1)
    hook.state()

    def next_program():
        if request.param == "the program goes on":
            return hook
        hook.end(2)
        return start(folder, **IN_VSCODE, MAKE_SILENT_SECONDS="3")

    if request.param == "a new program":
        hook.post("explain", {"question": None, "words": ""})
    return next_program


def test_a_closed_page_that_is_finished_again_opens(folder, code, shown, finish_again):
    finish_again()

    hook = shown()

    assert until(lambda: code[1]() == [f"{folder}/questions.html"] * 2)
    has(hook.end(2), "did not answer")


def test_an_open_page_that_is_finished_again_opens_no_second_time(code, shown, finish_again):
    finish_again()

    hook = shown()

    hook.live()
    for _ in range(5):
        hook.state()
        time.sleep(1)
    assert len(code[1]()) == 1
    assert hook.runs()


def test_the_page_opens_again_in_the_next_session(folder, start, code):
    first = start(folder, **IN_VSCODE)
    assert until(lambda: len(code[1]()) == 1)
    kill_the_parent(first)
    ask("chat", folder, session="s2")

    start(folder, session="s2", **IN_VSCODE)

    assert until(lambda: len(code[1]()) == 2)


def test_the_page_of_the_next_set_opens(folder, start, code):
    hook = start(folder, **IN_VSCODE)
    assert until(lambda: len(code[1]()) == 1)
    (folder / "questions.md").write_text(changed("Now each branch chooses", "Now nobody chooses"))
    ask("keep", folder, "build 2")
    hook.end(0)
    finish_page(folder)

    start(folder, **IN_VSCODE)

    assert until(lambda: len(code[1]()) == 2)


def with_no_line(folder, home):
    (home / USER_FOLDER / "settings.json").write_text("{}")
    return IN_VSCODE


def with_broken_settings(folder, home):
    (home / USER_FOLDER / "settings.json").write_text("[]")
    return IN_VSCODE


def with_no_code(folder, home):
    return {**IN_VSCODE, "PATH": str(links_to(home / "bin", "bash", "dirname", "python3", "xcode-select"))}


def with_a_broken_code(folder, home):
    return {**IN_VSCODE, **programs(home / "broken", code="exit 1")}


NOT_OPENED = {
    "no line in the settings": (with_no_line, "no line for this page"),
    "settings that make cannot read": (with_broken_settings, "make cannot read "),
    "no code": (with_no_code, "no code"),
    "a code that fails": (with_a_broken_code, "code --version gives no version"),
    "no VS Code": (lambda folder, home: {}, "not in VS Code"),
}


@pytest.mark.parametrize("change", [change for change, _ in NOT_OPENED.values()], ids=NOT_OPENED)
def test_a_page_that_code_cannot_show_opens_nothing(folder, start, code, tmp_path, change):
    hook = start(folder, **change(folder, tmp_path / "home"), MAKE_SILENT_SECONDS="1")
    hook.live()
    time.sleep(5)

    assert code[1]() == []
    assert hook.runs()


@pytest.fixture
def ready_in_vscode(tmp_path, code):
    """Finishes the page in a terminal where make can open it, so the user reads that it opens by itself."""

    def run(folder):
        has(finish_page(folder, HOME=str(tmp_path / "home"), **code[0], **IN_VSCODE), "opens by itself")

    return run


@pytest.mark.parametrize("change, why", NOT_OPENED.values(), ids=NOT_OPENED)
def test_a_page_that_make_said_it_opens_and_cannot_open_wakes_one_time(
    asked, start, code, tmp_path, ready_in_vscode, change, why
):
    ready_in_vscode(asked)
    env = change(asked, tmp_path / "home")

    message = start(asked, **env).end(2)

    for word in (f"make did not open the page {asked}/questions.html", why, RULE):
        has(message, word)
    assert code[1]() == []
    again = start(asked, **env)
    again.live()
    time.sleep(4)
    assert again.runs()
    assert again.post("answers", pressed())[0] == 200


def test_a_code_that_goes_away_before_it_opens_the_page_wakes(asked, start, tmp_path, ready_in_vscode):
    """As in an update of VS Code: it gives its version, and then it is not there."""
    ready_in_vscode(asked)
    path = links_to(tmp_path / "gone", "bash", "sh", "rm", "dirname", "python3", "xcode-select")
    (path / "code").write_text('#!/bin/sh\nrm "$0"\necho 1.151.1\n')
    (path / "code").chmod(0o755)

    message = start(asked, **IN_VSCODE, PATH=str(path)).end(2)

    has(message, f"make did not open the page {asked}/questions.html")
    has(message, "The reason: ")


NO_TAB_NOW = {"VSCODE_PID": None, "TERM_PROGRAM": None}
NOT_PROMISED = {
    "the next session shows the set": lambda folder: ask("chat", folder, session="s2") and "s2",
    "ready gave the link after it": lambda folder: ask("ready", folder, env=NO_TAB_NOW) and "s1",
}


@pytest.mark.parametrize("change", NOT_PROMISED.values(), ids=NOT_PROMISED)
def test_a_page_that_no_ready_of_the_session_said_it_opens_wakes_nobody(asked, start, ready_in_vscode, change):
    ready_in_vscode(asked)
    hook = start(asked, session=change(asked))
    hook.live()

    time.sleep(5)

    assert hook.runs()


def test_an_open_page_wakes_nobody_when_make_cannot_open_it(asked, start, ready_in_vscode):
    ready_in_vscode(asked)
    hook = start(asked)
    hook.live()
    hook.state()

    time.sleep(5)

    assert hook.runs()


def test_a_page_that_does_not_open_wakes_again_when_ready_says_again_that_it_opens(asked, start, ready_in_vscode):
    for _ in range(2):
        ready_in_vscode(asked)
        has(start(asked).end(2), "not in VS Code")


def test_a_program_that_runs_knows_what_a_slow_ready_said(folder, start, tmp_path):
    """The program looks for the reason three seconds after the page is finished."""
    hook = start(folder)
    hook.live()
    slow = programs(tmp_path / "slow", code="sleep 4; echo 1.151.1")

    has(ask("ready", folder, env={"HOME": str(tmp_path / "home"), **slow, **IN_VSCODE}), "opens by itself")

    has(hook.end(2), "not in VS Code")


def test_a_page_that_is_open_opens_no_second_time(folder, start, code):
    hook = start(folder, **IN_VSCODE)
    hook.live()
    hook.state()
    time.sleep(4)

    assert code[1]() == []


def test_a_page_that_the_user_opened_and_closed_stays_closed(folder, start, code):
    hook = start(folder, **IN_VSCODE)
    hook.live()
    hook.state()
    assert until((folder / "asking/opened").is_file)
    hook.post("explain", {"question": None, "words": ""})
    hook.end(2)

    start(folder, **IN_VSCODE).live()

    time.sleep(4)
    assert code[1]() == []


def test_ready_says_that_the_page_opens_by_itself(asked, code, tmp_path):
    out = finish_page(asked, HOME=str(tmp_path / "home"), **code[0], **IN_VSCODE)

    has(out, "opens by itself")
    assert code[1]() == []


@pytest.mark.parametrize("change, why", NOT_OPENED.values(), ids=NOT_OPENED)
def test_ready_gives_the_link_with_the_reason(asked, code, tmp_path, change, why):
    home = tmp_path / "home"

    out = finish_page(asked, HOME=str(home), **{**code[0], **change(asked, home)})

    has(out, f"{asked}/questions.html")
    has(out, why)
    has_not(out, "by itself")


def test_ready_needs_a_page_that_the_user_waits_for(asked):
    (asked / "explain.html").write_text(EXPLANATION)
    has(ask("ready", asked, code=1), f'ask.sh choose "{asked}"')
    ask("choose", asked)
    has(ask("ready", asked, code=1), f'ask.sh build "{asked}"')
    ask("build", asked)

    (asked / "questions.md").write_text(changed("Now each branch chooses", "Now nobody chooses"))
    ask("keep", asked, "build 2")
    has(ask("ready", asked, code=1), f'ask.sh choose "{asked}"')

    ask("choose", asked)
    ask("build", asked)
    ask("answer", asked, stdin="rest: recommended\n4: B\n")
    has(ask("ready", asked, code=1), "has an answer")
    assert (asked / "asking/page").read_text() == "chosen\n"


def test_ready_needs_a_build_of_the_new_set(folder):
    (folder / "questions.md").write_text(changed("Now each branch chooses", "Now nobody chooses"))
    ask("keep", folder, "build 2")
    ask("choose", folder)

    has(ask("ready", folder, code=1), "ask.sh build")


def test_choose_keeps_a_finished_page(folder):
    version = (folder / "asking/page").read_text()

    has(ask("choose", folder), f"{folder}/questions.html")

    assert (folder / "asking/page").read_text() == version


# the answers of the wizard, before the user picks "A page is needed" on the last card
WIZARD = "1: A\n2: two shelves\n3: B\n4: B\nrest: recommended\n"


@pytest.fixture(params=["a new page", "a page that was finished before"])
def answered(request, asked):
    """The folder of a set with an answer to each question, whose user chose the page after the last answer."""
    if request.param != "a new page":
        finish_page(asked)
    ask("answer", asked, stdin=WIZARD)
    finish_page(asked)
    return asked


def test_a_page_chosen_after_the_last_answer_asks_again(answered, start):
    hook = start(answered)
    hook.live()

    state = hook.state()

    assert state["answered"] == {}
    assert state["saved"] == {
        "1": {"choice": "A", "own": ""},
        "2": {"choice": "own", "own": "two shelves"},
        "3": {"choice": "B", "own": ""},
        "5": {"choice": "", "own": ""},
    }
    time.sleep(1.5)
    assert hook.runs()


def test_the_side_file_has_the_answers_that_the_page_asks_again(answered, start):
    """The page can open after the end of the program. Only the user can read the words in the file."""
    hook = start(answered)
    waits = hook.live()
    saved = hook.state()["saved"]
    path = answered / "questions.live.js"
    assert (waits.get("saved"), stat.S_IMODE(path.stat().st_mode)) == (saved, 0o600)

    end_the_program(hook)

    hook.end(0)
    closed = hook.side_file()
    assert (closed["state"], closed.get("saved"), stat.S_IMODE(path.stat().st_mode)) == ("closed", saved, 0o600)


def test_the_page_that_asks_again_changes_the_answers(answered, start):
    hook = start(answered)
    hook.live()

    status, reply = hook.post("answers", pressed(q1="B", q2="two shelves"))

    assert (status, reply) == (200, {"not_saved": []})
    hook.end(2)
    assert (answered / "answers.md").read_text().splitlines()[2:] == [
        f"- 1 ({mark_of(1)}): B — the user",
        f"- 2 ({mark_of(2)}): own words — the user",
        "  > two shelves",
        f"- 3 ({mark_of(3)}): A — by the recommendation",
        f"- 4 ({mark_of(4)}): B — the user",
        f"- 5 ({mark_of(5)}): A — by the recommendation",
    ]
    assert (hook.side_file()["state"], hook.side_file().get("saved")) == ("accepted", None)
    assert start(answered).end(0) == ""


def test_the_page_asks_again_after_another_explanation(answered, start):
    hook = start(answered)
    hook.live()
    hook.post("explain", {"question": 2, "words": "what is a shelf?"})
    hook.end(2)

    ask("build", answered)
    ask("ready", answered)

    again = start(answered)
    again.live()
    assert again.state()["saved"]["1"] == {"choice": "A", "own": ""}


def test_the_page_asks_again_in_the_next_session(answered, start):
    ask("chat", answered, session="s2")
    hook = start(answered, session="s2")
    hook.live()

    state = hook.state()

    assert state["answered"] == {}
    assert state["saved"]["1"] == {"choice": "A", "own": ""}


def test_a_new_set_is_not_asked_again(answered, start):
    (answered / "questions.md").write_text(changed("Now each branch chooses", "Now nobody chooses"))
    ask("keep", answered, "build 2")
    finish_page(answered)
    hook = start(answered)
    hook.live()

    assert hook.state()["answered"] == {"1": "A", "3": "B", "5": "A"}


def test_a_press_with_no_answer_keeps_what_the_page_asks_again(answered, start):
    before = (answered / "answers.md").read_text()
    hook = start(answered)
    hook.live()

    hook.post("answers", {"answers": [], "comment": "a note"})

    has(hook.end(2), "in English: the questions still wait, ")
    assert (answered / "answers.md").read_text() == f"{before}- comment — the user\n  > a note\n"


NO_ANSWER = {
    "a comment of the user": ([], "comment: a note\n"),
    "another answer to the permission": ([], "4: A\n"),
    "another answer to the permission and a comment": ([], "4: A\ncomment: a note\n"),
    "answers of the agent that are not saved": (["--by", "agent"], "1: B\nrest: recommended\n"),
    "another answer of the agent": (["--by", "agent"], "5: B\n"),
    "a comment of the agent": (["--by", "agent"], "comment: a note\n"),
}


@pytest.mark.parametrize("words, text", NO_ANSWER.values(), ids=NO_ANSWER)
def test_the_page_asks_again_until_the_user_answers(answered, start, words, text):
    saved = answered / "answers.md"
    saved.write_text(saved.read_text().replace("by the recommendation", "the agent"))
    hook = start(answered)
    address = hook.live()["address"]

    out = ask("answer", answered, *words, stdin=text)
    side_file = hook.side_file()

    has_line(out, "open: 1, 2, 3, 5")
    assert (side_file["state"], side_file["address"]) == ("waits", address)
    time.sleep(1.5)
    assert hook.runs()
    ask("ready", answered)


ENDS = [("answer", "2: B\n"), ("answer", "rest: recommended\ncomment: a note\n"), ("used", None)]


@pytest.mark.parametrize("verb, words", ENDS)
def test_the_chat_ends_the_wait_of_a_page_that_asks_again(answered, start, verb, words):
    hook = start(answered)
    hook.live()

    ask(verb, answered, stdin=words)

    assert hook.end(0) == ""
    assert hook.side_file()["state"] == "accepted"
    has(ask("ready", answered, code=1), "has an answer")


@pytest.mark.parametrize("verbs", [["choose", "ready"], ["choose"]], ids=["it is ready", "it is not ready yet"])
def test_a_page_that_the_user_chooses_again_at_once_waits(answered, start, verbs):
    """The chat confirms the same answers, and the program sees all of it in one look."""
    hook = start(answered)
    address = hook.live()["address"]
    os.kill(hook.pid(), signal.SIGSTOP)
    ask("answer", answered, stdin=WIZARD)
    assert hook.side_file()["state"] == "accepted"
    for verb in verbs:
        ask(verb, answered)

    os.kill(hook.pid(), signal.SIGCONT)

    assert until(lambda: hook.side_file()["state"] == "waits", 3)
    assert hook.side_file()["address"] == address
    assert hook.state()["saved"]["1"] == {"choice": "A", "own": ""}


def user(text):
    return lambda folder: ask("answer", folder, stdin=text)


def agent(text):
    return lambda folder: ask("answer", folder, "--by", "agent", stdin=text)


def used(folder):
    return ask("used", folder)


# the last word, and the state in the file of the page: while the program can go on, after its end, and when it ended before
FIRST_TIME = {
    "the user answers all": ([user("1: A\nrest: recommended\n")], ["accepted", "accepted", "accepted"]),
    "the user answers all, then only the permission": (
        [user("rest: recommended\n"), user("4: A\n")],
        ["accepted", "accepted", "accepted"],
    ),
    "the user answers a part": ([user("1: A\n")], ["waits", "closed", "closed"]),
    "the user answers only the permission": ([user("4: A\n")], ["waits", "closed", "closed"]),
    "the user writes only a comment": ([user("comment: a note\n")], ["waits", "closed", "closed"]),
    "the agent answers all": ([agent("rest: recommended\n")], ["decided", "decided", "decided"]),
    "the agent answers a part": ([agent("1: A\n")], ["waits", "closed", "closed"]),
    "the user answers a part, then the agent": (
        [user("1: A\n"), agent("rest: recommended\n")],
        ["decided", "decided", "decided"],
    ),
    "the user answers only the permission, then the agent": (
        [user("4: A\n"), agent("rest: recommended\n")],
        ["decided", "decided", "decided"],
    ),
    "the agent, then the user corrects one": (
        [agent("rest: recommended\n"), user("1: A\n")],
        ["accepted", "accepted", "accepted"],
    ),
    "the agent, then the user answers only the permission": (
        [agent("rest: recommended\n"), user("4: A\n")],
        ["decided", "decided", "decided"],
    ),
    "the agent, then the user writes only a comment": (
        [agent("rest: recommended\n"), user("comment: a note\n")],
        ["decided", "decided", "decided"],
    ),
    "the user answers all, then the agent": (
        [user("rest: recommended\n"), agent("1: B\n")],
        ["accepted", "accepted", "accepted"],
    ),
    "the agent answers a part, then the user, then the agent changes its own": (
        [agent("1: A\n"), user("rest: recommended\n"), agent("1: B\n")],
        ["accepted", "accepted", "accepted"],
    ),
}
ASKED_AGAIN = {
    "again, the user answers": ([user("1: B\n")], ["accepted", "accepted", "accepted"]),
    "again, the user writes only a comment": ([user("comment: a note\n")], ["waits", "closed", "closed"]),
    "again, the user answers only the permission": ([user("4: A\n")], ["waits", "closed", "closed"]),
    "again, the user answers the permission and a question": (
        [user("1: B\n4: A\n")],
        ["accepted", "accepted", "accepted"],
    ),
    "again, the user answers the permission, then a question": (
        [user("4: A\n"), user("1: B\n")],
        ["accepted", "accepted", "accepted"],
    ),
    "again, the user answers only the permission, then the agent answers": (
        [user("4: A\n"), agent("rest: recommended\n")],
        ["waits", "closed", "closed"],
    ),
    "again, the user answers only the permission, then the step used the answers": (
        [user("4: A\n"), used],
        ["accepted", "accepted", "closed"],
    ),
    "again, the agent answers": ([agent("rest: recommended\n")], ["waits", "closed", "closed"]),
    "again, the step used the answers": ([used], ["accepted", "accepted", "closed"]),
    "again, the step used the answers, then the user answers": (
        [used, user("1: B\n")],
        ["accepted", "accepted", "accepted"],
    ),
    "again, the step used the answers, then the user answers only the permission": (
        [used, user("4: A\n")],
        ["accepted", "accepted", "closed"],
    ),
    "again, the step used the answers, then the user writes only a comment": (
        [used, user("comment: a note\n")],
        ["accepted", "accepted", "closed"],
    ),
    "again, the step used the answers, then an answer of the agent is not saved": (
        [used, agent("1: B\nrest: recommended\n")],
        ["accepted", "accepted", "closed"],
    ),
    "again, the step starts": ([lambda folder: start_step(folder, "build 2")], ["accepted", "accepted", "closed"]),
}
LAST_WORDS = [(False, *row) for row in FIRST_TIME.values()] + [(True, *row) for row in ASKED_AGAIN.values()]


@pytest.mark.parametrize("program", ["it goes on", "it ends in the same second", "it ended before"])
@pytest.mark.parametrize("again, words, states", LAST_WORDS, ids=[*FIRST_TIME, *ASKED_AGAIN])
def test_the_last_word_decides_the_state_of_the_page(asked, start, again, words, states, program):
    """With the permission open and the deadline ahead, the program goes on after the last answer of the page."""
    if again:
        ask("answer", asked, stdin=WIZARD)
    deadline(asked, 3600)
    finish_page(asked)
    hook = start(asked)
    hook.live()
    pid = hook.pid()
    if program == "it ends in the same second":
        os.kill(pid, signal.SIGSTOP)
    elif program == "it ended before":
        end_the_program(hook)
        hook.end(0)

    for say in words:
        say(asked)

    if program == "it goes on":
        time.sleep(1.5)
        assert hook.side_file()["state"] == states[0]
    if hook.runs():
        os.kill(pid, signal.SIGTERM)
        os.kill(pid, signal.SIGCONT)
        hook.end(0)
    assert hook.side_file()["state"] == states[2 if program == "it ended before" else 1]


ALL_ANSWERS = {
    "the user": (user("1: A\nrest: recommended\n"), "accepted"),
    "the agent": (agent("1: A\nrest: recommended\n"), "decided"),
}


@pytest.mark.parametrize("say, state", ALL_ANSWERS.values(), ids=ALL_ANSWERS)
def test_a_request_to_explain_after_the_last_answer_changes_no_state(folder, start, say, state):
    """The page can press the button before it sees the answers of the chat."""
    deadline(folder, 3600)
    hook = start(folder)
    hook.live()
    say(folder)

    assert hook.post("explain", {"question": 2, "words": ""})[0] == 200

    hook.end(2)
    assert hook.side_file()["state"] == state


EXPLAINS = {**ALL_ANSWERS, "the user, only the permission": (user("4: A\n"), "works")}


@pytest.mark.parametrize("say, state", EXPLAINS.values(), ids=EXPLAINS)
def test_the_last_answer_ends_the_wait_for_another_explanation(folder, start, say, state):
    hook = start(folder)
    hook.live()
    hook.post("explain", {"question": 2, "words": ""})
    hook.end(2)

    say(folder)

    side_file = hook.side_file()
    assert (side_file["state"], "explains" in side_file) == (state, state == "works")


def test_a_press_after_the_answers_of_the_agent_is_not_accepted(folder, start):
    """The page can press the button before it sees the answers of the agent, and it keeps the choices then."""
    deadline(folder, 3600)
    hook = start(folder)
    hook.live()
    ask("answer", folder, "--by", "agent", stdin="rest: recommended\n")

    assert hook.post("answers", pressed(q1="B")) == (200, {"not_saved": [1, 2, 3, 5]})

    hook.end(2)
    assert hook.side_file()["state"] == "decided"


def test_the_program_gives_no_state_after_the_last_answer(folder, start):
    """An open page would mark the answers of the agent as accepted, and forget the choices that did not go out."""
    deadline(folder, 3600)
    hook = start(folder)
    hook.live()
    ask("answer", folder, "--by", "agent", stdin="1: A\n")
    assert hook.state()["answered"] == {"1": "A"}

    ask("answer", folder, "--by", "agent", stdin="rest: recommended\n")

    assert hook.request("GET", "state")[0] == 409


def test_the_end_of_the_program_waits_for_an_answer_in_work(folder, start):
    """Else it finds an open question, and then writes its state over the one that comes with the answer."""
    hook = start(folder)
    version = hook.live()["version"]
    accepted = f'makeLive({json.dumps({"state": "accepted", "version": version})});\n'
    place = os.open(folder, os.O_RDONLY)
    fcntl.flock(place, fcntl.LOCK_EX)
    end_the_program(hook)
    time.sleep(1)
    waits = hook.runs()

    write_answers(folder, q1="B", q2="A", q3="A", q5="A")
    (folder / "questions.live.js").write_text(accepted)
    os.close(place)

    hook.end(0)
    assert waits
    assert (folder / "questions.live.js").read_text() == accepted


@pytest.mark.parametrize("finished", [False, True], ids=["a new page", "a page that was finished before"])
def test_choose_refuses_a_set_with_only_a_permission_open(asked, finished):
    if finished:
        finish_page(asked)
    ask("answer", asked, stdin="1: A\n2: B\n3: B\n5: A\n")

    has(ask("choose", asked, code=1), "asks no permission")


def test_choose_finds_the_page_that_asks_again_in_another_session(answered):
    """There the yes to question 4 does not count, so it is open too."""
    has(ask("choose", answered, session="s2"), f"{answered}/questions.html")

    cards = json.loads(ask("cards", answered, session="s2"))
    assert [card["question"][0] for call in cards for card in call["questions"]] == list("123456")
    assert cards[-1]["questions"][-1]["options"][1]["label"] == "A page is needed"


def test_choose_refuses_a_set_of_permissions_that_all_have_an_answer(tmp_path):
    folder = make_set(ctx_of(tmp_path), form([QUESTION_4.replace("## 4.", "## 1.")]))
    ask("answer", folder, stdin="1: A\n")

    has(ask("choose", folder, code=1), "asks no permission")
    assert not (folder / "asking/page").exists()


@pytest.mark.parametrize("text", OLD_FORMS.values(), ids=OLD_FORMS)
def test_choose_names_a_set_of_the_old_form(asked, text):
    (asked / "questions.md").write_text(text)

    has(ask("choose", asked, code=1), "new form")
    assert not (asked / "asking/page").exists()


def test_a_tab_that_answers_in_time_wakes_nobody(folder, start, code):
    hook = start(folder, **IN_VSCODE, MAKE_SILENT_SECONDS="3")
    hook.live()
    assert until(lambda: len(code[1]()) == 1)
    time.sleep(1.5)
    assert hook.runs()

    hook.state()

    time.sleep(3.5)
    assert hook.runs()


@pytest.mark.parametrize("ready", [False, True], ids=["the same page", "a page that is finished again"])
def test_a_silent_tab_wakes_one_time(folder, start, code, ready):
    hook = start(folder, **IN_VSCODE, MAKE_SILENT_SECONDS="1")

    message = hook.end(2)

    has(message, "did not answer")
    has(message, f"{folder}/questions.html")
    assert len(code[1]()) == 1
    if ready:
        ask("ready", folder)
    again = start(folder, **IN_VSCODE, MAKE_SILENT_SECONDS="1")
    again.live()
    time.sleep(6)
    assert len(code[1]()) == 1 + ready
    assert again.post("answers", pressed())[0] == 200
    has(again.end(2), "answers.md")


LINKS = {
    "a named file": ("cart.py:12", 200),
    "another line": ("cart.py:13", 403),
    "another file": ("secret.py:1", 403),
    "a way out of the folder": ("../cart.py:12", 403),
    "a file that is not there": ("gone.py:3", 404),
}


@pytest.mark.parametrize("reference, status", LINKS.values(), ids=LINKS)
def test_a_link_opens_only_a_file_of_the_set(tmp_path, start, code, reference, status):
    folder = make_set(ctx_of(tmp_path), changed("(cart.py:12)", "(cart.py:12, gone.py:3)"))
    finish_page(folder)
    for name in ("cart.py", "secret.py"):
        (tmp_path / name).touch()
    hook = start(folder)
    hook.live()

    assert hook.post("open", {"reference": reference})[0] == status

    time.sleep(0.5)
    assert code[1]() == ([f"-r -g {tmp_path}/cart.py:12"] if status == 200 else [])


@pytest.fixture
def talk(tmp_path):
    """The folder of a finished page that only explains."""
    folder = tmp_path / "context/show/shelf"
    folder.mkdir(parents=True)
    scheme = f"<pre class='scheme'>{SCHEME}</pre>"
    (folder / "explain.html").write_text(f"<!-- language: English -->\n{EXPLANATION}{scheme}\n")
    ask("build", folder)
    return folder


@pytest.mark.parametrize("place", ["in VS Code", "outside"])
def test_open_shows_a_page_that_only_explains(talk, tmp_path, code, place):
    opened = programs(tmp_path / "system", **{name: 'echo "$*" >> "${0%/*}/calls"' for name in ("open", "xdg-open")})
    path = f"{tmp_path}/system:{code[0]['PATH']}"
    where = IN_VSCODE if place == "in VS Code" else {"VSCODE_PID": None}

    ask("open", talk, env={**opened, "HOME": str(tmp_path / "home"), "TERM_PROGRAM": None, "PATH": path, **where})

    calls = code[1]() if place == "in VS Code" else (tmp_path / "system/calls").read_text().splitlines()
    assert calls == [f"{talk}/index.html"]


def test_open_says_that_no_page_opened(talk, tmp_path):
    broken = programs(tmp_path / "system", **{name: "exit 1" for name in ("open", "xdg-open")})

    out = ask("open", talk, env={**broken, "VSCODE_PID": None, "TERM_PROGRAM": None}, code=1)

    has_line(out, f"the page did not open: {talk}/index.html")


def start_step(folder, name):
    (folder / "task.md").write_text("# T-7: x\n\n- **Branch**: T-7\n")
    script("step.sh", "started", folder, name)


def deadline(folder, seconds, clock=CLOCK):
    when = time.strftime(clock, time.localtime(time.time() + seconds))
    write_options(folder.parents[1], deadline=when)
    return when


def deadline_that_came(folder):
    """The deadline was ahead when the session showed the set, and it is over now."""
    when = deadline(folder, 1)
    assert until(lambda: time.strftime(CLOCK) >= when)


def test_the_deadline_wakes(asked, start):
    ask("answer", asked, stdin="1: A\n")
    deadline(asked, 3)
    hook = start(asked)

    message = hook.end(2)

    for word in ("T-7", "deadline", "2, 3, 4, 5", "the questions still wait", RULE):
        has(message, word)
    assert not list(asked.glob("*.live.js"))


@pytest.mark.parametrize(
    "answers, left, state",
    [("1: A\n", "questions 2, 3, 4, 5", "works"), ("1: A\n2: B\n3: B\n5: A\n", "question 4", "accepted")],
    ids=["a question of the page is open", "only the permission is open"],
)
def test_the_deadline_wakes_while_the_page_is_open(folder, start, answers, left, state):
    hook = start(folder)
    hook.live()
    deadline(folder, 3)
    ask("answer", folder, stdin=answers)

    message = hook.end(2)

    has(message, "deadline")
    has(message, f"Still open: {left}.")
    assert hook.side_file()["state"] == state


def test_the_deadline_names_a_permission_of_another_session(asked, start):
    ask("answer", asked, stdin="rest: recommended\n4: A\n")
    deadline(asked, 3)
    ask("chat", asked, session="s2")

    has(start(asked, session="s2").end(2), "Still open: question 4.")


@pytest.mark.parametrize("words", [None, "4: A\n"], ids=["no answer", "only the permission"])
def test_the_deadline_wakes_with_a_page_that_asks_again(answered, start, words):
    deadline(answered, 3)
    hook = start(answered)
    if words:
        ask("answer", answered, stdin=words)

    message = hook.end(2)

    has(message, "deadline")
    has(message, "Each question has an answer")
    has_not(message, "Still open")


def test_the_deadline_wakes_the_session_that_goes_on_with_the_step(asked, start):
    deadline(asked, 4)
    start_step(asked, "build 2")

    has(ask("chat", asked, session="s2"), "the agent answers")

    has(start(asked, session="s2").end(2), "deadline")


def test_a_page_that_comes_before_the_deadline_is_served(asked, start):
    deadline(asked, 60)
    hook = start(asked)
    time.sleep(1)
    assert hook.runs()

    finish_page(asked)

    hook.live()
    assert hook.post("answers", pressed())[0] == 200
    has(hook.end(2), "answers.md")


def test_a_turn_that_ends_after_the_deadline_wakes_one_time(asked, start):
    deadline_that_came(asked)

    has(start(asked).end(2), "deadline")

    assert start(asked).end(0) == ""


def test_a_deadline_with_no_seconds_wakes_one_time(asked, start):
    shown = time.time() - 120
    os.utime(asked / "asking/session", (shown, shown))
    deadline(asked, 0, MINUTE)

    has(start(asked).end(2), "deadline")

    assert start(asked).end(0) == ""


def test_a_set_shown_in_the_minute_of_the_deadline_does_not_wake(asked, start):
    deadline(asked, 0, MINUTE)
    ask("chat", asked)

    assert start(asked).end(0) == ""


def test_a_deadline_with_no_seconds_that_is_ahead_waits(asked, start):
    deadline(asked, 120, MINUTE)
    hook = start(asked)

    time.sleep(1.5)

    assert hook.runs()


def test_a_turn_that_ends_after_the_deadline_wakes_one_time_with_a_page(folder, start):
    deadline_that_came(folder)

    has(start(folder).end(2), "deadline")

    hook = start(folder)
    hook.live()
    time.sleep(2)
    assert hook.post("answers", pressed())[0] == 200
    has(hook.end(2), "answers.md")


def test_a_new_deadline_wakes_again(asked, start):
    deadline_that_came(asked)
    start(asked).end(2)

    deadline_that_came(asked)

    has(start(asked).end(2), "deadline")


def test_a_set_shown_after_the_deadline_does_not_wake(asked, start):
    deadline_that_came(asked)
    ask("chat", asked)

    assert start(asked).end(0) == ""


def test_a_show_in_the_second_of_the_deadline_does_not_stop_the_wake(asked, start):
    when = deadline(asked, 3)
    hook = start(asked)
    time.sleep(1)
    os.kill(hook.pid(), signal.SIGSTOP)
    assert until(lambda: time.strftime(CLOCK) >= when)
    ask("chat", asked)
    os.kill(hook.pid(), signal.SIGCONT)

    has(hook.end(2), "deadline")


def test_the_deadline_wakes_no_step_by_hand(asked, start):
    """After such a wake, the agent would answer "do we run it?" of proof itself."""
    write_mark(asked, "step", "proof\n")
    deadline(asked, 2)

    assert start(asked).end(0) == ""


@pytest.mark.parametrize("session", ["s1", "s2"], ids=["no set", "a set of another session"])
def test_a_quiet_session_starts_no_program(folder, tmp_path, session):
    """The PATH has only python3. A start of another program prints an error."""
    if session == "s1":
        (folder / "asking/session").unlink()
    path = programs(tmp_path / "bin", python3=f": > {tmp_path}/started")["PATH"].split(":")[0]
    before = sorted(folder.rglob("*"))
    env = {"CLAUDE_PROJECT_DIR": tmp_path, "CLAUDE_CODE_SESSION_ID": session, "PATH": path}

    for hook in ("card", "wait"):
        assert script("ask.sh", "hook", hook, env=env, stdin="{}").stdout == ""

    assert not (tmp_path / "started").exists()
    assert sorted(folder.rglob("*")) == before


@pytest.mark.parametrize("name", ["build 2", "fix"], ids=["the step that asked", "another step"])
def test_a_step_that_goes_on_makes_the_hooks_quiet(folder, tmp_path, start, name):
    hook = start(folder)
    hook.live()

    start_step(folder, name)

    assert hook.end(0) == ""
    assert hook.side_file()["state"] == "closed"
    env = {"CLAUDE_PROJECT_DIR": tmp_path, "CLAUDE_CODE_SESSION_ID": "s1"}
    event = json.dumps({"last_assistant_message": SCHEME})
    assert script("ask.sh", "hook", "card", env=env, stdin=event).stdout == ""
    assert start(folder).end(0) == ""


def test_no_hook_writes_into_the_log(asked, tmp_path, start):
    """An auto run reads the last line of the log after each step."""
    log = asked / "log.md"
    log.write_text("- 2026-12-24 10:00 asks: build 2\n")
    env = {"CLAUDE_PROJECT_DIR": tmp_path, "CLAUDE_CODE_SESSION_ID": "s1"}
    event = json.dumps({"last_assistant_message": SCHEME})
    has(script("ask.sh", "hook", "card", env=env, stdin=event).stdout, "additionalContext")
    finish_page(asked)
    hook = start(asked)
    hook.live()

    hook.post("answers", pressed(q1="A"))

    hook.end(2)
    assert log.read_text() == "- 2026-12-24 10:00 asks: build 2\n"


@pytest.mark.parametrize("name, value", [("CLAUDE_CODE_SESSION_ATTENDED", "0"), ("CLAUDE_CODE_ENTRYPOINT", "sdk-cli")])
def test_a_run_with_no_user_does_not_wait(folder, start, name, value):
    assert start(folder, **{name: value}).end(0) == ""
    assert not list(folder.glob("*.live.js"))
