import re
import shutil
import socket
import subprocess
import threading
import time

import pytest

from helpers import (
    append,
    commit,
    git,
    git_that,
    has,
    has_line,
    has_not,
    links_to,
    mate_of,
    programs,
    refused_by_ssh,
    revision,
    script,
)

NOW = "2026-12-27_11-37-05"


def research(verb, *words, env=None, code=0):
    return script("research.sh", verb, *words, env=env, code=code).stdout


@pytest.fixture
def clock(tmp_path):
    """An environment in which the time does not move."""
    return programs(tmp_path / "clock", date=f"echo {NOW}")


def researches(workspace):
    return workspace / "context/research"


def write_research(workspace, name, **files):
    folder = researches(workspace) / name
    folder.mkdir(parents=True)
    for file, text in files.items():
        (folder / f"{file}.md").write_text(text)
    return folder


@pytest.mark.parametrize(
    ("words", "name"),
    [("ABC-123", "ABC-123"), ("a/b c", "a-b-c"), ("../..", "research"), ("y" * 300, "y" * 60)],
    ids=["a key", "a path with a space", "only dots", "too long"],
)
def test_start_names_the_folder(calc, clock, words, name):
    out = research("start", calc, words, env=clock)

    has_line(out, f"folder={researches(calc)}/{name}-{NOW}")
    has_line(out, f"page={calc}/context/show/{name}-{NOW}")
    assert (researches(calc) / f"{name}-{NOW}").is_dir()


def test_two_researches_in_one_second_get_two_folders(calc, clock):
    first = researches(calc) / f"ABC-123-{NOW}"
    research("start", calc, "ABC-123", env=clock)
    (first / "request.md").write_text("the first\n")

    out = research("start", calc, "ABC-123", env=clock)

    has_line(out, f"folder={first}-2")
    has_line(out, f"page={calc}/context/show/{first.name}-2")
    assert [path.name for path in first.iterdir()] == ["request.md"]
    assert (first / "request.md").read_text() == "the first\n"


@pytest.mark.parametrize(
    ("ignored", "said"),
    [(".env\n", True), ("context\n", False), (None, False)],
    ids=["not ignored", "ignored", "no repo"],
)
def test_start_says_when_git_does_not_ignore_context(calc, tmp_path, ignored, said):
    workspace = tmp_path if ignored is None else calc
    if ignored:
        (calc / ".gitignore").write_text(ignored)

    out = research("start", workspace, "ABC-123")

    has(out, f"folder={researches(workspace)}/ABC-123-")
    if said:
        has_line(out, f"NOT IGNORED: git does not ignore context/ in {calc}; the research shows in git status")
    else:
        has_not(out, "NOT IGNORED")


def test_with_no_python_the_folder_comes_and_no_page(calc, tmp_path):
    has_not(research("start", calc, "ABC-123"), "no page:")
    needed = links_to(tmp_path / "needed", "bash", "dirname", "tr", "sed", "date", "mkdir", "git")

    out = research("start", calc, "ABC-124", env={"PATH": str(needed)})

    has_line(out, "no page: no python3")
    assert re.search(r"^folder=.*/ABC-124-\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d$", out, flags=re.MULTILINE)
    assert len(list(researches(calc).glob("ABC-124-*"))) == 1


def no_workspace(folder):
    return folder / "gone"


def a_file(folder):
    (folder / "context").write_text("")
    return folder


def no_permission(folder):
    researches(folder).mkdir(parents=True)
    researches(folder).chmod(0o555)
    return folder


@pytest.mark.parametrize(
    ("broken", "said"),
    [(no_workspace, "no folder {}"), (a_file, "cannot make {}/context/research"), (no_permission, "cannot make {}/")],
)
def test_start_says_when_it_cannot_make_the_folder(tmp_path, broken, said):
    workspace = broken(tmp_path)

    out = research("start", workspace, "ABC-123", code=1)

    has(out, f"FAILED: {said.format(workspace)}")
    has_not(out, "folder=")


def test_the_list_names_the_state_of_each_research(tmp_path):
    new = write_research(tmp_path, f"b-{NOW}", request="x\n")
    draft = write_research(tmp_path, "c-2026-12-27_09-00-00-2", request="x\n", report="# T\n**Status**: draft\n")
    done = write_research(
        tmp_path, "a-2026-12-26_10-00-00", request="x\n", report="# T\n**Status**: checked 2026-12-27\n"
    )
    write_research(tmp_path, "d-2026-12-27_10-00-00", report="# T\n**Status**: draft\n")
    write_research(tmp_path, "no-time", request="x\n")

    assert research("list", tmp_path).splitlines() == [
        f"2026-12-27 11:37:05 unfinished, no report: {new}",
        f"2026-12-27 09:00:00 unfinished, the report is not checked: {draft}",
        f"2026-12-26 10:00:00 finished: {done}",
    ]


def test_the_list_is_empty_with_no_research(tmp_path):
    assert research("list", tmp_path) == ""


@pytest.fixture
def folder(calc):
    """The folder of one research in calc."""
    research("start", calc, "ABC-123")
    [path] = researches(calc).iterdir()
    return path


def push_new_code(calc):
    """Another developer pushes two commits to main: one gives calc.go a new name, one adds a file."""
    mate = mate_of(calc)
    git(mate, "mv", "calc.go", "sum.go")
    git(mate, "commit", "-q", "-m", "a new name")
    commit(mate, "новый.go", "package calc\n", "a new file")
    git(mate, "push", "-q", "origin", "main")
    return revision(mate)


def change_the_folder(calc):
    append(calc / "calc_test.go", "// local\n")
    (calc / "новый файл.txt").write_text("x\n")


def push_version(calc, kind):
    """Another developer pushes a commit that only this branch or tag of origin has."""
    mate = mate_of(calc)
    name = "rel/5" if kind == "branch" else "v1.0"
    git(mate, "switch", "-q", "-c", "rel/5")
    commit(mate, "five.go", "package calc\n", "five")
    if kind == "light tag":
        git(mate, "tag", name)
    elif kind == "annotated tag":
        git(mate, "tag", "-a", "-m", "one", name)
    git(mate, "push", "-q", "origin", name)
    return name, revision(mate)


def list_of(folder, repo, sha):
    """The list of the files of the repo that differ from the commit."""
    return folder / f"differs{repo}@{sha[:12]}.txt"


def differs(folder, repo, sha):
    """The names in this list."""
    return list_of(folder, repo, sha).read_text().splitlines()


def test_code_names_the_newest_commit_and_the_files_that_differ(calc, folder):
    newest = push_new_code(calc)
    change_the_folder(calc)

    out = research("code", folder, calc)

    has(out, f"{calc}: {newest} is origin/main of ")
    has(out, f"5 file(s) differ in the folder: {list_of(folder, calc, newest)}\n")
    assert sorted(differs(folder, calc, newest)) == ["calc.go", "calc_test.go", "sum.go", "новый файл.txt", "новый.go"]


def test_the_list_has_no_ignored_file_and_no_repo_inside_the_repo(calc, folder):
    (calc / ".env").write_text("x\n")
    git(calc, "clone", "-q", calc.parent.parent / "origin.git", calc / "svc")

    research("code", folder, calc)

    assert differs(folder, calc, revision(calc)) == []


@pytest.mark.parametrize(
    "flags",
    [["--skip-worktree"], ["--assume-unchanged"], ["--skip-worktree", "--assume-unchanged"]],
    ids=["skip-worktree", "assume-unchanged", "both"],
)
@pytest.mark.parametrize("text", ["package calc // local\n", None, "the same"], ids=["changed", "gone", "the same"])
def test_the_list_has_each_file_that_is_hidden_from_git(calc, folder, flags, text):
    commit(calc, "context/x", "x\n", "a file of a task")
    commit(calc, "скрытый.go", "package calc\n", "a file that does not change")
    git(calc, "push", "-q", "origin", "main")
    for flag in flags:
        git(calc, "update-index", flag, "calc.go", "context/x", "скрытый.go")
    if text is None:
        (calc / "calc.go").unlink()
    elif text != "the same":
        (calc / "calc.go").write_text(text)

    research("code", folder, calc)

    assert differs(folder, calc, revision(calc)) == ["calc.go", "скрытый.go"]


@pytest.mark.parametrize("head", ["old", "none"])
def test_code_takes_the_default_branch_of_origin(calc, folder, head):
    mate = mate_of(calc)
    git(mate, "switch", "-q", "-c", "trunk")
    commit(mate, "trunk.go", "package calc\n", "trunk")
    git(mate, "push", "-q", "origin", "trunk")
    git(calc.parent.parent / "origin.git", "symbolic-ref", "HEAD", "refs/heads/trunk")
    if head == "none":
        git(calc, "remote", "set-head", "origin", "-d")

    has(research("code", folder, calc), f"{calc}: {revision(mate)} is origin/trunk of ")


@pytest.mark.parametrize("head", ["detached", "gone"])
def test_code_says_that_origin_did_not_name_its_default_branch(calc, folder, head):
    origin = calc.parent.parent / "origin.git"
    if head == "detached":
        git(origin, "update-ref", "--no-deref", "HEAD", revision(calc))
    else:
        git(origin, "symbolic-ref", "HEAD", "refs/heads/gone")

    out = research("code", folder, calc)

    has(out, f"{calc}: {revision(calc)} is origin/main of ")
    has(out, ".txt; origin did not name its default branch\n")


def test_code_keeps_the_checkout(calc, folder):
    append(calc / ".git/info/exclude", "context\n")
    push_new_code(calc)
    git(mate_of(calc), "tag", "v2.0")
    git(mate_of(calc), "push", "-q", "origin", "v2.0")
    change_the_folder(calc)
    tag, _ = push_version(calc, "annotated tag")

    def checkout():
        status = git(calc, "status", "--porcelain", "--untracked-files=all")
        return git(calc, "branch", "--show-current"), revision(calc), git(calc, "show-ref", "--heads", "--tags"), status

    before = checkout()
    has(before[3], "calc_test.go")

    has(research("code", folder, calc), " is origin/main of ")
    has(research("code", folder, f"{calc}@{tag}"), f" is {tag} of ")

    assert checkout() == before


@pytest.mark.parametrize("kind", ["branch", "light tag", "annotated tag"])
def test_code_takes_a_version(calc, folder, kind):
    version, sha = push_version(calc, kind)

    out = research("code", folder, f"{calc}@{version}")

    has(out, f"{calc}: {sha} is {version} of ")
    has(out, f"1 file(s) differ in the folder: {list_of(folder, calc, sha)}\n")


@pytest.mark.parametrize("version", ["rel/5", "both", "gone"], ids=["a branch", "a branch and a tag", "no branch now"])
def test_code_takes_a_version_with_the_name_of_origin(calc, folder, version):
    mate = mate_of(calc)
    push_branch_and_tag(calc, [], same=False)
    git(mate, "push", "-q", "origin", "HEAD:refs/heads/rel/5", "HEAD:refs/heads/gone")
    git(calc, "fetch", "-q", "--tags", "origin", "+refs/heads/*:refs/remotes/origin/*")
    known = revision(calc, f"origin/{version}")
    commit(mate, "new.go", "package calc\n", "new")
    git(mate, "push", "-q", "origin", "HEAD:refs/heads/both", "HEAD:refs/heads/rel/5", ":refs/heads/gone")

    out = research("code", folder, f"{calc}@origin/{version}")

    has(out, f"{calc}: {known if version == 'gone' else revision(mate)} is origin/{version} of ")
    why = "; origin has no branch and no tag of this name" if version == "gone" else ""
    has(out, f".txt{why}\n")


def test_code_takes_a_branch_whose_own_name_begins_with_origin(calc, folder):
    git(calc, "push", "-q", "origin", "main:refs/heads/origin/main")
    newest = push_new_code(calc)

    out = research("code", folder, f"{calc}@origin/origin/main", f"{calc}@origin/main")

    has(out, f"{calc}: {revision(calc)} is origin/origin/main of ")
    has(out, f"{calc}: {newest} is origin/main of ")


@pytest.mark.parametrize(
    ("place", "version"), [("me@work/app", "main"), ("app", "pkg@1.2.0"), ("me@work/app", "pkg@1.2.0")]
)
def test_code_takes_a_path_and_a_version_with_an_at_sign(calc, folder, tmp_path, place, version):
    mate = mate_of(calc)
    git(mate, "tag", "pkg@1.2.0")
    git(mate, "push", "-q", "origin", "pkg@1.2.0")
    repo = tmp_path / "clones" / place
    git(calc, "clone", "-q", tmp_path / "origin.git", repo)

    has(research("code", folder, f"{repo}@{version}"), f"{repo}: {revision(mate)} is {version} of ")


def test_code_takes_the_longest_name_of_a_repo_before_the_version(calc, folder, tmp_path):
    old = tmp_path / "clones/app@old"
    for repo in (tmp_path / "clones/app", old):
        git(calc, "clone", "-q", tmp_path / "origin.git", repo)

    has(research("code", folder, f"{old}@main"), f"{old}: {revision(calc)} is main of ")
    has(research("code", folder, old), f"{old}: {revision(calc)} is origin/main of ")


@pytest.mark.parametrize(("version", "name"), [("", "origin/main"), ("@main", "main")])
def test_code_takes_a_worktree(calc, folder, tmp_path, version, name):
    worktree = tmp_path / "work/app"
    git(calc, "worktree", "add", "-q", "-b", "T-7", worktree)
    commit(worktree, "seven.go", "package calc\n", "the branch of a task")

    out = research("code", folder, f"{worktree}{version}")

    has(out, f"{worktree}: {revision(calc)} is {name} of ")
    assert differs(folder, worktree, revision(calc)) == ["seven.go"]


@pytest.mark.parametrize("version", ["", "v1", "a commit id"])
def test_code_names_the_commit_that_a_repo_pins_for_a_submodule(calc, folder, version):
    pinned, sub = revision(calc), calc / "libs/sub"
    git(calc, "clone", "-q", calc.parent.parent / "origin.git", sub)
    git(calc, "update-index", "--add", "--cacheinfo", f"160000,{pinned},libs/sub")
    git(calc, "commit", "-q", "-m", "a submodule")
    git(calc, "tag", "v1")
    if version:
        git(calc, "update-index", "--force-remove", "libs/sub")
        git(calc, "commit", "-q", "-m", "no submodule")
    git(calc, "push", "-q", "origin", "main", "v1")

    word = {"": calc, "v1": f"{calc}@v1"}.get(version, f"{calc}@{revision(calc, 'v1')}")
    why = "; origin has no branch and no tag of this name" if version == "a commit id" else ""
    has(research("code", folder, word), f".txt{why}; it pins libs/sub at {pinned}\n")
    has(research("code", folder, f"{sub}@{pinned}"), f"{sub}: {pinned} is {pinned} of ")


def test_code_keeps_the_list_of_each_version(calc, folder):
    version, sha = push_version(calc, "light tag")
    append(calc / "calc.go", "// local\n")
    research("code", folder, calc)

    research("code", folder, f"{calc}@{version}")

    assert differs(folder, calc, revision(calc, "origin/main")) == ["calc.go"]
    assert differs(folder, calc, sha) == ["calc.go", "five.go"]


def push_branch_and_tag(calc, tag_options, same):
    """Another developer pushes a branch and a tag that are both `both`, at one commit or at two."""
    mate = mate_of(calc)
    git(mate, "switch", "-q", "-c", "both")
    commit(mate, "tag.go", "package calc\n", "the tag")
    git(mate, "tag", *tag_options, "both")
    tag = revision(mate)
    if not same:
        commit(mate, "branch.go", "package calc\n", "the branch")
    git(mate, "push", "-q", "origin", "refs/heads/both", "refs/tags/both")
    return tag


@pytest.mark.parametrize("same", [True, False], ids=["one commit", "two commits"])
@pytest.mark.parametrize("tag_options", [[], ["-a", "-m", "one"]], ids=["light", "annotated"])
def test_code_says_that_a_branch_has_the_name_of_the_tag(calc, folder, tag_options, same):
    tag = push_branch_and_tag(calc, tag_options, same)

    out = research("code", folder, f"{calc}@both")

    has(out, f"{calc}: {tag} is both of ")
    note = "; origin also has a branch of this name at a different commit; this is the tag"
    has(out, ".txt\n" if same else f".txt{note}\n")


def push_ref_that_ends_with(calc, name):
    """origin gets a ref that only ends with this name, at an older commit. It comes after refs/tags/ in a list."""
    git(mate_of(calc), "push", "-q", "origin", f"{revision(calc)}:refs/work/{name}")


@pytest.mark.parametrize("kind", ["branch", "light tag", "annotated tag"])
def test_code_takes_no_other_ref_that_ends_with_the_version(calc, folder, kind):
    version, sha = push_version(calc, kind)
    push_ref_that_ends_with(calc, f"refs/{'heads' if kind == 'branch' else 'tags'}/{version}")

    out = research("code", folder, f"{calc}@{version}")

    has(out, f"{calc}: {sha} is {version} of ")
    has(out, ".txt\n")


@pytest.mark.parametrize("place", ["heads", "tags"])
def test_code_says_that_only_another_ref_ends_with_the_version(calc, folder, place):
    push_ref_that_ends_with(calc, f"refs/{place}/v9")

    out = research("code", folder, f"{calc}@v9")

    has_line(out, f"{calc}: NO COMMIT of v9: origin has no branch and no tag of this name")


def test_code_takes_a_version_that_is_a_commit_id(calc, folder):
    head = revision(calc)
    push_version(calc, "branch")

    out = research("code", folder, f"{calc}@{head[:8]}")

    has(out, f"{calc}: {head} is {head[:8]} of ")
    has(out, ".txt; origin has no branch and no tag of this name\n")
    assert git(calc, "branch", "--remotes", "--list", "origin/rel/5") == ""


@pytest.mark.parametrize("length", [7, 40])
def test_code_takes_a_commit_id_that_only_a_branch_of_origin_has(calc, folder, length):
    _, sha = push_version(calc, "branch")
    mate = mate_of(calc)
    commit(mate, "six.go", "package calc\n", "six")
    git(mate, "tag", "v6")
    git(mate, "push", "-q", "origin", "rel/5", "v6")
    before = git(calc, "show-ref", "--heads", "--tags")

    out = research("code", folder, f"{calc}@{sha[:length]}")

    has(out, f"{calc}: {sha} is {sha[:length]} of ")
    has(out, ".txt; origin has no branch and no tag of this name\n")
    assert git(calc, "show-ref", "--heads", "--tags") == before


def test_code_takes_a_version_that_only_the_clone_has(calc, folder):
    git(calc, "tag", "mine")

    out = research("code", folder, f"{calc}@mine")

    has(out, f"{calc}: {revision(calc)} is mine of ")
    has(out, ".txt; origin has no branch and no tag of this name\n")


@pytest.mark.parametrize("answer", [True, False], ids=["an answer", "no answer"])
@pytest.mark.parametrize(
    ("version", "ref"),
    [("2.4", "refs/heads/2.4"), ("abcdef1", "refs/heads/abcdef1"), ("up/main", "refs/remotes/up/main"), ("id", None)],
    ids=["a local branch", "a local branch like an id", "a branch of another remote", "a commit id"],
)
def test_code_says_that_a_version_is_only_a_name_of_the_clone(calc, folder, version, ref, answer):
    commit(calc, "mine.go", "package calc\n", "not pushed")
    git(calc, "update-ref", ref or "refs/heads/other", "HEAD")
    if not answer:
        git(calc, "remote", "set-url", "origin", calc.parent / "gone.git")
    name = version if ref else revision(calc)[:9]

    out = research("code", folder, f"{calc}@{name}")

    has(out, f"{calc}: {revision(calc)} is {name} of ")
    has(out, ".txt; origin has no branch and no tag of this name" if answer else ".txt; FETCH FAILED: ")
    assert out.endswith(f"; this is {ref} of the clone, and not of origin\n") == (ref is not None)


@pytest.mark.parametrize(
    ("version", "why"),
    [
        ("v9", "origin has no branch and no tag of this name"),
        ("0123456789", "origin has no branch and no tag of this name"),
        ("main:refs/heads/y", "no name for a version"),
        ("-x", "no name for a version"),
    ],
)
def test_code_refuses_a_version_that_is_not_there(calc, folder, version, why):
    before = git(calc, "branch")

    has_line(research("code", folder, f"{calc}@{version}"), f"{calc}: NO COMMIT of {version}: {why}")

    assert git(calc, "branch") == before


@pytest.mark.parametrize(
    "version", ["", "@main", "@origin/main"], ids=["the default branch", "a version", "a version with origin"]
)
def test_code_with_a_broken_origin_gives_the_last_known_commit(calc, folder, version):
    pushed = revision(calc)
    commit(calc, "mine.go", "package calc\n", "not pushed")
    if version == "@origin/main":
        git(calc, "branch", "origin/main")
    git(calc, "remote", "set-url", "origin", calc.parent / "gone.git")

    out = research("code", folder, f"{calc}{version}")

    has(out, f"{calc}: {pushed} is ")
    assert re.search("; FETCH FAILED: .*gone.git", out)


@pytest.mark.parametrize("version", ["", "@main"], ids=["the default branch", "a version"])
@pytest.mark.parametrize("known", [True, False], ids=["the clone knows its default branch", "it does not"])
@pytest.mark.parametrize("answer", ["none", "no name", "a name"])
def test_code_says_that_the_default_branch_is_a_guess(calc, folder, answer, known, version):
    if not known:
        git(calc, "remote", "set-head", "origin", "-d")
    if answer == "none":
        git(calc, "remote", "set-url", "origin", calc.parent / "gone.git")
    elif answer == "no name":
        git(calc.parent.parent / "origin.git", "update-ref", "--no-deref", "HEAD", revision(calc))

    out = research("code", folder, f"{calc}{version}")

    guess = answer != "a name" and not known and not version
    note = "; the clone does not know the default branch, and origin/main is a guess\n"
    assert out.endswith(note) == guess, out


@pytest.mark.parametrize(
    ("same", "answer", "why"),
    [
        (False, False, "FETCH FAILED: "),
        (True, False, "FETCH FAILED: "),
        (False, True, "origin has no branch and no tag of this name"),
    ],
    ids=["no answer", "no answer, one commit", "origin has neither now"],
)
def test_code_takes_the_tag_that_the_clone_has_and_names_the_branch(calc, folder, same, answer, why):
    tag = push_branch_and_tag(calc, ["-a", "-m", "one"], same)
    git(calc, "fetch", "-q", "--tags", "origin", "+refs/heads/*:refs/remotes/origin/*")
    if answer:
        git(mate_of(calc), "push", "-q", "origin", ":refs/heads/both", ":refs/tags/both")
    else:
        git(calc, "remote", "set-url", "origin", calc.parent / "gone.git")

    out = research("code", folder, f"{calc}@both")

    has(out, f"{calc}: {tag} is both of ")
    has(out, f"; {why}")
    note = "; the clone also has a branch of this name at a different commit; this is the tag\n"
    assert out.endswith(note) == (not same)


def test_code_with_a_broken_origin_does_not_know_a_new_version(calc, folder):
    git(calc, "remote", "set-url", "origin", calc.parent / "gone.git")

    has(research("code", folder, f"{calc}@0123456789"), f"{calc}: NO COMMIT of 0123456789: FETCH FAILED: ")


@pytest.mark.parametrize("version", ["", "@main"], ids=["the default branch", "a version"])
@pytest.mark.parametrize(
    ("error", "why"),
    [("", "origin did not list its branches and tags"), ("echo no route >&2; ", "no route")],
    ids=["no reason", "a reason"],
)
def test_code_asks_an_origin_that_does_not_answer_one_time(calc, folder, tmp_path, version, error, why):
    asked = tmp_path / "asked"
    real = shutil.which("git")
    no_answer = f'case "$*" in *" ls-remote "*|*" fetch "*) echo x >> "{asked}"; {error}exit 1 ;; esac'
    env = programs(tmp_path / "x", git=f'{no_answer}\nexec "{real}" "$@"')

    out = research("code", folder, f"{calc}{version}", env=env)

    has(out, f"{calc}: {revision(calc, 'origin/main')} is ")
    has(out, f"; FETCH FAILED: {why}\n")
    assert asked.read_text() == "x\n"


@pytest.mark.parametrize(
    ("warnings", "why"),
    [
        ([], "Permission denied (publickey)."),
        (["Warning: Permanently added (ED25519) to the list of known hosts."], "Permission denied (publickey)."),
        (
            ["** WARNING: connection is not using a post-quantum key exchange algorithm.", "** The server is old."],
            "Permission denied (publickey).",
        ),
        (["@" * 59, "@    WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!     @"], "@    WARNING: REMOTE HOST"),
        (
            ["remote: ", f"remote: {'=' * 72}", "remote: ", "remote: ERROR: The project could not be found."],
            "remote: ERROR: The project could not be found.",
        ),
        (
            ["warning: auto-detection of host provider took too long (>2000ms)", "fatal: Authentication failed for x"],
            "fatal: Authentication failed for x",
        ),
        (["fatal: warning: the login failed"], "fatal: warning: the login failed"),
    ],
    ids=[
        "no warning",
        "a new host",
        "an old server",
        "a changed host",
        "a frame of GitLab",
        "a slow login",
        "a reason with the word warning",
    ],
)
def test_code_gives_the_reason_and_not_the_warning_of_ssh(calc, folder, tmp_path, warnings, why):
    out = research("code", folder, calc, env=refused_by_ssh(calc, tmp_path, *warnings))

    has(out, f"; FETCH FAILED: {why}")


@pytest.fixture
def silent_origin(calc):
    """calc has an HTTP origin that takes each connection. It lists its refs when it is told to, and answers nothing else."""
    server, answers = socket.create_server(("127.0.0.1", 0)), {"list": False}

    def serve(connection):
        request = connection.recv(65536)
        if answers["list"] and request.startswith(b"GET "):
            command = ["git", "upload-pack", "--stateless-rpc", "--advertise-refs", calc.parent.parent / "origin.git"]
            refs = subprocess.run(command, stdout=subprocess.PIPE, check=True).stdout
            kind = b"Content-Type: application/x-git-upload-pack-advertisement\r\nConnection: close\r\n\r\n"
            connection.sendall(b"HTTP/1.1 200 OK\r\n" + kind + b"001e# service=git-upload-pack\n0000" + refs)
        else:
            # not for ever: a script with no limit of its own must fail the test, and not hold it
            time.sleep(10)
        connection.close()

    def accept():
        while True:
            try:
                connection, _ = server.accept()
            except OSError:
                return
            threading.Thread(target=serve, args=(connection,), daemon=True).start()

    threading.Thread(target=accept, daemon=True).start()
    git(calc, "remote", "set-url", "origin", f"http://127.0.0.1:{server.getsockname()[1]}/x.git")
    yield answers
    server.close()


@pytest.mark.parametrize("silent", ["the list", "the fetch"])
def test_code_ends_when_an_http_origin_stays_silent(calc, folder, silent_origin, silent):
    known = revision(calc, "origin/main")
    if silent == "the fetch":
        mate = mate_of(calc)
        commit(mate, "new.go", "package calc\n", "new")
        git(mate, "push", "-q", "origin", "main")
        silent_origin["list"] = True

    out = research("code", folder, calc, env={"GIT_HTTP_LOW_SPEED_TIME": "1", "no_proxy": "127.0.0.1"})

    has(out, f"{calc}: {known} is origin/main of ")
    assert re.search("; FETCH FAILED: .*Operation too slow", out)


def test_code_waits_30_seconds_for_an_http_origin(calc, folder, tmp_path, monkeypatch):
    calls, real = tmp_path / "calls", shutil.which("git")
    monkeypatch.delenv("GIT_HTTP_LOW_SPEED_TIME", raising=False)
    log = f'echo "$GIT_HTTP_LOW_SPEED_LIMIT $GIT_HTTP_LOW_SPEED_TIME" >> "{calls}"'
    env = programs(tmp_path / "x", git=f'case "$*" in *" ls-remote "*|*" fetch "*) {log} ;; esac\nexec "{real}" "$@"')

    has(research("code", folder, calc, env=env), " is origin/main of ")

    assert calls.read_text().splitlines() == ["1 30"] * 2


def test_code_says_that_origin_did_not_list_the_version(calc, folder, tmp_path):
    real = shutil.which("git")
    no_version = 'case "$*" in *" ls-remote origin refs/heads/"*) exit 1 ;; esac'
    env = programs(tmp_path / "x", git=f'{no_version}\nexec "{real}" "$@"')

    out = research("code", folder, f"{calc}@main", env=env)

    has(out, f"{calc}: {revision(calc, 'origin/main')} is main of ")
    has(out, "; FETCH FAILED: origin did not list its branches and tags\n")


def test_code_says_that_a_repo_has_no_origin(calc, folder):
    git(calc, "remote", "remove", "origin")

    has_line(research("code", folder, calc), f"{calc}: NO COMMIT of origin/main: no origin")
    has(research("code", folder, f"{calc}@main"), ".txt; no origin\n")


def test_code_says_that_a_folder_has_no_repo_or_is_not_there(folder, tmp_path):
    empty, longer, gone = tmp_path / "empty", tmp_path / "empty@old", tmp_path / "gone"
    empty.mkdir()
    longer.mkdir()

    out = research("code", folder, empty, gone, f"{empty}@pkg@1", f"{longer}@main", f"{gone}@pkg@1")

    assert out.splitlines() == [
        f"{empty}: NO REPO",
        f"{gone}: NO SUCH FOLDER",
        f"{empty}: NO REPO",
        f"{longer}: NO REPO",
        f"{gone}@pkg@1: NO SUCH FOLDER",
    ]


def test_code_says_that_the_fetch_of_a_version_failed(calc, folder, tmp_path):
    tag, _ = push_version(calc, "light tag")
    real = shutil.which("git")
    env = programs(tmp_path / "x", git=f'case "$*" in *" fetch "*refs/tags/*) exit 1 ;; esac\nexec "{real}" "$@"')

    out = research("code", folder, f"{calc}@{tag}", env=env)

    has_line(out, f"{calc}: NO COMMIT of {tag}: origin has {tag}, and its fetch failed")


def test_code_asks_origin_with_no_prompt(calc, folder, tmp_path, monkeypatch):
    version, _ = push_version(calc, "light tag")
    calls, real = tmp_path / "calls", shutil.which("git")
    monkeypatch.delenv("GIT_SSH_COMMAND", raising=False)
    log = f'echo "$GIT_TERMINAL_PROMPT $GIT_SSH_COMMAND" >> "{calls}"'
    env = programs(tmp_path / "x", git=f'case "$*" in *" ls-remote "*|*" fetch "*) {log} ;; esac\nexec "{real}" "$@"')
    # a global or system config of the user can hold a core.sshCommand
    env |= {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}

    has(research("code", folder, f"{calc}@{version}", env=env), f" is {version} of ")

    assert calls.read_text().splitlines() == ["0 ssh -o BatchMode=yes -o ConnectTimeout=5"] * 4


@pytest.mark.parametrize("known", [True, False])
def test_code_names_the_failed_fetch_for_a_commit_id(calc, folder, tmp_path, known):
    sha = revision(calc) if known else push_new_code(calc)
    (tmp_path / "x").mkdir()
    no_fetch = git_that(tmp_path / "x", "fetch", "{ echo no space >&2; exit 1; }")

    out = research("code", folder, f"{calc}@{sha}", env=no_fetch)

    has(out, f"{calc}: {sha} is {sha} of " if known else f"{calc}: NO COMMIT of {sha}: ")
    has(out, "FETCH FAILED: no space; origin has no branch and no tag of this name\n")


def test_code_names_the_failed_fetch_of_all_branches(calc, folder, tmp_path):
    _, sha = push_version(calc, "branch")
    (tmp_path / "x").mkdir()
    all_branches = "'+refs/heads/*:refs/remotes/origin/*'"
    env = git_that(tmp_path / "x", all_branches, "{ echo no space >&2; exit 1; }")

    out = research("code", folder, f"{calc}@{sha}", env=env)

    why = "FETCH FAILED: no space; origin has no branch and no tag of this name"
    has_line(out, f"{calc}: NO COMMIT of {sha}: {why}")


def test_code_needs_no_fetch_for_a_commit_that_the_clone_has(calc, folder, tmp_path):
    (tmp_path / "x").mkdir()

    out = research("code", folder, f"{calc}@main", env=git_that(tmp_path / "x", "fetch", "exit 1"))

    has(out, f"{calc}: {revision(calc)} is main of ")
    has(out, ".txt\n")


def test_code_says_that_the_files_that_differ_are_not_known(calc, folder, tmp_path):
    research("code", folder, calc)
    (tmp_path / "x").mkdir()

    out = research("code", folder, calc, env=git_that(tmp_path / "x", "diff", "exit 1"))

    has(out, f"{calc}: {revision(calc, 'origin/main')} is origin/main of ")
    has(out, "; the files that differ are not known\n")
    assert not list_of(folder, calc, revision(calc, "origin/main")).exists()


def test_code_gives_one_line_for_each_repo(calc, folder):
    svc = calc.parent / "svc"
    git(calc, "clone", "-q", calc.parent.parent / "origin.git", svc)
    (svc / "context").mkdir()
    (svc / "context/x").write_text("x\n")

    lines = research("code", folder, calc.parent).splitlines()

    assert [line.split(": ")[0] for line in lines] == [str(calc), str(svc)]
    assert differs(folder, calc, revision(calc)) == []
    assert differs(folder, svc, revision(svc)) == ["context/x"]
