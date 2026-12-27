import ast
import json
import re
import subprocess
import textwrap
from datetime import datetime

import pytest

from helpers import (
    SCRIPTS,
    TABLE,
    append,
    begin,
    commit,
    ctx_of,
    git,
    has,
    has_line,
    has_not,
    history,
    preview,
    review,
    revision,
    row,
    run_round,
    script,
    state,
    step,
    write_options,
    write_rounds,
    write_task,
)

PLUGIN = SCRIPTS.parent
AGENTS = sorted((PLUGIN / "agents").glob("*.md"))
SKILLS = sorted((PLUGIN / "skills").glob("*/SKILL.md"))
REVIEWERS = ["diff-reviewer", "edge-case-hunter", "verification-gap", "spec-coverage", "rollout", "sweep"]
SCRIPT_RULE = r"Bash\(\$\{CLAUDE_PLUGIN_ROOT\}/scripts/(\S+) .*?\)"


def task_text(name):
    return (PLUGIN / f"skills/task/{name}.md").read_text()


def step_text(name):
    return task_text(f"steps/{name}")


def header(path):
    before, lines, _ = re.split(r"^---\n", path.read_text(), maxsplit=2, flags=re.MULTILINE)
    assert before == "", f"{path}: text before the header"
    return lines


def agent_header(name):
    return header(PLUGIN / f"agents/{name}.md")


def skill_header(name):
    return header(PLUGIN / f"skills/{name}/SKILL.md")


@pytest.mark.parametrize("path", AGENTS, ids=lambda path: path.stem)
def test_an_agent_has_the_name_of_its_file(path):
    has_line(header(path), f"name: {path.stem}")


@pytest.mark.parametrize("name", REVIEWERS)
def test_a_reviewer_runs_on_opus(name):
    has_line(agent_header(name), "model: opus")


@pytest.mark.parametrize("name", [name for name in REVIEWERS if name != "diff-reviewer"])
def test_a_reviewer_runs_at_effort_high(name):
    has_line(agent_header(name), "effort: high")


@pytest.mark.parametrize(("name", "effort"), [("researcher", "max"), ("research-check", "high")])
def test_an_agent_of_research_runs_on_opus_at_its_effort(name, effort):
    has_line(agent_header(name), "model: opus")
    has_line(agent_header(name), f"effort: {effort}")


@pytest.mark.parametrize("path", SKILLS, ids=lambda path: path.parent.name)
def test_a_skill_has_the_name_of_its_folder(path):
    has_line(header(path), f"name: {path.parent.name}")


TYPED = [path for path in SKILLS if path.parent.name != "show"]


@pytest.mark.parametrize("path", TYPED, ids=lambda path: path.parent.name)
def test_only_a_typed_command_starts_a_skill(path):
    has_line(header(path), "disable-model-invocation: true")


def test_an_agent_can_start_show():
    lines = skill_header("show")
    [description] = re.findall(r"^description: (.*)", lines, flags=re.MULTILINE)

    has_not(lines, "disable-model-invocation")
    # Claude Code cuts a longer one
    assert len(description) <= 1536


def test_the_guide_has_at_most_200_lines():
    assert len((PLUGIN / "skills/show/guide.md").read_text().splitlines()) <= 200


def test_the_rules_of_an_agent_have_at_most_17000_bytes():
    assert (PLUGIN / "skills/task/agent.md").stat().st_size <= 17_000


def test_the_instruction_of_the_main_session_has_at_most_14000_characters():
    assert len(task_text("SKILL")) <= 14_000


def test_the_instruction_of_the_main_session_ends_with_the_state():
    [*_, last] = task_text("SKILL").rstrip().splitlines()

    assert last == '!`${CLAUDE_PLUGIN_ROOT}/scripts/resolve.sh "${CLAUDE_PROJECT_DIR}"`'


def test_the_reader_reads_no_project_rules():
    has_line(agent_header("reader"), "omitClaudeMd: true")


@pytest.mark.parametrize("path", sorted((PLUGIN / "scripts").glob("*.py")), ids=lambda path: path.name)
def test_the_python_files_parse_with_the_grammar_of_3_9(path):
    ast.parse(path.read_text(), feature_version=(3, 9))


@pytest.mark.parametrize("path", SKILLS, ids=lambda path: path.parent.name)
def test_the_scripts_that_a_skill_may_run_exist(path):
    missing = [name for name in re.findall(SCRIPT_RULE, header(path)) if not (PLUGIN / "scripts" / name).is_file()]

    assert missing == []


@pytest.mark.parametrize(
    "skill, tool",
    [
        ("task", "Bash(${CLAUDE_PLUGIN_ROOT}/scripts/memory.sh *)"),
        ("task", "Bash(${CLAUDE_PLUGIN_ROOT}/scripts/preview.sh *)"),
        ("task", "Bash(${CLAUDE_PLUGIN_ROOT}/scripts/proofs.sh *)"),
        ("task", "Bash(${CLAUDE_PLUGIN_ROOT}/scripts/ask.sh *)"),
        ("task", "Bash(${CLAUDE_PLUGIN_ROOT}/scripts/plugin.sh state *)"),
        ("task", "Bash(${CLAUDE_PLUGIN_ROOT}/scripts/vscode.sh check *)"),
        ("task", "Bash(${CLAUDE_PLUGIN_ROOT}/scripts/vscode.sh no *)"),
        ("task", "Bash(${CLAUDE_PLUGIN_ROOT}/scripts/allow.sh check *)"),
        ("task", "Bash(${CLAUDE_PLUGIN_ROOT}/scripts/allow.sh no *)"),
        ("task", "mcp__claude-vscode__renameSession"),
        ("show", "Bash(${CLAUDE_PLUGIN_ROOT}/scripts/resolve.sh *)"),
        ("show", "Bash(${CLAUDE_PLUGIN_ROOT}/scripts/ask.sh *)"),
        ("review", "Bash(${CLAUDE_PLUGIN_ROOT}/scripts/ext.sh *)"),
        ("review", "Bash(${CLAUDE_PLUGIN_ROOT}/scripts/memory.sh *)"),
        ("research", "Bash(${CLAUDE_PLUGIN_ROOT}/scripts/resolve.sh *)"),
        ("research", "Bash(${CLAUDE_PLUGIN_ROOT}/scripts/research.sh *)"),
    ],
)
def test_a_skill_may_use_a_tool_with_no_question(skill, tool):
    has(skill_header(skill), tool)


@pytest.mark.parametrize("name", ["plugin.sh", "vscode.sh", "allow.sh"])
@pytest.mark.parametrize("mode", ["scripts/{} *)", "{} add"])
def test_the_task_skill_asks_before_it_changes_the_setup_of_the_user(name, mode):
    has_not(skill_header("task"), mode.format(name))


def test_resolve_reads_the_form_of_options(calc):
    text = task_text("settings")
    [form] = set(re.findall(r"^ *```text\n( *spec: \w+ \w+\n.*?)^ *```$", text, flags=re.MULTILINE | re.DOTALL))
    form = textwrap.dedent(form)
    values = dict(line.split(": ") for line in form.splitlines())
    git(calc, "switch", "-q", "-c", "T-1")
    write_task(calc / "context/T-1", "## Phase 1: R1 x\n\n- [ ] T001 [R1] test\n")
    (calc / "context/T-1/options").write_text(form)

    out = script("resolve.sh", calc).stdout

    steps = ", ".join(f"{step} {values[step]}" for step in ("spec", "plan", "build", "review", "fix", "record"))
    decide = {"ask": "", "recommendation": ", decide recommendation"}[values["decide"]]
    has_line(out, f"settings: {steps}, review rounds {values['review_rounds']}{decide}")
    has_not(out, "settings: ask")


HEADINGS = ["steps/review", "steps/finish", "steps/proof", "steps/outside", "steps/comments", "live-check"]


@pytest.mark.parametrize("name", HEADINGS)
def test_resolve_reads_the_round_heading_of_a_step(reviewed, name):
    text = (PLUGIN / f"skills/task/{name}.md").read_text()
    [form] = set(re.findall(r"\(round <n>, [^)]*\)", text))
    heading = f"\n## 2026-11-19 11:00 {form.replace('<n>', '2').replace('<pr or mr> <N>', 'pr 12')}\n"
    append(reviewed.ctx / "review/triage.md", heading + TABLE + row(1, decision="fix now"))

    out = state(reviewed.workspace)

    has(out, "review: 1 finding(s) decided fix now")
    has_line(out, "next: fix")


@pytest.mark.parametrize(
    "name, text, form",
    [
        ("plan", "steps/plan", r'step\.sh done "<ctx>" plan "([^"]*)"'),
        ("review", "live-check", r'step\.sh done "<ctx>" review "([^"]*)"'),
        ("outside", "live-check", r'step\.sh done "<ctx>" outside "([^"]*)"'),
        ("pr", "steps/pr", r"`(not created: [^`]*)`"),
        ("pr", "steps/pr", r"`(not updated: [^`]*)`"),
        ("review", "agent", r"the outcome say `(make:<name>: not run)`"),
        ("comments", "agent", r"the outcome say `(make:<name>: not run)`"),
    ],
    ids=["plan", "review", "outside", "pr, not created", "pr, not updated", "review, a helper fails", "comments, a helper fails"],
)
def test_resolve_reads_the_outcome_of_a_run_that_did_no_work(reviewed, name, text, form):
    [outcome] = set(re.findall(form, task_text(text)))
    step(reviewed.workspace, "wish", name, "small parts")
    step(reviewed.workspace, "started", name)

    step(reviewed.workspace, "done", name, outcome.replace("<name>", "sweep"))

    has(state(reviewed.workspace), f"wish: {name} — small parts")


@pytest.mark.parametrize("name", ["review", "outside"])
def test_done_reads_the_reviewers_line_of_a_step(reviewed, name):
    text = step_text(name)
    [form] = set(re.findall(r"`(reviewers: [^`]*<n>[^`]*)`", text))
    lines = f"\n## 2026-11-19 11:00 (round 2, full)\n{form.replace('<n>', '1')}\n"
    append(reviewed.ctx / "review/triage.md", lines + TABLE + row(1))

    out = script("review.sh", "done", reviewed.ctx).stdout

    has(out, f"the reviewers: line counts {form.count('<n>')} finding(s) and the round's table has 1 row(s)")


def test_resolve_reads_the_plugins_line_of_the_form_of_task_md(built):
    text = step_text("start")
    [line] = set(re.findall(r"^ *(- \*\*Plugins\*\*: .*\n)", text, flags=re.MULTILINE))
    append(ctx_of(built) / "task.md", line)

    has(state(built), "\nplugins: <after a no `pr-review-toolkit: no (<date>)`")


def test_proofs_reads_the_summary_form_of_proof(tmp_path):
    text = step_text("proof")
    [form] = set(re.findall(r"^ *```markdown\n(.*?)^ *```$", text, flags=re.MULTILINE | re.DOTALL))
    ctx = tmp_path / "context/T-7"
    write_task(ctx)
    run = ctx / "proofs/2026-12-21_15-30-05"
    run.mkdir(parents=True)
    (run / "summary.md").write_text(textwrap.dedent(form))

    out = script("proofs.sh", ctx).stdout

    has(out, "2026-12-21 15:30:05: passed | failed | not run, <repo> <short HEAD>")


@pytest.mark.parametrize("name", ["Light", "Normal", "Heavy"])
def test_resolve_reads_the_values_of_a_set(built, name):
    text = task_text("settings")
    names, values = (
        re.search(rf"^ *\| {first} \| (.*) \|$", text, flags=re.MULTILINE)[1].split(" | ") for first in ("Set", name)
    )
    write_options(built, **dict(zip(names, values)))

    out = state(built)

    steps = ", ".join(f"{key} {value}" for key, value in zip(names, values))
    has_line(out, f"settings: spec opus max, {steps}, review rounds 4")
    has_not(out, "settings: ask")


def test_resolve_reads_each_status_of_spec(built):
    stages = {"options": "spec: stage 3 is done", "decided": "spec: stage 4 is done", "checked": "next: review"}
    forms = set(re.findall(r"\*\*Status\*\*: ([^`\n]+)", step_text("spec")))

    assert {re.match(r"\w+", form)[0] for form in forms} == set(stages)
    for form in forms:
        (ctx_of(built) / "spec.md").write_text(f"# Spec: x\n**Status**: {form}\n")
        has(state(built), stages[re.match(r"\w+", form)[0]])


def test_research_list_reads_each_status_of_the_researcher(tmp_path):
    text = (PLUGIN / "agents/researcher.md").read_text()
    [draft] = re.findall(r"^\*\*Status\*\*: .*$", text, flags=re.MULTILINE)
    [checked] = re.findall(r"Set `(\*\*Status\*\*: [^`]+)`", text)
    folder = tmp_path / "context/research/ABC-123-2026-12-27_11-37-05"
    folder.mkdir(parents=True)
    (folder / "request.md").touch()

    for form, said in ((draft, "unfinished, the report is not checked"), (checked, "finished")):
        (folder / "report.md").write_text(f"# x\n{form}\n")
        has_line(script("research.sh", "list", tmp_path).stdout, f"2026-12-27 11:37:05 {said}: {folder}")


def test_resolve_reads_the_live_check_line_of_spec(reviewed):
    [start] = set(re.findall(r"`(- \*\*Live check\*\*: )`", step_text("spec")))
    [(yes, no)] = re.findall(r"\*\*Live check\*\*: stage 4: `([^`]+)` or `([^`]+)`", step_text("spec"))
    spec = reviewed.ctx / "spec.md"
    checked = spec.read_text()

    spec.write_text(f"{checked}{start}{yes}\n")
    has_line(state(reviewed.workspace), "live check: <where a person sees the change>")

    spec.write_text(f"{checked}{start}{no}\n")
    has_not(state(reviewed.workspace), "live check:")


def test_resolve_reads_the_result_of_the_form_of_live_check(reviewed):
    text = (PLUGIN / "skills/task/live-check.md").read_text()
    [form] = re.findall(r"^ *```markdown\n(.*?)^ *```$", text, flags=re.MULTILINE | re.DOTALL)
    [not_run] = set(re.findall(r"Set `(\*\*Result\*\*: [^`]+)`", text))
    waiting = textwrap.dedent(form)
    append(reviewed.ctx / "spec.md", "- **Live check**: yes: the State block\n")
    file = reviewed.ctx / "reports/live-check.md"
    file.parent.mkdir(exist_ok=True)

    file.write_text(waiting)
    has_line(state(reviewed.workspace), "live check: the State block")

    file.write_text(re.sub(r"\*\*Result\*\*: .*", not_run, waiting))
    has_not(state(reviewed.workspace), "live check:")


def test_the_scripts_read_the_marks_of_the_run_of_review(built):
    normal, rare = re.findall(r"^ *- `(\w+: <[^`]+>)`: ", step_text("review"), flags=re.MULTILINE)
    write_rounds(ctx_of(built), {"round 1, full": [], "round 2, full": [row(1, run=normal), row(2, run=rare)]})

    assert review(built, "done") == ""
    has_line(review(built, "advice"), "advice: fix: a normal run meets: r2 #1")


def test_the_scripts_read_the_start_of_a_missing_test_of_review(built):
    [start] = re.findall(r"starts with `([^`]+:)`", step_text("review"))
    rows = [row(1, fix=f"{start} the toll at noon", run="normal: a ride at noon")]
    write_rounds(ctx_of(built), {"round 1, full": [], "round 2, full": rows})

    has_line(review(built, "advice"), "advice: stop: only low findings and missing tests")


def test_preview_reads_the_start_of_a_defect_of_fix(built):
    [defect] = set(re.findall(r'review\.sh fixcell "<ctx>" "([^"]*<the right result>[^"]*)"', step_text("fix")))
    write_rounds(ctx_of(built), {"round 1, full": [row(n, decision="fix now") for n in (1, 2)]})
    review(built, "fixcell", defect, "r1", 1)

    assert [line[:6] for line in preview(built).splitlines()] == ["r1 #2 "]


def routes(name):
    text = step_text(name)
    if name == "review":
        return re.findall(r"^ *- `(\w+)`:", text.split("**Route**")[1].split("**Log**")[0], flags=re.MULTILINE)
    [cell] = set(re.findall(r"\broute[^\w`\n]+(`.*)", text))
    return re.findall(r"`([a-z]+)`", cell)


@pytest.mark.parametrize("name", ["review", "finish", "proof", "outside"])
def test_resolve_reads_the_routes_of_a_step(reviewed, name):
    rows = [row(number, route=route) for number, route in enumerate(routes(name), 1)]
    write_rounds(reviewed.ctx, {"round 1, full": rows})

    out = state(reviewed.workspace)

    has(out, f"review: 0 finding(s) decided fix now and not fixed yet, {len(rows)} kept finding(s) without a decision")


@pytest.fixture
def verdicts():
    """high, medium, low, false and maybe-false, as review.md writes them."""
    section = re.split(r"^ *- \*\*", step_text("review").split("**Verdict**")[1], flags=re.MULTILINE)[0]
    return re.findall(r"`([a-z-]+)`(?: \(|: )", section)


def test_low_reads_the_low_verdict(built, verdicts):
    _, _, low, _, _ = verdicts
    rows = [row(number, verdict=verdict) for number, verdict in enumerate(verdicts, 1)]
    write_rounds(ctx_of(built), {"round 1, full": rows})

    out = review(built, "low")

    assert [line.split(", patch")[0] for line in out.splitlines()] == [f"r1 #3 [fix now] {low}"]


def test_history_reads_the_verdicts(built, verdicts):
    fixed = [row(n, verdict=verdict, decision=f"fixed 2026-12-01 aaaaaa{n}") for n, verdict in enumerate(verdicts, 1)]
    kept = [row(n, verdict=verdict, evidence=verdict) for n, verdict in enumerate(verdicts, 1)]
    write_rounds(ctx_of(built), {"round 1, full": fixed, "round 2, full": kept, "round 3, full": [row(1)]})

    out = history(built, "r3", "1")

    has_line(out, "patches: api/rates.py (fare): 2 (aaaaaa1, aaaaaa2)")
    assert re.findall("reason: (.*)", out) == verdicts[3:]


@pytest.mark.parametrize("name", ["review", "comments", "finish", "proof"])
def test_history_reads_the_place_of_a_step(built, name):
    [place] = set(re.findall(r"`([^`]+:\d+ \([^`]+\))`", step_text(name)))
    file, names = re.fullmatch(r"(.*):\d+ \((.*)\)", place).groups()
    write_rounds(ctx_of(built), {"round 1, full": [row(1, place=place)]})

    patches = [line for line in history(built, "r1", "1").splitlines() if line.startswith("patches:")]

    assert patches == [f"patches: {file} ({function}): 0" for function in names.split(", ")]


def test_history_reads_the_note_of_a_low_decision(built):
    [form] = set(re.findall(r'"(no question: r<n> #<k> low [^"]+)"', step_text("fix")))
    values = {"<n>": "1", "<k>": "1", "<route>": "intent", "<decision>": "leave", "[ — <why>]": " — the unit"}
    for placeholder, value in values.items():
        form = form.replace(placeholder, value)
    left = row(1, verdict="low", route="intent", decision="leave")
    write_rounds(ctx_of(built), {"round 1, full": [left], "round 2, full": [row(1)]})
    step(built, "note", form)

    has_line(history(built, "r2", "1"), "  decided with no question: the unit")


@pytest.mark.parametrize("name", ["SKILL", "record"])
def test_the_log_search_finds_each_decision_with_no_question(built, name):
    main = task_text("SKILL") + task_text("showing")
    text = main if name == "SKILL" else step_text(name)
    [searched] = set(re.findall(r"grep -F '([^']*)' \"<ctx>/log\.md\"", text))
    notes = re.findall(r'step\.sh note "<ctx>" "(?!<[^<>]*>")([^"]+)"', main + task_text("agent") + step_text("fix"))
    for note in notes:
        step(built, "note", note)

    found = [line for line in (ctx_of(built) / "log.md").read_text().splitlines() if searched in line]

    assert notes != []
    assert len(found) == len(notes)


def test_the_log_search_of_fix_finds_the_note_of_a_low_decision(built):
    [searched] = set(re.findall(r'grep -F "([^"]*)" "<ctx>/log\.md"', step_text("fix")))
    [note] = set(re.findall(r'"(no question: r<n> #<k> low [^"]+)"', step_text("fix")))
    step(built, "note", note)

    has((ctx_of(built) / "log.md").read_text(), searched)


def test_the_scripts_read_the_decisions_of_fix(built):
    [form] = set(re.findall(r'review\.sh decide "<ctx>" "<([^>"]+)>"', step_text("fix")))
    [fixed] = set(re.findall(r"`(fixed <date>)`", step_text("fix")))
    decisions = [*re.split(", | or ", form), fixed.replace("<date>", "2026-12-01")]
    rows = [row(number) for number in range(1, 5)]
    write_rounds(ctx_of(built), {"round 1, full": rows, "round 2, full": [row(1, decision="leave")]})
    for number, decision in enumerate(decisions, 1):
        review(built, "decide", decision, "r1", number)

    open_rows = review(built, "rows")
    out = history(built, "r2", "1")

    assert [line.split(" medium")[0] for line in open_rows.splitlines()] == ["r1 #1 [fix now]"]
    assert out.count("put off or left by an answer") == 2
    has(out, "1 (r1 #4 with no commit)")


def test_the_search_of_fix_finds_a_defect_that_was_put_off(built):
    [form] = re.findall(r"`(fixed <date> <[^>]*> \(defect put off: [^`]*)`", step_text("fix"))
    [searched] = re.findall(r"grep -nE '([^']*defect put off[^']*)' \"<ctx>/review/triage\.md\"", step_text("fix"))
    decision = form.replace("<date>", "2026-12-01").replace("<the commit of its tests>", "aaa1111")
    with_no_commit = decision.replace(" aaa1111", "")
    mentions = row(3, claim="the decision has no (defect put off: x)", decision="fixed 2026-12-01 ccc3333")
    rows = [row(1, place="tests/test_rates.py:9 (test_fare)"), row(2), mentions, row(4)]
    write_rounds(ctx_of(built), {"round 1, full": rows, "round 2, full": [row(1)]})
    review(built, "decide", decision, "r1", 1, 4)
    review(built, "decide", with_no_commit, "r1", 2)

    triage = ctx_of(built) / "review/triage.md"
    found = subprocess.run(["grep", "-E", searched, triage], capture_output=True, text=True).stdout.splitlines()
    out = history(built, "r2", "1")

    assert [line[:4] for line in found] == ["## 2", "| 1 ", "| 2 ", "| 4 ", "## 2"]
    has(out, f"r1 #2 [{with_no_commit}] medium, patch")
    has_line(out, "patches: api/rates.py (fare): 3 (r1 #2 with no commit, ccc3333, aaa1111)")


def test_the_scripts_read_the_escaped_pipe_of_finish(built):
    [escaped] = set(re.findall(r"`(\\\|)`", step_text("finish")))
    write_rounds(ctx_of(built), {"round 1, finish": [row(1, claim=f"a {escaped} b", decision="fix now")]})

    has_line(review(built, "rows", "r1", 1), "  claim: a | b")
    has(state(built), "review: 1 finding(s) decided fix now")


def test_resolve_reads_the_report_names_of_review(reviewed):
    names = set(re.findall(r"<ctx>/review/([\w-]+\.md)", step_text("review"))) - {"known.md"}
    run_round(reviewed.workspace, "app", kind="full")
    for name in names:
        (reviewed.ctx / "review" / name).write_text("No findings.\n")

    [reports] = re.findall("this round's reports: (.*)", state(reviewed.workspace))

    assert sorted(reports.split()) == sorted(names)


def test_outside_reads_the_report_names_of_its_step(reviewed):
    names = re.findall(r"`<report>` = `<ctx>/review/([\w-]+\.md)`", step_text("outside"))

    out = script("review.sh", "outside", reviewed.workspace, reviewed.ctx, "-", "app").stdout

    has_line(out, f"reports to write: {' '.join(names)}")


def test_review_sh_reads_the_words_full_and_ask_of_review(reviewed):
    text = step_text("review")
    [full] = set(re.findall(r'review\.sh round "<workspace>" "<ctx>" <\w+, or (\w+) ', text))
    [ask] = set(re.findall(r'review\.sh rollout "<ctx>" (\w+)`', text))

    has(run_round(reviewed.workspace, "app", kind=full).stdout, "round 2: full (asked for)")
    has(script("review.sh", "rollout", reviewed.ctx, ask).stdout, "the user asks for it")


def test_done_reads_the_word_outside_of_outside(reviewed):
    [word] = set(re.findall(r'review\.sh done "<ctx>" (\w+)`', step_text("outside")))
    started = reviewed.ctx / "review/outside.next"
    started.touch()

    script("review.sh", "done", reviewed.ctx, word)

    assert not started.exists()


def test_resolve_reads_a_pr_outcome_that_names_the_pr(built):
    forms = set(re.findall(r"`([^`]*<#N or !N> <url>)`", step_text("pr")))

    assert len(forms) == 3
    for form in forms:
        outcome = form.replace("<#N or !N> <url>", "#12")
        step(built, "done", "pr", outcome)
        has_line(state(built), f"pr: done — {outcome}")


def test_resolve_reads_a_pr_outcome_with_no_pr(built):
    [outcome] = set(re.findall(r"`(not created: [^`]*)`", step_text("pr")))
    step(built, "done", "pr", outcome)

    has_not(state(built), "\npr: ")


@pytest.mark.parametrize("number", [0, 1], ids=["the first squash", "a squash after a pushed commit"])
def test_describe_reads_the_title_of_the_squash_commit(calc, number):
    first, later = re.findall(r"`(<task>: <[^`]*>)`", step_text("finish"))
    begin(calc)
    commit(calc, "level.go", "package calc\n", (first, later)[number].replace("<task>", "T-7"))
    git(calc, "switch", "-q", "main")
    git(calc, "merge", "-q", "--ff-only", "T-7")
    git(calc, "switch", "-q", "T-7")

    out = script("describe.sh", calc, ctx_of(calc), "main", ".", cwd=calc).stdout

    has(out, f"merged: the branch up to {revision(calc, '--short', 'HEAD')} is already on main")


def test_proofs_reads_the_run_path_of_proof(tmp_path):
    text = step_text("proof")
    [stamp] = set(re.findall(r"date '\+([^']+)'", text))
    [path] = set(re.findall(r"<ctx>/(proofs/<YYYY-MM-DD_HH-MM-SS>/[\w.]+)", text))
    ctx = tmp_path / "context/T-7"
    write_task(ctx)
    summary = ctx / path.replace("<YYYY-MM-DD_HH-MM-SS>", datetime(2026, 12, 21, 15, 30, 5).strftime(stamp))
    summary.parent.mkdir(parents=True)
    summary.write_text("- **Result**: passed\n")

    has(script("proofs.sh", ctx).stdout, "2026-12-21 15:30:05: passed")


@pytest.fixture
def pr_review(tmp_path):
    """The folder of make:review with run 1 and its facts."""
    (tmp_path / "review").mkdir()
    (tmp_path / "runs").write_text("run 1 round 1 head aaaaaaa base origin/main pr 7 repo .\nfacts 1\n")
    return tmp_path


def test_ext_reads_the_mark_of_a_raised_finding(pr_review):
    [mark] = set(re.findall(r"`(\w+ T<k>)`", (PLUGIN / "skills/review/SKILL.md").read_text()))
    write_rounds(pr_review, {"round 1, full": [row(1, evidence=f"{mark.replace('<k>', '3')}: x")]})

    has(script("ext.sh", "state", pr_review).stdout, "next: result ")


def test_ext_reads_the_name_of_the_result(pr_review):
    [name] = set(re.findall(r"\b(\w+<X>\.md)`", (PLUGIN / "skills/review/SKILL.md").read_text()))
    (pr_review / name.replace("<X>", "1")).touch()

    has(script("ext.sh", "state", pr_review).stdout, "next: none, run 1 is done")


def test_the_prompt_hook_runs_title_sh():
    hooks = json.loads((PLUGIN / "hooks/hooks.json").read_text())

    assert list(hooks) == ["hooks"]
    assert hooks["hooks"]["UserPromptSubmit"][0]["hooks"][0] == {
        "type": "command",
        "command": '"${CLAUDE_PLUGIN_ROOT}"/scripts/title.sh',
    }


def test_the_stop_hooks_run_ask_sh():
    hooks = [hook for entry in json.loads((PLUGIN / "hooks/hooks.json").read_text())["hooks"]["Stop"] for hook in entry["hooks"]]
    command = 'exec "${CLAUDE_PLUGIN_ROOT}"/scripts/ask.sh hook '

    assert hooks == [
        {"type": "command", "command": f"{command}card", "timeout": 10},
        {"type": "command", "command": f"{command}wait", "timeout": 86400, "asyncRewake": True},
    ]


def test_the_plugin_has_five_license_copies():
    assert sorted(path.name for path in (PLUGIN / "licenses").iterdir()) == [
        "BMAD-METHOD-LICENSE.txt",
        "feature-dev-LICENSE.txt",
        "mattpocock-skills-LICENSE.txt",
        "ponytail-LICENSE.txt",
        "spec-kit-LICENSE.txt",
    ]


@pytest.mark.parametrize("name, holder", [("mattpocock-skills", "Matt Pocock"), ("ponytail", "DietrichGebert")])
def test_a_license_copy_names_its_holder(name, holder):
    text = (PLUGIN / f"licenses/{name}-LICENSE.txt").read_text()

    assert text.splitlines()[:3] == ["MIT License", "", f"Copyright (c) 2026 {holder}"]
