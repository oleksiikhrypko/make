import contextlib
import os
import re
import shutil
import signal
import subprocess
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
ONE_PHASE = "## Phase 1: R1 x\n\n- [X] T001 [R1] test\n"
TABLE = """
| # | file:line (symbol) | reviewer | claim | verdict | route | decision | evidence | fix |
|---|---|---|---|---|---|---|---|---|
"""
ROLLOUT_DUE = "rollout: due, reads the whole change: no finished round had this reviewer"
NO_CODE = "rollout: not needed: only documents, tests, images or generated files changed"
OPTIONS = {
    "auto": "true",
    "plan": "opus high",
    "build": "sonnet high",
    "review": "opus high",
    "fix": "opus high",
    "record": "opus medium",
    "review_rounds": "4",
}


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
):
    return f"| {number} | {place} | sweep | {claim} | {verdict} | {route} | {decision} | {evidence} | {fix} |\n"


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
    """The options of auto mode with these values; a value None leaves out its line."""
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
