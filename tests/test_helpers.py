import signal

import pytest

from helpers import has, has_line, has_not, script

LINES = [f"line {number} of the output" for number in range(200)]
TEXT = "\n".join(LINES)


def shell_script(folder, text):
    path = folder / "one.sh"
    path.write_text(f"#!/bin/bash\n{text}\n")
    path.chmod(0o755)
    return path


@pytest.mark.parametrize(
    "check, expected",
    [(has, "no such text"), (has_line, "line 7 of the"), (has_not, "line 7 of the")],
)
def test_a_failure_shows_the_whole_text(check, expected):
    with pytest.raises(AssertionError) as failure:
        check(TEXT, expected)

    message = str(failure.value)
    assert expected in message.splitlines()[0]
    assert [line for line in LINES if line not in message] == []


@pytest.mark.parametrize(
    "text, code, reason",
    [
        ("echo one\nexit 7", 0, "exit code 7, expected 0"),
        ("echo one", 1, "exit code 0, expected 1"),
        ("echo one\nno_such_command\nexit 0", 0, "a shell error"),
        ("echo one\nno_such_command\nexit 1", 1, "a shell error"),
        ("echo one\nextra=$(if)\nexit 0", 0, "a shell error"),
    ],
    ids=["a wrong exit code", "no refusal", "a broken line", "a broken line and a refusal", "a broken substitution"],
)
def test_a_script_that_breaks_fails_its_test(tmp_path, text, code, reason):
    with pytest.raises(AssertionError) as failure:
        script(shell_script(tmp_path, text), code=code)

    message = str(failure.value)
    assert reason in message.splitlines()[0]
    assert "one" in message.splitlines()


def test_a_script_can_end_with_the_code_that_its_test_names(tmp_path):
    assert script(shell_script(tmp_path, "echo refused\nexit 1"), code=1).stdout == "refused\n"


def test_a_stopped_script_shows_its_output(tmp_path, capsys):
    def stop(*_):
        raise TimeoutError

    # the end of the input shows that the helper already waits for the script
    hanging = shell_script(tmp_path, "echo one\necho two\ncat\nkill -USR1 $PPID\nsleep 100")
    before = signal.signal(signal.SIGUSR1, stop)
    try:
        with pytest.raises(TimeoutError):
            script(hanging)
    finally:
        signal.signal(signal.SIGUSR1, before)

    assert capsys.readouterr().out == "one\ntwo\n\n"


def test_each_test_has_a_time_limit(pytestconfig):
    assert float(pytestconfig.getini("timeout")) == 60
