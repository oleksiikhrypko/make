import resource
import shutil
import time

import pytest

from helpers import append, ctx_of, git, has_line, programs, script, state, step, write_task

COMMAND = '{"prompt":"/make:task"}'


@pytest.fixture
def at_spec(calc):
    """The task T-7 at its spec step, on its branch."""
    git(calc, "switch", "-q", "-c", "T-7")
    write_task(ctx_of(calc))
    return calc


def run_title(project, stdin, env=None):
    return script("title.sh", env={"CLAUDE_PROJECT_DIR": str(project), **(env or {})}, stdin=stdin).stdout


def children_cpu():
    """The CPU seconds of the ended child processes. On a busy Mac they grow much less than the wall-clock time."""
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return usage.ru_utime + usage.ru_stime


def title_json(title):
    return '{"hookSpecificOutput":{"hookEventName":"UserPromptSubmit","sessionTitle":"%s"}}\n' % title


@pytest.mark.parametrize(
    "stdin",
    [
        '{"session_id":"s","hook_event_name":"UserPromptSubmit","prompt":"/make:task"}',
        r'{"session_id":"s","prompt":"src/a.go\n/make:task 1 2"}',
        r'{"prompt": "/make:task\tauto mode on", "cwd": "/x"}',
        r'{"prompt":"a\\\n/make:task"}',
        r'{"prompt":"say \"hi\"\n/make:task"}',
    ],
    ids=[
        "the command alone",
        "a VS Code prefix and a new line",
        "a tab after the command, spaces in the JSON",
        "an escaped backslash, then a new line",
        "an escaped quote before the line of the command",
    ],
)
def test_the_command_gives_the_task_and_its_next_step(at_spec, stdin):
    has_line(state(at_spec), "next: spec")

    assert run_title(at_spec, stdin) == title_json("T-7: spec")


def test_a_next_line_of_task_md_is_not_the_step(at_spec):
    append(ctx_of(at_spec) / "task.md", "next: the task text\n")
    has_line(state(at_spec), "next: the task text")

    assert run_title(at_spec, COMMAND) == title_json("T-7: spec")


def test_with_no_next_step_the_title_is_the_task_alone(built):
    step(built, "done", "pr", "merged #12")
    for name in ("review", "finish", "record"):
        step(built, "skip", name, "the test")
    has_line(state(built), "next: none: the PR is merged")

    assert run_title(built, COMMAND) == title_json("T-7")


@pytest.mark.parametrize(
    "stdin",
    [
        '{"prompt":"hello"}',
        r'{"prompt":"say \"/make:task\" now"}',
        '{"prompt":"/make:taskx"}',
        r'{"session_title":"a \"prompt\":\"/make:task\"","prompt":"hello"}',
        r'{"prompt":"a\\n/make:task"}',
        '{"prompt":"/make:task',
        "not json /make:task",
    ],
    ids=[
        "no command",
        "the command inside a line",
        "another command",
        "an escaped prompt key in another value",
        "an escaped backslash before n is not a new line",
        "no closing quote",
        "not JSON",
    ],
)
def test_a_prompt_with_no_line_of_the_command_gives_no_title(at_spec, stdin):
    assert run_title(at_spec, stdin) == ""


@pytest.mark.parametrize("tasks", [[], ["T-7", "T-8"]], ids=["no task", "two tasks"])
def test_a_folder_with_no_single_task_gives_no_title(tmp_path, tasks):
    for name in tasks:
        write_task(tmp_path / "context" / name)

    assert run_title(tmp_path, COMMAND) == ""


def test_with_no_project_folder_there_is_no_title():
    assert run_title("", COMMAND, env={"CLAUDE_PROJECT_DIR": None}) == ""


def test_a_slow_git_gives_no_title_and_leaves_no_temp_file(at_spec, tmp_path):
    temp = tmp_path / "temp"
    temp.mkdir()
    start = time.monotonic()

    out = run_title(at_spec, COMMAND, env={**programs(tmp_path / "slow", git="sleep 10"), "TMPDIR": str(temp)})

    assert time.monotonic() - start < 9
    assert out == ""
    assert list(temp.iterdir()) == []


def test_the_title_does_not_wait_for_its_timer(at_spec, tmp_path):
    start = time.monotonic()

    out = run_title(at_spec, COMMAND, env=programs(tmp_path / "timer", sleep=f"exec {shutil.which('sleep')} 30"))

    assert time.monotonic() - start < 20
    assert out == title_json("T-7: spec")


def test_a_prompt_of_700_kb_gives_the_title_in_less_than_5_s_of_cpu(at_spec):
    text = r"a \"q\" \\ b\n" * 51200
    start = children_cpu()

    out = run_title(at_spec, rf'{{"prompt":"/make:task\n{text}"}}')

    assert children_cpu() - start < 5
    assert out == title_json("T-7: spec")


def test_a_prompt_of_40_mb_with_no_command_ends_in_less_than_5_s_of_cpu(at_spec):
    stdin = '{"prompt":"%s"}' % ("a" * 40 * 1024 * 1024)
    start = children_cpu()

    # the case of title.sh is slow only in a UTF-8 locale, so the test does not take the locale of its runner
    out = run_title(at_spec, stdin, env={"LC_ALL": "C.UTF-8"})

    assert children_cpu() - start < 5
    assert out == ""


def test_the_errors_of_the_programs_are_not_in_the_output(at_spec, tmp_path):
    noise = {name: f'echo noise >&2\nexec "{shutil.which(name)}" "$@"' for name in ("sed", "sleep")}

    assert run_title(at_spec, COMMAND, env=programs(tmp_path / "noisy", **noise)) == title_json("T-7: spec")


def test_the_temp_file_has_the_prefix_of_the_plugin_and_goes_away(at_spec, tmp_path):
    temp, seen = tmp_path / "temp", tmp_path / "seen"
    temp.mkdir()
    listing = f'ls "$TMPDIR" >> "{seen}"\nexec "{shutil.which("git")}" "$@"'

    run_title(at_spec, COMMAND, env={**programs(tmp_path / "ls", git=listing), "TMPDIR": str(temp)})

    assert seen.read_text().startswith("mw-title.")
    assert list(temp.iterdir()) == []
