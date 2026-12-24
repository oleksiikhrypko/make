import os

import pytest

from helpers import has_line, has_not, links_to, programs, script

STUB = """cd "${0%/*}" || exit
echo "$*" >> calls
case "$*" in
"plugin list --json") cat plugins ;;
"plugin marketplace list --json") cat catalogs ;;
"plugin marketplace add "*)
  [ ! -e no-catalog ] || { echo "Error: no catalog" >&2; exit 1; }
  echo '[{"name":"claude-plugins-official"}]' > catalogs ;;
"plugin install "* | "plugin enable "*)
  [ ! -e no-network ] || { echo "Error: no network" >&2; exit 1; }
  echo "[{\\"id\\":\\"$3\\",\\"enabled\\":true}]" > plugins ;;
*) echo "Error: unexpected call: $*" >&2; exit 1 ;;
esac
"""
ON = '{"id":"pr-review-toolkit@claude-plugins-official","enabled":true,"mcpServers":{"x":{"command":"npx"}}}'
OFF = '{"id":"pr-review-toolkit@claude-plugins-official","enabled":false}'
OFFICIAL = '[{"name":"ai"},{"name":"claude-plugins-official"}]'
ON_NOW = "pr-review-toolkit: on; a new session sees it, and this one after /reload-plugins\n"


@pytest.fixture
def cli(tmp_path):
    """The folder of a stub of the claude CLI, which keeps its plugins, its catalogs and its calls in files."""
    folder = tmp_path / "cli"
    programs(folder, claude=STUB)
    return folder


@pytest.fixture
def no_claude(tmp_path):
    """A folder for PATH with the programs that the script needs, and no claude."""
    return links_to(tmp_path / "programs", "python3", "grep", "sed", "cat")


def run_plugin(cli, *args, plugins, catalogs=OFFICIAL, env=None):
    (cli / "plugins").write_text(plugins)
    (cli / "catalogs").write_text(catalogs)
    return script("plugin.sh", *args, env=env or {"PATH": f"{cli}:{os.environ['PATH']}"}).stdout


def changes(cli):
    """The calls of the CLI that change something."""
    return [call for call in (cli / "calls").read_text().splitlines() if not call.endswith(" --json")]


@pytest.mark.parametrize(
    "plugins, expected",
    [
        (f"[{ON}]", "pr-review-toolkit: on"),
        (f"[{OFF}]", "pr-review-toolkit: off"),
        (f"[{ON},{OFF}]", "pr-review-toolkit: on"),
        ("[]", "pr-review-toolkit: not installed"),
        ('[{"id":"pr-review-toolkit@other","enabled":true}]', "pr-review-toolkit: not installed"),
    ],
    ids=["on", "off", "on in one scope and off in another", "not installed", "the same name in another catalog"],
)
def test_the_state_of_a_plugin(cli, plugins, expected):
    out = run_plugin(cli, "state", "pr-review-toolkit", plugins=plugins)

    has_line(out, expected)
    has_not(out, "catalog:")


def test_the_states_of_two_plugins(cli):
    plugins = '[{"id":"playwright@claude-plugins-official","enabled":true}]'

    out = run_plugin(cli, "state", "playwright", "chrome-devtools-mcp", plugins=plugins)

    has_line(out, "playwright: on")
    has_line(out, "chrome-devtools-mcp: not installed")


def test_the_state_names_a_catalog_that_is_not_there(cli):
    out = run_plugin(cli, "state", "pr-review-toolkit", plugins="[]", catalogs="[]")

    has_line(out, "pr-review-toolkit: not installed")
    has_line(out, "catalog: claude-plugins-official is not there")


def test_a_broken_list_of_catalogs_does_not_show_that_the_catalog_is_absent(cli):
    out = run_plugin(cli, "state", "pr-review-toolkit", plugins="[]", catalogs="broken")

    has_line(out, "pr-review-toolkit: not installed")
    has_not(out, "catalog:")


def test_a_broken_list_of_plugins_gives_no_state(cli):
    out = run_plugin(cli, "state", "pr-review-toolkit", plugins="broken")

    has_line(out, "pr-review-toolkit: not checked: claude plugin list gave no list that make can read")


def test_without_the_claude_cli_a_plugin_is_not_checked(cli, no_claude):
    env = {"PATH": str(no_claude), "CLAUDE_CODE_EXECPATH": None}

    out = run_plugin(cli, "state", "pr-review-toolkit", plugins=f"[{ON}]", env=env)

    has_line(out, "pr-review-toolkit: not checked: no claude command")


def test_the_cli_of_the_extension_is_enough(cli, no_claude):
    env = {"PATH": str(no_claude), "CLAUDE_CODE_EXECPATH": str(cli / "claude")}

    out = run_plugin(cli, "state", "pr-review-toolkit", plugins=f"[{ON}]", env=env)

    has_line(out, "pr-review-toolkit: on")


def test_without_python3_a_plugin_is_not_checked(cli, no_claude):
    (no_claude / "python3").unlink()
    env = {"PATH": str(no_claude), "CLAUDE_CODE_EXECPATH": str(cli / "claude")}

    out = run_plugin(cli, "state", "pr-review-toolkit", plugins=f"[{ON}]", env=env)

    has_line(out, "pr-review-toolkit: not checked: no python3 to read the plugin list")


@pytest.mark.parametrize(
    "plugins, catalogs, expected",
    [
        (
            "[]",
            "[]",
            [
                "plugin marketplace add anthropics/claude-plugins-official",
                "plugin install pr-review-toolkit@claude-plugins-official",
            ],
        ),
        ("[]", OFFICIAL, ["plugin install pr-review-toolkit@claude-plugins-official"]),
        (f"[{OFF}]", OFFICIAL, ["plugin enable pr-review-toolkit@claude-plugins-official"]),
        (f"[{ON}]", OFFICIAL, []),
    ],
    ids=["no catalog", "not installed", "off", "on"],
)
def test_add_makes_only_the_changes_that_are_missing(cli, plugins, catalogs, expected):
    out = run_plugin(cli, "add", "pr-review-toolkit", plugins=plugins, catalogs=catalogs)

    assert out == ON_NOW
    assert changes(cli) == expected
    has_line((cli / "calls").read_text(), "plugin list --json")


@pytest.mark.parametrize(
    "plugins, expected",
    [("[]", "pr-review-toolkit: FAILED, not installed"), (f"[{OFF}]", "pr-review-toolkit: FAILED, off")],
    ids=["install", "enable"],
)
def test_a_failed_add_shows_the_error_of_the_cli(cli, plugins, expected):
    (cli / "no-network").touch()

    out = run_plugin(cli, "add", "pr-review-toolkit", plugins=plugins)

    has_line(out, expected)
    has_line(out, "  Error: no network")


def test_without_the_catalog_nothing_is_installed(cli):
    (cli / "no-catalog").touch()

    out = run_plugin(cli, "add", "pr-review-toolkit", plugins="[]", catalogs="[]")

    has_line(out, "  Error: no catalog")
    assert changes(cli) == ["plugin marketplace add anthropics/claude-plugins-official"]
