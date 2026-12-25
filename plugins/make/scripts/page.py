"""The page that explains, and that takes the answers when a set of questions waits: ask.sh says what each verb does.

The scheme and the questions come from questions.md, and the explanation from explain.html: skills/show/guide.md has the
form of that file and its blocks. It runs on Python 3.9.
"""

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import questions  # noqa: E402
import vscode  # noqa: E402

TEMPLATE = HERE.parent / "skills/show/page.html"
LANGUAGE = re.compile(r"<!--\s*language:\s*(.*?)\s*-->")
PARTS = ("decide", "intro", "words", "where", "broken", "change", "details")
QUESTION_PART = re.compile(r"q(\d+)([A-Z]?)")
# they act on the whole page, so an error in them can stop the buttons
WHOLE_PAGE = ("script", "style", "link", "meta", "base", "iframe")


class Look(HTMLParser):
    """What the build must know about the HTML of a part."""

    def __init__(self, text):
        super().__init__()
        self.tags = set()
        self.drawings = []
        self.has_scheme = False
        self.columns = []
        self.comparisons = []
        self.title = ""
        self.in_title = False
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        if tag in ("h1", "p", "div"):
            self.in_title = tag == "h1"
        values = dict(attrs)
        classes = (values.get("class") or "").split()
        if tag == "figure" and "drawing" in classes:
            self.drawings.append(values.get("data-file") or "")
        if tag == "pre" and "scheme" in classes:
            self.has_scheme = True
        if tag == "table":
            self.columns = []
            if "compare" in classes:
                self.comparisons.append((values.get("data-question"), self.columns))
        if tag == "th" and "data-answer" in values:
            self.columns.append(values["data-answer"] or "")

    def handle_endtag(self, tag):
        if tag == "h1":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data


def read_set(path):
    return questions.read(path.read_text(encoding="utf-8-sig"))


def changed_questions(asked, seen):
    now, before = ({question.number: question.mark for question in a_set.questions} for a_set in (asked, seen))
    for number in sorted({*now, *before}):
        if number not in before:
            yield f"question {number}: the user did not see it; the page shows only the kept set"
        elif number not in now:
            yield f"question {number}: the user saw it, and questions.md does not have it now"
        elif now[number] != before[number]:
            yield f"question {number}: it is not the same as in the kept set that the user saw"


def part_problems(name, text, asked, folder):
    of_question = QUESTION_PART.fullmatch(name)
    if of_question:
        number, letter = int(of_question[1]), of_question[2]
        question = next((question for question in asked.questions if question.number == number), None) if asked else None
        if question is None:
            yield f"question {number}: the part {name} is for a question that is not in the set"
        elif question.permission:
            yield f"question {number}: the page does not ask a permission, so it has no part {name}"
        elif letter and letter not in [option.letter for option in question.options]:
            yield f"question {number}: the part {name} is for an option that is not there"
    elif name not in PARTS:
        yield f"part {name}: no such part; the names are {', '.join(PARTS)}, q<number> and q<number><letter>"
    look = Look(text)
    for tag in WHOLE_PAGE:
        if tag in look.tags:
            yield f"part {name}: <{tag}> acts on the whole page; put an own drawing into a file"
    for drawing in look.drawings:
        if Path(drawing).name != drawing or Path(drawing).suffix not in (".svg", ".html"):
            yield f"part {name}: the drawing {drawing} must be an .svg or .html file beside explain.html"
        elif not (folder / drawing).is_file():
            yield f"part {name}: the drawing {drawing} is not in {folder}"


def comparison_problems(asked, parts):
    """A question with a table.compare shows no boxes, so each box needs its column and its part at the same question."""
    filled = {name for name, text in parts if text}
    by_part = {f"q{question.number}": question for question in asked.questions}
    for name, text in parts:
        question = by_part.get(name)
        for about, columns in Look(text).comparisons:
            if not question or about not in (None, str(question.number)):
                yield f"part {name}: a table compare stands only in the part of its question, such as q1"
                continue
            letters = [option.letter for option in question.options]
            if sorted(columns) != sorted(letters):
                yield f"part {name}: the table compare needs one <th data-answer> for each answer: {', '.join(letters)}"
            for option in question.options:
                if option.box and name + option.letter not in filled:
                    yield f"part {name}{option.letter}: it is not there, and the table compare takes its box off the page"


def problems(asked, folder, before, parts):
    if asked:
        seen = questions.newest_kept(folder)
        if seen is None:
            yield f'no set that the user saw: run ask.sh keep "{folder}" first'
        else:
            yield from changed_questions(asked, read_set(seen))
    elif not LANGUAGE.search(before):
        yield "explain.html does not start with <!-- language: <language> -->"
    before = LANGUAGE.sub("", before).strip()
    if before:
        yield f"explain.html: the text before the first part has no place on the page: {questions.one_line(before)[:60]}"
    names = [name for name, _ in parts]
    for name in ("decide", "intro", "where") if asked else ("decide", "intro"):
        if not dict(parts).get(name):
            yield f"explain.html has no part {name}"
    if not (asked and asked.scheme) and not Look(dict(parts).get("where", "")).has_scheme:
        yield 'the page has no scheme: write one at the start of the part where, in <pre class="scheme">'
    for name in sorted({name for name in names if names.count(name) > 1}):
        yield f"part {name}: it is there more than one time"
    for name, text in parts:
        yield from part_problems(name, text, asked, folder)
    if asked:
        yield from comparison_problems(asked, parts)


def with_drawings(text, folder):
    drawings = {name: (folder / name).read_text(encoding="utf-8") for name in Look(text).drawings}
    return {"text": text, "drawings": drawings}


def without_old(part):
    return part and {key: part[key] for key in ("text", "drawings")}


# a part that the new explanation does not have
GONE = {"text": "", "drawings": {}}


class Explanation:
    """The parts, each with the one that it replaced when the user asked for another explanation. When the new
    explanation has no part at this place, the old one stands there alone.

    asking/parts.json has the parts of the last build. While one request is open, a second build compares with the parts
    that the user did not understand, and not with those of the first try.
    """

    def __init__(self, folder, parts):
        self.path = folder / "asking/parts.json"
        request = folder / "asking/explain"
        saved = json.loads(self.path.read_text(encoding="utf-8")) if self.path.is_file() else {}
        # two requests can have the same words, so the time of the file tells them apart
        self.request = request.stat().st_mtime_ns if request.is_file() else None
        self.words = request.read_text(encoding="utf-8") if self.request else ""
        same = saved.get("request") == self.request
        self.base = saved.get("base", {}) if same else saved.get("parts", {})
        found = {name: self.with_old(name, parts.get(name, GONE)) for name in {**parts, **self.base}}
        self.parts = {name: part for name, part in found.items() if part != GONE}

    def with_old(self, name, part):
        before = self.base.get(name)
        if before is None:
            return part
        if without_old(before) == part:
            return before
        # a build with no request is a correction, which replaces no explanation
        old = without_old(before) if self.request and before["text"] else before.get("old")
        return {**part, "old": old} if old else part

    def problems(self):
        """A request at one question changes the explanation of that question only."""
        about = re.match(r"question (\d+)$", self.words, flags=re.MULTILINE)
        if not about or not self.base:
            return
        for name in sorted({*self.base, *self.parts}):
            of_question = QUESTION_PART.fullmatch(name)
            same = without_old(self.base.get(name)) == without_old(self.parts.get(name))
            if not same and not (of_question and of_question[1] == about[1]):
                yield f"part {name}: it changed, and the user asked only about question {about[1]}"

    def save(self, version):
        self.path.parent.mkdir(exist_ok=True)
        state = {"request": self.request, "base": self.base, "parts": self.parts, "version": version}
        questions.write_whole(self.path, json.dumps(state, ensure_ascii=False))


def on_the_page(question, explanation):
    if question.permission:
        return {"number": question.number, "tab": question.tab, "permission": True}
    options = [option._asdict() for option in question.options]
    if Look(explanation).comparisons:
        for option in options:
            option["box"] = None
    names = ("number", "title", "now", "reason", "mark")
    return {**{name: getattr(question, name) for name in names}, "options": options}


def page_text(data, title):
    # a "<" in the data can end the script element
    script = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    values = {"language": html.escape(data["words"]["code"]), "title": html.escape(title), "data": script}
    return re.sub(r"\{\{(\w+)\}\}", lambda place: values[place[1]], TEMPLATE.read_text(encoding="utf-8"))


def build(folder):
    source, explanation = folder / "questions.md", folder / "explain.html"
    if not explanation.is_file():
        sys.exit(f"no explain.html in {folder}")
    asked = read_set(source) if source.is_file() else None
    if asked and questions.is_old_form(asked):
        sys.exit(questions.NEW_FORM)
    before, parts = questions.read_parts(explanation)
    found = list(problems(asked, folder, before, parts))
    if found:
        sys.exit("\n".join(found))
    explained = Explanation(folder, {name: with_drawings(text, folder) for name, text in parts if text})
    found = list(explained.problems())
    if found:
        sys.exit("\n".join(found))
    language = asked.language if asked else LANGUAGE.search(before)[1]
    words, missing = questions.words_of(language, folder)
    if words is None:
        sys.exit(missing)
    data = {"parts": explained.parts, "words": words}
    page = questions.page_of(folder)
    of_task = questions.is_task(folder)
    if asked:
        data.update(
            task=of_task,
            set=asked.title,
            scheme=asked.scheme,
            # the parts of this explanation, and not an old one that stays folded on the page
            questions=[on_the_page(question, dict(parts).get(f"q{question.number}", "")) for question in asked.questions],
            last=asked.last and {"number": asked.last.number, "title": asked.last.title},
            references=sorted(name for name in questions.file_references(asked) if questions.place_to_open(name, folder)),
            live=questions.side_file_of(page).name,
            # a later build has a greater number, so an open page knows a newer one
            version=time.time_ns() // 1_000_000,
        )
    title = questions.one_line(Look(dict(parts)["decide"]).title) or data["words"]["decide"]
    questions.write_whole(page, page_text(data, title))
    if asked:
        explained.save(data["version"])
    print(page)


def choose(folder):
    asked, again = read_set(folder / "questions.md"), folder / "asking/again"
    if questions.is_old_form(asked):
        sys.exit(questions.NEW_FORM)
    if not questions.page_helps(questions.open_questions(asked, folder), asked):
        sys.exit("A page asks no permission, and no other question is open. Draw no page: explain in the chat.")
    questions.register(folder, [])
    waiting = questions.unanswered(asked, questions.saved_answers(asked, folder))
    if any(not question.permission for question in waiting):
        again.unlink(missing_ok=True)
    else:
        again.touch()
    page = questions.finished_page(folder)
    if page:
        print(f"The page of this set is there already: {page}")
        return
    questions.write_whole(folder / "asking/page", "chosen\n")


def ready(folder):
    """Marks the page as finished, unless nobody waits for it now. The next wait hook then opens it."""
    asking, page = folder / "asking", questions.page_of(folder)
    built = asking / "parts.json"
    if not (asking / "page").is_file():
        sys.exit(f'no page is chosen for this set, because it is a new one: ask.sh choose "{folder}" chooses it')
    if not built.is_file() or not page.is_file():
        sys.exit(f'no page of a set that waits: run ask.sh build "{folder}" first')
    if not questions.open_on_page(read_set(folder / "questions.md"), folder):
        sys.exit("Each question of the page has an answer now, so the page does not open.")
    why = vscode.why_no_tab(page)
    # the hook can find a reason later, for example with another PATH. A program that runs opens a finished page at once,
    # so this mark comes first
    if why:
        (asking / "promised").unlink(missing_ok=True)
    else:
        questions.write_whole(asking / "promised", f"{os.environ.get('CLAUDE_CODE_SESSION_ID', '')}\n")
    version = json.loads(built.read_text(encoding="utf-8"))["version"]
    questions.write_whole(asking / "page", f"{version}\n")
    (asking / "explain").unlink(missing_ok=True)
    if why:
        print(f"VS Code does not open this page. Give the user this link: {page}\nThe reason: {why}")
    else:
        print(f"The page opens by itself at the end of this turn: {page}")


def show(folder):
    page = questions.page_of(folder)
    if not page.is_file():
        sys.exit(f"no page in {folder}")
    program = "code" if not vscode.why_no_tab(page) else "open" if sys.platform == "darwin" else "xdg-open"
    command = shutil.which(program)
    if not command or subprocess.run([command, page], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL).returncode:
        sys.exit(f"the page did not open: {page}")


def main():
    parser = argparse.ArgumentParser(prog="ask.sh")
    verbs = {"build": build, "choose": choose, "ready": ready, "open": show}
    parser.add_argument("verb", choices=verbs)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    verbs[args.verb](args.folder.absolute())


if __name__ == "__main__":
    main()
