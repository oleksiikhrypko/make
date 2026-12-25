import os
import stat
import time
from pathlib import Path

import pytest

from helpers import BROWSER, LATIN, SHOWN, TASK_LINE, USER_FOLDER, has, links_to, programs, script, settings_with

BOTH = (TASK_LINE, SHOWN)
MARKDOWN = '"*.md": "vscode.markdown.preview.editor"'
COMMENTS = f"""// my settings
{{
    /* the viewers,
       with a brace {{ */
    "workbench.editorAssociations": {{ // see "the team page"
        // {SHOWN},
        {TASK_LINE},
        {MARKDOWN}, // notes
    }},
}}
"""
MISSING = {
    "one line": (settings_with(f"{MARKDOWN},", TASK_LINE), [SHOWN]),
    "both lines": (settings_with(MARKDOWN), BOTH),
    "comments and trailing commas": (COMMENTS, [SHOWN]),
    "slashes in a string": (settings_with(TASK_LINE, before='"http.proxy": "http://a/*b", "x": "\\"{//",'), [SHOWN]),
    "an empty block": (settings_with(), BOTH),
    "a block in one line": (f'{{"workbench.editorAssociations": {{{MARKDOWN}}}}}', BOTH),
    "an empty block in one line": ('{"workbench.editorAssociations": {}}', BOTH),
    "no block": ('{\n  "editor.fontSize": 13\n}\n', BOTH),
    "the block in a comment": ('{\n\t// "workbench.editorAssociations": {}\n\t"a": 1,\n}', BOTH),
    "no settings": ("{}", BOTH),
    "an empty file": ("", BOTH),
    "only a comment": ("// nothing yet", BOTH),
    "lines of Windows": (settings_with(MARKDOWN).replace("\n", "\r\n"), BOTH),
    "a byte order mark": ("\ufeff" + settings_with(MARKDOWN), BOTH),
    "letters that are not ASCII": (settings_with(MARKDOWN, before='"window.title": "Книга – 📚",'), BOTH),
    "a general rule for another viewer": (settings_with('"*.html": "default"'), BOTH),
    "a rule for another folder": (settings_with(f'"**/docs/**/*.html": "{BROWSER}"'), BOTH),
    "a rule that starts at the root": (settings_with(f'"/**/*.html": "{BROWSER}"'), BOTH),
    "a class that is no pattern": (settings_with(f'"**/[z-a]/*.html": "{BROWSER}"'), BOTH),
    "a class with no letter": (settings_with(f'"*.[!]": "{BROWSER}"'), BOTH),
    "a brace with no end": (settings_with(f'"**/{{context/**": "{BROWSER}"'), BOTH),
}
# the text of the settings, and what is wrong in it
BROKEN = {
    "a broken file": (
        '{\n    "editor.fontSize": 13\n    "files.eol": "\\n"\n}\n',
        "Expecting ',' delimiter: line 3 column 5 (char 32)",
    ),
    "a broken file with a long comment": (
        '{\n    /* the size,\n       and the end */\n    "editor.fontSize": 13\n    "files.eol": "\\n"\n}\n',
        "Expecting ',' delimiter: line 5 column 5 (char 71)",
    ),
    "a comment with no end": ("{} /* open", "Extra data: line 1 column 4 (char 3)"),
    "a list": ("[]", "not the form of the settings"),
    "the block of old versions": (
        '{"workbench.editorAssociations": [{"viewType": "default", "filenamePattern": "*.md"}]}',
        "not the form of the settings",
    ),
}
TWO_BLOCKS = f'{{\n    "workbench.editorAssociations": {{}},\n    "workbench.editorAssociations": {{{MARKDOWN}}}\n}}\n'


class VSCode:
    """A home with the settings of VS Code, and a stub of code that tells its version."""

    def __init__(self, folder):
        self.home = folder / "home"
        self.settings = self.home / USER_FOLDER / "settings.json"
        self.settings.parent.mkdir(parents=True)
        self.data = folder / "data"
        self.stub = folder / "stub"
        self.env = {"HOME": str(self.home), "VSCODE_PID": "1", "TERM_PROGRAM": None}
        self.env.update(programs(self.stub, code='cat "${0%/*}/version"'))
        self.version("1.151.1")

    def version(self, number):
        (self.stub / "version").write_text(f"{number}\n5333c1dd\narm64\n")

    def write(self, text):
        self.settings.write_bytes(text.encode())

    def read(self):
        return self.settings.read_bytes().decode()

    def run(self, verb, *args, code=0, **env):
        return script("vscode.sh", verb, *args, env={**self.env, **env}, code=code).stdout

    def check(self, **env):
        return self.run("check", self.data, **env)


@pytest.fixture
def vscode(tmp_path):
    return VSCode(tmp_path)


def missing(lines):
    return f"missing: {', '.join(lines)}\n"


@pytest.mark.parametrize(
    "text",
    [
        settings_with(f"{TASK_LINE},", SHOWN),
        COMMENTS.replace("// " + SHOWN, SHOWN),
        settings_with(f'"*.html": "{BROWSER}"'),
        settings_with(f'"*.{{HTM,HTML}}": "{BROWSER}"'),
        settings_with(f'"**/context/**": "{BROWSER}",', '"*.html": "default"'),
        settings_with(f'"**/[a-c]ontext/**/*.ht?l": "{BROWSER}"'),
        settings_with('"**/[z-a]/*.html": "default",', f"{TASK_LINE},", SHOWN),
    ],
    ids=[
        "both lines",
        "comments",
        "*.html",
        "a list of endings",
        "the longest rule",
        "a class and a question mark",
        "a rule that is no pattern",
    ],
)
def test_check_finds_the_browser(vscode, text):
    vscode.write(text)

    assert vscode.check() == "ok\n"


@pytest.mark.parametrize("text, lines", MISSING.values(), ids=MISSING)
def test_check_reads_the_settings(vscode, text, lines):
    vscode.write(text)

    assert vscode.check() == missing(lines)


def test_check_with_no_settings_file(vscode):
    assert vscode.check() == missing(BOTH)


@pytest.mark.parametrize("text, why", BROKEN.values(), ids=BROKEN)
def test_check_names_a_file_that_it_cannot_read(vscode, text, why):
    vscode.write(text)

    assert vscode.check() == f"not checked: make cannot read {vscode.settings}: {why}\n"


def test_check_names_settings_that_are_no_file(vscode):
    vscode.settings.mkdir()

    assert vscode.check() == f"not checked: make cannot read {vscode.settings}: Is a directory\n"


@pytest.mark.parametrize("rule", ["**/context/*/questions.html", "**/{context,contexts,folder}/*/questions.html"])
def test_check_leaves_the_viewer_that_the_user_chose(vscode, rule):
    vscode.write(settings_with(f'"{rule}": "default",', SHOWN))

    assert vscode.check() == f'not checked: the settings have another viewer: "{rule}": "default"\n'


def test_check_names_a_folder_in_another_locale(vscode, tmp_path):
    has(vscode.check(HOME=f"{tmp_path}/книги", **LATIN), f"not checked: no folder {tmp_path}/книги/")


@pytest.mark.parametrize(
    "version, expected",
    [
        ("1.133.4", "not checked: VS Code 1.133.4 is older than 1.134\n"),
        ("1.134.0", missing(BOTH)),
        ("2.0.0", missing(BOTH)),
        ("an error", "not checked: code --version gives no version\n"),
    ],
)
def test_check_asks_for_the_version(vscode, version, expected):
    vscode.version(version)

    assert vscode.check() == expected


def test_check_does_not_wait_for_a_code_that_hangs(vscode):
    hangs = programs(vscode.home / "hangs", code="sleep 25; echo 1.151.1")
    start = time.monotonic()

    assert vscode.check(**hangs) == "not checked: code --version gives no version\n"

    assert time.monotonic() - start < 20


def test_check_with_a_code_that_does_not_start(vscode, tmp_path):
    path = links_to(tmp_path / "programs", "python3", "dirname")
    (path / "code").write_bytes(b"\x7fELF of another computer")
    (path / "code").chmod(0o755)

    assert vscode.check(PATH=str(path)) == "not checked: code --version gives no version\n"


def test_check_in_the_terminal_of_vscode(vscode):
    assert vscode.check(VSCODE_PID=None, TERM_PROGRAM="vscode") == missing(BOTH)


@pytest.mark.parametrize("terminal", [None, "iTerm.app"])
def test_check_outside_vscode(vscode, terminal):
    assert vscode.check(VSCODE_PID=None, TERM_PROGRAM=terminal) == "not checked: this session is not in VS Code\n"


def test_check_with_no_code(vscode, tmp_path):
    path = links_to(tmp_path / "programs", "python3", "dirname")

    assert vscode.check(PATH=str(path)) == "not checked: no code command\n"


def test_check_with_no_python(vscode, tmp_path):
    path = links_to(tmp_path / "programs", "dirname")

    assert vscode.check(PATH=str(path)) == "not checked: no python3\n"


def test_check_with_no_settings_folder(vscode):
    vscode.settings.parent.rmdir()

    assert vscode.check() == f"not checked: no folder {vscode.settings.parent}\n"


def test_check_knows_a_kept_no(vscode):
    vscode.run("no", vscode.data)

    assert vscode.check() == "no: kept\n"
    assert not vscode.settings.exists()


@pytest.mark.parametrize("text, lines", MISSING.values(), ids=MISSING)
def test_add_changes_only_the_missing_lines(vscode, text, lines):
    vscode.write(text)

    assert vscode.run("add") == f"added: {', '.join(lines)}\n"

    changed = vscode.read()
    start = next((at for at, letter in enumerate(text) if changed[at] != letter), len(text))
    end = start + len(changed) - len(text)
    assert changed[:start] + changed[end:] == text
    for line in BOTH:
        assert changed.count(line) == text.count(line) + (line in lines)
    assert vscode.check() == "ok\n"


BLOCK = f'  "workbench.editorAssociations": {{\n    {TASK_LINE},\n    {SHOWN}\n  }},\n'
FORMS = {
    "a line in the block": (settings_with(MARKDOWN), settings_with(f"{TASK_LINE},", f"{SHOWN},", MARKDOWN)),
    "an empty block": (settings_with(), settings_with(f"{TASK_LINE},", SHOWN)),
    "no block": ('{\n  "editor.fontSize": 13\n}\n', f'{{\n{BLOCK}  "editor.fontSize": 13\n}}\n'),
}


@pytest.mark.parametrize("end", ["\n", "\r\n"], ids=["lines of Unix", "lines of Windows"])
@pytest.mark.parametrize("before, after", FORMS.values(), ids=FORMS)
def test_add_keeps_the_form_of_the_file(vscode, before, after, end):
    vscode.write(before.replace("\n", end))

    vscode.run("add")

    assert vscode.read() == after.replace("\n", end)


def test_add_with_no_file(vscode):
    vscode.run("add")

    assert vscode.check() == "ok\n"


def test_add_changes_nothing_when_the_lines_are_there(vscode):
    vscode.write(settings_with(f"{TASK_LINE},", SHOWN))

    assert vscode.run("add") == "ok\n"

    assert vscode.read() == settings_with(f"{TASK_LINE},", SHOWN)


@pytest.mark.parametrize("mode", [0o600, 0o644], ids=oct)
def test_add_writes_through_a_link(vscode, tmp_path, mode):
    real = tmp_path / "dotfiles.json"
    real.write_text(settings_with(MARKDOWN))
    real.chmod(mode)
    vscode.settings.symlink_to(real)

    vscode.run("add")

    assert vscode.settings.readlink() == Path(real)
    has(real.read_text(), TASK_LINE)
    assert stat.S_IMODE(real.stat().st_mode) == mode


FAILED = "FAILED, the file did not change: "
UNSAFE = {**BROKEN, "the block two times": (TWO_BLOCKS, "no safe place")}


@pytest.mark.parametrize("text, why", UNSAFE.values(), ids=UNSAFE)
def test_add_leaves_a_file_that_it_cannot_read(vscode, text, why):
    vscode.write(text)

    out = vscode.run("add", code=1)

    assert out.startswith(FAILED)
    has(out, why)
    assert vscode.read() == text
    assert os.listdir(vscode.settings.parent) == ["settings.json"]


def test_add_in_a_folder_that_it_cannot_change(vscode):
    vscode.write("{}")
    folder = vscode.settings.parent
    folder.chmod(0o555)
    try:
        out = vscode.run("add", code=1)
    finally:
        folder.chmod(0o755)

    assert out.startswith(FAILED)
    assert vscode.read() == "{}"


@pytest.mark.parametrize("change", [Path.mkdir, lambda path: path.parent.rmdir()], ids=["a folder", "no place for it"])
def test_add_with_no_file_that_it_can_write(vscode, change):
    change(vscode.settings)

    assert vscode.run("add", code=1).startswith(FAILED)
