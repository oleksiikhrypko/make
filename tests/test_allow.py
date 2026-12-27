import json
import os
import re
import shutil
import stat
from pathlib import Path

import pytest

from helpers import SCRIPTS, has, links_to, script

BROKEN = {
    "a trailing comma": ('{\n  "model": "opus",\n}\n', "Illegal trailing comma|Expecting property name"),
    "a comment": ('{\n  // mine\n  "model": "opus"\n}\n', "Expecting property name"),
    "a list": ("[]", "not the form of the settings"),
    "permissions that are no object": ('{"permissions": []}', "not the form of the settings"),
    "allow that is no list": ('{"permissions": {"allow": "Read"}}', "not the form of the settings"),
}
FAILED = "FAILED, the file did not change: "


class Claude:
    """A home with the settings of Claude Code, and the scripts of make in its plugin cache."""

    def __init__(self, folder):
        self.folder = folder
        self.home = folder / "home"
        self.settings = self.home / ".claude/settings.json"
        self.settings.parent.mkdir(parents=True)
        self.data = folder / "data"
        self.env = {"HOME": str(self.home), "CLAUDE_CONFIG_DIR": None}
        make = folder / "plugins/cache/ai/make"
        self.scripts = make / "9.9.9/scripts"
        shutil.copytree(SCRIPTS, self.scripts)
        self.lines = [f"Bash({make}/*/scripts/*)", f"Read(/{make}/**)"]

    def write(self, text):
        self.settings.write_bytes(text.encode())

    def read(self):
        return self.settings.read_bytes().decode()

    def run(self, verb, *args, code=0, **env):
        return script(self.scripts / "allow.sh", verb, *args, env={**self.env, **env}, code=code).stdout

    def check(self, **env):
        return self.run("check", self.data, **env)

    def allowed(self):
        return json.loads(self.read())["permissions"]["allow"]


@pytest.fixture
def claude(tmp_path):
    return Claude(tmp_path)


def words(lines):
    return ", ".join(json.dumps(line) for line in lines)


def settings(mode="default", allow=(), **others):
    return json.dumps({**others, "permissions": {"defaultMode": mode, "allow": list(allow)}}, indent=2)


@pytest.mark.parametrize("others", [{}, {"disableAutoMode": "disable"}], ids=["the auto mode is on", "the auto mode is off"])
@pytest.mark.parametrize("mode", ["default", "manual", "acceptEdits"])
def test_check_names_the_two_lines(claude, mode, others):
    claude.write(settings(mode, ["Read(~/notes/**)"], **others))

    assert claude.check() == f"missing: {words(claude.lines)}\n"


@pytest.mark.parametrize("there, other", [(0, 1), (1, 0)])
def test_check_names_only_the_line_that_is_missing(claude, there, other):
    claude.write(settings(allow=[claude.lines[there]]))

    assert claude.check() == f"missing: {words([claude.lines[other]])}\n"


@pytest.mark.parametrize("mode", ["default", "auto"])
def test_check_finds_both_lines(claude, mode):
    claude.write(settings(mode, claude.lines))

    assert claude.check() == "ok\n"


@pytest.mark.parametrize(
    "text, why",
    [
        (settings("auto"), "the default mode is auto"),
        (settings("plan"), "the default mode is plan"),
        (settings("dontAsk"), "the default mode is dontAsk"),
        (settings("bypassPermissions"), "the default mode is bypassPermissions"),
        ('{"permissions": {"allow": []}}', "the settings have no default mode"),
        ('{"model": "opus"}', "the settings have no default mode"),
        ("", "the settings have no default mode"),
        (None, "the settings have no default mode"),
    ],
    ids=["auto", "plan", "dontAsk", "bypassPermissions", "no mode", "no permissions", "an empty file", "no file"],
)
def test_check_offers_nothing_in_another_mode(claude, text, why):
    if text is not None:
        claude.write(text)

    assert claude.check() == f"not checked: {why}\n"


@pytest.mark.parametrize(
    "text",
    [
        '{"disableAutoMode": "disable"}',
        '{"permissions": {"disableAutoMode": "disable"}}',
        '{"disableAutoMode": "disable", "permissions": {"defaultMode": "auto"}}',
    ],
    ids=["at the top", "in permissions", "with the mode auto"],
)
def test_check_knows_that_the_auto_mode_is_off(claude, text):
    claude.write(text)

    assert claude.check() == f"missing: {words(claude.lines)}\n"


@pytest.mark.parametrize("mode", ["plan", "dontAsk", "bypassPermissions"])
def test_check_leaves_another_mode_when_the_auto_mode_is_off(claude, mode):
    claude.write(settings(mode, disableAutoMode="disable"))

    assert claude.check() == f"not checked: the default mode is {mode}\n"


def test_check_knows_a_kept_no(claude):
    claude.write(settings())
    claude.run("no", claude.data)

    assert claude.check() == "no: kept\n"
    assert claude.read() == settings()


@pytest.mark.parametrize("text, why", BROKEN.values(), ids=BROKEN)
def test_check_names_a_broken_file_and_the_lines(claude, text, why):
    claude.write(text)

    out = claude.check()

    assert out.startswith(f"broken: make cannot read {claude.settings}: ")
    assert re.search(why, out), out
    assert out.endswith(f"; the lines: {words(claude.lines)}\n")
    assert claude.read() == text


def test_check_names_settings_that_are_no_file(claude):
    claude.settings.mkdir()

    assert claude.check() == f"not checked: make cannot read {claude.settings}: Is a directory\n"


def test_check_reads_the_folder_of_another_configuration(claude, tmp_path):
    other = tmp_path / "work"
    other.mkdir()
    (other / "settings.json").write_text(settings())

    assert claude.check(CLAUDE_CONFIG_DIR=str(other)) == f"missing: {words(claude.lines)}\n"


def test_check_outside_the_plugin_cache(claude, tmp_path):
    claude.write(settings())
    claude.scripts = tmp_path / "work/plugins/make/scripts"
    shutil.copytree(SCRIPTS, claude.scripts)

    why = f"make runs from {claude.scripts.parent}, not from the plugin cache"
    assert claude.check() == f"not checked: {why}\n"
    has(claude.run("add", code=1), FAILED + why)
    assert claude.read() == settings()


def test_check_shows_a_folder_with_letters_that_are_not_ascii(tmp_path):
    claude = Claude(tmp_path / "книги")
    claude.write(settings())

    has(claude.check(), "/книги/plugins/cache/ai/make/")


def test_the_lines_have_the_path_that_the_commands_have(claude, tmp_path):
    claude.write(settings())
    (tmp_path / "link").symlink_to(tmp_path / "plugins")
    claude.scripts = tmp_path / "link/cache/ai/make/9.9.9/scripts"

    has(claude.check(), f'"Bash({tmp_path}/link/cache/ai/make/*/scripts/*)"')


def test_check_with_no_python(claude, tmp_path):
    path = links_to(tmp_path / "programs", "dirname")

    assert claude.check(PATH=str(path)) == "not checked: no python3\n"


TEXTS = {
    "an empty object": "{}",
    "no permissions": '{\n  "model": "opus",\n  "env": {}\n}\n',
    "no permissions in one line": '{"model": "opus"}',
    "no allow": '{\n  "permissions": {\n    "defaultMode": "default"\n  }\n}\n',
    "an empty permissions": '{\n  "permissions": {}\n}\n',
    "an empty allow": '{\n  "permissions": {\n    "allow": [],\n    "deny": ["Read(./.env)"]\n  }\n}\n',
    "an empty allow in two lines": '{\n  "permissions": {\n    "allow": [\n    ]\n  }\n}\n',
    "other entries": '{\n  "permissions": {\n    "allow": [\n      "Read(~/a/**)",\n      "Bash(ls \\"a\\")"\n    ]\n  }\n}\n',
    "other entries in one line": '{"permissions": {"allow": ["Read(~/a/**)"]}, "model": "opus"}',
    "allow in another block first": '{\n  "sandbox": {"allow": ["x"]},\n  "permissions": {\n    "allow": ["y"]\n  }\n}\n',
    "allow only in another block": '{\n  "permissions": {\n    "deny": []\n  },\n  "sandbox": {"allow": ["x"]}\n}\n',
    "lines of Windows": '{\r\n  "permissions": {\r\n    "allow": [\r\n      "Read(~/a/**)"\r\n    ]\r\n  }\r\n}\r\n',
    "letters that are not ASCII": '{\n  "language": "русский",\n  "permissions": {\n    "allow": []\n  }\n}\n',
}


@pytest.mark.parametrize("text", TEXTS.values(), ids=TEXTS)
def test_add_changes_only_the_missing_lines(claude, text):
    claude.write(text)

    assert claude.run("add") == f"added: {words(claude.lines)}\n"

    changed = claude.read()
    old = json.loads(text)
    permissions = old.get("permissions", {})
    allow = [*claude.lines, *permissions.get("allow", [])]
    assert json.loads(changed) == {**old, "permissions": {**permissions, "allow": allow}}
    start = next((at for at, letter in enumerate(text) if changed[at] != letter), len(text))
    end = start + len(changed) - len(text)
    assert changed[:start] + changed[end:] == text
    assert claude.check() == "ok\n"


@pytest.mark.parametrize("text", [None, "", "\n"], ids=["no file", "an empty file", "an empty line"])
def test_add_writes_a_new_object(claude, text):
    if text is not None:
        claude.write(text)

    claude.run("add")

    assert claude.read() == json.dumps({"permissions": {"allow": claude.lines}}, indent=2) + "\n"


def test_add_keeps_the_form_of_the_file(claude):
    claude.write('{\n  "model": "opus"\n}\n')

    claude.run("add")

    bash, read = map(json.dumps, claude.lines)
    block = f'  "permissions": {{\n    "allow": [\n      {bash},\n      {read}\n    ]\n  }},\n'
    assert claude.read() == f'{{\n{block}  "model": "opus"\n}}\n'


@pytest.mark.parametrize("there", [0, 1])
def test_add_writes_only_the_line_that_is_missing(claude, there):
    claude.write(settings(allow=["Read(~/a/**)", claude.lines[there]]))

    assert claude.run("add") == f"added: {words([claude.lines[1 - there]])}\n"

    assert claude.allowed() == [claude.lines[1 - there], "Read(~/a/**)", claude.lines[there]]


def test_a_second_add_changes_nothing(claude):
    claude.write(settings(allow=["Read(~/a/**)"]))
    claude.run("add")
    text = claude.read()

    assert claude.run("add") == "ok\n"

    assert claude.read() == text


@pytest.mark.parametrize("mode", [0o600, 0o644], ids=oct)
def test_add_writes_through_a_link(claude, tmp_path, mode):
    real = tmp_path / "dotfiles.json"
    real.write_text(settings())
    real.chmod(mode)
    claude.settings.symlink_to(real)

    claude.run("add")

    assert claude.settings.readlink() == Path(real)
    assert claude.allowed() == claude.lines
    assert stat.S_IMODE(real.stat().st_mode) == mode


UNSAFE = {
    **BROKEN,
    "the block two times": ('{"permissions": {"allow": []}, "permissions": {"allow": ["x"]}}', "no safe place"),
}


@pytest.mark.parametrize("text, why", UNSAFE.values(), ids=UNSAFE)
def test_add_leaves_a_file_that_it_cannot_change(claude, text, why):
    claude.write(text)

    out = claude.run("add", code=1)

    assert out.startswith(FAILED)
    assert re.search(why, out), out
    assert out.endswith(f"; the lines: {words(claude.lines)}\n")
    assert claude.read() == text
    assert os.listdir(claude.settings.parent) == ["settings.json"]


def test_add_in_a_folder_that_it_cannot_change(claude):
    claude.write("{}")
    folder = claude.settings.parent
    folder.chmod(0o555)
    try:
        out = claude.run("add", code=1)
    finally:
        folder.chmod(0o755)

    assert out.startswith(FAILED)
    has(out, words(claude.lines))
    assert claude.read() == "{}"
