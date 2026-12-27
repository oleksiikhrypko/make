"""The lines in the VS Code settings that open the pages of make as a tab: vscode.sh says what each verb does.

It knows only the settings of the default profile. It runs on Python 3.9.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

BLOCK = "workbench.editorAssociations"
BROWSER = "workbench.editor.browser"
# each rule, with a page that it is for
RULES = {
    "**/context/*/questions.html": "context/task/questions.html",
    "**/context/show/*/index.html": "context/show/name/index.html",
}
# the first version that opens an HTML file in its browser by these settings
OLDEST = (1, 134)
STRING = r'"(?:[^"\\]|\\.)*"'
GLOB = re.compile(r"(?<![^/{,])\*\*(?:/|(?![^,}]))|\[[^\]]+\]|.")


def settings_path():
    of_system = "Library/Application Support" if sys.platform == "darwin" else ".config"
    return Path.home() / of_system / "Code/User/settings.json"


def blank(text, junk):
    """The text with spaces in place of the junk outside strings. So each other character keeps its place."""
    pattern = re.compile(rf"{STRING}|({junk})", re.DOTALL)
    return pattern.sub(lambda found: " " * len(found[0]) if found[1] else found[0], text)


def parse(text):
    """The text as plain JSON, and its values. ValueError when it is not a settings file."""
    plain = blank(blank(text, r"//[^\r\n]*|/\*.*?\*/|^\ufeff"), r",(?=\s*[}\]])")
    try:
        values = json.loads(plain) if plain.strip() else {}
    except json.JSONDecodeError as error:
        # plain has no line ends in a comment, so only the text of the user gives the right line
        raise json.JSONDecodeError(error.msg, text, error.pos) from None
    if not isinstance(values, dict) or not isinstance(values.get(BLOCK, {}), dict):
        raise ValueError("not the form of the settings")
    return plain, values


def read_settings(path):
    text = path.read_bytes().decode() if path.exists() else ""
    return text, parse(text)[1]


def read_viewers():
    """The viewer of each rule in the settings, or None with the reason."""
    path = settings_path()
    try:
        return read_settings(path)[1].get(BLOCK, {}), ""
    except (OSError, ValueError) as error:
        return None, f"make cannot read {path}: {getattr(error, 'strerror', None) or error}"


def regex_of(rule):
    parts = []
    in_braces = False
    for token in GLOB.findall(rule):
        if token.startswith("**"):
            parts.append("(?:.*/)?" if token.endswith("/") else ".*")
        elif token in "{}":
            in_braces = token == "{"
            parts.append("(?:" if in_braces else ")")
        elif token == "," and in_braces:
            parts.append("|")
        elif len(token) > 1:
            letters = token[1:-1].replace("\\", r"\\").replace("[", r"\[")
            parts.append(f"[{re.sub('^[!^]', '^', letters)}]")
        else:
            parts.append({"*": "[^/]*", "?": "[^/]"}.get(token) or re.escape(token))
    return "".join(parts)


def matches(rule, page):
    """As VS Code does: a rule with a slash is for the whole address, and case does not count."""
    try:
        return re.fullmatch(regex_of(rule.strip()), f"file:{page}" if "/" in rule else page.name, re.IGNORECASE)
    except re.error:
        return None


def rule_for(page, viewers):
    """The rule that VS Code takes for the page, the longest one that matches, or None."""
    return max((rule for rule in viewers if matches(rule, page)), key=len, default=None)


def look(viewers):
    """The rules of make that are missing, and the rules of the user that give a page another viewer."""
    missing, others = [], []
    for ours, page in RULES.items():
        rule = rule_for(Path.cwd() / page, viewers)
        if rule is not None and viewers[rule] == BROWSER:
            continue
        if rule is None or len(rule) < len(ours):
            missing.append(ours)
        else:
            others.append(rule)
    return missing, others


def lines_of(rules, viewers):
    return [f"{json.dumps(rule)}: {json.dumps(viewers[rule])}" for rule in rules]


def why_not_here():
    """Why this session cannot open a page as a tab, or None."""
    if not os.environ.get("VSCODE_PID") and os.environ.get("TERM_PROGRAM") != "vscode":
        return "this session is not in VS Code"
    if not shutil.which("code"):
        return "no code command"
    try:
        run = subprocess.run(["code", "--version"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10)
        version = re.match(r"(\d+)\.(\d+)\S*", run.stdout)
    except (OSError, subprocess.TimeoutExpired):
        version = None
    if not version:
        return "code --version gives no version"
    if (int(version[1]), int(version[2])) < OLDEST:
        return f"VS Code {version[0]} is older than {'.'.join(map(str, OLDEST))}"
    folder = settings_path().parent
    return None if folder.is_dir() else f"no folder {folder}"


def why_no_tab(page):
    """Why VS Code does not open this page as a tab, or None when it does."""
    why = why_not_here()
    if why:
        return why
    viewers, why = read_viewers()
    if viewers is None:
        return why
    rule = rule_for(page, viewers)
    if rule is None:
        return "the settings of VS Code have no line for this page"
    return None if viewers[rule] == BROWSER else f"the settings have another viewer: {lines_of([rule], viewers)[0]}"


def state(kept_no):
    viewers, why = read_viewers()
    if viewers is None:
        return f"not checked: {why}"
    missing, others = look(viewers)
    if missing:
        return "no: kept" if kept_no else f"missing: {', '.join(lines_of(missing, dict.fromkeys(RULES, BROWSER)))}"
    if others:
        return f"not checked: the settings have another viewer: {', '.join(lines_of(others, viewers))}"
    return "ok"


def indent_at(text, place):
    return re.compile(r"[ \t]*").match(text, text.rfind("\n", 0, place) + 1)[0]


def insert(text, start, entries):
    """The text with the entries at the start of an object or a list. start is the place after its bracket."""
    plain = parse(text)[0]
    first = re.compile(r"\s*").match(plain, start).end()
    empty = plain[first] in "}]"
    line = re.compile(r"[^\S\n]*\n").match(plain, start)
    if not line:
        return text[:start] + ", ".join(entries) + ("" if empty else ", ") + text[start:]
    end = "\r\n" if line[0].endswith("\r\n") else "\n"
    outer = indent_at(text, start)
    indent = outer + (outer or "    ") if empty else indent_at(text, first)
    new = f",{end}".join(indent + entry.replace("\n", end + indent) for entry in entries)
    return text[: line.end()] + new + ("" if empty else ",") + end + text[line.end() :]


def with_lines(text, entries):
    if not parse(text)[0].strip():
        text += "\n{\n}\n" if text.strip("\ufeff") else "{\n}\n"
    block = re.compile(rf'"{re.escape(BLOCK)}"\s*:\s*\{{')
    if not block.search(parse(text)[0]):
        text = insert(text, parse(text)[0].index("{") + 1, [f'"{BLOCK}": {{\n}}'])
    return insert(text, block.search(parse(text)[0]).end(), entries)


def write_through(path, text):
    """Writes the file that a link names, whole or not at all, and keeps its mode."""
    path = Path(os.path.realpath(path))
    new = path.with_name(f"{path.name}.make-new")
    try:
        new.touch(mode=0o600)
        new.write_bytes(text.encode())
        if path.exists():
            shutil.copymode(path, new)
        new.replace(path)
    finally:
        new.unlink(missing_ok=True)


def add():
    path = settings_path()
    failed = "FAILED, the file did not change:"
    try:
        text, values = read_settings(path)
        viewers = values.get(BLOCK, {})
        missing = dict.fromkeys(look(viewers)[0], BROWSER)
        if not missing:
            return state(kept_no=False)
        entries = lines_of(missing, missing)
        new = with_lines(text, entries)
        if parse(new)[1] != {**values, BLOCK: {**viewers, **missing}}:
            sys.exit(f"{failed} make finds no safe place for the lines in {path}")
        write_through(path, new)
    except ValueError as error:
        sys.exit(f"{failed} make cannot read {path}: {error}")
    except OSError as error:
        sys.exit(f"{failed} {error}")
    return f"added: {', '.join(entries)}"


def main():
    parser = argparse.ArgumentParser(prog="vscode.sh")
    verbs = parser.add_subparsers(dest="verb", required=True)
    verbs.add_parser("add")
    for verb in ("check", "no"):
        verbs.add_parser(verb).add_argument("data", type=Path)
    args = parser.parse_args()
    if args.verb == "add":
        print(add())
        return
    kept = args.data / "vscode-no"
    if args.verb == "no":
        args.data.mkdir(parents=True, exist_ok=True)
        kept.touch()
        return
    why = why_not_here()
    print(f"not checked: {why}" if why else state(kept.exists()))


if __name__ == "__main__":
    main()
