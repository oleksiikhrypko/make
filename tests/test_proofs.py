import pytest

from helpers import ctx_of, script, write_task

PASSED = "- **Result**: passed\n- **Commit**: . d2a033b, 0 uncommitted files\n"


@pytest.fixture
def ctx(tmp_path):
    """The folder of the task T-7, with no runs."""
    folder = ctx_of(tmp_path)
    write_task(folder)
    return folder


def write_run(ctx, name, fields=None):
    """A run of proof. With no fields, it has no summary.md."""
    run = ctx / "proofs" / name
    (run / "data").mkdir(parents=True)
    if fields is not None:
        (run / "summary.md").write_text(f"# Proof: T-7 {name}\n\n{fields}- **Where**: local\n")


def proofs(ctx):
    return script("proofs.sh", ctx).stdout


@pytest.mark.parametrize(
    "fields, expected",
    [
        (None, "interrupted, no summary.md — context/T-7/proofs/2026-12-21_15-30-05/"),
        (
            PASSED,
            "passed, . d2a033b, 0 uncommitted files — context/T-7/proofs/2026-12-21_15-30-05/summary.md",
        ),
        ("", "unknown, unknown — context/T-7/proofs/2026-12-21_15-30-05/summary.md"),
    ],
    ids=["no summary", "a result and a commit", "a summary with no Result or Commit field"],
)
def test_the_line_of_a_run(ctx, fields, expected):
    write_run(ctx, "2026-12-21_15-30-05", fields)

    assert proofs(ctx) == f"2026-12-21 15:30:05: {expected}\n"


def test_the_newest_run_is_first(ctx):
    for name in ("2026-12-21_15-30-05", "2026-12-21_16-00-00", "2026-12-20_09-00-00"):
        write_run(ctx, name, PASSED)

    times = [line.split(": ")[0] for line in proofs(ctx).splitlines()]

    assert times == ["2026-12-21 16:00:00", "2026-12-21 15:30:05", "2026-12-20 09:00:00"]


def test_a_folder_of_another_name_is_no_run(ctx):
    write_run(ctx, "notes", PASSED)

    assert proofs(ctx) == "proofs: none\n"


def test_a_task_with_no_runs(ctx):
    assert proofs(ctx) == "proofs: none\n"


def test_the_task_folder_does_not_change(ctx):
    write_run(ctx, "2026-12-21_15-30-05", PASSED)
    write_run(ctx, "2026-12-21_16-00-00")

    def content():
        return {path: path.is_file() and path.read_bytes() for path in ctx.rglob("*")}

    before = content()
    proofs(ctx)

    assert content() == before
