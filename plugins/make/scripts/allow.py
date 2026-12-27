"""The two lines in the settings of Claude Code that let make work with no question: allow.sh says what each verb does.

It knows only the settings of the user. It runs on Python 3.9.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

import vscode  # noqa: E402


def settings_path():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "settings.json"


def lines_of_make():
    """The two lines for each version of make in the plugin cache, or none when this file is not in the cache."""
    # a rule matches the text of a command, so the path stays as the command has it, with its links
    make = re.fullmatch(r"(.*/cache/ai/make)/[^/]+/scripts", str(HERE))
    return [f"Bash({make[1]}/*/scripts/*)", f"Read(/{make[1]}/**)"] if make else []


def show(lines):
    return ", ".join(json.dumps(line, ensure_ascii=False) for line in lines)


def read_settings(path):
    """The text and its values. ValueError when it is not a settings file: Claude Code takes only strict JSON."""
    text = path.read_bytes().decode() if path.exists() else ""
    values = json.loads(text) if text.strip() else {}
    permissions = values.get("permissions", {}) if isinstance(values, dict) else None
    if not isinstance(permissions, dict) or not isinstance(permissions.get("allow", []), list):
        raise ValueError("not the form of the settings")
    return text, values


def missing_in(values, lines):
    allow = values.get("permissions", {}).get("allow", [])
    return [line for line in lines if line not in allow]


def why_no_offer(values):
    """Why the lines do not help this user, or None: Claude Code ignores them in the auto mode."""
    permissions = values.get("permissions", {})
    mode = permissions.get("defaultMode")
    if mode in ("default", "manual", "acceptEdits"):
        return None
    # with this value, a session that would start in the auto mode starts in the default mode
    if mode in (None, "auto") and "disable" in (values.get("disableAutoMode"), permissions.get("disableAutoMode")):
        return None
    return f"the default mode is {mode}" if mode else "the settings have no default mode"


def state(lines, kept_no):
    path = settings_path()
    try:
        values = read_settings(path)[1]
    except OSError as error:
        return f"not checked: make cannot read {path}: {error.strerror}"
    except ValueError as error:
        return f"broken: make cannot read {path}: {error}; the lines: {show(lines)}"
    missing = missing_in(values, lines)
    if not missing:
        return "ok"
    if kept_no:
        return "no: kept"
    why = why_no_offer(values)
    return f"not checked: {why}" if why else f"missing: {show(missing)}"


def with_lines(text, values, lines):
    def block(value):
        return json.dumps(value, ensure_ascii=False, indent=2)

    def inside(key, start=0):
        return re.compile(rf'"{key}"\s*:\s*[{{\[]').search(text, start).end()

    if not text.strip():
        return block({"permissions": {"allow": lines}}) + "\n"
    if "permissions" not in values:
        return vscode.insert(text, text.index("{") + 1, [f'"permissions": {block({"allow": lines})}'])
    if "allow" not in values["permissions"]:
        return vscode.insert(text, inside("permissions"), [f'"allow": {block(lines)}'])
    return vscode.insert(text, inside("allow", inside("permissions")), [show([line]) for line in lines])


def add(lines):
    path = settings_path()
    missing = lines
    try:
        text, values = read_settings(path)
        missing = missing_in(values, lines)
        if not missing:
            return "ok"
        permissions = values.get("permissions", {})
        allow = [*missing, *permissions.get("allow", [])]
        new = with_lines(text, values, missing)
        if json.loads(new) != {**values, "permissions": {**permissions, "allow": allow}}:
            raise ValueError("no safe place for the lines")
        vscode.write_through(path, new)
    except (OSError, ValueError) as error:
        sys.exit(f"FAILED, the file did not change: make cannot change {path}: {error}; the lines: {show(missing)}")
    return f"added: {show(missing)}"


def main():
    parser = argparse.ArgumentParser(prog="allow.sh")
    verbs = parser.add_subparsers(dest="verb", required=True)
    verbs.add_parser("add")
    for verb in ("check", "no"):
        verbs.add_parser(verb).add_argument("data", type=Path)
    args = parser.parse_args()
    if args.verb == "no":
        args.data.mkdir(parents=True, exist_ok=True)
        (args.data / "allow-no").touch()
        return
    lines = lines_of_make()
    why = None if lines else f"make runs from {HERE.parent}, not from the plugin cache"
    if args.verb == "add":
        if why:
            sys.exit(f"FAILED, the file did not change: {why}")
        print(add(lines))
        return
    print(f"not checked: {why}" if why else state(lines, (args.data / "allow-no").exists()))


if __name__ == "__main__":
    main()
