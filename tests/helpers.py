import contextlib
import hashlib
import http.client
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import NamedTuple

SCRIPTS = Path(__file__).parent.parent / "plugins/make/scripts"
SHELL_ERROR = re.compile(r"\.sh: (?:[\w ]+: )?line \d+: ")
IDENTITY = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@t",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@t",
}
# a computer whose locale is not UTF-8
LATIN = {"LC_ALL": "en_US.ISO8859-1"}
ONE_PHASE = "## Phase 1: R1 x\n\n- [X] T001 [R1] test\n"
TABLE = """
| # | file:line (symbol) | reviewer | claim | verdict | route | decision | evidence | fix |
|---|---|---|---|---|---|---|---|---|
"""
ROLLOUT_DUE = "rollout: due, reads the whole change: no finished round had this reviewer"
NO_CODE = "rollout: not needed: only documents, tests, images or generated files changed"
OPTIONS = {
    "spec": "opus max",
    "plan": "opus high",
    "build": "sonnet high",
    "review": "opus high",
    "fix": "opus high",
    "record": "opus medium",
    "review_rounds": "4",
}
# a good set of questions, and its parts
SCHEME = """A reader books a book in the app
→ The library puts it on the shelf        ← questions 2 and 4
→ The reader gets a message               ← question 3
✗ After 72 hours the booking ends         ← question 1
"""
QUESTION_1 = """## 1. How do we count three days?

`Days` Now it is 72 hours,
and a closed day counts too.

### A. Four days in a row

One number changes. A book stays one day longer.

### B. Working days ✔

The reader gets three open days.
The check must read a calendar.

```text
Fri → Sat 1 → Mon 2 → Tue 3

Risk: a wrong calendar
```

> B: the reader gets what the message promises. Easy to change later.
"""
QUESTION_2 = """## 2. Which shelf holds the book?

`Shelf` Now each branch chooses.

### A. One shelf for all ✔

The reader knows where to look.

### B. As now

Nothing changes.

> A: a reader asks less. Easy to change later.
"""
QUESTION_3 = """## 3. What does the message say?

`Message` Now it says "3 days" (cart.py:12).

### A. The last day ✔

The reader sees "until Tuesday".

### B. The number of days

The text stays as it is.

> A: the last day is clear. Easy to change later.
"""
QUESTION_4 = """## 4. Do we send the text to all branches?

`Send` `permission` Now one branch has it.

### A. Yes, all ✔

Each branch gets the text.

### B. No, one

The others wait.

> A: one text for all. A sent text cannot come back.
"""
QUESTION_5 = """## 5. What if the shelf is full?

`Full shelf` Now the book goes back.

### A. A second shelf ✔

The book waits.

### B. As now

The reader books again.

> A: no booking is lost. Easy to change later.
"""
QUESTIONS = [QUESTION_1, QUESTION_2, QUESTION_3, QUESTION_4, QUESTION_5]
LAST = "What else should we take into account?"
# the lines of the VS Code settings that open the pages of make
BROWSER = "workbench.editor.browser"
TASK_LINE = f'"**/context/*/questions.html": "{BROWSER}"'
SHOWN = f'"**/context/show/*/index.html": "{BROWSER}"'
USER_FOLDER = "Library/Application Support/Code/User" if sys.platform == "darwin" else ".config/Code/User"
CODE = 'case "$1" in --version) echo 1.151.1 ;; *) echo "$*" >> "${0%/*}/calls" ;; esac'


def script(name, *args, cwd=None, env=None, stdin=None, code=0):
    """The run of one script of the plugin. In env, a value None leaves out its variable.

    It fails when the script ends with another exit code or prints an error of the shell.
    """
    variables = {**os.environ, **IDENTITY, **(env or {})}
    process = subprocess.Popen(
        [str(word) for word in (SCRIPTS / name, *args)],
        cwd=cwd,
        env={key: value for key, value in variables.items() if value is not None},
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    try:
        out, _ = process.communicate((stdin or "").encode())
    except BaseException:
        out = None
        while out is None:
            # a program that the script starts at the moment of a kill survives it
            os.killpg(process.pid, signal.SIGKILL)
            with contextlib.suppress(subprocess.TimeoutExpired):
                out, _ = process.communicate(timeout=0.2)
        print(out.decode(errors="replace"))
        raise
    out = out.decode(errors="replace")
    print(f"{name}:\n{out}")
    ended = f"exit code {process.returncode}, expected {code}"
    assert process.returncode == code, f"{ended}: {name}\nin the output:\n{out}"
    assert not SHELL_ERROR.search(out), f"a shell error: {name}\nin the output:\n{out}"
    return subprocess.CompletedProcess(process.args, process.returncode, out)


def git(repo, *args):
    settings = ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
    command = ["git", "-C", str(repo), *settings, *map(str, args)]
    return subprocess.run(command, check=True, stdout=subprocess.PIPE, text=True).stdout


def revision(repo, *args):
    return git(repo, "rev-parse", *(args or ["HEAD"])).strip()


def has(out, text):
    assert text in out, f"expected: {text}\nin the output:\n{out}"


def has_line(out, line):
    assert line in out.split("\n"), f"expected the line: {line}\nin the output:\n{out}"


def has_not(out, text):
    assert text not in out, f"unexpected: {text}\nin the output:\n{out}"


def configure(repo, settings):
    for key, value in settings.items():
        git(repo, "config", key, value)


def copy_of(ready, folder):
    shutil.copytree(ready, folder, dirs_exist_ok=True)
    app = folder / "proj/app"
    git(app, "remote", "set-url", "origin", folder / "origin.git")
    return app


def copy_two_repos(ready, folder):
    """A copy of a ready project folder with the repos app and svc. The two repos have one origin."""
    workspace = copy_of(ready, folder).parent
    git(workspace / "svc", "remote", "set-url", "origin", folder / "origin.git")
    return workspace


class Task(NamedTuple):
    """A task in a workspace that holds its repo in the folder app."""

    workspace: Path

    @property
    def ctx(self):
        return ctx_of(self.workspace)

    @property
    def app(self):
        return self.workspace / "app"


def worktree_task(calc):
    """The task T-7 in a feature folder, with its repo as a worktree of calc, as worktree.sh makes it."""
    task = Task(calc.parent.parent / "worktree/proj/T-7")
    git(calc, "worktree", "add", "-q", "-b", "T-7", task.app)
    return task


def write_task(ctx, tasks=None):
    """A task on the branch of its name. With tasks, the text of tasks.md, it has a checked spec and a plan."""
    ctx.mkdir(parents=True)
    (ctx / "task.md").write_text(f"# {ctx.name}: x\n\n- **Kind**: feature\n- **Branch**: {ctx.name}\n")
    if tasks is None:
        return
    (ctx / "spec.md").write_text("# Spec: x\n**Status**: checked 2026-12-12\n")
    (ctx / "plan.md").write_text("# Plan\n")
    (ctx / "tasks.md").write_text(f"# Tasks\n\n{tasks}")


def begin(app):
    """The branch of the task T-7, with each phase done and no commit."""
    git(app, "switch", "-q", "-c", "T-7", "--no-track", "origin/main")
    write_task(ctx_of(app), ONE_PHASE)


def row(
    number,
    place="api/rates.py:6 (fare)",
    claim="x",
    verdict="medium",
    route="patch",
    decision="",
    evidence="x",
    fix="y",
    run=None,
):
    """A row of the triage table. With run, it has the tenth cell, which names the run that meets the finding."""
    cells = [number, place, "sweep", claim, verdict, route, decision, evidence, fix]
    if run is not None:
        cells.append(run)
    return f"| {' | '.join(map(str, cells))} |\n"


def write_triage(ctx, *kinds, row=""):
    """A heading per finished round, of these kinds; the first round has the row."""
    rounds = [f"## 2026-11-19 {10 + number}:00 (round {number}, {kind})\n" for number, kind in enumerate(kinds, 1)]
    rounds[0] += TABLE + row
    (ctx / "review").mkdir(exist_ok=True)
    (ctx / "review/triage.md").write_text("# Review triage\n\n" + "\n".join(rounds))


def reviewed_rounds(app, *kinds, row=""):
    """Finished rounds of these kinds, as write_triage writes them, and the diff of the last one."""
    write_triage(ctx_of(app), *kinds, row=row)
    (ctx_of(app) / "review/ROOT.diff").touch()


def write_rounds(ctx, rounds):
    """The finished rounds of triage.md: the rows by the round and its kind."""
    text = "# Review triage\n"
    for name, rows in rounds.items():
        text += f"\n## 2026-12-01 10:00 ({name})\n{TABLE}" + "".join(rows)
    (ctx / "review").mkdir(exist_ok=True)
    (ctx / "review/ROOT.diff").touch()
    (ctx / "review/triage.md").write_text(text)


def append(path, text="more\n"):
    with open(path, "a") as file:
        file.write(text)


def old_log(ctx, text):
    """A line of the log that step.sh of an earlier version wrote, and that it does not take now."""
    append(ctx / "log.md", f"- 2026-12-01 10:00 {text}\n")


def commit(repo, name, text, subject, *options):
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    append(repo / name, text)
    git(repo, "add", name)
    git(repo, "commit", "-q", *options, "-m", subject)


def state(folder, *task, env=None):
    return script("resolve.sh", folder, *task, env=env).stdout


def ctx_of(workspace):
    return workspace / "context/T-7"


def preview(workspace):
    return script("preview.sh", workspace, "T-7").stdout


def step(workspace, verb, *args, code=0):
    return script("step.sh", verb, ctx_of(workspace), *args, code=code).stdout


def table_row(name):
    """What the step does and where it stops, from the step table of the task skill."""
    lines = (SCRIPTS.parent / "skills/task/SKILL.md").read_text().splitlines()
    [line] = [line for line in lines if line.startswith(f"| `{name}` | ")]
    _, does, stops = line.removesuffix(" |").split(" | ")
    return does, stops


def has_row(out, name, label=None):
    """The step with its row of the step table."""
    does, stops = table_row(name)
    has_line(out, f"{label or name}: {does}")
    has_line(out, f"stops for you: {'none' if stops == '—' else stops}")


def write_options(app, **values):
    """The settings of the task with these values; a value None leaves out its line."""
    lines = {**OPTIONS, **values}
    text = "".join(f"{key}: {value}\n" for key, value in lines.items() if value is not None)
    (ctx_of(app) / "options").write_text(text)


def run_round(workspace, *repos, kind="auto", base="-", env=None, code=0):
    return script("review.sh", "round", workspace, ctx_of(workspace), kind, base, *repos, env=env, code=code)


def start_round(workspace, *repos, **options):
    return run_round(workspace, *(repos or ["."]), **options).stdout


def finish_round(workspace, number, kind, reviewers="edge cases 0", rows="", report=True):
    review = ctx_of(workspace) / "review"
    if report:
        (review / "rollout.md").write_text("No findings.\n")
    heading = f"\n## 2026-11-21 1{number}:00 (round {number}, {kind})\n"
    append(review / "triage.md", f"{heading}reviewers: {reviewers}\ncommits: x\n\n{rows}")
    return script("review.sh", "done", ctx_of(workspace)).stdout


def review(app, mode, *words):
    return script("review.sh", mode, ctx_of(app), *words).stdout


def history(app, *rows, place="-"):
    return review(app, "history", place, *rows)


def rollout(workspace, *words):
    return script("review.sh", "rollout", ctx_of(workspace), *words).stdout


def mate_of(app):
    """The clone of another developer."""
    clone = app.parent.parent / "mate"
    if not clone.exists():
        git(app, "clone", "-q", app.parent.parent / "origin.git", clone)
    return clone


def move_base(app, name="one.go", text="package conf\n"):
    """Another developer pushes a commit to main."""
    mate = mate_of(app)
    commit(mate, name, text, f"main: {name}")
    git(mate, "push", "-q", "origin", "main")


def git_that(folder, word, action):
    """An environment with a git that does the action when one of its arguments is the word."""
    test = f'for a in "$@"; do [ "$a" = {word} ] && {action}; done'
    return programs(folder / "shim", git=f'{test}\nexec "{shutil.which("git")}" "$@"')


def refused_by_ssh(app, folder, *warnings):
    """An environment whose ssh writes these warnings and gets no access. app then has an ssh origin."""
    git(app, "remote", "set-url", "origin", "ssh://git@h.invalid/x.git")
    lines = "".join(f"echo '{line}' >&2\n" for line in (*warnings, "Permission denied (publickey)."))
    programs(folder / "ssh", refuses=f"{lines}exit 255")
    return {"GIT_SSH_COMMAND": f"{folder}/ssh/refuses"}


def programs(folder, **texts):
    """An environment in which these shell texts take the place of the programs with their names."""
    folder.mkdir()
    for name, text in texts.items():
        (folder / name).write_text(f"#!/bin/sh\n{text}\n")
        (folder / name).chmod(0o755)
    return {"PATH": f"{folder}:{os.environ['PATH']}"}


def links_to(folder, *names):
    """A folder for PATH that holds only these programs."""
    folder.mkdir()
    for name in names:
        (folder / name).symlink_to(shutil.which(name))
    return folder


def form(questions, scheme=SCHEME, language="English", last=LAST):
    """A set of questions. With no scheme, the scheme is not there."""
    parts = ["# Questions: build 2\n", f"**Page language**: {language}\n"]
    if scheme:
        parts.append(f"```text\n{scheme}```\n")
    parts += questions
    if last:
        parts.append(f"## {len(questions) + 1}. {last}\n")
    return "\n".join(parts)


GOOD = form(QUESTIONS)
# the sets of an earlier version, with no options under a heading
OLD_FORMS = {
    "a list": "# Questions: plan\n\n1. Which currency? A or B\n",
    "headings with no options": "# Questions: plan\n\n## 1. Which currency?\n\nA or B\n",
}


def changed(old, new, text=GOOD):
    assert text.count(old) == 1, f"{text.count(old)} times in the set: {old}"
    return text.replace(old, new)


def ask(verb, folder, *words, session="s1", env=None, stdin=None, code=0):
    # the hook of a test sees no VS Code, so ready must not see the one where the tests run
    env = {"CLAUDE_CODE_SESSION_ID": session, "VSCODE_PID": None, "TERM_PROGRAM": None, **(env or {})}
    return script("ask.sh", verb, folder, *words, env=env, stdin=stdin, code=code).stdout


def mark_of(number):
    return hashlib.sha256(" ".join(QUESTIONS[number - 1].split()).encode()).hexdigest()[:8]


def write_answers(folder, session="s1", **answers):
    """The saved answers: q1="A" answers question 1 as it stands in the set now. This session gives each permission."""
    lines = []
    for name, answer in answers.items():
        number = int(name.removeprefix("q"))
        lines.append(f"- {number} ({mark_of(number)}): {answer} — the user\n")
    (folder / "answers.md").write_text("# Answers\n\n" + "".join(lines))
    write_mark(folder, "permits", f"{session}\n")


STEPS_OF_THE_RUN = ["plan", "build 2", "review", "fix", "outside", "finish", "record"]
STEPS_BY_HAND = ["start", "spec", "change", "proof", "pr", "pr-check", "comments"]


def write_mark(folder, name, text=""):
    """A file that a script or a hook leaves in asking/ while the set waits."""
    (folder / "asking").mkdir(exist_ok=True)
    (folder / "asking" / name).write_text(text)


def settings_with(*lines, before='"editor.fontSize": 13,', after='"files.eol": "\\n"'):
    """The text of a settings file with these lines in its block of viewers."""
    block = "".join(f"        {line}\n" for line in lines)
    return f'{{\n    {before}\n    "workbench.editorAssociations": {{\n{block}    }},\n    {after}\n}}\n'


def until(check, seconds=10):
    """What the check returns when it is true, or its last value after these seconds."""
    end = time.monotonic() + seconds
    while not (found := check()) and time.monotonic() < end:
        time.sleep(0.05)
    return found


class Hook:
    """The wait hook at the end of a turn. Its parent is a shell of its own, in the place of Claude Code."""

    def __init__(self, folder, env):
        self.folder = folder
        self.shell = subprocess.Popen(
            ["/bin/sh", "-c", '"$0" hook wait; exit $?', SCRIPTS / "ask.sh"],
            env={key: value for key, value in {**os.environ, **env}.items() if value is not None},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )

    def side_file(self):
        """What the hook tells the page now, or None."""
        path = next(self.folder.glob("*.live.js"), None)
        if not path:
            return None
        start, _, data = path.read_text().partition("(")
        assert start == "makeLive"
        return json.loads(data.removesuffix(");\n"))

    def live(self, after=None):
        """The address of the page's program. after is the address of an earlier program."""

        def waits():
            found = self.side_file()
            return found and found["state"] == "waits" and found["address"] != after and found

        found = until(waits)
        assert found, "no side file"
        self.address = found["address"]
        return found

    def request(self, method, verb, body=None, address=None, headers=None):
        """The status and the JSON of the reply."""
        place = (address or self.address).removeprefix("http://")
        host, _, secret = place.partition("/")
        connection = http.client.HTTPConnection(host, timeout=10)
        data = body if body is None or isinstance(body, bytes) else json.dumps(body).encode()
        connection.request(method, "/".join(["", *filter(None, [secret, verb])]), data, headers or {})
        reply = connection.getresponse()
        text = reply.read()
        connection.close()
        return reply.status, json.loads(text) if text else None

    def post(self, verb, body, **words):
        return self.request("POST", verb, body, **words)

    def state(self):
        status, state = self.request("GET", "state")
        assert status == 200
        return state

    def pid(self):
        """The process of the program itself."""
        found = until(lambda: subprocess.run(["pgrep", "-P", str(self.shell.pid)], capture_output=True, text=True).stdout)
        return int(found)

    def runs(self):
        return self.shell.poll() is None

    def end(self, code, seconds=10):
        """The message of a hook that ends with this code."""
        out = self.shell.communicate(timeout=seconds)[0].decode()
        assert self.shell.returncode == code, f"exit code {self.shell.returncode}, expected {code}:\n{out}"
        return out

    def stop(self):
        # the program can outlive its parent, and it holds the output open then
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(self.shell.pid, signal.SIGKILL)
        self.shell.communicate()
