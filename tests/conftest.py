import subprocess

import pytest

from helpers import (
    CODE,
    ONE_PHASE,
    SHOWN,
    TASK_LINE,
    USER_FOLDER,
    Hook,
    Task,
    begin,
    configure,
    copy_of,
    ctx_of,
    git,
    has,
    programs,
    script,
    settings_with,
    start_round,
    worktree_task,
    write_task,
)

CALC = """package calc

func Add(a, b int) int {
	return a + b
}
"""
CALC_TEST = """package calc

import "testing"

func TestAdd(t *testing.T) {
	if Add(1, 2) != 3 {
		t.Fatal("add")
	}
}
"""
STEPS = "package conf\n" + "".join(f"\nfunc Step{n:02}() int {{\n\treturn {n}\n}}\n" for n in range(1, 13))


@pytest.fixture(scope="session")
def settings(tmp_path_factory):
    """The git settings that a user's config may hold: no script may depend on any of them."""
    folder = tmp_path_factory.mktemp("settings")
    difft, attributes, key, signers = (folder / name for name in ("difft", "attributes", "key", "signers"))
    difft.write_text('#!/bin/sh\necho "external diff of $1"\n')
    difft.chmod(0o755)
    attributes.write_text("*.go diff=upper\n*.py diff=upper\n")
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "t@t", "-f", key], check=True)
    signers.write_text(f"t@t {key.with_suffix('.pub').read_text()}")
    return {
        "color.ui": "always",
        "diff.external": difft,
        "core.attributesFile": attributes,
        "diff.upper.textconv": "tr a-z A-Z <",
        "gpg.format": "ssh",
        "user.signingKey": key,
        "gpg.ssh.allowedSignersFile": signers,
        "commit.gpgSign": "true",
        "log.showSignature": "true",
        "status.showUntrackedFiles": "no",
        "submodule.recurse": "true",
        "diff.srcPrefix": "old/",
        "diff.dstPrefix": "new/",
    }


def make_ready(folder, settings, files):
    """The repo app with these files, and its bare origin."""
    origin, app = folder / "origin.git", folder / "proj/app"
    git(folder, "init", "-q", "--bare", "-b", "main", origin)
    git(folder, "clone", "-q", origin, app)
    configure(app, settings)
    for name, text in files.items():
        (app / name).write_text(text)
    git(app, "add", "-A")
    git(app, "commit", "-q", "-m", "init")
    git(app, "push", "-q", "origin", "main")
    git(app, "remote", "set-head", "origin", "main")
    return folder


@pytest.fixture(scope="session")
def ready_calc(settings, tmp_path_factory):
    files = {"calc.go": CALC, "calc_test.go": CALC_TEST, ".gitignore": ".env\n"}
    return make_ready(tmp_path_factory.mktemp("calc"), settings, files)


@pytest.fixture(scope="session")
def ready_steps(settings, tmp_path_factory):
    return make_ready(tmp_path_factory.mktemp("steps"), settings, {"steps.go": STEPS})


@pytest.fixture
def calc(ready_calc, tmp_path):
    return copy_of(ready_calc, tmp_path)


@pytest.fixture
def steps(ready_steps, tmp_path):
    return copy_of(ready_steps, tmp_path)


@pytest.fixture
def begun(steps):
    """The task T-7 with each phase done and no commit."""
    begin(steps)
    return steps


@pytest.fixture
def built(tmp_path):
    """The task T-7 with its one phase done, in a workspace with no repo."""
    write_task(ctx_of(tmp_path), ONE_PHASE)
    return tmp_path


@pytest.fixture(scope="session")
def ready_reviewed(ready_calc, tmp_path_factory):
    folder = tmp_path_factory.mktemp("reviewed")
    task = worktree_task(copy_of(ready_calc, folder))
    write_task(task.ctx, "## Phase 1: R1 the sum\n\n- [X] T001 [R1] test\n\n## Phase 2: R2 guard\n\n- [X] T002 [R2] test\n")
    (task.app / "calc.go").write_text(CALC + "// changed\n")
    # commit.sh signs its commits by the settings, so a script that prints a signature line shows it
    has(script("commit.sh", "wip", task.workspace, "T-7", "build 1", "app", "app/calc.go").stdout, "T-7: wip build 1")
    start_round(task.workspace, "app")
    (task.ctx / "review/rollout.md").write_text("No findings.\n")
    (task.ctx / "review/triage.md").write_text("# Review triage\n\n## 2026-11-19 10:00 (round 1, full)\n")
    script("review.sh", "done", task.ctx)
    return folder


@pytest.fixture
def reviewed(ready_reviewed, tmp_path):
    """The task T-7 with each phase done, one wip commit, and a finished review round with no findings."""
    links = copy_of(ready_reviewed, tmp_path) / ".git/worktrees/app"
    task = Task(tmp_path / "worktree/proj/T-7")
    # git worktree repair keeps the link to the ready repo, because that repo still exists
    (task.app / ".git").write_text(f"gitdir: {links}\n")
    (links / "gitdir").write_text(f"{task.app}/.git\n")
    return task


@pytest.fixture
def code(tmp_path):
    """A stub of code in the terminal of a VS Code that opens the pages of make. The test names no VS Code itself."""
    settings = tmp_path / "home" / USER_FOLDER / "settings.json"
    settings.parent.mkdir(parents=True)
    settings.write_text(settings_with(f"{TASK_LINE},", SHOWN))
    env = programs(tmp_path / "stub", code=CODE)
    calls = tmp_path / "stub/calls"
    return env, lambda: calls.read_text().splitlines() if calls.exists() else []


@pytest.fixture
def start(tmp_path, code):
    """Starts the hook of a session. Each hook ends with the test."""
    hooks = []

    def run(folder, session="s1", **env):
        base = {
            "HOME": str(tmp_path / "home"),
            "CLAUDE_CODE_SESSION_ID": session,
            "CLAUDE_PROJECT_DIR": str(tmp_path),
            "CLAUDE_CODE_SESSION_ATTENDED": "1",
            "CLAUDE_CODE_ENTRYPOINT": "claude-vscode",
            "VSCODE_PID": None,
            "TERM_PROGRAM": None,
            **code[0],
        }
        hooks.append(Hook(folder, {**base, **env}))
        return hooks[-1]

    yield run
    for hook in hooks:
        hook.stop()
