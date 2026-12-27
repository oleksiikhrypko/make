"""The set of questions in <folder>/questions.md: ask.sh says what each verb does.

The chat, the cards and the page all take the set from read(), so they cannot differ. It runs on Python 3.9.
"""

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import List, NamedTuple, Optional

WORDS = Path(__file__).resolve().parent.parent / "skills/show/words.json"
FENCE = re.compile(r"\s*(`{3,}|~{3,})\s*(\w*)")
QUESTION = re.compile(r"##\s+(\d+)\.\s+(.+)")
OPTION = re.compile(r"###\s+([A-Z])\.\s+(.+)")
TAB = re.compile(r"`([^`]+)`(\s+`permission`)?\s*")
NO_ANSWER_NOW = "does not count"
ANSWER = re.compile(rf"- (\d+) \((?:[0-9a-f]{{8}}|{NO_ANSWER_NOW})\): ")
COMMENT = "comment"
OWN_WORDS = "own words"
BY_RECOMMENDATION = "by the recommendation"
PART = re.compile(r"<!--\s*part:\s*([\w-]+)\s*-->")
EXTENSIONS = (
    "bash c cfg conf cpp cs css csv go graphql h html ini java js json jsx kt lock lua md php proto py rb rs scss sh "
    "sql swift toml ts tsx txt vue xml yaml yml"
)
ENDING = rf"\.(?:{'|'.join(EXTENSIONS.split())})"
FILE_REFERENCE = re.compile(rf"[\w./-]+{ENDING}:\d+")
REFERENCE = re.compile(rf"\br\d+ #\d+|\bR\d+\b|\b(?:PR|MR) [#!]?\d+|{FILE_REFERENCE.pattern}")
GOES_ON = re.compile(r"[←-⇿├└│]|->")
CODE_NAME = re.compile(
    r"\w*_\w+"
    r"|\b[a-z]{2,}[A-Z][a-z]\w*"
    r"|\b\w+\(\)"
    rf"|\b[\w-]+{ENDING}\b"
)
DEADLINE = re.compile(r"\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01]) ([01]\d|2[0-3]):[0-5]\d(:[0-5]\d)?")
CLOCK = "%Y-%m-%d %H:%M:%S"
STEP_OF_THE_RUN = re.compile(r"plan|build \d+|review|fix|outside|finish|record")
TELL = (
    "The main session: start the next message that ends a turn with the lines below, in the page language, also when an "
    "agent still works in the background. A step agent: the main session told these answers already, so do not tell them "
    "again. Say under `For the user:` only how you understood own words and the comment."
)
TELL_COMMENT = "The comment: say in one line how you understood it, and where it stands now."
NEW_FORM = "Write questions.md in the new form: no question in it has a heading `## 1. ...` with options `### A. ...`."


class Option(NamedTuple):
    letter: str
    label: str
    recommended: bool
    text: str
    box: Optional[List[str]]


class Question(NamedTuple):
    number: int
    title: str
    tab: str
    permission: bool
    now: str
    reason: str
    options: List[Option]
    block: str

    @property
    def mark(self):
        return hashlib.sha256(one_line(self.block).encode()).hexdigest()[:8]


class Set(NamedTuple):
    title: str
    language: str
    scheme: Optional[List[str]]
    questions: List[Question]
    last: Optional[Question]


class Section:
    """What stands under one heading: the text, the quote, and the first text block."""

    def __init__(self, heading=None):
        self.heading = heading
        self.text = []
        self.quote = []
        self.box = None


def one_line(text):
    return " ".join(text.split())


def scan(lines):
    """Each line with its place: out of a code block, or the open, the in or the close of one."""
    fence = None
    for line in lines:
        mark = FENCE.match(line)
        if not fence:
            fence = mark and mark[1]
            yield ("open" if mark else "out"), line
        elif mark and mark[1].startswith(fence) and not line.strip(" \t`~"):
            fence = None
            yield "close", line
        else:
            yield "in", line


def blocks(text):
    """The lines before the first question, and the lines of each question. A block starts with its heading."""
    found = [[]]
    for place, line in scan(text.splitlines()):
        if place == "out" and QUESTION.match(line):
            found.append([])
        found[-1].append(line)
    return found


def sections(lines):
    """The lines before the first heading, and those under each heading."""
    found = [Section()]
    box = None
    for place, line in scan(lines):
        if place == "open":
            box = []
            if FENCE.match(line)[2] == "text" and found[-1].box is None:
                found[-1].box = box
        elif place == "in":
            box.append(line.rstrip())
        elif place == "out" and (QUESTION.match(line) or OPTION.match(line)):
            found.append(Section(line))
        elif place == "out":
            (found[-1].quote if line.startswith(">") else found[-1].text).append(line)
    return found


def read_option(section):
    letter, label = OPTION.match(section.heading).groups()
    label = label.rstrip("\ufe0f ")
    text = one_line(" ".join(section.text))
    return Option(letter, label.rstrip("✔ "), label.endswith("✔"), text, section.box)


def read_question(lines):
    top, *options = sections(lines)[1:]
    number, title = QUESTION.match(top.heading).groups()
    now = one_line(" ".join(top.text))
    tab = TAB.match(now)
    return Question(
        int(number),
        title.strip(),
        tab[1] if tab else "",
        bool(tab and tab[2]),
        now[tab.end() :] if tab else now,
        one_line(" ".join(line[1:] for section in (top, *options) for line in section.quote)),
        [read_option(option) for option in options],
        "\n".join(lines),
    )


def read(text):
    top, *rest = blocks(text)
    header = "\n".join(top)
    title = re.search(r"^# (.*)", header, flags=re.MULTILINE)
    language = re.search(r"^\*\*Page language\*\*:[ \t]*(.*)", header, flags=re.MULTILINE)
    questions = [read_question(lines) for lines in rest]
    last = questions.pop() if questions and not questions[-1].options else None
    return Set(
        title[1].strip() if title else "",
        language[1].strip() if language else "",
        sections(top)[0].box,
        questions,
        last,
    )


def is_old_form(asked):
    return not any(question.options for question in asked.questions)


def bare_references(text):
    """The references that stand outside brackets."""
    while True:
        shorter = re.sub(r"\([^()]*\)", " ", text)
        if shorter == text:
            return REFERENCE.findall(text)
        text = shorter


def scheme_problems(asked):
    count = len(asked.questions)
    if asked.scheme is None:
        if count > 3:
            yield f"there is none, and the set has {count} questions"
        return
    lines = [(number, line) for number, line in enumerate(asked.scheme, 1) if line.strip()]
    steps = [(number, line) for number, line in lines if not re.match(r"\s*[├└]─", line)]
    if not 3 <= len(steps) <= 7:
        yield f"{len(steps)} steps; it must have 3 to 7"
    broken = sum(line.startswith("✗") for _, line in steps)
    if broken != 1:
        yield f"{broken} steps start with ✗; exactly one must"
    for number, line in steps[1:]:
        if line[0] not in "→✗":
            yield f"line {number} starts with no → and no ✗"
    for number, line in steps:
        if re.match(r"[→✗]?\s*\d+[.)]\s", line):
            yield f"line {number} has a number; only the questions have numbers"
    for number, line in lines:
        if len(line) > 75:
            yield f"line {number} has {len(line)} characters; at most 75 fit"
    text = "\n".join(asked.scheme)
    for name in CODE_NAME.findall(text):
        yield f"a name from the code: {name}"
    for reference in bare_references(text):
        yield f"{reference} stands outside brackets; write what it is, and the reference after it in brackets"
    numbers = {question.number for question in asked.questions}
    for marked in re.findall(r"←(.*)", text):
        for number in map(int, re.findall(r"\d+", marked)):
            if number not in numbers:
                yield f"a mark for question {number}, which is not in the set"


def option_problems(question):
    options = question.options
    if not 2 <= len(options) <= 4:
        yield f"{len(options)} option{'s' if len(options) != 1 else ''}; it must have 2 to 4"
    letters = [option.letter for option in options]
    for letter in sorted({letter for letter in letters if letters.count(letter) > 1}):
        yield f"the letter {letter} is there more than one time"
    recommended = sum(option.recommended for option in options)
    if recommended != 1:
        yield f"{recommended} options have ✔; exactly one must"
    for option in options:
        if not option.text:
            yield f"option {option.letter} has no text"
        box = option.box or []
        if len(box) > 12:
            yield f"the box of {option.letter} has {len(box)} lines; at most 12 fit"
        longest = max(map(len, box), default=0)
        if longest > 45:
            yield f"the box of {option.letter} has a line of {longest} characters; at most 45 fit"


def question_problems(question):
    if not question.tab:
        yield "no tab label: a code span after the heading"
    if len(question.tab) > 12:
        yield f"the tab label has {len(question.tab)} characters; at most 12 fit"
    texts = [question.title, question.now]
    for option in question.options:
        texts += [option.label, option.text]
    if any(text.startswith("(") for text in texts):
        yield "a text starts with a bracket; the content stands first"
    for reference in bare_references(question.block):
        yield f"{reference} stands outside brackets; write what it is, and the reference after it in brackets"
    yield from option_problems(question)


def problems(asked, folder):
    if not asked.language:
        yield "language: no line **Page language**: <language>"
    for problem in scheme_problems(asked):
        yield f"scheme: {problem}"
    before = 0
    for question in asked.questions:
        if question.number <= before:
            yield f"question {question.number}: its number must be greater than {before}, the number before it"
        for problem in question_problems(question):
            yield f"question {question.number}: {problem}"
        before = question.number
    if asked.last is None:
        yield f"question {before + 1}: the last item, a heading with no options, is not there"
    elif asked.last.number != before + 1:
        yield f"question {asked.last.number}: the last item must have the next number, {before + 1}"
    page = folder / "explain.html"
    if page.is_file():
        filled = {name for name, text in read_parts(page)[1] if text}
        for name in ("intro", "where"):
            if name not in filled:
                yield f"page: explain.html has no part {name}"


def newest_kept(folder):
    """The set as the user saw it last, or None: ask.sh keep makes these copies."""
    return max((folder / "questions").glob("*.md"), key=lambda path: path.stem, default=None)


def read_parts(path):
    """The text of explain.html before its first part, and the name and the text of each part."""
    before, *found = PART.split(path.read_text(encoding="utf-8"))
    return before.strip(), [(name, text.strip()) for name, text in zip(found[::2], found[1::2])]


def session_now():
    return os.environ.get("CLAUDE_CODE_SESSION_ID", "")


def saved_answers(asked, folder):
    """The lines of answers.md: each answer by the number of its question, and the comment. A permission and a comment
    hold for one stop, as for ask.sh keep: after a step used them they are not there. A permission that this session did
    not give, or gave before another step ran, is there and does not count."""
    saved, lines, used = {}, [], False
    path = folder / "answers.md"
    for line in path.read_text(encoding="utf-8").split("\n") if path.is_file() else []:
        answer = ANSWER.match(line)
        if answer or line.startswith(f"- {COMMENT}"):
            lines = saved[int(answer[1]) if answer else COMMENT] = [line]
        elif line.startswith("  >"):
            lines.append(line)
        elif line.startswith("- used:"):
            used = True
    permissions = [question.number for question in asked.questions if question.permission]
    if used:
        for key in (COMMENT, *permissions):
            saved.pop(key, None)
    permits = folder / "asking/permits"
    if not permits.is_file() or mark_text(folder, "permits") != session_now():
        for number in saved.keys() & permissions:
            saved[number][0] = re.sub(r"\(.*?\)", f"({NO_ANSWER_NOW})", saved[number][0], count=1)
    return saved


def unanswered(asked, saved):
    """The questions with no saved answer. An answer to an earlier text of a question does not count."""
    first = {key: lines[0] for key, lines in saved.items()}
    return [question for question in asked.questions if not first.get(question.number, "").startswith(head(question))]


def asks_again(folder):
    """The user chose the page after the last answer. So the page asks its questions again, until the user answers."""
    return (folder / "asking/again").is_file() and (folder / "asking/page").is_file()


def open_questions(asked, folder):
    """The questions that wait for the user."""
    waiting = unanswered(asked, saved_answers(asked, folder))
    if asks_again(folder):
        return [question for question in asked.questions if not question.permission or question in waiting]
    return waiting


def entry_of(words, language):
    """The words of a language. An entry can have more names for it."""
    wanted = language.casefold()
    for name, entry in words.items():
        if wanted in (name.casefold(), *entry.get("names", [])):
            return entry
    return None


def is_in_form_of(english, word):
    """A text, or the texts for the numbers. The page takes `other` for a number with no form of its own."""
    if isinstance(english, str):
        return isinstance(word, str)
    return isinstance(word, dict) and "other" in word and all(isinstance(text, str) for text in word.values())


def words_of(language, folder):
    """The fixed words in the page language, or None with the lines that say how to write them, and what is wrong in those
    of the agent."""
    built_in = json.loads(WORDS.read_text(encoding="utf-8"))
    language = language or "English"
    entry = entry_of(built_in, language)
    if entry is not None:
        return entry, ""
    english = {key: text for key, text in built_in["en"].items() if key != "names"}
    path = folder / "asking/words.json"
    form = json.dumps({language: english}, ensure_ascii=False)
    order = f"Write {path} with these words in {language}, then run this command again: {form}"
    if not path.is_file():
        return None, order
    try:
        entry = entry_of(json.loads(path.read_text(encoding="utf-8")), language) or {}
        wrong = [key for key, word in english.items() if not is_in_form_of(word, entry.get(key))]
    except (ValueError, AttributeError, TypeError) as error:
        return None, f"{order}\nThe file that is there has another form: {error}"
    return (None, f"{order}\nMissing or not in this form: {', '.join(wrong)}") if wrong else (entry, "")


def mark_text(folder, name):
    """The text of asking/<name>, or nothing when the file is not there."""
    path = folder / "asking" / name
    return path.read_text(encoding="utf-8").strip() if path.is_file() else ""


def register(folder, only):
    """This session shows the set now: its hooks find the set by asking/session, and ask for a new card."""
    asking = folder / "asking"
    asking.mkdir(exist_ok=True)
    if mark_text(folder, "session") != session_now() and mark_text(folder, "page") == "chosen":
        (asking / "page").unlink()
    write_whole(asking / "session", f"{session_now()}\n")
    if (asking / "card").exists():
        (asking / "card").unlink()
    if only:
        (asking / "only").write_text(",".join(map(str, only)) + "\n", encoding="utf-8")
    elif (asking / "only").exists():
        (asking / "only").unlink()


def option_name(option, words):
    return f"{option.letter}: {option.label}" + (f" ({words['recommended']})" if option.recommended else "")


def text_of(question, words, saved):
    """An open question. A permission that the user answered before also says why it comes again: a line of the agent
    before a card can be lost."""
    text = f"{question.number}. {question.title} {question.now}".rstrip()
    return f"{text} {words['asked_again']}" if question.permission and question.number in saved else text


def chat_text(asked, questions, words, saved):
    parts = ["\n".join(["```text", *asked.scheme, "```"])] if asked.scheme else []
    for question in questions:
        options = " · ".join(option_name(option, words) for option in question.options)
        parts.append(f"{text_of(question, words, saved)}\n   {options}")
    if asked.last:
        parts.append(f"{asked.last.number}. {asked.last.title}")
    return "\n\n".join(parts)


def deadline_of(folder):
    """The time until which only the user answers a step of the run, or None: in each other step only the user
    answers. resolve.sh reads the options in the same way."""
    if not STEP_OF_THE_RUN.fullmatch(mark_text(folder, "step")):
        return None
    path = folder / "options"
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    options = {name: value.strip() for name, _, value in (line.partition(":") for line in reversed(lines))}
    deadline = options.get("deadline", "")
    if options.get("auto") == "false" or options.get("decide") == "recommendation" or not DEADLINE.fullmatch(deadline):
        return None
    return deadline


def deadline_ahead(folder):
    """The deadline when it is not over, or None."""
    deadline = deadline_of(folder)
    return deadline if deadline and deadline > time.strftime(CLOCK) else None


def is_task(folder):
    """A folder of a task, and not context/show/<name>."""
    return folder.parent.name != "show"


def page_of(folder):
    return folder / ("questions.html" if is_task(folder) else "index.html")


def side_file_of(page):
    """The file in which the wait hook tells an open page its address and its state."""
    return page.with_suffix(".live.js")


def write_side_file(path, data):
    """Only the user can read the file, from its first byte: it holds the secret. Each program has a new file of its own, so
    this alone needs no lock."""
    new = path.with_name(f"{path.name}.{os.getpid()}.new")
    new.unlink(missing_ok=True)
    with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as file:
        file.write(f"makeLive({json.dumps(data)});\n")
    new.replace(path)


def told(folder):
    """What the file beside the page says now, or nothing when no program told this page anything."""
    path = side_file_of(page_of(folder))
    return json.loads(path.read_text(encoding="utf-8").partition("(")[2].rpartition(")")[0]) if path.is_file() else {}


def tell_last_answer(folder, by_user):
    """No question of the page is open now. The program of the page can be at its end, and no other one starts. So the
    one who saves the answer tells the page. After an answer of the user to a question of the page, the older answers of
    the file and of the draft must not come back. After one of the agent, the page keeps the choices that did not go
    out."""
    before = told(folder)
    if before and (by_user or before["state"] != "accepted"):
        data = {"state": "accepted" if by_user else "decided", "version": before["version"]}
        write_side_file(side_file_of(page_of(folder)), data)


def page_version(folder):
    """The version of the finished page, or None."""
    version = mark_text(folder, "page")
    return version if version not in ("", "chosen") and page_of(folder).is_file() else None


def finished_page(folder):
    return None if page_version(folder) is None else page_of(folder)


def open_on_page(asked, folder):
    """The open questions that the page asks: it asks no permission."""
    return [question for question in open_questions(asked, folder) if not question.permission]


def page_helps(waiting, asked):
    """The page asks one of the waiting questions. With an answer to each question, it can ask the answered ones again."""
    return any(not question.permission for question in waiting or asked.questions)


def file_references(asked):
    """The lines of files that the page of the set names."""
    texts = [*(asked.scheme or []), *(question.block for question in asked.questions if not question.permission)]
    return {found for text in texts for found in FILE_REFERENCE.findall(text)}


def place_to_open(reference, folder):
    """The path and the line of a reference from the workspace, or None when no file is there."""
    name, _, line = reference.rpartition(":")
    path = folder.parents[1 if is_task(folder) else 2] / name
    # Path.is_file raises an error for a name that is too long, and in a closed folder
    return f"{path}:{line}" if os.path.isfile(path) else None


def chat(asked, folder, only):
    if is_old_form(asked):
        return NEW_FORM
    words, missing = words_of(asked.language, folder)
    if words is None:
        return missing
    register(folder, only)
    questions = open_questions(asked, folder)
    if not questions:
        permissions = [question.number for question in asked.questions if question.permission]
        lines = [f"Each question has an answer: take the answers from {folder / 'answers.md'}."]
        # no script sees that a new call of the same session began
        lines += [f"Question {number} is a permission: only a yes of this call counts." for number in permissions]
        return " ".join(lines)
    request, deadline = folder / "asking/explain", deadline_ahead(folder)
    # an open card holds back the wake, by the page and at the deadline
    waits = deadline or (folder / "asking/page").exists()
    for_page, end = open_on_page(asked, folder), "End the turn with the text below, and call no tool after it."
    if for_page and request.is_file():
        todo = f"The user did not understand, explain it again: {one_line(request.read_text(encoding='utf-8'))}"
    elif for_page and mark_text(folder, "page") == "chosen":
        # the copy that draws it stops when the user closes the conversation, and no script sees that
        todo = f"The user chose the page, and it is not ready: do what `Show it` in showing.md says about it. {end}"
    elif not waits and (len(questions) == 1 or (asked.scheme is None and len(questions) <= 3)):
        named = f" --only {','.join(map(str, only))}" if only else ""
        return f'Ask the cards at once, with no text before them: ask.sh cards "{folder}"{named}'
    else:
        todo = end
    page = finished_page(folder)
    ends = [f"{words['page_ready']} {page}"] if page else []
    if deadline:
        line = words["deadline" if page_helps(questions, asked) else "deadline_permission"]
        ends.append(line.replace("{time}", deadline))
    return "\n\n".join([todo, chat_text(asked, questions, words, saved_answers(asked, folder)), *ends])


def shows_previews():
    """Only the VS Code extension takes a box beside an option: a card with one fails in a terminal. A terminal of a VS
    Code window can have the entry point of the extension too. So the process of the session must also have no terminal.
    """
    process = os.environ.get("CLAUDE_PID")
    if os.environ.get("CLAUDE_CODE_ENTRYPOINT") != "claude-vscode" or not process:
        return False
    try:
        found = subprocess.run(["ps", "-o", "tty=", "-p", process], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return found.stdout.strip() in ("?", "??")


def one_text(lines):
    """The lines as sentences of one text. An arrow or a fork goes on with the line before it."""
    sentences = []
    for line in filter(None, map(one_line, lines)):
        if sentences and GOES_ON.match(line):
            sentences[-1] += f" {line}"
        else:
            sentences.append(line)
    return " ".join(sentence if sentence[-1] in ".!?…:;,→" else f"{sentence}." for sentence in sentences)


def card(question, words, saved, previews):
    options = []
    for option in sorted(question.options, key=lambda option: not option.recommended):
        options.append({"label": option_name(option, words), "description": option.text})
        if option.box and previews:
            options[-1]["preview"] = "\n".join(option.box)
        elif option.box:
            options[-1]["description"] = f"{one_text([option.text])} {one_text(option.box)}".strip()
    text = text_of(question, words, saved)
    return {"question": text, "header": question.tab, "multiSelect": False, "options": options}


def last_card(last, words, more):
    options = [{"label": words[key], "description": words[f"{key}_text"]} for key in ("nothing", more)]
    text = f"{last.number}. {last.title}"
    return {"question": text, "header": words["more"], "multiSelect": False, "options": options}


def cards(asked, folder, only):
    if is_old_form(asked):
        sys.exit(NEW_FORM)
    words, missing = words_of(asked.language, folder)
    if words is None:
        sys.exit(missing)
    waiting = [question for question in open_questions(asked, folder) if not only or question.number in only]
    saved = saved_answers(asked, folder)
    previews = shows_previews()
    found = [card(question, words, saved, previews) for question in waiting]
    if asked.last:
        found.append(last_card(asked.last, words, "page" if page_helps(waiting, asked) else "by_chat"))
    calls = [{"questions": found[start : start + 4]} for start in range(0, len(found), 4)]
    return json.dumps(calls, ensure_ascii=False, indent=2)


def head(question):
    return f"- {question.number} ({question.mark}): "


def quoted(text):
    return [f"  > {line}" for line in text.split("\n")]


def given_answers(text, last):
    """The words after each key: the number of a question, rest or comment. The number of the last item is the comment
    too, because the last card shows this number. All that follows comment: is the comment. After the number, the line
    rest: recommended ends it, because in the order of the numbers the rest comes after the last item."""
    given, key, last_number = {}, None, str(last.number) if last else ""
    for line in text.split("\n"):
        keys = rf"rest(?=:[ \t]*recommended\s*$)|{COMMENT}" if key == last_number else rf"\d+|rest|{COMMENT}"
        start = key != COMMENT and re.match(rf"({keys}):[ \t]*(.*)", line)
        if start:
            key = start[1]
            if key == COMMENT and last_number in given:
                sys.exit(
                    f"question {last_number}: it is the comment, and {key}: is there too; nothing is saved. Write only one"
                )
            if key in given:
                named = f"question {key}" if key.isdigit() else key
                sys.exit(f"{named}: it is there two times; nothing is saved. Start a further line of own words with spaces")
            given[key] = [start[2]]
        elif key:
            given[key].append(line)
        elif line.strip():
            sys.exit(f"nothing is saved: a line starts with no number, rest: or {COMMENT}: {line}")
    found = {key: "\n".join(lines).strip("\n") for key, lines in given.items()}
    return {COMMENT if key == last_number else key: words for key, words in found.items()}


def saved_lines(question, who, letter=None, own=""):
    """An answer as answers.md has it: the letter of an option, or the own words of the user."""
    if letter:
        return [f"{head(question)}{letter} — {who}"]
    return [f"{head(question)}{OWN_WORDS} — {who}", *quoted(own)]


def read_answer(question, lines):
    """The parts of saved_lines: the letter, or nothing for own words, then these words, and who gave the answer."""
    answer, _, who = lines[0][len(head(question)) :].partition(" — ")
    return "" if answer == OWN_WORDS else answer, "\n".join(line[4:] for line in lines[1:]), who


def answer_lines(question, words, who):
    letter = words.strip().upper()
    if len(letter) != 1 or not letter.isalpha():
        return saved_lines(question, who, own=words)
    if letter not in [option.letter for option in question.options]:
        sys.exit(f"question {question.number}: it has no option {letter}; nothing is saved")
    return saved_lines(question, who, letter)


@contextlib.contextmanager
def only_writer(folder):
    """One program at a time changes answers.md. The lock is on the folder, so it leaves no file."""
    place = os.open(folder, os.O_RDONLY)
    try:
        fcntl.flock(place, fcntl.LOCK_EX)
        yield
    finally:
        os.close(place)


def write_whole(path, text):
    new = path.with_name(f"{path.name}.new")
    new.write_text(text, encoding="utf-8")
    new.replace(path)


def save(asked, folder, new, comment, who, rest=(), rest_by=BY_RECOMMENDATION, replace=True):
    """Saves the lines of new by the number of the question, and the recommendation for the questions of rest that are
    still open. With no replace, an answer that is there already stays, but the agent can replace its own. While the
    page asks again, each answer of the user takes the place of the saved one. Returns all that is saved."""
    with only_writer(folder):
        saved = saved_answers(asked, folder)
        if who == "the user" and asks_again(folder):
            for number in (*new, *(question.number for question in rest if not question.permission)):
                saved.pop(number, None)
        free = [question.number for question in unanswered(asked, saved)]
        if who == "the agent":
            free += [number for number, lines in saved.items() if lines[0].endswith(f" — {who}")]
        saved.update((number, lines) for number, lines in new.items() if replace or number in free)
        for question in unanswered(asked, saved):
            letters = [option.letter for option in question.options if option.recommended]
            if question in rest and letters and not question.permission:
                saved[question.number] = saved_lines(question, rest_by, letters[0])
        before = saved.get(COMMENT, [])[1:]
        if comment and quoted(comment) != before[-len(quoted(comment)) :]:
            saved[COMMENT] = [f"- {COMMENT} — {who}", *before, *quoted(comment)]
        order = sorted(saved, key=lambda key: (key == COMMENT, key))
        lines = [line for key in order for line in saved[key]]
        write_whole(folder / "answers.md", "\n".join(["# Answers", "", *lines, ""]))
        if any(question.permission and question.number in new for question in asked.questions):
            (folder / "asking").mkdir(exist_ok=True)
            write_whole(folder / "asking/permits", f"{session_now()}\n")
        # the page asks no permission, so an answer to one is no answer to the page
        on_page = [question for question in asked.questions if not question.permission]
        given = [question.number for question in on_page if question.number in new or question in rest]
        by_user = who == "the user" and bool(given)
        if by_user:
            (folder / "asking/again").unlink(missing_ok=True)
        # the agent replaces no answer of the user, so its call can save no answer
        saves = by_user or any(number in free for number in given)
        # the answers are saved, so they count also when the page cannot hear it
        with contextlib.suppress(OSError, ValueError):
            if saves and not open_on_page(asked, folder):
                tell_last_answer(folder, by_user)
    return saved


def answer(asked, folder, text, by_agent):
    """Saves the answers, and prints the open questions and the kept set. A question of a permission gets only an
    answer that names it, from the user. The agent replaces no answer of the user."""
    if is_old_form(asked):
        sys.exit(NEW_FORM)
    given = given_answers(text, asked.last)
    comment, rest = given.pop(COMMENT, ""), given.pop("rest", None)
    if not given and not comment and rest is None:
        sys.exit("no answer on the standard input")
    if rest is not None and rest.strip() != "recommended":
        sys.exit(f"rest: it can only be recommended, not {rest}; nothing is saved")
    who = "the agent" if by_agent else "the user"
    questions = {str(question.number): question for question in asked.questions}
    new = {}
    for number, words in given.items():
        question = questions.get(number)
        if question is None:
            sys.exit(f"question {number}: no such question; the last item is {COMMENT}: and nothing is saved")
        if not words.strip():
            sys.exit(f"question {number}: no answer; nothing is saved")
        if by_agent and question.permission:
            sys.exit(f"question {number}: only the user can give a permission; nothing is saved")
        new[question.number] = answer_lines(question, words, who)
    by = {"rest_by": who, "replace": False} if by_agent else {}
    saved = save(asked, folder, new, comment, who, asked.questions if rest else (), **by)
    still_open = ", ".join(str(question.number) for question in open_questions(asked, folder))
    stays = ", ".join(str(number) for number, lines in new.items() if saved[number] != lines)
    kept = newest_kept(folder)
    lines = [f"open: {still_open or 'none'}"]
    if stays:
        lines.append(f"not saved, because the user answered: {stays}")
    if kept:
        lines.append(f"set: {kept}")
    return "\n".join(lines)


def taken(folder):
    """What the user must read now: each answer in words, and the comment. An earlier message with these lines can be
    lost, but the agent reads the output of a command at once."""
    # the answers are for the set that the user saw, and questions.md can have the next one already
    path = newest_kept(folder) or folder / "questions.md"
    asked = read(path.read_text(encoding="utf-8-sig") if path.is_file() else "")
    saved = saved_answers(asked, folder)
    lines, still_open = [], unanswered(asked, saved)
    for question in asked.questions:
        if question not in still_open:
            letter, _, who = read_answer(question, saved[question.number])
            labels = {option.letter: f"{option.letter}: {option.label}" for option in question.options}
            lines.append(f"{question.number}. {question.title} — {labels.get(letter, OWN_WORDS)} — {who}")
            lines += saved[question.number][1:]
    if COMMENT in saved:
        lines += [TELL_COMMENT, *saved[COMMENT][1:]]
    return [TELL, *lines] if lines else []


def used(folder):
    """The step wrote the answers into its files. The hooks find the set no more, and with no step the wait ends too.
    Returns the lines for the user, one time for the same answers."""
    path, asking = folder / "answers.md", folder / "asking"
    if not path.is_file():
        sys.exit(f"no answers.md in {folder}")
    with only_writer(folder):
        before = path.read_text(encoding="utf-8").split("\n")
        lines = [line for line in before if not line.startswith("- used:")]
        tells = taken(folder) if lines == before else []
        text = "\n".join(lines).rstrip("\n")
        write_whole(path, f"{text}\n- used: {time.strftime('%Y-%m-%d %H:%M')}\n")
    if (asking / "step").exists():
        (asking / "again").unlink(missing_ok=True)
        (asking / "session").unlink(missing_ok=True)
    else:
        shutil.rmtree(asking, ignore_errors=True)
    return tells


def numbers(text):
    try:
        return [int(number) for number in text.split(",")]
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a list of numbers: {text}") from None


def main():
    parser = argparse.ArgumentParser(prog="ask.sh")
    verbs = parser.add_subparsers(dest="verb", required=True)
    for verb in ("check", "chat", "cards"):
        command = verbs.add_parser(verb)
        command.add_argument("folder", type=Path)
        if verb != "check":
            command.add_argument("--only", type=numbers, default=[])
    command = verbs.add_parser("answer")
    command.add_argument("folder", type=Path)
    command.add_argument("--by", choices=["agent"])
    verbs.add_parser("used").add_argument("folder", type=Path)
    args = parser.parse_args()
    folder = args.folder.absolute()
    if args.verb == "used":
        lines = used(folder)
        print("\n".join(lines), end="\n" if lines else "")
        return 0
    try:
        asked = read((folder / "questions.md").read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        sys.exit(f"no questions.md in {folder}")
    if args.verb == "check":
        found = [NEW_FORM] if is_old_form(asked) else list(problems(asked, folder))
        print("\n".join(found), end="\n" if found else "")
        return 1 if found else 0
    if args.verb == "answer":
        print(answer(asked, folder, sys.stdin.read(), bool(args.by)))
        return 0
    unknown = set(args.only) - {question.number for question in asked.questions}
    if unknown:
        sys.exit(f"--only: no such question: {', '.join(map(str, sorted(unknown)))}")
    print({"chat": chat, "cards": cards}[args.verb](asked, folder, args.only))
    return 0


if __name__ == "__main__":
    sys.exit(main())
