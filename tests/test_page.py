import html
import json
import os
import re
import shutil
import signal
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from helpers import (
    GOOD,
    LAST,
    LATIN,
    QUESTION_5,
    QUESTIONS,
    SCHEME,
    SCRIPTS,
    ask,
    changed,
    ctx_of,
    form,
    links_to,
    has,
    has_not,
    script,
    until,
    write_mark,
    write_options,
)

# on a busy computer some starts of Chrome need more than the limit of each other test
pytestmark = pytest.mark.timeout(180)

BROWSERS = [
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
]
PARTS = {
    "decide": "<h1>How long a booked book waits</h1><p>We choose how the days count.</p>",
    "intro": "<p>Readers book a book in the app.</p>",
    "words": "<dl><dt>Booking</dt><dd>The book waits for one reader.</dd></dl>",
    "where": "<p>No code is there yet.</p>",
    "broken": "<p>A Sunday takes one day.</p>",
    "change": "<p>The app counts in another way.</p>",
    "details": "<p>The rule is in one file.</p>",
}
# the set with no permission, so that the page asks each of the five questions
ASKED = changed("`Send` `permission`", "`Send`")
SHORT = form(QUESTIONS[:2], scheme=None)
# the boxes of this set are those of 1B and 2A
BOXED = changed("The reader knows where to look.", "The reader knows where to look.\n\n```text\nOne sign\n```", ASKED)
COMPARE = """<table class="compare"><tr><th><th data-answer="A">Four days<th data-answer="B">Open days</tr>
<tr><td>Risk<td>one day late<td>a wrong calendar</tr></table>"""
COMPARED = {"q1": COMPARE, "q1B": "<p>Three open days.</p>"}
SCHEME_BLOCK = f"<pre class='scheme'>{SCHEME}</pre>"
# the first line of explain.html when no question waits
ENGLISH = "<!-- language: English -->\n"
# what a test of the browser can use: the visible text, a section of a question, and a click on what starts with a word
TOOLS = """
const shown = (root = document.body) => root.innerText;
const all = (selector, root = document) => [...root.querySelectorAll(selector)];
const question = number => document.querySelector(`section[data-question="${number}"]`);
const find = (selector, word, root) => all(selector, root).find(e => e.checkVisibility() && shown(e).trim().startsWith(word));
const press = (word, root) => find("button, label, summary", word, root).click();
const type = (field, text) => { field.value = text; field.dispatchEvent(new Event("input", {bubbles: true})) };
const last = () => all("textarea:not([readonly])").at(-1);
const wait = ms => new Promise(done => setTimeout(done, ms));
"""


def explain(folder, start="", **changes):
    """Writes explain.html with a part for each name. A change with None leaves out its part."""
    parts = {name: text for name, text in {**PARTS, **changes}.items() if text is not None}
    texts = [f"<!-- part: {name} -->\n{text}\n" for name, text in parts.items()]
    (folder / "explain.html").write_text(start + "".join(texts))


def show_set(folder, text):
    """The set as the user saw it: questions.md with its kept copy."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "questions.md").write_text(text)
    ask("keep", folder, "build 2")


@pytest.fixture
def folder(tmp_path):
    """The folder of a task that waits with five questions, with an explanation of them and the file that they name."""
    folder = ctx_of(tmp_path)
    (tmp_path / "cart.py").touch()
    show_set(folder, ASKED)
    explain(folder)
    return folder


@pytest.fixture
def talk(tmp_path):
    """The folder of a page that only explains."""
    folder = tmp_path / "context/show/booking"
    folder.mkdir(parents=True)
    explain(folder, start=ENGLISH, intro="<p>Readers book a book.</p>", where=SCHEME_BLOCK)
    return folder


@pytest.fixture(scope="session")
def browser():
    found = next((path for path in map(shutil.which, BROWSERS) if path), None)
    if not found:
        pytest.skip("no Google Chrome and no Chromium")
    return found


@pytest.fixture
def chrome(browser, tmp_path):
    """The command that opens a page with a test script at its end, and with one before the script of the page. The
    browser has no network."""

    def command(page, script, *more, before=""):
        text = page.read_text()
        assert text.count("<body>") == text.count("</body>") == 1
        text = text.replace("<body>", f"<body><script>{before}</script>")
        copy = page.with_name("test-copy.html")
        copy.write_text(text.replace("</body>", f"<script>{script}</script></body>"))
        options = [
            "--headless=new",
            f"--user-data-dir={tmp_path / 'profile'}",
            "--no-first-run",
            "--disable-gpu",
            "--use-mock-keychain",
            "--password-store=basic",
            "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
            *more,
        ]
        if os.environ.get("CI"):
            options.append("--no-sandbox")
        return [browser, *options, copy.as_uri()]

    return command


@pytest.fixture
def run_page(chrome):
    """Opens a page and returns what the body of the test script on it returns. The time of the page is virtual. A second
    run is a tab that was closed and opened again. The test keeps what the page saved, because Chrome can end before it
    writes that to the disk."""
    saved = {}

    def run(page, body, ms=3000, before=""):
        test = f"{TOOLS}(async () => {{ {body} }})().catch(error => `failed: ${{error.stack}}`)"
        test += ".then(found => { const out = document.createElement('pre'); out.id = 'found';"
        test += " out.textContent = JSON.stringify([found, {...localStorage}]); document.body.replaceChildren(out) })"
        before = f"Object.assign(localStorage, {json.dumps(saved)}); {before}"
        command = chrome(page, test, f"--virtual-time-budget={ms}", "--dump-dom", before=before)
        try:
            out = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=150).stdout
        except subprocess.TimeoutExpired as late:
            # on a busy computer Chrome can print the page and then not end
            out = late.stdout or b""
        out = out.decode()
        found = re.search(r'<pre id="found">(.*?)</pre>', out, flags=re.DOTALL)
        assert found, f"the test script did not end:\n{out[-3000:]}"
        found, entries = json.loads(html.unescape(found[1]))
        assert not str(found).startswith("failed: "), found
        saved.update(entries)
        return found

    return run


@pytest.fixture
def open_page(chrome):
    """Opens a page in real time, until the end of the test. In virtual time a reload can stop Chrome for ever."""
    opened = []

    def run(page, script):
        command = chrome(page, script, "--remote-debugging-port=0")
        opened.append(subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))

    yield run
    for process in opened:
        process.kill()
        process.wait()


def build(folder, code=0):
    """The page, or the output of a build that ends with this code."""
    out = ask("build", folder, code=code)
    if code:
        return out
    page = folder / ("index.html" if folder.parent.name == "show" else "questions.html")
    assert page.is_file(), "no page file"
    assert out == f"{page}\n"
    return page


REFUSED = {
    "a changed letter": (ASKED.replace("### B. As now\n\nNothing", "### C. As now\n\nNothing"), {}, "question 2: "),
    "a removed option": (ASKED.replace("### B. As now\n\nNothing changes.\n", ""), {}, "question 2: "),
    "another recommendation": (
        ASKED.replace("all ✔\n\nThe reader", "all\n\nThe reader").replace("As now\n\nNo", "As now ✔\n\nNo"),
        {},
        "question 2: ",
    ),
    "a new question": (form([*QUESTIONS, QUESTION_5.replace("## 5.", "## 6.")]), {}, "question 6: "),
    "a question that is gone": (form(QUESTIONS[:4]), {}, "question 5: "),
    "a part for no question": (ASKED, {"q9": "<p>x</p>"}, "question 9: "),
    "a part for no letter": (ASKED, {"q1D": "<p>x</p>"}, "question 1: "),
    "a part with an unknown name": (ASKED, {"introduction": "<p>x</p>"}, "introduction"),
    "a drawing that is not there": (
        ASKED,
        {"q1": '<figure class="drawing" data-file="shelf.svg">'},
        "part q1: the drawing shelf.svg is not in ",
    ),
    "a drawing of another folder": (
        ASKED,
        {"q1": '<figure class="drawing" data-file="../a.svg">'},
        "part q1: the drawing ../a.svg must be ",
    ),
    "a style for the whole page": (ASKED, {"broken": "<style>button{display:none}</style>"}, "<style>"),
    "no line of what is to be decided": (ASKED, {"decide": None}, "explain.html has no part decide"),
    "no intro": (ASKED, {"intro": None}, "explain.html has no part intro"),
    "no line of where the work is now": (ASKED, {"where": None}, "explain.html has no part where"),
    "an empty part": (ASKED, {"where": "\n"}, "explain.html has no part where"),
    "a comparison with no column of an answer": (
        ASKED,
        {**COMPARED, "q1": COMPARE.replace(' data-answer="B"', "")},
        "part q1: the table compare needs one <th data-answer> for each answer: A, B",
    ),
    "a comparison with a column too many": (
        ASKED,
        {**COMPARED, "q1": COMPARE.replace("</tr>", '<th data-answer="C">As now</tr>', 1)},
        "part q1: the table compare needs one <th data-answer> for each answer: A, B",
    ),
    "a comparison that leaves out a box": (ASKED, {"q1": COMPARE}, "part q1B: "),
    "a comparison with an empty part for a box": (ASKED, {**COMPARED, "q1B": "\n"}, "part q1B: "),
    "a comparison before the questions": (ASKED, {**COMPARED, "q1": None, "change": COMPARE}, "part change: a table compare"),
    "a comparison in the details": (ASKED, {**COMPARED, "q1": None, "details": COMPARE}, "part details: a table compare"),
    "a comparison at one answer": (ASKED, {"q1B": COMPARE}, "part q1B: a table compare"),
    "a comparison of another question": (
        ASKED,
        {**COMPARED, "q1": COMPARE.replace("compare", 'compare" data-question="2')},
        "part q1: a table compare",
    ),
}


@pytest.mark.parametrize("text, parts, problem", REFUSED.values(), ids=REFUSED)
def test_build_refuses_a_changed_question(folder, text, parts, problem):
    page = folder / "questions.html"
    page.write_text("an older page")
    (folder / "questions.md").write_text(text)
    explain(folder, **parts)

    has(build(folder, code=1), problem)

    assert page.read_text() == "an older page"


@pytest.mark.parametrize("tag", ["script", "style", "link", "meta", "base", "iframe"])
def test_build_refuses_a_tag_for_the_whole_page(folder, tag):
    refused = f"part intro: <{tag}> acts on the whole page"
    explain(folder, intro=f"<p>Readers book a book.</p><{tag}>")
    has(build(folder, code=1), refused)

    explain(folder, intro=f"<div><{tag.upper()} title='x'/></div>")
    has(build(folder, code=1), refused)

    explain(folder, intro=f"<p>A tag &lt;{tag}> in a text, and one in a comment. <!-- <{tag}> --></p>")
    build(folder)


@pytest.mark.parametrize("name", ["../a.svg", "shelf.png", ""], ids=["another folder", "another ending", "no name"])
def test_build_refuses_a_file_that_is_no_drawing(folder, name):
    for path in (folder / "../a.svg", folder / "shelf.png"):
        path.write_text("<svg></svg>")
    explain(folder, q1=f'<figure class="drawing" data-file="{name}">')

    out = build(folder, code=1)

    has(out, f"part q1: the drawing {name} must be an .svg or .html file beside explain.html")


def test_build_names_a_part_in_another_locale(folder):
    explain(folder, введение="<p>x</p>")

    has(ask("build", folder, env=LATIN, code=1), "part введение: no such part")
    assert not (SCRIPTS / "__pycache__").exists()


def test_build_refuses_a_part_that_is_there_two_times(folder):
    with open(folder / "explain.html", "a") as file:
        file.write("<!-- part: intro -->\n<p>x</p>\n")

    has(build(folder, code=1), "intro")


def test_build_refuses_an_explanation_of_a_permission(folder):
    show_set(folder, GOOD)
    explain(folder, q4="<p>x</p>")

    has(build(folder, code=1), "question 4: ")


def test_build_needs_the_set_that_the_user_saw(folder):
    shutil.rmtree(folder / "questions")

    has(build(folder, code=1), f'ask.sh keep "{folder}"')


@pytest.mark.parametrize("start", ["", "<!-- language: English -->\nA note.\n"], ids=["no language", "a lost text"])
def test_build_refuses_a_page_that_only_explains(talk, start):
    explain(talk, start=start)

    has(build(talk, code=1), "language" if not start else "A note.")


@pytest.mark.parametrize("name", ["decide", "intro"])
def test_build_refuses_a_page_that_only_explains_with_no_start(talk, name):
    explain(talk, start=ENGLISH, where=SCHEME_BLOCK, **{name: None})

    has(build(talk, code=1), f"explain.html has no part {name}")


NO_SCHEME = {
    "no scheme": {},
    "a scheme in another part": {"intro": SCHEME_BLOCK},
    "no part where": {"where": None},
    "another diagram": {"where": "<pre class='mermaid'>graph LR; a --> b</pre>"},
    "a block that the page does not draw": {"where": f"<div class='scheme'>{SCHEME}</div>"},
}


@pytest.mark.parametrize("parts", NO_SCHEME.values(), ids=NO_SCHEME)
@pytest.mark.parametrize("waits", [True, False], ids=["a short set", "a page that only explains"])
def test_build_refuses_a_page_with_no_scheme(tmp_path, waits, parts):
    folder = tmp_path / "context/show/shelf"
    folder.mkdir(parents=True)
    if waits:
        show_set(folder, SHORT)
    explain(folder, start="" if waits else ENGLISH, **parts)

    has(build(folder, code=1), "no scheme: write one at the start of the part where")


@pytest.mark.parametrize("waits", [True, False], ids=["a set", "a page that only explains"])
def test_build_orders_the_words_of_another_language(folder, talk, waits):
    if waits:
        show_set(folder, ASKED.replace(": English", ": German"))
    else:
        folder = talk
        explain(talk, start="<!-- language: German -->\n", where=SCHEME_BLOCK)

    order = build(folder, code=1)

    assert order.startswith(f"Write {folder}/asking/words.json with these words in German, ")
    words = json.loads(order[order.index("{") :])
    german = words["German"]
    write_mark(folder, "words.json", json.dumps({"German": {**german, "intro": 5}}))
    has(build(folder, code=1), "Missing or not in this form: intro\n")
    write_mark(folder, "words.json", json.dumps({"German": {**german, "code": "de", "intro": "Worum es geht"}}))
    text = build(folder).read_text()
    has(text, '<html lang="de"')
    has(text, "Worum es geht")


TITLES = {
    "a heading": ("<h1>How long a booked book waits</h1><p>We choose.</p>", "How long a booked book waits"),
    "a heading with an emphasis": ("<h1>How <em>long</em> a book\nwaits</h1> We choose.", "How long a book waits"),
    "signs of HTML": ("<h1>Days &lt; 3 &amp; more</h1>", "Days &lt; 3 &amp; more"),
    "no heading": ("<p>We choose how the days count.</p>", "What we decide"),
}


@pytest.mark.parametrize("decide, title", TITLES.values(), ids=TITLES)
def test_the_tab_has_the_heading_of_the_page(folder, decide, title):
    explain(folder, decide=decide)

    has(build(folder).read_text(), f"<title>{title}</title>")


def never_ends(printed):
    """In place of subprocess.run: a Chrome that printed this and was stopped at the time limit."""

    def run(command, timeout, **more):
        raise subprocess.TimeoutExpired(command, timeout, output=printed)

    return run


def test_a_page_counts_when_chrome_prints_it_and_does_not_end(talk, run_page, monkeypatch):
    page = build(talk)
    monkeypatch.setattr(subprocess, "run", never_ends(b'<pre id="found">["a text", {}]</pre>'))

    assert run_page(page, "return shown()") == "a text"


@pytest.mark.parametrize("printed", [None, b"<p>half a page"], ids=["nothing", "no result"])
def test_a_chrome_that_does_not_end_and_gives_no_result_fails(talk, run_page, monkeypatch, printed):
    page = build(talk)
    monkeypatch.setattr(subprocess, "run", never_ends(printed))

    with pytest.raises(AssertionError, match="the test script did not end"):
        run_page(page, "return shown()")


def test_the_page_of_a_short_set_has_the_scheme_of_its_explanation(folder, run_page):
    show_set(folder, SHORT)
    explain(folder, where=f"{SCHEME_BLOCK}<p>No code is there yet.</p>")

    text = run_page(build(folder), "return shown()")

    places = ["Booking", "A reader books a book in the app", "No code is there yet.", "1. How do we count three days?"]
    for place in places:
        has(text, place)
    assert [text.index(place) for place in places] == sorted(text.index(place) for place in places)
    assert text.count("✗") == 1


def test_an_explanation_of_one_question_changes_only_that_question(folder):
    explain(folder, q2="<p>A shelf is a place.</p>")
    page = build(folder)
    before = page.read_text()
    write_mark(folder, "explain", "question 2\nwhat is a shelf?\n")

    explain(folder, q2="<p>Look at the map.</p>", intro="<p>Another intro.</p>", details=None)
    refused = build(folder, code=1)

    has(refused, "intro")
    has(refused, "details")
    assert page.read_text() == before

    explain(folder, q2="<p>Look at the map.</p>", q2B="<p>Each branch has a map.</p>")
    build(folder)

    has(page.read_text(), "Look at the map.")


def test_the_order_of_the_page(folder, run_page):
    explain(folder, q1="<p>Look at a week.</p>")

    text = run_page(build(folder), "return shown()")

    places = [
        "How long a booked book waits",
        "5 questions",
        "Readers book a book in the app.",
        "Booking",
        "A reader books a book in the app",
        "No code is there yet.",
        "A Sunday takes one day.",
        "The app counts in another way.",
        "Not clear?",
        "1. How do we count three days?",
        "Now it is 72 hours, and a closed day counts too.",
        "Look at a week.",
        "One number changes. A book stays one day longer.",
        "Risk: a wrong calendar",
        "Easy to change later.",
        "2. Which shelf holds the book?",
        "5. What if the shelf is full?",
        f"6. {LAST}",
        "Apply: 5 by the recommendation",
    ]
    for place in places:
        has(text, place)
    assert [text.index(place) for place in places] == sorted(text.index(place) for place in places)
    assert text.count("✗") == 1
    has_not(text, "The rule is in one file.")


FORKS = """A reader books a book in the app

→ The library puts it on the shelf        ← questions 2 and 4
→ The reader gets a message               ← question 3
  ├─ by mail                              ← question 5
  └─ in the app
✗ After 72 hours the booking ends         ← question 1
  └─ late: no booking
"""
MARKED = {
    "Which shelf holds": "Which **shelf** holds",
    "Now each branch chooses": "Now **each** `branch` chooses",
    "### B. As now\n\nNothing changes": "### B. As **now**\n\nNothing `changes`, `**` too",
    "a reader asks less": "a reader asks **less**",
}


def test_the_page_draws_the_forks_the_own_headings_and_the_marks_of_a_text(folder, run_page):
    text = changed(SCHEME, FORKS, ASKED)
    for plain, marked in MARKED.items():
        text = changed(plain, marked, text)
    show_set(folder, text)
    change = "<p>The app reads a calendar.</p><h2>The days</h2><p>Three open days.</p>"
    explain(folder, broken="<h2>Sunday takes one day</h2><p>A Sunday counts.</p>", change=change)
    body = """return [all(".scheme > li").map(li => shown(li)), all(".broken").map(li => shown(li)[0]), all("h2").map(h => shown(h)),
      question(2).innerHTML]"""

    steps, broken, headings, card = run_page(build(folder), body)

    assert steps == [
        "A reader books a book in the app",
        "→The library puts it on the shelf\nquestions 2 and 4",
        "→The reader gets a message\nquestion 3\n├─ by mail\nquestion 5\n└─ in the app",
        "✗After 72 hours the booking ends\nquestion 1\n└─ late: no booking",
    ]
    assert broken == ["✗"]
    assert headings[2:6] == ["Where we are now", "Sunday takes one day", "What we do", "The days"]
    for text in (
        "2. Which <strong>shelf</strong> holds the book?",
        "Now <strong>each</strong> <code>branch</code> chooses.",
        "B. As <strong>now</strong>",
        "Nothing <code>changes</code>, <code>**</code> too.",
        "a reader asks <strong>less</strong>.",
    ):
        has(card, text)


def test_a_page_that_only_explains_takes_no_answer(talk, run_page):
    page = build(talk)

    text, fields = run_page(page, "return [shown(), all('input, textarea, button').length]")

    assert page == talk / "index.html"
    has(text, "Readers book a book.")
    assert text.count("✗") == 1
    assert fields == 0
    for word in ("Not clear?", LAST, "Apply", "closed"):
        has_not(text, word)
    assert not list(talk.glob("*.live.js"))


def test_a_permission_is_not_on_the_page(folder, run_page):
    show_set(folder, GOOD)
    page = build(folder)

    text, fields = run_page(page, "return [shown(question(4)), all('input, button', question(4)).length]")

    assert text.strip() == 'Question 4 ("Send") is a permission. The agent asks it in the chat.'
    assert fields == 0
    for word in ("Do we send", "Yes, all", "Each branch gets the text."):
        has_not(page.read_text(), word)


BUTTON = {
    "two own answers and a comment": (["1A", "3B"], "a note", "2 ваших ответа, 3 по рекомендации, комментарий"),
    "one own answer": (["1A"], "", "1 ваш ответ, 4 по рекомендации"),
    "the recommended answer by hand": (["1B"], "", "1 ваш ответ, 4 по рекомендации"),
    "five own answers": (["1A", "2A", "3A", "4A", "5B"], "", "5 ваших ответов"),
    "an empty comment": ([], " \n", "5 по рекомендации"),
}


@pytest.mark.parametrize("answers, comment, says", BUTTON.values(), ids=BUTTON)
def test_the_button_says_what_goes(folder, run_page, answers, comment, says):
    show_set(folder, ASKED.replace(": English", ": Russian"))
    clicks = "".join(f"press('{letter}', question({number}));" for number, letter in answers)

    body = f"{clicks} type(last(), {json.dumps(comment)}); return shown(find('button', 'Применить'))"

    assert run_page(build(folder), body) == f"Применить: {says}"


def test_own_words_are_an_answer_when_they_are_there(folder, run_page):
    body = """const seen = [], look = () => seen.push([shown(find("button", "Apply")), shown(question(2)).includes("While the field is empty")]);
      const own = text => { type(all("textarea", question(2))[0], text); look() };
      look(); press("My own answer", question(2)); look(); own("two shelves"); own(" "); press("B", question(2)); look(); return seen"""
    nothing, one = "Apply: 5 by the recommendation", "Apply: 1 own answer, 4 by the recommendation"

    before, empty, words, a_space, another = run_page(build(folder), body)

    assert before == [nothing, False]
    assert empty == a_space == [nothing, True]
    assert words == another == [one, False]


def test_the_reply_goes_into_the_chat_as_the_script_takes_it(folder, run_page):
    body = """press("A", question(1)); type(all("textarea", question(2))[0], "two shelves\\n3: is no answer");
      type(last(), "a note\\nof two lines"); return [shown(), all("textarea[readonly]")[0].value]"""

    text, reply = run_page(build(folder), body)

    has(text, "The session is closed. Run /make:task")
    assert reply.startswith("/make:task ")
    ask("answer", folder, stdin=reply.removeprefix("/make:task "))
    saved = (folder / "answers.md").read_text()
    has(saved, "): A — the user\n")
    has(saved, "): own words — the user\n  > two shelves\n  >   3: is no answer\n")
    has(saved, "): A — by the recommendation\n")
    has(saved, "- comment — the user\n  > a note\n  > of two lines\n")


def test_the_copy_button_copies_the_reply_also_with_no_clipboard(folder, run_page):
    """A browser can refuse the clipboard, and then the old way to copy takes the text that is selected."""
    body = """let refuses = false, old = true; const copied = [], says = [];
      const selected = ({value, selectionStart, selectionEnd} = document.activeElement) => value?.slice(selectionStart, selectionEnd);
      Object.defineProperty(navigator, "clipboard", {value: {writeText: async text => {
        if (refuses) throw new Error("denied"); copied.push(["clipboard", text]) }}});
      document.execCommand = verb => old && copied.push([verb, selected()]) > 0;
      const look = () => says.push(shown(find("button", "Cop")));
      const copy = async () => { find("button", "Cop").click(); await wait(10); look() };
      await copy(); press("A", question(1)); look(); refuses = true; await copy(); press("A", question(1)); look();
      press("B", question(1)); look(); old = false; await copy(); return [copied, says, selected()]"""

    copied, says, selected = run_page(build(folder), body)

    assert copied == [["clipboard", "/make:task rest: recommended"], ["copy", "/make:task 1: A\nrest: recommended"]]
    assert says == ["Copied", "Copy", "Copied", "Copied", "Copy", "Copy"]
    assert selected == "/make:task 1: B\nrest: recommended"


def test_the_reply_of_a_conversation_names_no_task(tmp_path, run_page):
    talk = tmp_path / "context/show/shelf"
    show_set(talk, ASKED)
    explain(talk)

    text, reply = run_page(build(talk), "return [shown(), all('textarea[readonly]')[0].value]")

    has(text, "The session is closed")
    has_not(text, "/make:task")
    assert reply == "rest: recommended"


def test_the_example_follows_the_answer(folder, run_page):
    explain(folder, q1A="<p>Four days in a line.</p>", q1B="<p>Three open days.</p>")
    body = """const seen = [shown(question(1))]; press("A", question(1)); seen.push(shown(question(1)));
      type(all("textarea", question(1))[0], "a week"); seen.push(shown(question(1))); return seen"""

    recommended, chosen, own = run_page(build(folder), body)

    has(recommended, "Three open days.")
    has_not(recommended, "Four days in a line.")
    has(chosen, "Four days in a line.")
    has_not(chosen, "Three open days.")
    has_not(own, "Four days in a line.")
    has_not(own, "Three open days.")


CASES = """<table class="cases" data-question="1"><tr><th>Day<th data-answer="A">A<th data-answer="B">B</tr>
<tr><td>Friday<td>four<td>three</tr></table>"""
BLOCKS = {
    "the steps": (
        '<ol class="steps"><li>One</li><li>Two</li></ol>',
        """const now = () => shown(document.querySelector("[aria-current=step]")).trim(); const seen = [shown().includes("Two")];
        for (let n = 0; n < 3; n++) { seen.push(now()); press("Next") } return seen""",
        [True, "One", "Two", "One"],
    ),
    "now and then": (
        '<div class="now-then"><div data-say="72 hours">Sun counts</div><div data-say="open days">Sun is out</div></div>',
        """const both = () => ["Now: 72 hours", "Then: open days", "Sun counts", "Sun is out"].map(w => shown().includes(w));
        const seen = [both()]; press("Now"); seen.push(both()); press("Then"); return [...seen, both()]""",
        [[True, True, False, True], [True, True, True, False], [True, True, False, True]],
    ),
    "now and then with a third side": (
        '<div class="now-then"><div>Sun counts</div><div>Sun is out</div><div>Sun is half</div></div>',
        """return ["Sun counts", "Sun is out", "Sun is half", "Now:"].map(w => shown().includes(w))""",
        [True, True, True, False],
    ),
    "the table of cases": (
        CASES,
        """const seen = () => all("td.chosen").map(shown); const first = seen(); press("A", question(1)); return [first, seen()]""",
        [["three"], ["four"]],
    ),
    "a term": (
        '<p>A <dfn data-say="a book that waits">booking</dfn> ends.</p>',
        """const first = shown().includes("a book that waits"); press("booking"); return [first, shown().includes("a book that waits")]""",
        [False, True],
    ),
    "a diagram with no network": (
        '<pre class="mermaid">flowchart LR\n  a[Friday] --> b[Monday]</pre>',
        """await wait(1000); return shown().includes("a[Friday] --> b[Monday]")""",
        True,
    ),
    "an own drawing": (
        '<figure class="drawing" data-file="shelf.svg"><figcaption>The shelf</figcaption></figure>',
        """await wait(500); const frame = document.querySelector("iframe");
        return [frame.srcdoc.includes("<circle"), frame.getAttribute("sandbox"), shown().includes("The shelf")]""",
        [True, "allow-scripts", True],
    ),
}


@pytest.mark.parametrize("part, body, found", BLOCKS.values(), ids=BLOCKS)
def test_each_block_works(folder, run_page, part, body, found):
    (folder / "shelf.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"><circle r="4"/></svg>')
    explain(folder, change=part)

    assert run_page(build(folder), body) == found


COLUMN_A, COLUMN_B = '<th data-answer="A">Four days', '<th data-answer="B">Open days'
GOOD_COMPARISONS = {
    "the number of its question": {**COMPARED, "q1": COMPARE.replace("compare", 'compare" data-question="1')},
    "the columns in another order": {**COMPARED, "q1": COMPARE.replace(COLUMN_A + COLUMN_B, COLUMN_B + COLUMN_A)},
    "another class": {**COMPARED, "q1": COMPARE.replace("compare", "wide compare")},
    "a table of cases after it": {**COMPARED, "q1": COMPARE + CASES},
    "a table of cases before it": {**COMPARED, "q1": CASES + COMPARE},
    "one more, at a question with no box": {**COMPARED, "q3": COMPARE},
}


@pytest.mark.parametrize("parts", GOOD_COMPARISONS.values(), ids=GOOD_COMPARISONS)
def test_build_takes_each_good_form_of_a_comparison(folder, parts):
    explain(folder, **parts)

    # the box of 1B: the build leaves it out only when it sees the comparison
    has_not(build(folder).read_text(), "Risk: a wrong calendar")


def test_a_drawing_has_the_height_of_its_content(folder, actions, open_page):
    """In virtual time a frame does not tell its size, and in real time only a frame on the screen tells it."""
    heights = {"low": 40, "high": 700, "too-high": 3000}
    for name, height in heights.items():
        (folder / f"{name}.html").write_text(f'<div style="height:{height}px">x</div>')
    explain(folder, change="".join(f'<figure class="drawing" data-file="{name}.html"></figure>' for name in heights))
    fits = []
    act = actions(fits=lambda: fits.append(1))

    open_page(
        build(folder),
        f"""{act} let count = 0; const frames = [...document.querySelectorAll("iframe")];
          const measure = setInterval(() => {{
            const [low, high, highest] = frames.map(frame => frame.offsetHeight);
            if (low < 100 && high >= 700 && high < 760 && highest === 1600) {{ clearInterval(measure); act("fits") }}
            else frames[count++ % 3].scrollIntoView();
          }}, 200);""",
    )

    assert until(lambda: fits, 20)


def test_a_diagram_takes_the_place_of_its_text(folder, run_page):
    """A stub stands for the library, because the browser has no network."""
    texts = ["a --> b", "no diagram", "c --> d"]
    explain(folder, change="".join(f'<pre class="mermaid">{html.escape(text)}</pre>' for text in texts))
    library = """{ const append = document.head.append.bind(document.head);
      document.head.append = node => node.src?.includes("mermaid") ? node.onload() : append(node); }
      window.mermaid = {initialize() {}, render: async (id, text) => {
        if (text === "no diagram") throw new Error("a wrong text");
        return {svg: `<svg id="${id}"><text>${text.replace(">", "&gt;")}</text></svg>`} }};"""
    body = """await wait(500); const drawn = all("figure.drawing svg"); return [drawn.map(e => e.textContent),
      new Set(drawn.map(e => e.id)).size, all("pre.mermaid").map(shown)]"""

    assert run_page(build(folder), body, before=library) == [["a --> b", "c --> d"], 2, ["no diagram"]]


def test_each_step_of_a_scheme_has_the_same_width(talk, run_page):
    """The last one alone in its line is not wider, and a scheme with one line fills the page."""
    scheme = lambda count: "<pre class='scheme'>The start\n" + "→ A step\n" * (count - 2) + "✗ The end</pre>"
    explain(talk, start=ENGLISH, where="".join(map(scheme, (3, 4, 5, 7))))
    body = """return all(".scheme").map(scheme => {
        const width = e => Math.round(e.getBoundingClientRect().width), steps = [...scheme.children];
        const line = steps.filter(step => step.offsetTop === steps[0].offsetTop);
        return [new Set(steps.map(width)).size, line.length < steps.length,
          Math.abs(line.at(-1).getBoundingClientRect().right - scheme.getBoundingClientRect().right) < 1];
      })"""

    three, four, five, seven = run_page(build(talk), body)

    assert three == [1, False, True]
    assert four[0] == 1
    assert five == seven == [1, True, True]


def test_a_table_that_compares_the_answers_takes_the_place_of_their_boxes(folder, run_page):
    show_set(folder, BOXED)
    explain(folder, **COMPARED)
    body = """const seen = () => all("td.chosen", question(1)).map(shown); const first = seen(); press("A", question(1));
      return [shown(question(1)), all("pre", question(2)).map(shown), first, seen()]"""

    text, boxes, recommended, chosen = run_page(build(folder), body)

    has(text, "The reader gets three open days.")
    has_not(text, "Fri → Sat 1")
    assert boxes == ["One sign"]
    assert [recommended, chosen] == [["a wrong calendar"], ["one day late"]]


def test_a_page_that_only_explains_can_compare_answers(talk):
    explain(talk, start=ENGLISH, where=SCHEME_BLOCK, change=COMPARE)

    has(build(talk).read_text(), "a wrong calendar")


def test_the_details_open_with_a_click(folder, run_page):
    body = """const first = shown().includes("The rule is in one file."); press("Details");
      return [first, shown().includes("The rule is in one file.")]"""

    assert run_page(build(folder), body) == [False, True]


SEEN = """return [1, 2, 3].map(n => all("input", question(n)).findIndex(i => i.checked))
  .concat(all("textarea", question(3))[0].value, last().value, all("input[type=text]")[0].value, all("input[type=text]", question(2))[0].value)"""


CHOOSE = """press("A", question(1)); press("B", question(2)); type(all("textarea", question(3))[0], "until Tue");
  type(last(), "half a com"); type(all("input[type=text]")[0], "who reads?");
  type(all("input[type=text]", question(2))[0], "which shelf?"); """


def test_the_draft_comes_back(folder, run_page):
    page = build(folder)
    assert run_page(page, CHOOSE + SEEN) == [0, 1, 2, "until Tue", "half a com", "who reads?", "which shelf?"]

    assert run_page(page, SEEN) == [0, 1, 2, "until Tue", "half a com", "who reads?", "which shelf?"]

    show_set(folder, ASKED.replace("Now each branch chooses", "Now nobody chooses"))
    assert run_page(build(folder), SEEN) == [0, -1, 2, "until Tue", "half a com", "who reads?", ""]


def test_the_draft_of_another_task_does_not_come_back(folder, run_page):
    """The pages are files of one browser, and two tasks can ask the same in the same step."""
    other = folder.with_name("T-8")
    show_set(other, ASKED)
    explain(other)
    run_page(build(folder), f"{CHOOSE} return 0")

    assert run_page(build(other), SEEN) == [-1, -1, -1, "", "", "", ""]


def test_a_browser_with_no_storage_has_the_whole_page(folder, run_page):
    no_storage = """const storage = Object.getOwnPropertyDescriptor(window, "localStorage");
      Object.defineProperty(window, "localStorage", {configurable: true, get() { throw new DOMException("denied", "SecurityError") }})"""
    body = """press("A", question(1)); type(all("textarea", question(2))[0], "two shelves"); type(last(), "a note");
      const says = shown(find("button", "Apply")); Object.defineProperty(window, "localStorage", storage); return says"""

    says = run_page(build(folder), body, before=no_storage)

    assert says == "Apply: 2 own answers, 3 by the recommendation, a comment"


def test_the_next_run_of_a_page_needs_no_disk(folder, tmp_path, run_page):
    """Chrome can end before it writes the entries of the page to its profile."""
    page = build(folder)
    run_page(page, 'type(last(), "a note"); return 0')
    (tmp_path / "profile").rename(tmp_path / "lost")

    assert run_page(page, "return last().value") == "a note"


# the two fields that are about the whole set: the comment, and what is not clear on the page
OF_THE_SET = 'const ofTheSet = [last(), all("input[type=text]")[0]];'


def test_the_words_of_another_step_do_not_come_back(folder, run_page):
    run_page(build(folder), f'{OF_THE_SET} ofTheSet.forEach(field => type(field, "a note")); return 0')

    show_set(folder, ASKED.replace("# Questions: build 2", "# Questions: build 3"))

    assert run_page(build(folder), f"{OF_THE_SET} return ofTheSet.map(field => field.value)") == ["", ""]


def test_a_new_explanation_keeps_the_choices(folder, run_page):
    explain(folder, q2="<p>A shelf is a place.</p>")
    run_page(build(folder), 'press("B", question(2)); return 0')
    write_mark(folder, "explain", "question 2\nwhat is a shelf?\n")
    for text in ("<p>A first try.</p>", "<p>Look at the map.</p>"):
        explain(folder, q2=text)
        page = build(folder)

    body = """const seen = [all("input", question(2))[1].checked, shown(question(2))];
      press("The earlier explanation", question(2)); return [...seen, shown(question(2))]"""
    chosen, closed, opened = run_page(page, body)

    assert chosen
    has(closed, "Look at the map.")
    has_not(closed, "A shelf is a place.")
    has(opened, "A shelf is a place.")
    has_not(opened, "A first try.")


def test_a_second_request_folds_the_newest_explanation(folder):
    explain(folder, intro="<p>The first.</p>")
    build(folder)
    for text in ("<p>The second.</p>", "<p>The third.</p>"):
        write_mark(folder, "explain", "the page\n")
        explain(folder, intro=text)
        page = build(folder)
        (folder / "asking/explain").unlink()

    has(page.read_text(), "The second.")
    has(page.read_text(), "The third.")
    has_not(page.read_text(), "The first.")


def test_a_request_at_another_question_keeps_the_folded_explanation(folder):
    parts = {"q2": "<p>The first.</p>"}
    explain(folder, **parts)
    build(folder)
    for number, text in ((2, "<p>The second.</p>"), (3, "<p>The days.</p>")):
        write_mark(folder, "explain", f"question {number}\n")
        parts[f"q{number}"] = text
        explain(folder, **parts)
        build(folder)
        (folder / "asking/explain").unlink()

    text = build(folder).read_text()

    for words in ("The first.", "The second.", "The days."):
        has(text, words)
    assert text.count('"old"') == 1


@pytest.mark.parametrize("requests", [0, 1], ids=["before a request", "after a request"])
def test_a_correction_with_no_request_folds_nothing(folder, requests):
    build(folder)
    for _ in range(requests):
        write_mark(folder, "explain", "the page\n")
        explain(folder, intro="<p>The second.</p>")
        build(folder)
        (folder / "asking/explain").unlink()
    explain(folder, intro="<p>The second.</p>", where="<p>The code is in one file.</p>")

    text = build(folder).read_text()

    has(text, "The code is in one file.")
    has_not(text, "No code is there yet.")


def end_session(hook, how=signal.SIGTERM):
    """Ends the session of a page. The time of the page is virtual, so it can run past a program that still ends."""
    os.kill(hook.pid(), how)
    hook.shell.wait(10)


def build_each(folder, steps):
    """Builds the page after each explanation, and returns the last page. A step is the open request and its parts."""
    for request, parts in steps:
        if request:
            write_mark(folder, "explain", f"{request}\n")
        explain(folder, **parts)
        page = build(folder)
        (folder / "asking/explain").unlink(missing_ok=True)
    return page


def data_of(page):
    return json.loads(re.search(r'id="data">(.*?)</script>', page.read_text(), flags=re.DOTALL)[1])


def of_questions(page):
    """The text of each part of a question on the page, and the text that is folded under it."""
    found = {name: part for name, part in data_of(page)["parts"].items() if name.startswith("q")}
    return {name: (part["text"], part.get("old", {}).get("text")) for name, part in found.items()}


FIRST = ("", {"q2": "one"})
SECOND = ("question 2", {"q2": "two"})
RENAMED = ("question 2", {"q2A": "two"})
FOLDED = {
    "a correction": ([FIRST, SECOND, ("", {"q2": "2"})], {"q2": ("2", "one")}),
    "two corrections": ([FIRST, SECOND, ("", {"q2": "2"}), ("", {"q2": "II"})], {"q2": ("II", "one")}),
    "a correction with another part": (
        [FIRST, SECOND, ("", {"q2A": "two"})],
        {"q2": ("", "one"), "q2A": ("two", None)},
    ),
    "a correction with no such part": (
        [FIRST, ("question 3", {"q2": "one", "q3": "days"}), ("", {"q3": "days"})],
        {"q3": ("days", None)},
    ),
    "another part": ([FIRST, RENAMED], {"q2": ("", "one"), "q2A": ("two", None)}),
    "another part, the second time": (
        [FIRST, SECOND, ("question 2", {"q2A": "three"})],
        {"q2": ("", "two"), "q2A": ("three", None)},
    ),
    "another part, then a correction": (
        [FIRST, RENAMED, ("", {"q2A": "2"}), ("", {"q2A": "II"})],
        {"q2": ("", "one"), "q2A": ("II", None)},
    ),
    "another part, then the first one in a correction": (
        [FIRST, RENAMED, ("", {"q2": "two"})],
        {"q2": ("two", "one")},
    ),
    "another part, then another question": (
        [FIRST, RENAMED, ("question 3", {"q2A": "two", "q3": "days"})],
        {"q2": ("", "one"), "q2A": ("two", None), "q3": ("days", None)},
    ),
    "another part, then the same question": (
        [FIRST, RENAMED, ("question 2", {"q2A": "three"})],
        {"q2": ("", "one"), "q2A": ("three", "two")},
    ),
    "another part, then the first one again": (
        [FIRST, RENAMED, ("question 2", {"q2": "three"})],
        {"q2": ("three", "one"), "q2A": ("", "two")},
    ),
    "other parts for the whole page": (
        [("", {"q1": "days", "q2": "one"}), ("the page", {"q1B": "a week", "q2A": "two"})],
        {"q1": ("", "days"), "q1B": ("a week", None), "q2": ("", "one"), "q2A": ("two", None)},
    ),
}


@pytest.mark.parametrize("steps, expected", FOLDED.values(), ids=FOLDED)
def test_the_newest_explanation_of_each_place_stays_folded(folder, steps, expected):
    assert of_questions(build_each(folder, steps)) == expected


WEEK = "<p>Look at a week.</p>"
BOXES = {
    "no comparison": ([("", {**COMPARED, "q1": WEEK})], ["1B", "2A"]),
    "a table of cases": ([("", {**COMPARED, "q1": CASES})], ["1B", "2A"]),
    "a comparison": ([("", COMPARED)], ["2A"]),
    "a new explanation with no comparison": ([("", COMPARED), ("question 1", {**COMPARED, "q1": WEEK})], ["1B", "2A"]),
    "a new explanation with no such part": ([("", COMPARED), ("question 1", {"q1B": WEEK})], ["1B", "2A"]),
    "a new explanation with a comparison": ([("", {"q1": WEEK}), ("question 1", COMPARED)], ["2A"]),
    "a new explanation of another question": ([("", COMPARED), ("question 2", {**COMPARED, "q2": WEEK})], ["2A"]),
}


@pytest.mark.parametrize("steps, expected", BOXES.values(), ids=BOXES)
def test_the_newest_explanation_decides_which_boxes_the_page_shows(folder, steps, expected):
    show_set(folder, BOXED)

    questions = data_of(build_each(folder, steps))["questions"]

    boxes = [f"{question['number']}{option['letter']}" for question in questions for option in question["options"] if option["box"]]
    assert boxes == expected


def test_a_folded_part_does_not_stand_for_a_box(folder):
    build_each(folder, [("", COMPARED)])
    write_mark(folder, "explain", "question 1\n")
    explain(folder, q1=COMPARE + WEEK)

    has(build(folder, code=1), "part q1B: ")


def test_the_page_shows_a_folded_explanation_with_no_new_one_over_it(folder, run_page):
    texts = {"q2": "<p>A shelf is a place.</p>", "broken": "<p>A Sunday takes one day.</p>"}
    page = build_each(folder, [("", texts), ("the page", {"q2A": "<p>Look at the map.</p>", "broken": None})])
    body = """press("A", question(2)); const closed = shown(); press("The earlier explanation", question(2));
      const place = all("section").find(e => shown(e).startsWith("What is broken")); press("The earlier explanation", place);
      return [closed, shown(question(2)), shown(place)]"""

    closed, of_question, of_page = run_page(page, body)

    has(closed, "Look at the map.")
    for text in ("A shelf is a place.", "A Sunday takes one day."):
        has_not(closed, text)
    has(of_question, "A shelf is a place.")
    has(of_page, "A Sunday takes one day.")


FIGURE = '<figure class="drawing" data-file="shelf.svg"><figcaption>The shelf</figcaption></figure>'
# the part of the new explanation, and the drawings on the page
REDRAWN = {"no new one over it": (None, ["circle"]), "a new one in the same file": (FIGURE, ["rect", "circle"])}


@pytest.mark.parametrize("new, drawings", REDRAWN.values(), ids=REDRAWN)
def test_a_folded_explanation_keeps_its_own_drawing(folder, run_page, new, drawings):
    for shape, step in (("circle", ("", {"broken": FIGURE})), ("rect", ("the page", {"broken": new}))):
        (folder / "shelf.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg"><{shape}/></svg>')
        page = build_each(folder, [step])
    body = """press("The earlier explanation"); await wait(500);
      return all("iframe").map(frame => frame.checkVisibility() && frame.srcdoc.match(/<(circle|rect)/)?.[1])"""

    assert run_page(page, body) == drawings


OTHER_SETS = {
    "the question was rewritten": (2, ASKED.replace("Now each branch chooses", "Now nobody chooses")),
    "the question is gone": (5, form(QUESTIONS[:4])),
}


@pytest.mark.parametrize("number, text", OTHER_SETS.values(), ids=OTHER_SETS)
def test_no_explanation_of_an_earlier_set_comes_back(folder, number, text):
    name = f"q{number}"
    before = build_each(folder, [("", {name: "one"}), (f"question {number}", {f"{name}A": "two"})])
    assert of_questions(before)
    show_set(folder, text)

    assert of_questions(build_each(folder, [("", {})])) == {}


BROKEN = {
    "open tags": "<div><table><tr><td><b>A week<textarea><!-- ",
    "the end of a script": "<p>A week</script><button disabled>",
    "a script error in a drawing": '<p>A week</p><figure class="drawing" data-file="bad.html"></figure>',
    "blocks with nothing in them": '<p>A week</p><ol class="steps"></ol><div class="now-then"></div><table class="cases">',
}


@pytest.mark.parametrize("part", BROKEN.values(), ids=BROKEN)
def test_a_broken_part_does_not_stop_the_buttons(folder, run_page, part):
    (folder / "bad.html").write_text("<script>parent.document.body.remove(); nothing.there()</script><div>")
    explain(folder, broken=part)
    body = """await wait(500); press("A", question(1)); type(last(), "a note");
      return [shown(), shown(find("button", "Apply")), all("section[data-question]").length]"""

    text, button, questions = run_page(build(folder), body)

    has(text, "A week")
    assert button == "Apply: 1 own answer, 4 by the recommendation, a comment"
    assert questions == 5


APPLY = """const apply = () => find("button", "Apply"); const on = () => !apply().disabled;
"""
CHOSEN = """const chosen = () => [1, 2, 3, 4, 5].map(n => all("input[type=radio]", question(n)).findIndex(e => e.checked));
"""


def finish(folder):
    ask("choose", folder)
    page = build(folder)
    ask("ready", folder)
    return page


@pytest.fixture
def finished(folder):
    """The folder with a finished page, which waits for its program."""
    return finish(folder)


@pytest.mark.parametrize(
    "terminal",
    [{"VSCODE_PID": "1"}, {"TERM_PROGRAM": "vscode"}, {"VSCODE_PID": "1", "TERM_PROGRAM": "vscode"}],
    ids=["the process", "the terminal", "both"],
)
def test_a_finished_page_does_not_see_the_vs_code_of_the_developer(folder, tmp_path, code, monkeypatch, terminal):
    """The hook of a test sees no VS Code. When ready promises the page there, a slow browser ends the hook too early."""
    for name in ("VSCODE_PID", "TERM_PROGRAM"):
        monkeypatch.delenv(name, raising=False)
    for name, value in {"HOME": str(tmp_path / "home"), **code[0], **terminal}.items():
        monkeypatch.setenv(name, value)

    finish(folder)

    assert not (folder / "asking/promised").exists()


@pytest.fixture
def actions():
    """Runs a function of the test when the page asks for it: await act("name")."""
    found = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            found[self.path[1:]]()
            self.send_response(200)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def named(**functions):
        found.update(functions)
        return f"const act = name => fetch('http://127.0.0.1:{server.server_port}/' + name);"

    yield named
    server.shutdown()


# what the file of an earlier page says, and the line of the new page in its first two minutes
EARLIER = {
    "accepted": ({"state": "accepted"}, "The agent works."),
    "the agent answered": ({"state": "decided"}, "The agent works."),
    "the agent works": ({"state": "works"}, "The agent works."),
    "a request to explain": ({"state": "works", "explains": True}, "The agent prepares another explanation."),
    "a killed program": ({"state": "waits", "address": "http://127.0.0.1:9/gone"}, "The session is closed."),
    "a closed session": ({"state": "closed"}, "The session is closed."),
}


@pytest.mark.parametrize("told, says", EARLIER.values(), ids=EARLIER)
def test_the_file_of_an_earlier_page_says_nothing_of_a_new_one(folder, run_page, told, says):
    page = build(folder)
    (folder / "questions.live.js").write_text(f"makeLive({json.dumps({**told, 'version': 1, 'at': 0})});\n")
    body = f"""{COPY} const line = () => shown(document.querySelector("[role=status]")); await wait(2000);
      const soon = line(); await wait(125000); return [soon, line(), copy()]"""

    soon, later, reply = run_page(page, body, ms=140_000)

    assert soon.startswith(says)
    assert later.startswith("The session is closed.")
    assert reply == "/make:task rest: recommended"


def test_the_button_follows_the_program(finished, folder, start, actions, run_page):
    hooks = [start(folder)]
    first = hooks[0].live()["address"]

    def new_one():
        hooks.append(start(folder))
        assert hooks[1].live(after=first)["address"] != first

    act = actions(kill=lambda: end_session(hooks[0], signal.SIGKILL), start=new_one)
    body = f"""{APPLY}{act} const seen = [], look = async () => {{
        await wait(5000); seen.push([on(), shown().includes("The session is closed")]) }};
      press("A", question(1)); type(last(), "half a com");
      await look(); await act("kill"); await look(); await act("start"); await look();
      return [...seen, all("input", question(1))[0].checked, last().value]"""

    found = run_page(finished, body, ms=30_000)

    assert found == [[True, False], [False, True], [True, False], True, "half a com"]


def test_a_press_goes_to_the_program_one_time(finished, folder, start, run_page):
    hook = start(folder)
    hook.live()
    body = f"""{APPLY} await wait(2000); press("A", question(1)); type(all("textarea", question(2))[0], "two shelves");
      type(last(), "a note"); apply().click(); apply().click(); await wait(1000); const soon = shown();
      await wait(8000); return [soon, shown(), on()]"""

    soon, later, on = run_page(finished, body, ms=20_000)

    for text in (soon, later):
        has(text, "The answers are accepted.")
        has_not(text, "The session is closed")
    assert not on
    has(hook.end(2), "The answers are in")
    saved = (folder / "answers.md").read_text()
    has(saved, "): A — the user\n")
    has(saved, "): own words — the user\n  > two shelves\n")
    assert saved.count("by the recommendation") == 3
    has(saved, "- comment — the user\n  > a note\n")


def test_a_saved_answer_is_no_draft_of_a_later_set(finished, folder, start, run_page):
    start(folder).live()
    (folder / "questions.md").write_text(ASKED.replace("Now each branch chooses", "Now nobody chooses"))
    run_page(finished, f"""{APPLY} await wait(2000); press("A", question(1)); press("B", question(2)); apply().click();
      await wait(3000); return 0""", ms=9000)
    (folder / "answers.md").unlink()

    assert run_page(finished, SEEN)[:2] == [-1, 1]


LOST = {"one load": ("[1]", False), "each second load": ("[1, 3, 5, 7]", False), "two in a row": ("[1, 2]", True)}


@pytest.mark.parametrize("words", [None, "rest: recommended\n"], ids=["it waits", "all is answered"])
@pytest.mark.parametrize("lost, closed", LOST.values(), ids=LOST)
def test_one_lost_load_of_the_side_file_does_not_close_the_page(
    finished, folder, start, run_page, words, lost, closed
):
    hook = start(folder)
    hook.live()
    if words:
        ask("answer", folder, stdin=words)
        hook.end(0)
    body = f"""{APPLY} await wait(3000); const line = () => shown(document.querySelector("[role=status]"));
      const before = [line(), on()], add = document.head.append.bind(document.head); let loads = 0, changes = 0;
      document.head.append = script => {{ if ({lost}.includes(++loads)) script.src = "gone.js"; add(script) }};
      let closed = false; for (let n = 0; n < 100; n++) {{
        await wait(100); closed ||= line().includes("The session is closed"); changes += `${{[line(), on()]}}` !== `${{before}}` }}
      return [loads > 8, closed, changes > 0, `${{[line(), on()]}}` === `${{before}}`]"""

    assert run_page(finished, body, ms=20_000) == [True, closed, closed, True]


# a page that opens has no earlier state to keep
LOST_STATES = {name: (3000, *words) for name, words in LOST.items()} | {"the first one of a page": (0, "[1]", True)}


@pytest.mark.parametrize("after, lost, closed", LOST_STATES.values(), ids=LOST_STATES)
def test_one_lost_request_for_the_state_does_not_close_the_page(finished, folder, start, run_page, after, lost, closed):
    start(folder).live()
    body = f"""{APPLY} const real = fetch, line = () => shown(document.querySelector("[role=status]")); let requests = 0;
      if ({after}) await wait({after}); const before = [on(), line()];
      window.fetch = (url, options) => {lost}.includes(url.endsWith("/state") && ++requests)
        ? Promise.reject(new TypeError()) : real(url, options);
      let closed = false, off = false; for (let n = 0; n < 100; n++) {{
        await wait(100); closed ||= requests > 0 && line().includes("The session is closed"); off ||= requests > 0 && !on() }}
      return [requests > 8, before, closed, off, [on(), line()]]"""

    many, before, seen_closed, off, now = run_page(finished, body, ms=20_000)

    assert many
    assert before == ([True, ""] if after else [False, "The session is closed. Run /make:task"])
    assert (seen_closed, off) == (closed, closed)
    assert now == [True, ""]


def test_a_page_whose_program_is_not_there_is_closed_at_once(folder, run_page):
    page = build(folder)

    assert "The session is closed" in run_page(page, "await wait(500); return shown()")


CHAT = {"one answer": ("1: B", [-1, 1]), "all answers": ("1: B\nrest: recommended", [-1, -1])}


@pytest.mark.parametrize("words, left", CHAT.values(), ids=CHAT)
def test_an_answer_of_the_chat_leaves_no_draft_for_a_later_set(
    finished, folder, start, actions, run_page, words, left
):
    hook = start(folder)
    hook.live()

    def chat():
        ask("answer", folder, stdin=f"{words}\n")
        if "rest" in words:
            # the page then finds only the file of the program
            hook.end(0)

    act = actions(chat=chat)
    run_page(finished, f"""{act} await wait(2000); press("A", question(1)); press("B", question(2)); await act("chat");
      await wait(4000); return 0""", ms=20_000)
    (folder / "answers.md").unlink()

    assert run_page(finished, SEEN)[:2] == left


AFTER_THE_CHAT = {
    "one answer": (["1: B\n"], "a note"),
    "all answers": (["rest: recommended\n"], ""),
    "all answers, with the comment": (["rest: recommended\ncomment: a note\n"], ""),
    "the agent answers": (["rest: recommended\n", "--by", "agent"], "a note"),
}


@pytest.mark.parametrize("words, left", AFTER_THE_CHAT.values(), ids=AFTER_THE_CHAT)
def test_the_words_of_a_page_do_not_come_back_after_the_last_answer_of_the_chat(
    finished, folder, start, actions, run_page, words, left
):
    """The user still sees them in the open page."""
    start(folder).live()
    text, *by = words
    act = actions(chat=lambda: ask("answer", folder, *by, stdin=text))
    seen = "return ofTheSet.map(field => field.value)"
    here = run_page(finished, f"""{act}{OF_THE_SET} await wait(2000); ofTheSet.forEach(field => type(field, "a note"));
      await act("chat"); await wait(4000); {seen}""", ms=20_000)

    show_set(folder, ASKED.replace("Now each branch chooses", "Now nobody chooses"))

    assert here == ["a note"] * 2
    assert run_page(build(folder), OF_THE_SET + seen) == [left] * 2


# what comes after the comment, and if the field of the comment still takes words then
THEN = {
    "the button": ("apply().click();", False),
    "all answers in the chat": ('await act("chat");', False),
    "one answer in the chat": ('await act("one");', True),
    "the agent answers": ('await act("agent");', True),
    "a press that does not go out": ("cut = true; apply().click();", True),
}


@pytest.mark.parametrize("then, takes", THEN.values(), ids=THEN)
def test_the_comment_takes_no_words_after_the_answers_are_accepted(
    finished, folder, start, actions, run_page, then, takes
):
    """They would go nowhere, and the page of a later set would send them. The words that are there stay visible."""
    start(folder).live()
    act = actions(
        chat=lambda: ask("answer", folder, stdin="rest: recommended\n"),
        one=lambda: ask("answer", folder, stdin="1: A\n"),
        agent=lambda: ask("answer", folder, "--by", "agent", stdin="rest: recommended\n"),
    )
    body = f"""{APPLY}{CUT}{act} cut = false; await wait(2000); type(last(), "a note"); const before = !last().disabled;
      {then} await wait(4000); return [before, !last().disabled, last().value]"""

    assert run_page(finished, body, ms=20_000) == [True, takes, "a note"]


def test_an_answer_of_the_chat_takes_the_place_of_a_choice_in_an_open_page(folder, start, actions, run_page):
    """The user confirms the saved answer in the chat, and then chooses the same page again."""
    ask("answer", folder, stdin="1: B\nrest: recommended\n")
    ask("choose", folder)
    page = build(folder)
    ask("ready", folder)
    hooks = [start(folder)]
    first = hooks[0].live()["address"]

    def chat():
        ask("answer", folder, stdin="1: B\n")
        hooks[0].end(0)

    def again():
        ask("choose", folder)
        ask("ready", folder)
        hooks.append(start(folder))
        hooks[1].live(after=first)

    act = actions(chat=chat, again=again)
    body = f"""{APPLY}{CHOSEN}{act} await wait(2000); press("A", question(1)); const seen = [chosen()[0]];
      const can = () => [on(), !all("fieldset", question(1))[0].disabled, shown(question(1)).includes("is accepted"),
        !last().disabled];
      await act("chat"); await wait(4000); seen.push(can()); await act("again"); await wait(4000);
      return [...seen, can(), chosen()[0]]"""

    assert run_page(page, body, ms=20_000) == [0, [False, False, False, False], [True, True, False, True], 1]


MINE = 'type(all("textarea", question(1))[0], "my own");'
BY_THE_AGENT = ("--by", "agent")
# the letter that each question shows, own for own words, and the text in the field of the own words
NOW = """const now = () => [1, 2, 3, 4, 5].map(n => { const radios = all("input[type=radio]", question(n));
  const place = radios.findIndex(e => e.checked), field = all("textarea", question(n))[0];
  return [place < 0 ? "" : place === radios.length - 1 ? "own" : "ABC"[place], field.value] });
const own = (n, text) => type(all("textarea", question(n))[0], text);
"""
# at question 3 the own words stay in the field under the letter, at 4 the user took them out, and 5 is untouched
UNSENT = 'own(1, "my own"); press("A", question(2)); own(3, "my own"); press("A", question(3)); own(4, "x"); own(4, "");'
ALL_B = "1: B\n2: B\n3: B\n4: B\n5: B\n"
AFTER_B = {
    "the agent": (BY_THE_AGENT, [["own", "my own"], ["A", ""], ["A", "my own"], ["B", ""], ["B", ""]]),
    "the user": ((), [["B", ""]] * 5),
}


@pytest.mark.parametrize("stays", [True, False], ids=["an open page", "a page that opens again"])
@pytest.mark.parametrize("by, right", AFTER_B.values(), ids=AFTER_B)
def test_only_an_answer_of_the_user_takes_the_place_of_what_did_not_go_out(
    finished, folder, start, actions, run_page, by, right, stays
):
    """The user then chooses the page again, and it asks its questions with the saved answers."""
    hook = start(folder)
    first = hook.live()["address"]

    def answer():
        ask("answer", folder, *by, stdin=ALL_B)
        hook.end(0)

    def again():
        ask("choose", folder)
        ask("ready", folder)
        start(folder).live(after=first)

    if stays:
        body = f"""{NOW}{actions(answer=answer, again=again)} await wait(2000); {UNSENT} await act("answer");
          await wait(3000); await act("again"); await wait(4000); return now()"""
        assert run_page(finished, body, ms=20_000) == right
    else:
        run_page(finished, f"{NOW} await wait(2000); {UNSENT} return 0", ms=9000)
        answer()
        again()

    assert run_page(finished, f"{NOW} await wait(3000); return now()", ms=9000) == right


# the page asks again and shows B of the agent. At question 3 the user clicks this B, and at 4 does nothing
TOUCHED = 'own(1, "my own"); press("A", question(2)); press("B", question(3)); own(5, "x"); own(5, "");'
NEWER = {
    "the agent": (
        "1: A\n2: until Tuesday\n3: A\n4: A\n5: A\n",
        BY_THE_AGENT,
        [["own", "my own"], ["A", ""], ["B", ""], ["A", ""], ["A", ""]],
    ),
    "the user, who confirms B at 1 and 2": (
        "1: B\n2: B\n3: A\n4: A\n5: A\n",
        (),
        [["B", ""], ["B", ""], ["A", ""], ["A", ""], ["A", ""]],
    ),
}


@pytest.mark.parametrize("stays", [True, False], ids=["an open page", "a page that opens again"])
@pytest.mark.parametrize("words, by, right", NEWER.values(), ids=NEWER)
def test_a_page_with_answers_of_the_agent_keeps_what_the_user_then_did(
    folder, start, actions, run_page, words, by, right, stays
):
    ask("answer", folder, "--by", "agent", stdin=ALL_B)
    ask("choose", folder)
    page = build(folder)
    ask("ready", folder)
    hook = start(folder)
    first = hook.live()["address"]

    def answer():
        ask("answer", folder, *by, stdin=words)
        if not by:
            hook.end(0)
            ask("choose", folder)
            ask("ready", folder)
            start(folder).live(after=first)

    before = f"{NOW} await wait(2000); const first = now(); {TOUCHED}"
    if stays:
        body = f"""{actions(answer=answer)}{before} await act("answer"); await wait(4000); return [first, now()]"""
        assert run_page(page, body, ms=20_000) == [[["B", ""]] * 5, right]
    else:
        assert run_page(page, f"{before} return first", ms=9000) == [["B", ""]] * 5
        answer()

    assert run_page(page, f"{NOW} await wait(3000); return now()", ms=9000) == right


def test_what_the_user_does_after_a_newer_answer_of_the_agent_goes_out_as_the_page_shows_it(
    folder, start, actions, run_page
):
    """The page asks again, and what the user did at 1 to 4 stays against the newer answers. Then the user takes the own
    words out at 1 and 2, and clicks a letter at 3. At 5 the user does nothing at all."""
    ask("answer", folder, "--by", "agent", stdin=ALL_B)
    ask("choose", folder)
    page = build(folder)
    ask("ready", folder)
    hook = start(folder)
    hook.live()
    act = actions(answer=lambda: ask("answer", folder, "--by", "agent", stdin=ALL_B.replace("B", "A")))
    body = f"""{APPLY}{NOW}{act} await wait(2000); own(1, "my own"); press("A", question(2)); own(3, "my own"); own(4, "my own");
      await act("answer"); await wait(3000); own(1, ""); own(2, "x"); own(2, ""); press("B", question(3)); await wait(3000);
      const seen = [now(), shown(apply())]; apply().click(); await wait(3000); return seen"""

    seen, button = run_page(page, body, ms=20_000)

    assert seen == [["own", ""], ["own", ""], ["B", "my own"], ["own", "my own"], ["A", ""]]
    assert button == "Apply: 3 own answers, 2 by the recommendation"
    hook.end(2)
    saved = (folder / "answers.md").read_text()
    assert re.findall(r"^- \d \(\w+\): (.*)", saved, flags=re.MULTILINE) == [
        "B — by the recommendation",
        "A — by the recommendation",
        "B — the user",
        "own words — the user",
        "A — the user",
    ]


def test_a_later_stop_with_the_same_questions_shows_what_the_agent_did_not_see(finished, folder, start, run_page):
    start(folder).live()
    run_page(finished, f"{NOW} await wait(2000); {UNSENT} return 0", ms=9000)
    ask("answer", folder, "--by", "agent", stdin=ALL_B)
    ask("used", folder)
    (folder / "task.md").touch()
    script("step.sh", "done", folder, "build 2", "done")
    show_set(folder, ASKED)

    found = run_page(build(folder), f"{NOW} return now()")

    assert found == [["own", "my own"], ["A", ""], ["A", "my own"], ["own", ""], ["", ""]]


def test_the_page_names_an_answer_that_the_program_did_not_save(finished, folder, start, run_page):
    hook = start(folder)
    hook.live()
    (folder / "questions.md").write_text(ASKED.replace("Now each branch chooses", "Now nobody chooses"))

    text = run_page(finished, f"{APPLY} await wait(2000); apply().click(); await wait(3000); return shown()", ms=9000)

    has(text, "Not accepted: 2.")
    has(hook.end(2), "question 2")


def test_the_page_marks_the_answers_of_the_chat(folder, start, actions, run_page):
    explain(folder, q1A="<p>Four days in a line.</p>", q1B="<p>Three open days.</p>", q3A="<p>One clear day.</p>")
    page = finish(folder)
    start(folder).live()
    act = actions(
        part=lambda: ask("answer", folder, stdin="1: A\n3: until Tuesday\n"),
        rest=lambda: ask("answer", folder, stdin="rest: recommended\n"),
    )
    body = f"""{APPLY}{act} await wait(2000); await act("part"); await wait(3000);
      const part = [1, 2, 3].map(n => [shown(question(n)).includes("This answer is accepted"), all(":disabled", question(n)).length > 0]);
      const says = shown(apply()), texts = [1, 3].map(n => shown(question(n))); await act("rest"); await wait(4000);
      return [part, texts, says, on(), shown().includes("The answers are accepted."), shown().includes("The session is closed")]"""

    part, (first, third), says, on, accepted, closed = run_page(page, body, ms=20_000)

    assert part == [[True, True], [False, False], [True, True]]
    has(first, "This answer is accepted: A\n")
    has(first, "Four days in a line.")
    has_not(first, "Three open days.")
    has(third, "This answer is accepted: My own answer")
    has_not(third, "One clear day.")
    assert says == "Apply: 3 by the recommendation"
    assert (on, accepted, closed) == (False, True, False)


def test_the_page_marks_the_answers_that_it_asks_again(folder, start, run_page):
    """A draft from before the last answer is older than the answer, and a draft from after it is newer."""
    run_page(build(folder), 'press("A", question(1)); press("B", question(4)); return 0')
    ask("answer", folder, stdin="1: B\n2: two shelves\n3: B\nrest: recommended\n4: A\n")
    ask("choose", folder)
    page = build(folder)
    ask("ready", folder)
    hook = start(folder)
    hook.live()
    seen = f"""{APPLY} await wait(2000);
      const seen = () => [1, 2, 3, 4, 5].map(n => all("input[type=radio]", question(n)).findIndex(e => e.checked));
      const now = () => [...seen(), all("textarea", question(2))[0].value, shown(apply())];"""

    first = run_page(page, f"""{seen} const before = now(); press("A", question(3)); return [before, now()]""", ms=9000)
    second = run_page(page, f"""{seen} const before = now(); apply().click(); await wait(3000); return before""", ms=9000)

    says = "Apply: 4 own answers, 1 by the recommendation"
    assert first == [[1, 2, 1, 0, -1, "two shelves", says], [1, 2, 0, 0, -1, "two shelves", says]]
    assert second == first[1]
    hook.end(2)
    saved = (folder / "answers.md").read_text()
    assert re.findall(r"^- \d \(\w+\): (.*)", saved, flags=re.MULTILINE) == [
        "B — the user",
        "own words — the user",
        "A — the user",
        "A — the user",
        "A — by the recommendation",
    ]


OWN = 'two "shelves" \\ </script><img src="x">'


@pytest.mark.parametrize("end", [signal.SIGKILL, signal.SIGTERM], ids=["it tells nothing", "it tells its end"])
@pytest.mark.parametrize("earlier", [False, True], ids=["a new page", "a page that was finished before"])
def test_a_page_that_opens_after_the_end_of_the_session_has_the_saved_answers(folder, start, run_page, earlier, end):
    """The text to copy then gives the same answers to the next session."""
    if earlier:
        ask("choose", folder)
        page = build(folder)
        run_page(page, 'press("A", question(1)); return 0')
        ask("ready", folder)
        hook = start(folder)
        hook.live()
        # the program does not see the moment between the last answer and the choice of the page
        os.kill(hook.pid(), signal.SIGSTOP)
    ask("answer", folder, stdin=f"1: B\n2: {OWN}\n3: B\nrest: recommended\n4: A\n")
    ask("choose", folder)
    if earlier:
        os.kill(hook.pid(), signal.SIGCONT)
        until(lambda: hook.side_file().get("saved"), 3)
    else:
        page = build(folder)
        ask("ready", folder)
        hook = start(folder)
        hook.live()
    before = (folder / "answers.md").read_text()
    os.kill(hook.pid(), end)
    hook.shell.wait(10)

    body = f"""{COPY}{CHOSEN} await wait(3000);
      return [chosen(), all("textarea", question(2))[0].value, all("img").length, copy()]"""
    chosen, own, images, reply = run_page(page, body, ms=9000)

    assert reply == f"/make:task 1: B\n2: {OWN}\n3: B\n4: A\nrest: recommended"
    assert (chosen, own, images) == ([1, 2, 1, 0, -1], OWN, 0)
    ask("answer", folder, stdin=reply.removeprefix("/make:task "), session="s2")
    assert (folder / "answers.md").read_text() == before


OLDER = {
    "nobody opened the page": ("1: B\n2: own old\n3: B\nrest: recommended\n", ""),
    "the page was open": ("1: B\n2: own old\n3: B\nrest: recommended\n", "await wait(2000); return 0"),
    "a choice that did not go out": ("", """await wait(2000); press("B", question(1)); return 0"""),
}


@pytest.mark.parametrize("starts", [False, True], ids=["the answers come first", "the step starts first"])
@pytest.mark.parametrize("wizard, before", OLDER.values(), ids=OLDER)
def test_a_page_of_a_closed_session_does_not_bring_back_older_answers(
    folder, start, run_page, wizard, before, starts
):
    """The next session took newer answers from the chat, and no program starts after them."""
    if wizard:
        ask("answer", folder, stdin=wizard)
    ask("choose", folder)
    page = build(folder)
    ask("ready", folder)
    hook = start(folder)
    hook.live()
    if before:
        run_page(page, before, ms=9000)
    os.kill(hook.pid(), signal.SIGTERM)
    hook.shell.wait(10)
    if starts:
        (folder / "task.md").touch()
        script("step.sh", "started", folder, "build 2")
    ask("answer", folder, stdin="1: A\n2: B\nrest: recommended\n", session="s2")

    body = f"""{COPY} await wait(3000); return [shown(document.querySelector("[role=status]")), copy()]"""
    assert run_page(page, body, ms=9000) == ["The answers are accepted. The agent goes on in the chat.", False]
    assert run_page(page, f"{CHOSEN} return chosen()") == [-1] * 5


def in_the_same_second(end):
    """The program does not see the answers before the session closes."""

    def close(folder, hook):
        pid = hook.pid()
        os.kill(pid, signal.SIGSTOP)
        ask("answer", folder, stdin="1: A\nrest: recommended\n4: A\n")
        os.kill(pid if end == "the program" else hook.shell.pid, signal.SIGTERM if end == "the program" else signal.SIGKILL)
        os.kill(pid, signal.SIGCONT)

    return close


def before_the_deadline(folder, hook):
    """The permission is still open, so the program goes on after the last answer of the page."""
    ask("answer", folder, stdin="1: A\nrest: recommended\n")
    time.sleep(1.5)
    assert hook.runs()
    os.kill(hook.pid(), signal.SIGTERM)


CLOSES = {
    "the program ends in the same second": in_the_same_second("the program"),
    "the session ends in the same second": in_the_same_second("the session"),
    "the session ends before the deadline": before_the_deadline,
}


@pytest.mark.parametrize("stays", [True, False], ids=["an open page", "a page that opens again"])
@pytest.mark.parametrize("close", CLOSES.values(), ids=CLOSES)
def test_a_session_that_closes_after_the_last_answer_leaves_it_accepted(
    folder, tmp_path, start, actions, run_page, close, stays
):
    show_set(folder, GOOD)
    write_options(tmp_path, deadline=time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + 7200)))
    ask("choose", folder)
    page = build(folder)
    ask("ready", folder)
    hook = start(folder)
    hook.live()

    def closes():
        pid = hook.pid()
        close(folder, hook)
        assert until(lambda: subprocess.run(["kill", "-0", str(pid)], stderr=subprocess.DEVNULL).returncode)

    choice, act = """await wait(2000); press("B", question(1));""", actions(closes=closes)
    seen = """await wait(4000); return [shown(document.querySelector("[role=status]")), copy()]"""
    if stays:
        found = run_page(page, f"""{COPY}{act}{choice} await act("closes"); {seen}""", ms=20_000)
    else:
        run_page(page, f"{choice} return 0", ms=9000)
        closes()
        found = run_page(page, f"{COPY}{seen}", ms=9000)

    assert found == ["The answers are accepted. The agent goes on in the chat.", False]


BY_AGENT = "The agent answered the questions that were still open. It goes on in the chat."


@pytest.mark.parametrize("stays", [True, False], ids=["an open page", "a page that opens again"])
@pytest.mark.parametrize("over", [True, False], ids=["after the deadline", "while the program waits"])
def test_the_answers_of_the_agent_leave_the_own_words_of_the_page(folder, tmp_path, start, actions, run_page, over, stays):
    """The user did not send them, so the page must not say that the answers are accepted."""
    ask("choose", folder)
    page = build(folder)
    ask("ready", folder)
    hook = start(folder)
    hook.live()

    def answers():
        if over:
            write_options(tmp_path, deadline=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() + 1)))
            hook.end(2)
        ask("answer", folder, "--by", "agent", stdin="1: B\nrest: recommended\n")

    own = """await wait(2000); type(all("textarea", question(1))[0], "my own"); type(last(), "my note");"""
    line, act = """shown(document.querySelector("[role=status]"))""", actions(answers=answers)
    seen = f"""await wait(4000); const soon = [{line}, copy()]; await wait(125000);
      return [...soon, {line}, copy(), chosen()[0]]"""
    if stays:
        found = run_page(page, f"""{COPY}{CHOSEN}{act}{own} await act("answers"); {seen}""", ms=150_000)
    else:
        run_page(page, f"{own} return 0", ms=9000)
        answers()
        found = run_page(page, f"{COPY}{CHOSEN}{seen}", ms=150_000)

    reply = "/make:task 1: my own\nrest: recommended\ncomment: my note"
    assert found == [BY_AGENT, reply, BY_AGENT, reply, 2]


# the questions with a choice that did not go out. The user then answers question 1 in the chat
UNSENT_AT = {"another one too": ("[1, 3]", "/make:task 3: B\nrest: recommended"), "only that one": ("[1]", False)}


@pytest.mark.parametrize("chosen, reply", UNSENT_AT.values(), ids=UNSENT_AT)
def test_the_text_to_copy_after_the_agent_has_no_older_choice_of_an_answer_of_the_user(
    folder, start, actions, run_page, chosen, reply
):
    ask("choose", folder)
    page = build(folder)
    ask("ready", folder)
    hook = start(folder)
    hook.live()
    act = actions(
        user=lambda: ask("answer", folder, stdin="1: A\n"),
        agent=lambda: ask("answer", folder, "--by", "agent", stdin="rest: recommended\n"),
    )
    body = f"""{COPY}{act} await wait(2000); {chosen}.forEach(n => press("B", question(n))); await act("user");
      await wait(3000); await act("agent"); await wait(4000);
      return [shown(document.querySelector("[role=status]")), copy()]"""

    assert run_page(page, body, ms=20_000) == [BY_AGENT, reply]


REPLIES = {
    "the session closes": ("[2, 3, 4, 5]", 'await act("end");', "2: B\n3: B\n4: B\n5: B"),
    "a press fails": ("[2]", "cut = true; apply().click();", "2: B\nrest: recommended"),
}


@pytest.mark.parametrize("own, then, reply", REPLIES.values(), ids=REPLIES)
def test_the_text_to_copy_has_only_the_questions_that_are_still_open(
    finished, folder, start, actions, run_page, own, then, reply
):
    hook = start(folder)
    hook.live()
    act = actions(chat=lambda: ask("answer", folder, stdin="1: B\n"), end=lambda: end_session(hook))
    body = f"""{APPLY}{COPY}{CUT}{act} cut = false; await wait(2000); press("A", question(1));
      {own}.forEach(n => press("B", question(n))); await act("chat"); await wait(3000); {then}
      await wait(4000); return copy()"""

    assert run_page(finished, body, ms=20_000) == f"/make:task {reply}"


def test_an_answer_of_the_user_after_the_agent_is_accepted(finished, folder, start, actions, run_page):
    """The user pastes the text of the page, and the page then takes no choice."""
    start(folder).live()
    act = actions(
        agent=lambda: ask("answer", folder, "--by", "agent", stdin="rest: recommended\n"),
        user=lambda: ask("answer", folder, stdin="1: B\nrest: recommended\n"),
    )
    body = f"""{COPY}{act} const seen = () => [shown(document.querySelector("[role=status]")), copy(),
        all("fieldset", question(1))[0].disabled];
      await wait(2000); press("B", question(1)); await act("agent"); await wait(3000); const before = seen();
      await act("user"); await wait(3000); return [before, seen()]"""

    assert run_page(finished, body, ms=20_000) == [
        [BY_AGENT, "/make:task 1: B\nrest: recommended", False],
        ["The answers are accepted. The agent goes on in the chat.", False, True],
    ]


# two answers in the chat, and what each question shows when the user then chooses the page again
IN_TURN = {
    "the agent, then the user": ([(ALL_B, *BY_THE_AGENT), ("5: A\n",)], [["B", ""]] * 4 + [["A", ""]]),
    "the agent two times": (
        [("1: B\n", *BY_THE_AGENT), (ALL_B, *BY_THE_AGENT)],
        [["own", "my own"], ["A", ""], ["A", "my own"], ["B", ""], ["B", ""]],
    ),
}


@pytest.mark.parametrize("calls, right", IN_TURN.values(), ids=IN_TURN)
def test_what_did_not_go_out_does_not_come_back_after_the_page_said_accepted(
    finished, folder, start, actions, run_page, calls, right
):
    hook = start(folder)
    first = hook.live()["address"]

    def again():
        hook.end(0)
        ask("choose", folder)
        ask("ready", folder)
        start(folder).live(after=first)

    one, two = (lambda text=text, by=by: ask("answer", folder, *by, stdin=text) for text, *by in calls)
    act = actions(one=one, two=two, again=again)
    body = f"""{NOW}{act} await wait(2000); {UNSENT} await act("one"); await wait(3000); await act("two"); await wait(3000);
      const accepted = shown().includes("The answers are accepted."); await act("again"); await wait(4000);
      return [accepted, now()]"""

    assert run_page(finished, body, ms=20_000) == [len(calls[1]) == 1, right]
    assert run_page(finished, f"{NOW} await wait(3000); return now()", ms=9000) == right


# what the user did before and after the answers of the agent, and the text to copy then
LEFT = {
    "nothing": ("", "", False),
    "a press with no own answer that did not go out": ("apply().click();", "", False),
    "own words that are gone": (f"{MINE} {MINE.replace('my own', '')}", "", False),
    "a comment": ('type(last(), "a note");', "", "/make:task rest: recommended\ncomment: a note"),
    "a choice after the agent": ("", 'press("B", question(1));', "/make:task 1: B\nrest: recommended"),
}


@pytest.mark.parametrize("before, after, reply", LEFT.values(), ids=LEFT)
def test_after_the_agent_a_text_to_copy_comes_only_with_an_answer_of_the_user(
    finished, folder, start, actions, run_page, before, after, reply
):
    """The recommendation takes the place of no answer of the agent, so a text with nothing else would change nothing."""
    start(folder).live()
    act = actions(agent=lambda: ask("answer", folder, "--by", "agent", stdin="1: A\nrest: recommended\n"))
    body = f"""{APPLY}{COPY}{CUT}{act} await wait(2000); {before} await wait(1000); await act("agent"); await wait(4000);
      {after} return [shown(document.querySelector("[role=status]")).endsWith("{BY_AGENT}"), copy()]"""

    assert run_page(finished, body, ms=20_000) == [True, reply]


def test_a_choice_after_the_saved_answer_holds_after_the_end_of_the_session(folder, start, run_page):
    ask("answer", folder, stdin="1: B\n3: B\nrest: recommended\n")
    ask("choose", folder)
    page = build(folder)
    ask("ready", folder)
    hook = start(folder)
    hook.live()
    run_page(page, """await wait(2000); press("A", question(3)); return 0""", ms=9000)
    os.kill(hook.pid(), signal.SIGTERM)
    hook.shell.wait(10)

    reply = run_page(page, f"{COPY} await wait(3000); return copy()", ms=9000)

    assert reply == "/make:task 1: B\n3: A\nrest: recommended"


PAGES = {"this page": (0, 1), "an earlier page": (-1, -1), "a later page": (1, -1)}


@pytest.mark.parametrize("later, choice", PAGES.values(), ids=PAGES)
def test_the_side_file_gives_its_answers_only_to_its_own_page(folder, actions, run_page, later, choice):
    page = build(folder)
    version = json.loads((folder / "asking/parts.json").read_text())["version"] + later

    def tell(**words):
        data = {"state": "closed", "version": str(version), "at": 0, **words}
        (folder / "questions.live.js").write_text(f"makeLive({json.dumps(data)});\n")

    tell()
    act = actions(save=lambda: tell(saved={"1": {"choice": "B", "own": ""}}))
    # the mark says that the page did its one reload for this version already
    body = f"""sessionStorage.setItem(draft.key("reloaded"), "{version}"); {CHOSEN}{act} await wait(2000);
      const before = chosen()[0]; await act("save"); await wait(3000); return [before, chosen()[0]]"""

    assert run_page(page, body, ms=9000) == [-1, choice]


def test_each_new_answer_of_the_agent_shows_when_the_user_took_the_own_words_out(folder, actions, run_page):
    page = build(folder)
    version = json.loads((folder / "asking/parts.json").read_text())["version"]

    def tell(letter):
        saved = {"1": {"choice": letter, "own": "", "agent": True}}
        data = {"state": "closed", "version": str(version), "at": 0, "saved": saved}
        (folder / "questions.live.js").write_text(f"makeLive({json.dumps(data)});\n")

    act = actions(first=lambda: tell("B"), second=lambda: tell("A"))
    body = f"""{CHOSEN}{act} const seen = []; {MINE} {MINE.replace("my own", "")}
      for (const name of ["first", "second"]) {{ await act(name); await wait(3000); seen.push(chosen()[0]) }} return seen"""

    assert run_page(page, body, ms=9000) == [1, 0]


def test_the_program_that_runs_knows_the_saved_answers_better_than_its_file(finished, folder, start, run_page):
    hook = start(folder)
    data = {**hook.live(), "saved": {"1": {"choice": "B", "own": ""}}}
    (folder / "questions.live.js").write_text(f"makeLive({json.dumps(data)});\n")

    found = run_page(finished, f"{APPLY}{CHOSEN} await wait(3000); return [on(), chosen()[0]]", ms=9000)

    assert found == [True, -1]


def test_a_request_to_explain_goes_to_the_program(finished, folder, start, run_page):
    hook = start(folder)
    hook.live()
    field = 'find("input[type=text]", "", question(2)).value'
    body = f"""{APPLY} await wait(2000); press("B", question(2)); type(find("input[type=text]", "", question(2)), "what is a shelf?");
      press("Explain in another way", question(2)); const seen = [];
      for (const ms of [5000, 100000, 20000]) {{
        await wait(ms); seen.push([shown().includes("prepares another explanation"), shown().includes("The session is closed")]) }}
      return [...seen, on(), all("input", question(2))[1].checked, {field}]"""

    found = run_page(finished, body, ms=140_000)

    assert found == [[True, False], [True, False], [False, True], False, True, ""]
    assert run_page(finished, f"return {field}") == ""
    has(hook.end(2), "what is a shelf?")
    assert (folder / "asking/explain").read_text() == "question 2\nwhat is a shelf?\n"


CUT = """const real = fetch; let cut = true;
  window.fetch = (url, options) => cut && options?.method ? Promise.reject(new TypeError()) : real(url, options);"""
# the program refuses a text that no file can hold
FAILS = {"no connection": (CUT, "a note"), "a refusal": ("", "\\ud800")}
COPY = """const copy = () => { const field = all("textarea[readonly]")[0]; return field.checkVisibility() && field.value };
"""


@pytest.mark.parametrize("before, words", FAILS.values(), ids=FAILS)
def test_the_page_says_when_the_answers_did_not_go_out(finished, folder, start, run_page, before, words):
    start(folder).live()
    body = f"""{APPLY}{COPY}{before} await wait(2000); press("A", question(1)); type(last(), "{words}"); apply().click();
      await wait(3000); return [shown(), copy(), on(), all("input", question(1))[0].checked]"""

    text, reply, on, chosen = run_page(finished, body, ms=9000)

    has(text, "The answers did not go out.")
    has_not(text, "The session is closed")
    assert reply.startswith("/make:task 1: A\nrest: recommended\ncomment: ")
    assert on
    assert chosen
    assert not (folder / "answers.md").exists()


@pytest.mark.parametrize("before, words", FAILS.values(), ids=FAILS)
def test_the_page_says_when_a_request_to_explain_did_not_go_out(finished, folder, start, run_page, before, words):
    start(folder).live()
    body = f"""{APPLY}{COPY}{before} await wait(2000); const field = find("input[type=text]", "", question(2));
      type(field, "{words}"); press("Explain in another way", question(2)); await wait(3000);
      return [shown(), copy(), find("button", "Explain", question(2)).disabled, field.value === "{words}"]"""

    text, reply, off, kept = run_page(finished, body, ms=9000)

    has(text, "The request to explain did not go out.")
    has_not(text, "The answers did not go out.")
    assert reply is False
    assert not off
    assert kept
    assert not (folder / "asking/explain").exists()


NEXT = ASKED.replace("Now each branch chooses", "Now nobody chooses")
SENT = {
    "it went out": (ASKED, "", ""),
    "it went out and an answer was not saved": (NEXT, "", ""),
    "it did not go out": (ASKED, CUT, "a note"),
}


@pytest.mark.parametrize("text, before, left", SENT.values(), ids=SENT)
def test_the_next_page_of_a_step_has_only_a_comment_that_did_not_go_out(
    finished, folder, start, run_page, text, before, left
):
    start(folder).live()
    (folder / "questions.md").write_text(text)
    run_page(finished, f"""{APPLY}{before} await wait(2000); type(last(), "a note"); apply().click();
      await wait(3000); return 0""", ms=9000)

    show_set(folder, NEXT)

    assert run_page(build(folder), "return last().value") == left


LATE = {
    "the answers": ("apply().click()", "The answers did not go out."),
    "a request to explain": ('press("Explain in another way", question(2))', "The request to explain did not go out."),
}


@pytest.mark.parametrize("click, says", LATE.values(), ids=LATE)
def test_a_press_just_after_the_end_of_the_session(finished, folder, start, actions, run_page, click, says):
    hook = start(folder)
    hook.live()
    act = actions(kill=lambda: end_session(hook, signal.SIGKILL))
    body = f"""{APPLY}{COPY}{act} await wait(2000); await act("kill"); {click}; await wait(5000);
      return [shown(document.querySelector("[role=status]")), copy()]"""

    found = run_page(finished, body, ms=20_000)

    assert found == [f"{says} The session is closed. Run /make:task", "/make:task rest: recommended"]


ENDS = {
    "a press that goes out": ('cut = false; press("Explain in another way", question(2))', "The agent prepares"),
    "the answers in the chat": ('await act("chat")', "The answers are accepted."),
}


@pytest.mark.parametrize("then, says", ENDS.values(), ids=ENDS)
def test_the_line_of_a_failed_press_goes_away(finished, folder, start, actions, run_page, then, says):
    start(folder).live()
    act = actions(chat=lambda: ask("answer", folder, stdin="rest: recommended\n"))
    body = f"""{APPLY}{COPY}{act}{CUT} await wait(2000); apply().click(); await wait(2000); const first = shown();
      {then}; await wait(4000); return [first, shown(), copy()]"""

    first, later, reply = run_page(finished, body, ms=20_000)

    has(first, "The answers did not go out.")
    has(later, says)
    has_not(later, "did not go out")
    assert reply is False


EXPLAIN = 'press("Explain in another way", question(2));'
NOT_SENT = {"answers": "The answers did not go out.", "explain": "The request to explain did not go out."}
# the press that fails, who answers then, and the line and the text to copy after that
FAILED_FIRST = {
    "own answers, then the agent": (
        'press("A", question(1)); apply().click();',
        BY_THE_AGENT,
        [f"{NOT_SENT['answers']} {BY_AGENT}", "/make:task 1: A\nrest: recommended"],
    ),
    "no own answer, then the agent": ("apply().click();", BY_THE_AGENT, [f"{NOT_SENT['answers']} {BY_AGENT}", False]),
    "a request and an own answer, then the agent": (
        f'press("A", question(1)); {EXPLAIN}',
        BY_THE_AGENT,
        [f"{NOT_SENT['explain']} {BY_AGENT}", "/make:task 1: A\nrest: recommended"],
    ),
    "a request, then the agent": (EXPLAIN, BY_THE_AGENT, [f"{NOT_SENT['explain']} {BY_AGENT}", False]),
    "a request, then the user": (EXPLAIN, (), ["The answers are accepted. The agent goes on in the chat.", False]),
}


@pytest.mark.parametrize("press, by, right", FAILED_FIRST.values(), ids=FAILED_FIRST)
def test_the_line_of_a_failed_press_stays_after_the_answers_of_the_agent(
    finished, folder, start, actions, run_page, press, by, right
):
    """Without it the user thinks that the own answers count."""
    start(folder).live()
    act = actions(answer=lambda: ask("answer", folder, *by, stdin="rest: recommended\n"))
    body = f"""{APPLY}{COPY}{act}{CUT} await wait(2000); {press} await wait(2000); await act("answer"); await wait(4000);
      return [shown(document.querySelector("[role=status]")), copy()]"""

    assert run_page(finished, body, ms=20_000) == right


# the state of each button to explain: one for the page, and one at each question
CAN_ASK = """const canAsk = () => all("button").filter(e => shown(e) === "Explain in another way").map(e => !e.disabled);
"""


def test_the_page_takes_answers_while_the_program_waits_for_an_explanation(finished, folder, start, run_page):
    """A second request would take the place of the first one."""
    write_mark(folder, "explain", "the page\n")
    start(folder).live()

    on, can_ask, text = run_page(
        finished, f"{APPLY}{CAN_ASK} await wait(3000); return [on(), canAsk(), shown()]", ms=9000
    )

    assert on
    assert can_ask == [False] * 6
    has(text, "prepares another explanation")


def test_a_second_press_to_explain_sends_no_second_request(finished, folder, start, run_page):
    hook = start(folder)
    hook.live()
    body = """await wait(2000); type(find("input[type=text]", "", question(2)), "what is a shelf?");
      press("Explain in another way", question(2)); press("Explain in another way", question(3)); await wait(4000);
      return shown(document.querySelector("[role=status]"))"""

    line = run_page(finished, body, ms=9000)

    assert line.startswith("The agent prepares another explanation.")
    hook.end(2)
    assert (folder / "asking/explain").read_text() == "question 2\nwhat is a shelf?\n"


@pytest.mark.parametrize("closes", [True, False], ids=["the session closed", "each question has an answer"])
def test_the_buttons_to_explain_are_off_when_nothing_waits(finished, folder, start, actions, run_page, closes):
    hook = start(folder)
    hook.live()

    def answers():
        # the agent adds a question, so the program goes on after the last answer of this page
        with open(folder / "questions.md", "a") as file:
            file.write(QUESTION_5.replace("## 5.", "\n## 7."))
        ask("answer", folder, stdin="1: A\n2: A\n3: A\n4: A\n5: A\n")

    act = actions(then=(lambda: end_session(hook)) if closes else answers)
    body = f"""{CAN_ASK}{act} await wait(2000); const before = canAsk(); await act("then"); await wait(3000);
      return [before, canAsk()]"""

    assert run_page(finished, body, ms=9000) == [[True] * 6, [False] * 6]
    assert hook.runs() != closes


def test_a_new_version_reloads_the_page_of_the_program_one_time(finished, folder, start, actions, open_page):
    hook = start(folder)
    hook.live()
    old = finished.read_text()
    build(folder)
    ask("ready", folder)
    newest = (folder / "asking/page").read_text().strip()
    # the copy that the test opens keeps the old version, so a page with no guard would reload again and again
    finished.write_text(old)
    assert until(lambda: str(hook.side_file()["version"]) == newest)
    loads = []

    open_page(finished, f"{actions(load=lambda: loads.append(1))} act('load')")

    assert until(lambda: len(loads) == 2, 20)
    time.sleep(3)
    assert len(loads) == 2


@pytest.mark.parametrize("where", ["T-7", "show/booking"], ids=["a task", "no task"])
def test_only_a_file_in_the_workspace_is_a_link(tmp_path, where, run_page):
    folder = tmp_path / "context" / where
    (tmp_path / "api").mkdir()
    (tmp_path / "shelf.py").mkdir()
    for name in ("cart.py", "api/rates.py"):
        (tmp_path / name).touch()
    links = ["cart.py:1", "cart.py:12", "api/rates.py:6", f"{tmp_path}/cart.py:7"]
    others = ["rates.py:6", "old/cart.py:12", "gone.py:3", "shelf.py:1", f"{'long' * 99}.py:1"]
    named = ", ".join([*others, *links])
    show_set(folder, changed("(cart.py:12)", f"({named})", ASKED))
    explain(folder)

    found, text = run_page(build(folder), "return [all('.reference').map(link => link.textContent), shown(question(3))]")

    assert found == links
    has(text, f"({named})")


def test_a_part_and_the_example_of_an_answer_have_links(folder, start, run_page):
    """The page draws each example at its start, and shows it only after the choice."""
    counts = {"q1A": "<p>cart.py:12 counts four days.</p>", "q1B": "<p>cart.py:12 counts three days.</p>"}
    explain(folder, change="<p>The rule of cart.py:12 changes.</p>", **counts)
    page = finish(folder)
    start(folder).live()
    body = """const links = () => all(".example .reference", question(1)).map(e => [shown(e), e.disabled]);
      await wait(2000); const recommended = links(); press("A", question(1));
      return [recommended, links(), shown(question(1).querySelector(".example")), all(".reference").map(e => shown(e))]"""

    recommended, chosen, example, each = run_page(page, body, ms=9000)

    assert recommended == chosen == [["cart.py:12", False]]
    assert each == ["cart.py:12"] * 3
    has(example, "cart.py:12 counts four days.")


def test_a_link_to_a_file_that_went_away_becomes_text(finished, folder, tmp_path, start, code, run_page):
    start(folder).live()
    (tmp_path / "cart.py").unlink()
    body = """const links = () => all(".reference", question(3)).length; await wait(2000); const before = links();
      find("button", "cart.py:12", question(3)).click(); await wait(1000);
      return [before, links(), shown(question(3)).includes("(cart.py:12)")]"""

    assert run_page(finished, body, ms=9000) == [1, 0, True]

    assert code[1]() == []


def test_a_reference_is_off_with_no_code_command(finished, folder, tmp_path, start, run_page):
    hook = start(folder, PATH=str(links_to(tmp_path / "programs", "python3")))
    hook.live()

    body = f"""{APPLY} await wait(2000); return [on(), find("button", "cart.py:12", question(3)).disabled]"""

    assert run_page(finished, body, ms=9000) == [True, True]
    assert not hook.state()["code"]
    assert hook.post("open", {"reference": "cart.py:12"})[0] == 404


def test_a_reference_opens_with_the_program(finished, folder, tmp_path, start, code, run_page):
    body = """const link = () => find("button", "cart.py:12", question(3)); const first = link().disabled;
      await wait(2000); link().click(); await wait(1000); return [first, link().disabled]"""
    assert run_page(finished, body, ms=9000) == [True, True]
    start(folder).live()

    assert run_page(finished, body, ms=9000) == [True, False]

    assert until(code[1]) == [f"-r -g {tmp_path}/cart.py:12"]
