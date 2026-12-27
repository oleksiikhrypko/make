"""The two Stop hooks of the plugin, for the sets of questions that this session waits with: ask.sh finds them.

  wait.py card <folder>...    < the JSON of the hook    asks the agent for the card "how will you answer"
  wait.py wait <folder>...    waits in the background for the answers to one of the sets. Code 2 wakes the session with
                              the message on stderr: the answers came, the user wants another explanation, the deadline
                              is over, the page did not open, or an error stays. Code 0 wakes nobody: the wait ended in
                              another way

While a finished page waits, the second one is a server for this computer only. The page finds it by a file beside it,
<page>.live.js, which holds the address with its secret and the state: waits, accepted, works or closed. When the page
asks again, the file also has the saved answers, for a page that opens after the end of the program. After the last
answer, save of questions.py writes the state: accepted for the user, and decided for the agent.

It runs on Python 3.9.
"""

import contextlib
import fcntl
import json
import os
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import NamedTuple

HERE = Path(__file__).resolve().parent
RULE = HERE.parent / "skills/task/showing.md"
sys.path.insert(0, str(HERE))

import questions  # noqa: E402
import vscode  # noqa: E402

STOPS = (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)
BODY_LIMIT = 200_000
# an open page looks for a program each second, so it needs less than this to find a new one
OPEN_PAGE_SECONDS = 3
# the waiter of another session needs up to a second to see that it must leave
LOCK_SECONDS = 3
DEADLINE_OVER = "that the deadline is over"


def shows(message, scheme):
    """The message has each line of the scheme. White space does not count."""
    text = questions.one_line(message)
    return bool(scheme) and all(questions.one_line(line) in text for line in scheme)


def only_the_user(folder, open_numbers):
    """The open questions that only the user can answer: chat --only named them."""
    named = questions.mark_text(folder, "only").split(",")
    return [number for number in open_numbers if str(number) in named]


def how_card(asked, folder, words):
    """The card with the fixed text: how the user wants to answer the open questions."""
    waiting = questions.open_questions(asked, folder)
    topics = ", ".join(question.tab for question in waiting)
    ways = ("by_page" if questions.page_helps(waiting, asked) else "by_chat", "by_wizard")
    options = [{"label": words[key], "description": words[f"{key}_text"]} for key in ways]
    only = only_the_user(folder, [question.number for question in waiting])
    if only:
        label = words["only_many" if len(only) > 1 else "only"].replace("{numbers}", ", ".join(map(str, only)))
        options.insert(0, {"label": label, "description": words["only_text"]})
    text = words["how"].replace("{count}", str(len(waiting))).replace("{topics}", topics)
    question = {"question": text, "header": words["how_tab"], "multiSelect": False, "options": options}
    return {"questions": [question]}


def card_message(card):
    return "\n".join(
        [
            "The scheme and the questions are in the chat now. Ask with a card how the user wants to answer.",
            "Call AskUserQuestion at once, with no text before it and with exactly this input:",
            json.dumps(card, ensure_ascii=False),
            f"Then do what `The card` in {RULE} says for the answer. When this session has no AskUserQuestion, write the "
            "same message once more, with this question and its options as its last line.",
        ]
    )


def or_none(read, *words):
    """What read returns, or None when it fails."""
    try:
        return read(*words)
    except Exception:
        return None


def card_for(folder, message):
    """The card that a set needs after this message, or None. One card per show: chat and a new set remove asking/card."""
    asking = folder / "asking"
    if (asking / "card").exists() or (asking / "page").exists():
        return None
    # an open card holds back the wake at the deadline
    if questions.deadline_ahead(folder):
        return None
    asked = set_now(folder)
    if asked is None:
        return None
    words, _ = questions.words_of(asked.language, folder)
    if words is None or not shows(message, asked.scheme) or len(questions.open_questions(asked, folder)) < 2:
        return None
    card = how_card(asked, folder, words)
    with contextlib.suppress(OSError):
        (asking / "card").touch()
    return card


def ask_for_card(folders, event):
    for folder in folders:
        # the wait hook says what is wrong with a set, and here it holds back no other one
        card = or_none(card_for, folder, event.get("last_assistant_message") or "")
        if card:
            output = {"hookEventName": "Stop", "additionalContext": card_message(card)}
            print(json.dumps({"hookSpecificOutput": output}))
            return


class End(NamedTuple):
    """The end of a wait: what a page with an open question shows from now on, and the message that wakes the session, if
    there is one."""

    state: str
    message: str = ""


class Refused(Exception):
    """A request of the page that changes nothing."""

    def __init__(self, status):
        super().__init__(status)
        self.status = status


def numbered(numbers):
    return f"question{'s' if len(numbers) > 1 else ''} {', '.join(map(str, numbers))}"


def set_now(folder):
    """The set in questions.md, or None when no set of the new form is there."""
    path = folder / "questions.md"
    asked = questions.read(path.read_text(encoding="utf-8-sig")) if path.is_file() else None
    return None if asked is None or questions.is_old_form(asked) else asked


def shown_at(folder):
    """The time of the last show of the set: keep and chat write asking/session."""
    return time.strftime(questions.CLOCK, time.localtime((folder / "asking/session").stat().st_mtime))


def deadline_to_tell(folder, shown, deadline):
    """The deadline when it came after this show of the set and no wake told it yet, or None."""
    if not deadline or deadline == questions.mark_text(folder, "over"):
        return None
    return deadline if shown < deadline <= time.strftime(questions.CLOCK) else None


def needs_waiter(folder):
    """A finished page with an open question, or a deadline that is ahead or that no wake told yet."""
    asked = set_now(folder)
    if asked is None:
        return False
    if questions.finished_page(folder) and questions.open_on_page(asked, folder):
        return True
    waits = questions.deadline_ahead(folder) or deadline_to_tell(folder, shown_at(folder), questions.deadline_of(folder))
    return bool(waits and questions.open_questions(asked, folder))


def lock_of(folder, session):
    """The lock of the one waiter of a set, or None when this session has a waiter already."""
    path, end = folder / "asking/lock", time.monotonic() + LOCK_SECONDS
    while True:
        lock = open(path, "a+", encoding="utf-8")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            lock.seek(0)
            holder = lock.read().strip()
            lock.close()
            if holder == session:
                return None
            if time.monotonic() > end:
                # it is slow, or stopped with its session. When it goes on, it sees another file here, and leaves
                path.unlink(missing_ok=True)
            time.sleep(0.1)
            continue
        lock.truncate(0)
        lock.write(f"{session}\n")
        lock.flush()
        return lock


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, waiter):
        super().__init__(("127.0.0.1", 0), Handler)
        self.waiter = waiter
        self.host = f"127.0.0.1:{self.server_port}"
        self.secret = secrets.token_hex(16)
        self.address = f"http://{self.host}/{self.secret}"

    def handle_error(self, request, client_address):
        """Keeps stderr for the message that wakes the session: a page can close its connection at any time."""


class Handler(BaseHTTPRequestHandler):
    timeout = 10

    def log_message(self, *args):
        pass

    def verb(self):
        _, secret, verb = f"{self.path}//".split("/")[:3]
        if self.headers.get("Host") != self.server.host or not secrets.compare_digest(
            secret.encode(), self.server.secret.encode()
        ):
            raise Refused(403)
        return verb

    def body(self):
        length = self.headers.get("Content-Length", "")
        if not length.isdecimal():
            raise Refused(400)
        if int(length) > BODY_LIMIT:
            raise Refused(413)
        try:
            return json.loads(self.rfile.read(int(length)))
        except ValueError:
            raise Refused(400) from None

    def reply(self, status, data=None):
        text = json.dumps(data).encode() if data is not None else b""
        self.send_response(status)
        # the page is a file, so each reply goes to another origin. The secret in the path guards the program
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(text)))
        self.end_headers()
        self.wfile.write(text)

    def answer(self, verbs, *words):
        waiter = self.server.waiter
        try:
            action = verbs.get(self.verb())
            if action is None:
                raise Refused(404)
            waiter.heard = True
            self.reply(200, action(*(word() for word in words)))
        except Refused as refused:
            self.reply(refused.status)
        finally:
            if waiter.ended_by == threading.get_ident():
                waiter.replied.set()

    def do_GET(self):
        self.answer({"state": self.server.waiter.open_state})

    def do_POST(self):
        waiter = self.server.waiter
        self.answer({"answers": waiter.take, "explain": waiter.explain, "open": waiter.open_line}, self.body)


def given_answer(sent, asked):
    """The question of an answer from the page, and its lines for answers.md, or None for the recommendation. A question
    whose text changed after the page came is not there."""
    if not isinstance(sent, dict) or not isinstance(sent.get("number"), int):
        raise Refused(400)
    letter, own, shown = sent.get("letter"), sent.get("own"), (sent["number"], sent.get("mark"))
    question = next((question for question in asked.questions if (question.number, question.mark) == shown), None)
    if question is None:
        return None, None
    if question.permission:
        raise Refused(400)
    if letter is None and own is None:
        return question, None
    if own is not None:
        if not isinstance(own, str) or not own.strip():
            raise Refused(400)
        return question, questions.saved_lines(question, "the user", own=own)
    if letter not in [option.letter for option in question.options]:
        raise Refused(400)
    return question, questions.saved_lines(question, "the user", letter)


def choice_of(question, lines):
    """A saved answer as a choice on the page, where an answer by the recommendation is an untouched question. The page
    must know an answer of the agent, which takes the place of nothing that the user left there."""
    letter, own, who = questions.read_answer(question, lines)
    if who == questions.BY_RECOMMENDATION:
        return {"choice": "", "own": ""}
    choice = {"choice": letter or "own", "own": own}
    return {**choice, "agent": True} if who == "the agent" else choice


def text_of(sent, name):
    """A text of the page, one that a file can hold."""
    text = sent.get(name) if isinstance(sent, dict) else None
    try:
        text.encode()
    except (AttributeError, UnicodeEncodeError):
        raise Refused(400) from None
    return text.replace("\r\n", "\n").strip()


class Waiter:
    """One wait of one session for the answers to one set."""

    def __init__(self, folder, session, parent):
        self.folder = folder
        self.session = session
        self.parent = parent
        self.lock = self.shown = self.deadline = None
        # the time since when no look worked, or None
        self.failing = time.monotonic()
        self.server = None
        self.version = self.sent = None
        self.finished = self.served = self.opened = None
        self.heard = False
        # a request and a look at the files never run together: else a look takes the answers of the page for some of the chat
        self.turn = threading.Lock()
        self.end = self.ended_by = None
        self.replied = threading.Event()

    def has_lock(self):
        """This program is the waiter of the set. No when this session has another one already."""
        self.lock = self.lock or lock_of(self.folder, self.session)
        return self.lock is not None

    def name(self):
        step = or_none(questions.mark_text, self.folder, "step")
        return f"make, task {self.folder.name}, step {step}" if step else f"make, the questions in {self.folder}"

    def message(self, *lines, saved=False, moves=""):
        """The conversation can have lost the questions or the task, so the message says what to do in each case. It goes
        out also when make cannot read the set. When the step can go on now, moves is what a session that only shows the
        questions of the step tells the user in place of that."""
        of_task = questions.is_task(self.folder)
        subject = f"the task {self.folder.name}" if of_task else "the subject of these questions"
        now = "the answers are saved" if saved else "the questions still wait"
        goes_on = "the user types `/make:task` to go on" if of_task else f"they are in {self.folder}"
        asked = or_none(set_now, self.folder)
        language = asked.language if asked and asked.language else "the language of the user"
        shows_only = (
            f"- Yes, but `/make:task` did not run for this task in it, for example after a typed `/make:show`: do not go "
            f"on with the step. Write only, in {language}, {moves}, and that {goes_on}."
        )
        return "\n".join(
            [
                f"{self.name()}: {lines[0]}",
                *lines[1:],
                f"First: does this conversation know {subject}?",
                f"- No, for example after /clear: start no work and read no file. Write only one line, in {language}: {now}, "
                f"and {goes_on}.",
                *([shows_only] if moves and of_task else []),
                f"- Yes: read `When the answers come` in {RULE}, and do what it says. The questions are in "
                f"{self.folder / 'questions.md'}: read them when the conversation lost them, for example after /compact.",
            ]
        )

    def asked(self):
        asked = set_now(self.folder)
        if self.end or asked is None:
            raise Refused(409)
        return asked

    def finish(self, end):
        """The page must read its new state after the reply, so the file comes first."""
        self.end, self.ended_by = end, threading.get_ident()
        self.tell_end(end.state)

    def state(self):
        asked = set_now(self.folder)
        saved = questions.saved_answers(asked, self.folder) if asked else {}
        open_numbers = [question.number for question in questions.unanswered(asked, saved)] if asked else []
        given = {
            question.number: (question, saved[question.number])
            for question in (asked.questions if asked else [])
            if question.number not in open_numbers and not question.permission
        }
        if questions.asks_again(self.folder):
            answers = {"answered": {}, "saved": {number: choice_of(*answer) for number, answer in given.items()}}
        else:
            answers = {"answered": {number: questions.read_answer(*answer)[0] for number, answer in given.items()}}
        return {**answers, "explains": self.explains(), "code": bool(shutil.which("code"))}

    def open_state(self):
        """An open page marks each answer of its state, and forgets its own choice there. After the last answer the file
        beside the page says if the user gave it, so no state goes out."""
        state, asked = self.state(), set_now(self.folder)
        if asked and not questions.open_on_page(asked, self.folder):
            raise Refused(409)
        return state

    def take(self, sent):
        comment = text_of(sent, "comment")
        if not isinstance(sent.get("answers"), list):
            raise Refused(400)
        with self.turn:
            asked = self.asked()
            still_open = [question.number for question in questions.open_questions(asked, self.folder)]
            new, rest, changed, late = {}, [], [], []
            for one in sent["answers"]:
                question, lines = given_answer(one, asked)
                if question is None:
                    changed.append(one["number"])
                elif question.number not in still_open:
                    late.append(question.number)
                elif lines:
                    new[question.number] = lines
                else:
                    rest.append(question)
            questions.save(asked, self.folder, new, comment, "the user", rest, replace=False)
            lines = [f"the user pressed the button on the page. The answers are in {self.folder / 'answers.md'}."]
            if changed:
                lines.append(f"Not saved, because the text changed after the page came: {numbered(changed)}.")
            if late:
                lines.append(f"Not saved, because an earlier answer is there: {numbered(late)}.")
            saved = bool(new or rest or late)
            moves = "what the user chose, in words, each answer that is not saved" if saved else ""
            self.finish(End("works", self.message(*lines, saved=saved, moves=moves)))
        return {"not_saved": sorted(changed + late)}

    def explain(self, sent):
        words = text_of(sent, "words")
        with self.turn:
            number = sent.get("question")
            if number not in [None, *(question.number for question in self.asked().questions if not question.permission)]:
                raise Refused(400)
            about = "the page" if number is None else f"question {number}"
            path = self.folder / "asking/explain"
            questions.write_whole(path, f"{about}\n{words}\n")
            self.finish(
                End(
                    "works",
                    self.message(
                        f"the user pressed `Not clear?` on the page, for {about}: "
                        f"{questions.one_line(words) or 'with no words'}",
                        f"The request is in {path}. Give another explanation on the same page. No answer came yet.",
                    ),
                )
            )
        return {}

    def open_line(self, sent):
        reference = text_of(sent, "reference")
        asked = set_now(self.folder)
        if asked is None or reference not in questions.file_references(asked):
            raise Refused(403)
        code, place = shutil.which("code"), questions.place_to_open(reference, self.folder)
        if not code or not place:
            raise Refused(404)
        self.start_code(code, "-r", "-g", place)
        return {}

    @staticmethod
    def start_code(*command):
        subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def tell(self, state):
        """Tells the page its state, unless a later waiter of this set does it now. The state is for a page with an open
        question: save of questions.py tells the page itself when the last answer comes."""
        if not self.server or not self.is_mine():
            return
        # an answer can come after the last look
        with questions.only_writer(self.folder):
            asked = set_now(self.folder)
            if asked and not questions.open_on_page(asked, self.folder):
                if questions.told(self.folder).get("state") != "waits":
                    return
                # used, or the start of the step, ended the wait: the answers that the page asks again hold
                state = "accepted"
            data = {
                "address": self.server.address,
                "state": state,
                "explains": self.explains(),
                "version": self.version,
                "at": int(time.time() * 1000),
                "saved": self.saved_now(),
            }
            questions.write_side_file(questions.side_file_of(questions.page_of(self.folder)), data)

    def tell_end(self, state):
        """The session wakes also when the page cannot hear its last state."""
        with contextlib.suppress(Exception):
            self.tell(state)

    def saved_now(self):
        return self.state().get("saved")

    def explains(self):
        return (self.folder / "asking/explain").is_file()

    def is_mine(self):
        """The lock is still the one of the set. With no lock file the set ended, and nobody else waits."""
        path = self.folder / "asking/lock"
        return not path.exists() or path.stat().st_ino == os.fstat(self.lock.fileno()).st_ino

    def serve(self, version):
        if not self.server:
            self.server = Server(self)
            threading.Thread(target=self.server.serve_forever, daemon=True).start()
        finished = (self.folder / "asking/page").stat().st_mtime_ns
        if finished != self.finished:
            # the user can close the tab before the next ready, so an earlier request says nothing about it
            self.finished, self.served, self.opened, self.heard = finished, time.monotonic(), None, False
        saved = self.saved_now()
        # the user can choose the page again just after the last answer, which wrote its own state into the file
        waits = questions.told(self.folder).get("state") == "waits"
        if not waits or (version, saved) != self.sent:
            self.version = version
            self.tell("waits")
            # a killed program can leave a file that says waits, so only a write that worked counts
            self.sent = (version, saved)

    def tab(self):
        """Opens the page one time per session and ready. When ready said so to the user and the page cannot open now, the
        session wakes with the reason. A tab that stays silent wakes the session one time per page."""
        asking = self.folder / "asking"
        now = time.monotonic()
        if self.opened is None:
            opening = f"{self.session} {self.finished}"
            if questions.mark_text(self.folder, "opened") == opening:
                return None
            mark = asking / "opened"
            if self.heard:
                questions.write_whole(mark, f"{opening}\n")
            elif now - self.served >= OPEN_PAGE_SECONDS:
                page = questions.page_of(self.folder)
                why, promised = vscode.why_no_tab(page), questions.mark_text(self.folder, "promised") == self.session
                # after the mark nothing can fail, because the next look opens no page and says no reason
                questions.write_whole(mark, f"{opening}\n")
                why = why or self.why_not_opened(page)
                if why is None:
                    self.opened = now
                elif promised:
                    reason = f"The reason: {why}. No answer came yet."
                    return End("works", self.message(f"make did not open the page {page}.", reason))
            return None
        if self.heard or now - self.opened < silent_seconds() or (asking / "silent").exists():
            return None
        self.mark("silent")
        return End(
            "works",
            self.message(
                f"make opened the page {questions.page_of(self.folder)}, and the page did not answer.",
                "The tab can be empty, for example when VS Code does not trust the folder. No answer came yet.",
            ),
        )

    def why_not_opened(self, page):
        """Opens the page, or says why code does not start, for example in an update of VS Code."""
        try:
            self.start_code("code", str(page))
        except OSError as error:
            return f"code did not start: {error}"
        return None

    def mark(self, name, text=""):
        """Marks a wake, so that it comes one time. A full disk takes no mark. Then the hooks lose this set until its next
        show, because a removal needs no space."""
        try:
            questions.write_whole(self.folder / "asking" / name, f"{text}\n")
        except OSError:
            (self.folder / "asking/session").unlink(missing_ok=True)

    def look(self):
        """The end of the wait, or None while it goes on."""
        # a task that is deleted has no session too, and its set does not come back
        if os.getppid() != self.parent or questions.mark_text(self.folder, "session") != self.session:
            return End("closed")
        # chat can run again in the second of the deadline, and the wake must still come
        self.shown = self.shown or shown_at(self.folder)
        # it comes before all that can fail, because an error that stays wakes the session at the deadline too
        self.deadline = questions.deadline_of(self.folder)
        if not self.has_lock() or not self.is_mine():
            return End("closed")
        asked = set_now(self.folder)
        if asked is None:
            raise FileNotFoundError(f"no set of questions in {self.folder / 'questions.md'}")
        still_open = questions.open_questions(asked, self.folder)
        ahead = questions.deadline_ahead(self.folder)
        over = deadline_to_tell(self.folder, self.shown, self.deadline)
        if still_open and over:
            waiting = questions.unanswered(asked, questions.saved_answers(asked, self.folder))
            numbers = [question.number for question in waiting]
            left = f"Still open: {numbered(numbers)}." if numbers else "Each question has an answer in answers.md."
            self.mark("over", over)
            return End("works", self.message(f"the deadline {over} is over. {left}", moves=DEADLINE_OVER))
        version = questions.page_version(self.folder)
        if version and questions.open_on_page(asked, self.folder):
            self.serve(version)
            return self.tab()
        if ahead and still_open:
            return None
        return End("works")

    def next_look(self):
        """Most errors pass, for example when a script removes a file between two reads of one look. So an error does not
        end the wait."""
        try:
            end = self.look()
        except Exception as error:
            reason = f"The reason: {type(error).__name__}: {error}"
        else:
            if self.failing:
                self.failing = None
                with contextlib.suppress(OSError):
                    (self.folder / "asking/failed").unlink(missing_ok=True)
            return end
        self.failing = self.failing or time.monotonic()
        # a wake that make cannot mark would come again at each end of a turn
        with contextlib.suppress(OSError):
            return self.end_of_trouble(reason)
        return None if self.lock else End("closed")

    def end_of_trouble(self, reason):
        """An error that stays wakes the session one time, and one more time at the deadline and for each new ready."""
        page = self.folder / "asking/page"
        told = f"{self.session} {page.stat().st_mtime_ns if page.is_file() else ''}".strip()
        over = or_none(deadline_to_tell, self.folder, self.shown, self.deadline)
        if not over:
            if or_none(questions.mark_text, self.folder, "failed") == told:
                # with no lock, each end of a turn would add one more program
                return None if self.lock else End("closed")
            if time.monotonic() - self.failing < silent_seconds():
                return None
        self.mark("failed", told)
        if not over:
            return End("works", self.message("make cannot wait for the answers.", reason))
        self.mark("over", over)
        lines = (f"the deadline {over} is over. make cannot see what is still open.", reason)
        return End("works", self.message(*lines, moves=DEADLINE_OVER))

    def run(self):
        """Waits until the end. The code of the hook."""
        for number in STOPS:
            signal.signal(number, stop)
        end = None
        try:
            while True:
                with self.turn:
                    end = self.end or self.next_look()
                if end:
                    break
                self.replied.wait(1)
        except KeyboardInterrupt:
            end = self.end or End("closed")
        if self.end:
            self.replied.wait(5)
        else:
            self.tell_end(end.state)
        if not end.message:
            return 0
        print(end.message, file=sys.stderr)
        return 2


def silent_seconds():
    """After this time, the session hears that a page is silent or that an error stays. It is longer than all that can
    pass: code --version has a limit of ten seconds."""
    return float(os.environ.get("MAKE_SILENT_SECONDS", "30"))


def stop(*_):
    for number in STOPS:
        signal.signal(number, signal.SIG_IGN)
    raise KeyboardInterrupt


def wait(folders):
    # a run with no user, such as claude -p, does not end while a hook waits
    if os.environ.get("CLAUDE_CODE_SESSION_ATTENDED") == "0" or os.environ.get("CLAUDE_CODE_ENTRYPOINT") == "sdk-cli":
        return 0
    session, parent = os.environ.get("CLAUDE_CODE_SESSION_ID", ""), os.getppid()
    broken = []
    for folder in folders:
        waiter = Waiter(folder, session, parent)
        try:
            starts = needs_waiter(folder) and waiter.has_lock()
        except Exception:
            broken.append(waiter)
            continue
        if starts:
            return waiter.run()
    # a set with an error comes last, so that it holds back no other one. Its waiter says what is wrong
    for waiter in broken:
        with contextlib.suppress(OSError):
            if not waiter.has_lock():
                continue
        return waiter.run()
    return 0


def main():
    verb, *names = sys.argv[1:]
    folders = [Path(name) for name in names]
    if verb == "card":
        ask_for_card(folders, json.load(sys.stdin))
        return 0
    return wait(folders)


if __name__ == "__main__":
    sys.exit(main())
