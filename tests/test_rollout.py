import os
import time
from datetime import datetime, timedelta, timezone

import pytest

from helpers import (
    NO_CODE,
    ONE_PHASE,
    ROLLOUT_DUE,
    append,
    begin,
    commit,
    configure,
    copy_of,
    ctx_of,
    finish_round,
    git,
    git_that,
    has,
    has_line,
    has_not,
    move_base,
    old_log,
    rollout,
    script,
    start_round,
    state,
    step,
    write_options,
    write_task,
)

NO_SIGN = "rollout: not needed: no sign in the new commits"
NO_ROUND = "rollout: no started round"
NEW_SETTING = "rollout: due, reads the new commits: setting (limit.go)"
NEW_MIGRATION = "rollout: due, reads the new commits: migration (db/migrations/0002_note.sql)"
ASKED_NEW = "rollout: due, reads the new commits: the user asks for it"
ASKED_WHOLE = "rollout: due, reads the whole change: the user asks for it"
MISSING = "; review/rollout.md is missing"
WAITS = "done: the round stays open: the rollout reviewer is due and review/rollout.md is missing"

CODE = "package note\n\nconst Kind = 1\n"
NOTE = CODE + "".join(f"// note {n}\n" for n in range(1, 21))
LIMIT = 'limit := os.Getenv("NOTE_LIMIT")\n'
CLEAN_JOB = 'schedule_id="clean-old-notes",\n'
MIGRATION = "ALTER TABLE note ADD kind text;\n"
SIGNS = """package note

const create = "CREATE TABLE note (id int)"
tick := time.NewTicker(hour)
limit := os.Getenv("NOTE_LIMIT")
fast := FeatureFlag("fast_list")
client := http.Client{}
"""
NO_MORE_REVIEW = "the user: no more review"
LONG_AGO = 1767225600


def review_of(app):
    return ctx_of(app) / "review"


def make_old(*paths):
    for path in paths:
        os.utime(path, (LONG_AGO, LONG_AGO))


def refresh(app):
    return script("review.sh", "refresh", app, ctx_of(app), "-", ".")


def drop_commits(app, count):
    git(app, "reset", "-q", "--hard", f"HEAD~{count}")


def remove_line(app, word):
    note = app / "note.go"
    note.write_text("".join(line for line in note.read_text().splitlines(True) if word not in line))
    git(app, "commit", "-q", "-am", f"T-7: no {word}")


def close_round(app, number):
    """The end of a round that had the reviewer. Its report goes, so that no later round takes it for its own."""
    finish_round(app, number, "full")
    (review_of(app) / "rollout.md").unlink()


def stays_open(app):
    has_line(script("review.sh", "done", ctx_of(app)).stdout, WAITS)
    assert (review_of(app) / "ROOT.reviewed.next").is_file()


def ready_after_a_round(ready_steps, folder, files):
    app = copy_of(ready_steps, folder)
    begin(app)
    for name, text in files.items():
        commit(app, name, text, "T-7: note")
    start_round(app)
    close_round(app, 1)
    return folder


@pytest.fixture
def documents(ready_steps, tmp_path):
    """The task T-7 with a commit that has no code. The name of the folder tests must not make a new file a test."""
    app = copy_of(ready_steps, tmp_path / "tests")
    begin(app)
    names = ["README.md", "docs/notes.txt", "tests/test_note.py", "logo.png", "note.pb.go", "package-lock.json"]
    for name in names:
        (app / name).parent.mkdir(exist_ok=True)
        (app / name).write_text("note\n")
    git(app, "add", *names)
    git(app, "commit", "-q", "-m", "T-7: no code")
    return app


@pytest.fixture
def documents_reviewed(documents):
    """The task of documents after a round that did not have the reviewer."""
    start_round(documents)
    finish_round(documents, 1, "full", report=False)
    return documents


@pytest.fixture(scope="session")
def ready_noted(ready_steps, tmp_path_factory):
    return ready_after_a_round(ready_steps, tmp_path_factory.mktemp("noted"), {"note.go": NOTE})


@pytest.fixture
def noted(ready_noted, tmp_path):
    """The task T-7 with one commit of plain code, after a round that had the reviewer."""
    return copy_of(ready_noted, tmp_path)


@pytest.fixture(scope="session")
def ready_signs(ready_steps, tmp_path_factory):
    files = {"note.go": SIGNS, "cron.go": "package note\n\n// one\n"}
    return ready_after_a_round(ready_steps, tmp_path_factory.mktemp("signs"), files)


@pytest.fixture
def signs(ready_signs, tmp_path):
    """The task T-7 with five signs in note.go, after a round that had the reviewer."""
    return copy_of(ready_signs, tmp_path)


def test_a_change_with_no_code_does_not_need_the_reviewer(documents):
    has_line(start_round(documents), NO_CODE)

    has_line(state(documents), NO_CODE)
    step(documents, "state")
    has_line((ctx_of(documents) / "state.md").read_text(), NO_CODE)


def test_a_new_file_of_code_that_is_not_committed_counts(documents):
    (documents / "note.go").write_text(CODE)

    has_line(start_round(documents), ROLLOUT_DUE)


def test_a_document_that_is_not_utf_8_hides_no_code(documents):
    (documents / "README.md").write_bytes(b"note\ncaf\xe9\n")
    git(documents, "add", "README.md")
    commit(documents, "note.go", CODE, "T-7: bytes in a document")

    has_line(start_round(documents, env={"LC_ALL": "en_US.UTF-8"}), ROLLOUT_DUE)


def test_a_request_starts_the_reviewer_in_a_round_of_documents(documents):
    start_round(documents)

    has_line(rollout(documents, "ask"), ASKED_WHOLE + MISSING)

    stays_open(documents)


def test_a_round_that_does_not_need_the_reviewer_ends_with_no_report(documents_reviewed):
    review = review_of(documents_reviewed)
    assert (review / "ROOT.reviewed").is_file()
    assert not (review / "ROOT.reviewed.next").exists()

    has_line(rollout(documents_reviewed, "ask"), NO_ROUND)


def test_a_request_in_a_later_round_of_documents_outlives_a_new_start(documents_reviewed):
    commit(documents_reviewed, "README.md", "more\n", "T-7: more documents")
    has(start_round(documents_reviewed), "round 2: full")

    has_line(rollout(documents_reviewed, "ask"), ASKED_WHOLE + MISSING)

    commit(documents_reviewed, "README.md", "one more\n", "T-7: one more document")
    has_line(start_round(documents_reviewed), ASKED_WHOLE)


def test_the_first_code_after_rounds_of_documents_is_due(documents_reviewed):
    commit(documents_reviewed, "note.go", CODE, "T-7: note")

    out = start_round(documents_reviewed)

    has_line(out, ROLLOUT_DUE)
    has(out.rstrip("\n").split("\n")[-1], "round 2: ")


def test_a_round_of_an_earlier_version_with_no_decision_is_due(documents_reviewed):
    commit(documents_reviewed, "note.go", CODE, "T-7: note")
    start_round(documents_reviewed)
    (review_of(documents_reviewed) / "rollout.next").unlink()

    has_line(state(documents_reviewed), ROLLOUT_DUE + MISSING)


# an agent writes "No findings." when it has none: an empty report is a write that failed
@pytest.mark.parametrize("empty", [False, True], ids=["no report", "an empty report"])
def test_a_round_stays_open_without_the_report_of_the_reviewer(begun, empty):
    commit(begun, "note.go", CODE, "T-7: note")
    start_round(begun)
    if empty:
        (review_of(begun) / "rollout.md").touch()

    has_line(state(begun), ROLLOUT_DUE + MISSING)
    stays_open(begun)


@pytest.mark.parametrize(
    ("sign", "file", "line"),
    [
        ("migration", "db/migrations/0002_note.sql", MIGRATION),
        ("data schema", "store/tables.go", 'const create = "CREATE TABLE note (id int)"'),
        ("data schema", "store/report.sql", "select 1;"),
        ("background job", "jobs/clean.py", CLEAN_JOB),
        ("background job", "cron/clean.py", "x = 1"),
        ("background job", "ci/clean.yaml", 'cron: "0 3 * * *"'),
        ("setting", "cmd/main.go", LIMIT),
        ("setting", "conf/port.go", 'Port string `env:"PORT"`'),
        ("setting", "deploy/values.yaml", "limit: 1"),
        ("flag", "notes/list.py", 'if FeatureFlag("fast_list"):'),
        ("flag", "notes/fast.py", "FAST_LIST_ENABLED = True"),
        ("API contract", "api/note.proto", "string kind = 3;"),
        ("API contract", "api/openapi.yaml", "title: note"),
        ("API contract", "docs/openapi.yaml", "title: note"),
        ("external call", "notes/send.py", "httpx.post(url, json=note)"),
        ("external call", "web/send.ts", "axios.post(url)"),
    ],
)
def test_a_sign_in_a_new_commit_is_due(noted, sign, file, line):
    commit(noted, file, line, f"T-7: {sign}")

    has_line(start_round(noted), f"rollout: due, reads the new commits: {sign} ({file})")


def test_a_round_names_each_sign(noted):
    commit(noted, "jobs/clean.py", CLEAN_JOB + "httpx.post(url, json=note)\n", "T-7: two signs")

    out = start_round(noted)

    has_line(
        out,
        "rollout: due, reads the new commits: background job (jobs/clean.py), external call (jobs/clean.py)",
    )
    has(out, "round 2: full")


def test_a_sign_after_bytes_that_are_not_utf_8_is_due(noted):
    (noted / "limit.go").write_bytes(b"// \xff\xfe\n" + LIMIT.encode())
    commit(noted, "limit.go", "", "T-7: bytes")

    has_line(start_round(noted), NEW_SETTING)


@pytest.mark.parametrize(
    ("file", "text"),
    [
        ("note.go", "// micron, crony\nFAST_ENABLED_AT = 1\n"),
        ("note.go", "// plain\n"),
        ("note_test.go", 'package note\n\nvar limit = os.Getenv("NOTE_LIMIT")\n'),
    ],
    ids=["a sign word in a longer word", "plain code", "a sign only in a test"],
)
def test_a_new_commit_with_no_sign_does_not_need_the_reviewer(noted, file, text):
    commit(noted, file, text, "T-7: plain")

    has_line(start_round(noted), NO_SIGN)


@pytest.mark.parametrize(
    ("sign", "word"),
    [
        ("data schema", "CREATE TABLE"),
        ("background job", "time.NewTicker"),
        ("setting", "os.Getenv"),
        ("flag", "FeatureFlag"),
        ("external call", "http.Client"),
    ],
)
def test_a_commit_that_only_removes_a_sign_is_due(signs, sign, word):
    remove_line(signs, word)

    has_line(start_round(signs), f"rollout: due, reads the new commits: {sign} (note.go)")


def test_the_header_of_a_diff_is_no_sign(signs):
    commit(signs, "cron.go", "// two\n", "T-7: plain")

    has_line(start_round(signs), NO_SIGN)


def test_a_migration_that_a_merge_brought_in_is_no_sign(noted):
    move_base(noted, "db/migrations/0001_base.sql", "CREATE TABLE base (id int);\n")
    git(noted, "fetch", "-q", "origin", "main")
    git(noted, "merge", "-q", "--no-edit", "origin/main")
    assert (noted / "db/migrations/0001_base.sql").is_file()
    commit(noted, "note.go", "// more\n", "T-7: more")

    has_line(start_round(noted), NO_SIGN)


@pytest.fixture
def conflict(signs):
    """A merge with a conflict in note.go, not committed. The file has the text of the branch, with no retry setting."""
    git(signs, "switch", "-q", "-c", "T-7-side")
    commit(signs, "note.go", 'retry := os.Getenv("NOTE_RETRY")\n', "T-7: a cron word")
    git(signs, "switch", "-q", "T-7")
    commit(signs, "note.go", "// plain\n", "T-7: behind the feature flag")
    git(signs, "merge", "-q", "--no-commit", "-X", "ours", "T-7-side")
    return signs


def test_the_conflict_markers_of_a_merge_are_no_sign(conflict):
    commit(conflict, "note.go", 'retry := os.Getenv("NOTE_RETRY")\n', "T-7: a merge that keeps both sides")

    has_line(start_round(conflict), NO_SIGN)


def test_a_merge_that_drops_a_setting_by_hand_is_due(conflict):
    git(conflict, "commit", "-q", "-m", "T-7: a merge that drops a setting")

    has_line(start_round(conflict), "rollout: due, reads the new commits: setting (note.go)")


@pytest.mark.parametrize(
    ("kind", "name", "earlier_version"),
    [("auto", "full", False), ("auto", "delta", True), ("full", "full", False)],
    ids=["a later round", "delta of an earlier version", "asked for"],
)
def test_a_refresh_keeps_the_kind_of_the_round(noted, kind, name, earlier_version):
    commit(noted, "db/migrations/0002_note.sql", MIGRATION, "T-7: a migration")
    start_round(noted, kind=kind)
    files = [review_of(noted) / "ROOT.reviewed.next", review_of(noted) / "round.next"]
    if earlier_version:
        files.pop().unlink()
    has_line(state(noted), f"round: {name}")

    make_old(*files)
    refresh(noted)

    has_line(state(noted), f"round: {name}")


@pytest.mark.parametrize("kind_file", [True, False], ids=["0.1.24", "a version with no round.next"])
def test_a_started_delta_round_of_an_earlier_version_ends_and_brings_a_review(noted, kind_file):
    commit(noted, "note.go", "// plain\n", "T-7: plain")
    start_round(noted)
    if kind_file:
        (review_of(noted) / "round.next").write_text("delta\n")
    else:
        (review_of(noted) / "round.next").unlink()
    has_line(state(noted), "round: delta")

    finish_round(noted, 2, "delta", report=False)

    out = state(noted)
    has(out, "review: the last round read only new commits")
    has_line(out, "next: review")
    has(start_round(noted), "round 3: full (the last round read only new commits)")


def test_the_kind_of_an_earlier_round_does_not_count(noted):
    commit(noted, "jobs/clean.py", CLEAN_JOB, "T-7: job")
    start_round(noted)
    review = review_of(noted)
    (review / "round.next").write_text("full\n")
    (review / "APP.reviewed.next").touch()
    make_old(review / "round.next", review / "APP.reviewed.next")

    has_line(state(noted), "round: delta")


def test_the_decision_of_an_earlier_round_does_not_count(noted):
    commit(noted, "note.go", "// plain\n", "T-7: plain")
    start_round(noted)
    decision = review_of(noted) / "rollout.next"
    decision.write_text("due, reads the new commits: flag (old.go)\n")
    make_old(decision)

    has_line(state(noted), NO_SIGN)


def test_code_that_changed_after_the_start_leaves_no_decision(noted):
    commit(noted, "limit.go", LIMIT, "T-7: limit")
    start_round(noted)
    commit(noted, "note.go", "// late\n", "T-7: late")

    out = state(noted)

    has(out, "the round starts again")
    has_not(out, "rollout:")


def test_a_closed_round_leaves_no_kind(noted):
    commit(noted, "note.go", "// plain\n", "T-7: plain")
    start_round(noted)
    assert (review_of(noted) / "round.next").is_file()

    close_round(noted, 2)

    assert not (review_of(noted) / "round.next").exists()


def test_a_full_round_with_no_new_commit_does_not_need_the_reviewer(noted):
    has_line(start_round(noted, kind="full"), "rollout: not needed: no new commit since the last round")

    assert not (review_of(noted) / "ROOT.delta.diff").exists()
    has_line(rollout(noted, "ask"), ASKED_WHOLE + MISSING)


def test_a_full_round_with_no_new_commit_is_due_when_no_round_had_the_reviewer(noted):
    (review_of(noted) / "rollout.done").unlink()

    has_line(start_round(noted, kind="full"), ROLLOUT_DUE)


def test_the_reviewer_reads_only_the_new_commits_in_a_full_round(noted):
    commit(noted, "db/migrations/0002_note.sql", MIGRATION, "T-7: a migration")

    out = start_round(noted, kind="full")

    has_line(out, NEW_MIGRATION)
    has(out, "round 2: full (asked for)")
    delta = (review_of(noted) / "ROOT.delta.diff").read_text()
    has(delta, "+ALTER TABLE note ADD kind text;")
    has_not(delta, "+const Kind = 1")
    has_line(state(noted), NEW_MIGRATION + MISSING)


def test_a_full_round_of_an_earlier_version_reads_the_whole_change(noted):
    commit(noted, "db/migrations/0002_note.sql", MIGRATION, "T-7: a migration")
    start_round(noted, kind="full")
    for name in ("rollout.next", "round.next", "ROOT.delta.diff"):
        (review_of(noted) / name).unlink()

    out = state(noted)

    has(out, "rollout: due, reads the whole change: migration (")
    has_line(out, "round: full")


# the user asks for the reviewer: a new start keeps the request until a round with a report is closed


def test_a_report_of_an_earlier_round_does_not_answer_a_request(noted):
    commit(noted, "note.go", "// plain\n", "T-7: plain")
    start_round(noted)
    report = review_of(noted) / "rollout.md"
    report.write_text("No findings.\n")
    make_old(report)

    has_line(rollout(noted, "ask"), ASKED_NEW + MISSING)

    stays_open(noted)


def test_a_request_in_a_round_with_a_sign_keeps_the_sign(noted):
    commit(noted, "limit.go", LIMIT, "T-7: limit")
    start_round(noted)

    has(rollout(noted, "ask"), NEW_SETTING)

    commit(noted, "note.go", "// one\n", "T-7: one")
    has_line(start_round(noted), NEW_SETTING)


@pytest.fixture
def asked(noted):
    """The user asked in a round with a sign, and the round started again with no sign."""
    commit(noted, "limit.go", LIMIT, "T-7: limit")
    start_round(noted)
    rollout(noted, "ask")
    drop_commits(noted, 1)
    commit(noted, "note.go", "// two\n", "T-7: two")
    return noted


def test_a_request_outlives_the_sign(asked):
    has_line(start_round(asked), ASKED_NEW)

    has_line(state(asked), ASKED_NEW + MISSING)
    has(script("review.sh", "done", ctx_of(asked)).stdout, "done: the round stays open")


def test_a_closed_round_ends_the_request(asked):
    start_round(asked)
    close_round(asked, 2)
    commit(asked, "note.go", "// three\n", "T-7: three")

    has_line(start_round(asked), NO_SIGN)


@pytest.fixture
def asked_with_no_sign(noted):
    """The user asked in a round that does not need the reviewer."""
    commit(noted, "note.go", "// three\n", "T-7: three")
    start_round(noted)
    has(rollout(noted, "ask"), ASKED_NEW)
    return noted


def test_a_request_outlives_a_new_start_until_a_sign_comes(asked_with_no_sign):
    commit(asked_with_no_sign, "note.go", "// four\n", "T-7: four")
    has_line(start_round(asked_with_no_sign), ASKED_NEW)

    commit(asked_with_no_sign, "limit.go", LIMIT, "T-7: limit")
    has_line(start_round(asked_with_no_sign), NEW_SETTING)


def test_a_refresh_takes_the_code_of_now_and_keeps_the_request(asked_with_no_sign):
    review = review_of(asked_with_no_sign)
    make_old(review / "rollout.next")
    append(asked_with_no_sign / "note.go", "// not committed\n")
    (asked_with_no_sign / "new.go").write_text("// new\n")

    refresh(asked_with_no_sign)

    has_line((review / "ROOT.diff").read_text(), "+// not committed")
    has_line((review / "ROOT.untracked").read_text(), f"{asked_with_no_sign}/new.go")
    has(rollout(asked_with_no_sign), ASKED_NEW)


def test_a_request_outlives_a_round_that_ends_early(asked_with_no_sign):
    drop_commits(asked_with_no_sign, 1)
    has(start_round(asked_with_no_sign), "round: nothing to review")
    assert not (review_of(asked_with_no_sign) / "round.next").exists()

    commit(asked_with_no_sign, "note.go", "// five\n", "T-7: five")
    has_line(start_round(asked_with_no_sign), ASKED_NEW)
    has_line(start_round(asked_with_no_sign, kind="full"), ASKED_WHOLE)


def test_a_request_with_each_commit_reviewed_has_no_round(noted):
    has(start_round(noted), "round: nothing to review")

    has_line(rollout(noted, "ask"), NO_ROUND)


@pytest.fixture
def asked_for_the_whole(noted):
    """The user asked in a full round with no new commit."""
    start_round(noted, kind="full")
    has(rollout(noted, "ask"), ASKED_WHOLE)
    return noted


def test_a_full_round_answers_a_request_after_a_round_with_nothing_to_review(asked_for_the_whole):
    git(asked_for_the_whole, "commit", "-q", "--amend", "-m", "T-7: a new message")
    has(start_round(asked_for_the_whole), "round: nothing to review")

    has_line(start_round(asked_for_the_whole, kind="full"), ASKED_WHOLE)


def test_a_request_for_the_whole_change_does_not_shrink(asked_for_the_whole):
    commit(asked_for_the_whole, "note.go", "// six\n", "T-7: six")
    has_line(start_round(asked_for_the_whole), ASKED_WHOLE)

    has(rollout(asked_for_the_whole, "ask"), ASKED_WHOLE)

    commit(asked_for_the_whole, "limit.go", LIMIT, "T-7: limit")
    has_line(start_round(asked_for_the_whole), ASKED_WHOLE)


def test_a_request_in_a_full_round_of_an_earlier_version_does_not_shrink(noted):
    commit(noted, "limit.go", LIMIT, "T-7: limit")
    start_round(noted, kind="full")
    for name in ("rollout.next", "ROOT.delta.diff"):
        (review_of(noted) / name).unlink()
    has(rollout(noted, "ask"), "rollout: due, reads the whole change: setting (limit.go)")

    commit(noted, "limit.go", LIMIT, "T-7: limit")
    has_line(start_round(noted), ASKED_WHOLE)

    drop_commits(noted, 2)
    commit(noted, "note.go", "// seven\n", "T-7: seven")
    has_line(start_round(noted), ASKED_WHOLE)


# after a dropped review the State block names each commit with a sign that no finished round reviewed


def not_checked(app, text, name="ROOT"):
    return f"rollout: not checked: {name}: {git(app, 'rev-parse', 'HEAD')[:10]} T-7: {text}"


def job_line(app, name, text="notes"):
    """A commit with a job, and the line that names it."""
    commit(app, f"jobs/{name}.py", f'schedule_id="{name}-notes",\n', f"T-7: {name} {text}")
    return not_checked(app, f"{name} {text}: background job (jobs/{name}.py)")


@pytest.fixture
def job(noted):
    """The line of a job that came after the last round. The review is not dropped."""
    return job_line(noted, "clean", "old notes")


@pytest.fixture
def dropped(noted, job):
    step(noted, "skip", "review", NO_MORE_REVIEW)
    return noted


def test_plain_code_after_a_dropped_review_is_not_named(noted):
    commit(noted, "note.go", "// after\n", "T-7: after the review")
    step(noted, "skip", "review", NO_MORE_REVIEW)

    out = state(noted)

    has_line(out, "next: finish")
    has_not(out, "rollout:")


def test_only_a_sign_that_no_round_saw_is_named(noted):
    limit = noted / "limit.go"
    limit.write_text(f"package note\n\n{LIMIT}")
    has_line(start_round(noted), NEW_SETTING)
    close_round(noted, 2)
    step(noted, "skip", "review", NO_MORE_REVIEW)

    commit(noted, "limit.go", "// plain\n", "T-7: limit")
    has_not(state(noted), "rollout: not checked")

    commit(noted, "limit.go", 'var most = os.Getenv("NOTE_MOST")\n', "T-7: most")
    has_line(state(noted), not_checked(noted, "most: setting (limit.go)"))


def test_a_job_after_a_dropped_review_is_named(dropped, job):
    out = state(dropped)

    has_line(out, job)
    has_line(out, "next: finish")
    step(dropped, "state")
    has_line((ctx_of(dropped) / "state.md").read_text(), job)


def test_the_state_block_does_not_fetch_the_base(dropped):
    move_base(dropped, "main9.go", "// base\n")
    before = git(dropped, "rev-parse", "origin/main")

    state(dropped)

    assert git(dropped, "rev-parse", "origin/main") == before
    assert git(dropped, "ls-remote", "origin", "refs/heads/main").split()[0] != before.strip()


def test_a_started_round_with_no_triage_keeps_the_job(dropped, job):
    start_round(dropped)

    has_line(state(dropped), job)


def test_a_job_asks_for_no_setting_and_no_limit(dropped, job):
    write_options(dropped)

    out = state(dropped)

    has_line(out, job)
    has(out, "settings: spec")
    has_not(out, "settings: ask")
    has_not(out, "limit:")


@pytest.fixture
def merged_by_hand(dropped):
    """The task of dropped after a merge of the base, where the merge commit adds a job of its own."""
    move_base(dropped, "db/migrations/0003_other.sql", "CREATE TABLE other (id int);\n")
    git(dropped, "fetch", "-q", "origin", "main")
    git(dropped, "merge", "-q", "--no-commit", "--no-ff", "origin/main")
    commit(dropped, "jobs/merge.py", 'schedule_id="merge-notes",\n', "T-7: a merge by hand")
    return dropped


def test_a_job_that_a_merge_adds_by_hand_is_named(merged_by_hand):
    line = not_checked(merged_by_hand, "a merge by hand: background job (jobs/merge.py)")

    has_line(state(merged_by_hand), line)


def test_a_merge_that_git_cannot_show_hides_no_other_job(merged_by_hand, job, tmp_path):
    has_line(state(merged_by_hand, env=git_that(tmp_path, "--remerge-diff", "exit 128")), job)


def test_a_job_is_not_named_while_the_review_is_not_dropped(noted, job):
    out = state(noted)

    has_line(out, "next: review")
    has_not(out, "rollout: not checked")


def test_a_commit_that_only_removes_a_setting_is_named(signs):
    remove_line(signs, "os.Getenv")
    step(signs, "skip", "review", NO_MORE_REVIEW)

    has_line(state(signs), not_checked(signs, "no os.Getenv: setting (note.go)"))


@pytest.mark.parametrize(
    "steps_before",
    [
        [],
        [f"skip: review — {NO_MORE_REVIEW}", "review: started", "review: done — round 7, delta"],
        ["skip: review full — the user: no closing pass"],
    ],
    ids=["no skip", "a review after the skip", "only the closing pass was dropped"],
)
def test_a_finish_that_ended_with_a_review_named_no_job(noted, job, steps_before):
    for line in steps_before:
        old_log(ctx_of(noted), line)
    step(noted, "done", "finish", "squashed, a conflict resolved by hand")
    step(noted, "skip", "review", NO_MORE_REVIEW)

    has_line(state(noted), job)


@pytest.mark.parametrize("asks", [False, True], ids=["it ends", "it asks and ends"])
def test_a_review_that_ends_after_its_drop_names_the_job_until_finish_ends(noted, job, asks):
    step(noted, "started", "review")
    step(noted, "skip", "review", NO_MORE_REVIEW)
    if asks:
        old_log(ctx_of(noted), "review: started, to ask")
    step(noted, "done", "review", "round 7")
    has_line(state(noted), job)

    step(noted, "done", "finish", "squashed")

    has_not(state(noted), "rollout: not checked")


def test_a_job_is_named_until_finish_ends(dropped, job):
    has_line(state(dropped), job)

    step(dropped, "done", "finish", "squashed")

    has_not(state(dropped), "rollout: not checked")


def job_at(app, seconds, name):
    """A job in a commit of this time. Its clock is UTC."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("GIT_COMMITTER_DATE", f"{seconds} +0000")
        return job_line(app, name)


def finish_ends(app, when):
    append(ctx_of(app) / "log.md", f"- {when:%Y-%m-%d %H:%M} finish: done — squashed again\n")


@pytest.fixture
def tomorrow():
    return int(time.time()) + 86400


@pytest.fixture
def later_job(dropped, tomorrow):
    """The line of a job that came a day after finish ended."""
    step(dropped, "done", "finish", "squashed")
    return job_at(dropped, tomorrow, "count")


def test_only_a_job_after_finish_is_named(dropped, later_job):
    out = state(dropped)

    has_line(out, later_job)
    has_not(out, "jobs/clean.py")


def test_a_finish_that_stopped_names_no_job(dropped, later_job, tomorrow):
    step(dropped, "started", "finish")
    report = ctx_of(dropped) / "reports/finish.md"
    report.parent.mkdir()
    report.write_text("# Finish: T-7\n\n## Preview\n\nSTOP: x\n")
    os.utime(report, (tomorrow, tomorrow))

    has_line(state(dropped), later_job)


def test_a_second_finish_names_the_later_job(dropped, later_job, tomorrow):
    finish_ends(dropped, datetime.fromtimestamp(tomorrow))

    has_not(state(dropped), "rollout: not checked")


def test_the_times_of_finish_and_of_a_commit_are_in_one_time_zone(dropped, later_job, tomorrow):
    # half an hour after finish in UTC, so the commit's own clock shows a time before finish
    finish_ends(dropped, datetime.fromtimestamp(tomorrow, timezone(timedelta(hours=2))))
    line = job_at(dropped, tomorrow + 1800, "sum")

    has_line(state(dropped, env={"TZ": "Etc/GMT-2"}), line)


def test_an_open_pr_keeps_the_job(dropped, later_job):
    step(dropped, "done", "pr", "PR #7 https://example.com/pull/7")

    has_line(state(dropped), later_job)


@pytest.mark.parametrize("end", ["merged", "closed"])
def test_the_end_of_the_pr_takes_the_job_out(dropped, later_job, end):
    step(dropped, "done", "pr", f"PR #7 {end}")

    out = state(dropped)

    has_line(out, f"pr: done — PR #7 {end}")
    has_not(out, "rollout: not checked")


def test_a_job_with_no_round_at_all_is_named(begun):
    line = job_line(begun, "clean", "old notes")
    step(begun, "skip", "review", NO_MORE_REVIEW)

    has_line(state(begun), line)


def test_a_job_of_the_base_branch_is_not_named(steps):
    git(steps, "switch", "-q", "-c", "T-41", "--no-track", "origin/main")
    job_line(steps, "clean", "old notes")
    git(steps, "switch", "-q", "-c", "T-7")
    write_task(ctx_of(steps), ONE_PHASE)
    append(ctx_of(steps) / "task.md", "- **Base**: T-41\n")
    commit(steps, "plain.go", "package plain\n", "T-7: plain")
    step(steps, "skip", "review", NO_MORE_REVIEW)

    out = state(steps)

    has_line(out, "base: T-41")
    has_line(out, "next: finish")
    has_not(out, "rollout: not checked")


@pytest.fixture
def two_repos(steps, settings, tmp_path):
    """The task T-7 in a folder with the repos app and svc. After a round, app got plain code and svc a job."""
    workspace = tmp_path / "two"
    write_task(ctx_of(workspace), ONE_PHASE)
    for name in ("app", "svc"):
        git(tmp_path, "clone", "-q", tmp_path / "origin.git", workspace / name)
        configure(workspace / name, settings)
        git(workspace / name, "switch", "-q", "-c", "T-7", "--no-track", "origin/main")
        commit(workspace / name, "note.go", NOTE, "T-7: note")
    start_round(workspace, "app", "svc")
    close_round(workspace, 1)
    commit(workspace / "app", "note.go", "// plain\n", "T-7: plain")
    job_line(workspace / "svc", "clean", "old notes")
    return workspace


def test_the_signs_of_each_repo_count(two_repos):
    out = start_round(two_repos, "app", "svc")
    has_line(out, "rollout: due, reads the new commits: background job (jobs/clean.py)")

    has_line(start_round(two_repos, "app"), NO_SIGN)


def test_a_named_job_has_the_name_of_its_repo(two_repos):
    step(two_repos, "skip", "review", NO_MORE_REVIEW)

    has_line(
        state(two_repos),
        not_checked(two_repos / "svc", "clean old notes: background job (jobs/clean.py)", "svc"),
    )


DOT_REPOS = [
    (".github", "_github"),
    (".infra/app", "_infra_app"),
    ("svc/.github", "svc_.github"),
    ("my.app", "my.app"),
]


@pytest.fixture
def dot_repo(steps, tmp_path, repo):
    """A folder of make:review with a round of the repo."""
    workspace = tmp_path / "review-run"
    (workspace / repo).parent.mkdir(parents=True)
    steps.rename(workspace / repo)
    git(workspace / repo, "switch", "-q", "-c", "T-7", "--no-track", "origin/main")
    commit(workspace / repo, "note.go", "// note\n", "T-7: note")
    (workspace / "runs").write_text("run 1 round 1 head aaaaaaaaaaaa base origin/main\nfacts 1\n")
    return workspace


def dot_round(folder, repo):
    return script("review.sh", "round", folder, folder, "auto", "origin/main", repo).stdout


# the patterns that read review/ skip a file whose name starts with a dot
@pytest.mark.parametrize(("repo", "name"), DOT_REPOS)
def test_the_files_of_a_repo_have_no_dot_at_their_start(dot_repo, repo, name):
    has_line(dot_round(dot_repo, repo), ROLLOUT_DUE)

    files = "\n".join(os.listdir(dot_repo / "review"))
    has_line(files, f"{name}.diff")
    has_line(files, f"{name}.untracked")
    has_line(script("ext.sh", "state", dot_repo).stdout, "next: round 1 is started; this round's reports: none")


@pytest.mark.parametrize("repo", [repo for repo, _ in DOT_REPOS])
def test_the_finished_round_of_a_repo_is_known(dot_repo, repo):
    dot_round(dot_repo, repo)
    review = dot_repo / "review"
    (review / "rollout.md").write_text("No findings.\n")
    (review / "triage.md").write_text("## 2026-12-23 10:00 (round 1, full)\nreviewers: edge cases 0\n")
    script("review.sh", "done", dot_repo)

    has(dot_round(dot_repo, repo), "round: nothing to review since round 1")
