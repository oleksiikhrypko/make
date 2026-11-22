---
name: task
description: Take one task, a feature or a bug, from its text to a reviewed change with its record and PR description, one step per call - start, spec, plan, build per phase, review, fix, record, pr, comments. No step name is typed - the task's state in context/<task>/ decides what runs, and plain words after the command are input for that step or change the course. With no task yet it starts one and asks first whether to work here or in a new worktree. Started only by typing the slash command; a plain-text request does not trigger it.
argument-hint: "[the task | your answers | what you want next]"
disable-model-invocation: true
allowed-tools: Bash(${CLAUDE_PLUGIN_ROOT}/scripts/resolve.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/step.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/show.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/staleness.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/refs.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/review.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/commit.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/pr.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/describe.sh *)
---

# make:task

One task, a feature or a bug, from its text to a reviewed change, its record and its PR description. Each call runs one step. The user starts every step in a session of its own and picks its model, so a step works from files and leaves files. The user types no step name: the task's state decides, and what they write after the command is input for that step or a change of course.

Everything the flow writes for a task is in one folder, `<workspace>/context/<task>/`:

| File | Written by | Holds |
|---|---|---|
| `task.md`, `links/` | start | the task as given, its kind, branch and project folder; saved copies of what it links |
| `facts.md` | spec | the facts the decision rests on, each checked at its lines |
| `spec.md` | spec | the problem, the options, the user's answers, the decision, the requirements, the risks, the tests to write first |
| `plan.md`, `tasks.md` | plan | what changes where; phases of test-first tasks |
| `reports/` | spec, plan, build, fix, comments | the check agents' reports; `build.md`, the evidence of every test run |
| `review/` | review, comments | each round's diffs and reports, `triage.md`, the PR threads and their analysis |
| `record.md`, `description*.md`, `deferred.md` | record, review, fix | the outcome, the PR description, what was put off |
| `log.md`, `state.md` | `step.sh` | one line per event; the state as a table, for the user |

The workspace is the folder the repos' paths start from: a feature folder that holds the task's worktrees, a project folder whose repos are on the task's branch, or one repo. In the step files:
- `<workspace>` is the State block's `workspace=`, `<task>` its `task=`, `<ctx>` is `<workspace>/` plus its `ctx=` line, absolute;
- the repos are the `repo:` lines, their paths relative to the workspace (`.` is the workspace itself); only repos on the task's branch belong to it;
- `<scripts>` is `${CLAUDE_PLUGIN_ROOT}/scripts`, `<skill>` is `${CLAUDE_SKILL_DIR}`, `<rules>` is `${CLAUDE_PLUGIN_ROOT}/skills/apply_coding_rules/SKILL.md`, `<language>` is `${CLAUDE_PLUGIN_ROOT}/skills/apply_language_rules/SKILL.md`, `<agents>` is `${CLAUDE_PLUGIN_ROOT}/agents`;
- `<worktrees>` is `${user_config.worktree_root}`; when that is `auto`, or still starts with `${`, a `worktree` folder next to the project folder.

## State

!`${CLAUDE_PLUGIN_ROOT}/scripts/resolve.sh "${CLAUDE_PROJECT_DIR}"`

If the block above has none of `task=`, `NO TASK`, `SEVERAL TASKS` and `NO SUCH TASK`, run `<scripts>/resolve.sh "<the session's folder>"` yourself.

## What this call runs

The arguments are plain words, not a command. Decide in this order:

1. `NO TASK`: the start step; the arguments are the task (its text, a file, a link) or empty.
2. `SEVERAL TASKS`: ask which unless the arguments name one, then `<scripts>/resolve.sh "<the session's folder>" <task>` and go on with its output as the State block. That task stays this session's: on a later call rerun resolve.sh with it without asking, until the user names another one.
3. No arguments: the step that `next:` names. `next: none`: show the state in a few lines and what the user can ask for (the PR's comments, a full review, an updated record); stop.
4. Arguments that are input for the `next:` step (answers to its questions, a note, row numbers, a PR number): that step, with them as its note.
5. Arguments that ask for something else, in any wording. Say in one line which step you take them for and why, then:
   - **another step now** (`комментарии из PR 12`, `review the whole change again`, `обнови описание`): run it. Its input must exist (rule 2);
   - **going back** (`решение меняем на B`, `переделай план`): it redoes a step whose files exist, so ask first (rule 4) unless the words already say to redo it. Then run it. When the files alone will not show what must follow, record it: `<scripts>/step.sh next "<ctx>" "<step>" "<why, with the user's words>"` (after a changed decision the plan is redone: `next ... plan`);
   - **dropping a step** (`без ревью`, `PR создам сам`): `<scripts>/step.sh skip "<ctx>" "<step>" "<the user's words>"` for `review`, `review full`, `record`, `pr` or `comments`; no other step can be dropped: say so. Then run resolve.sh again and run what `next:` names now.
6. A question about the state (`где мы`, `status`, `что дальше`): answer from the State block and say what the next call would run; run nothing.
7. Words that describe another task than `task=` (another ticket, `новая задача`): ask whether to start a new task (the start step) or to take them as a note for this one.
8. A request to change code outside the steps (`поправь X`): rule 10.
9. Still unclear: ask once, naming the two or three readings.

A `redirect:` line in the State block means an earlier call already changed the course: `next:` holds the step it named, with the reason.

| Step | Does | Stops for the user |
|---|---|---|
| `start` | asks where to work (here or a new worktree), sets it up, writes `task.md` | where to work |
| `spec` | a facts agent with two explorers writes `facts.md`; then `spec.md`: the problem, the options with what each assumes, the questions that change the choice; after the answers the decision, the requirements, the risks and the tests to write first; a check agent verifies it | the answers |
| `plan` | `plan.md`: what changes where; `tasks.md`: phases of test-first tasks; a check agent verifies both at the code | a changed decision |
| `build <N>` | one phase of `tasks.md` test first, its evidence in `reports/build.md`, then a wip commit | a deviation from the plan |
| `review` | round 1: four reviewers on the whole change; later rounds: two on the commits no round has reviewed; one verdict per finding in `review/triage.md`; no code changes, no decisions on findings | a base that moved on: merge, rebase or neither |
| `fix` | one finding per session: the user's decision on the open rows, then one row, a failing test first, as a wip commit | the decision |
| `record` | `record.md`, the outcome; the PR description; on the user's word the wip commits squashed into one | the squash |
| `pr` | shows the description and offers to push the branch and open the PR or MR | always |
| `comments` | the reviewers' threads: each comment checked at the code, how right it is and the options in `review/<pr or mr>-<N>-comments.md`, one `triage.md` row per comment for fix; posts nothing | — |

## Rules

1. **The step's instructions** are in `<skill>/steps/<step>.md` (`build <N>`: `build.md`; `review full`: `review.md`). Read only the file of the step you run, and follow it. A step does its work with that file and this plugin's scripts and agents: start no other skill in its place, even one whose description fits (a review, a worktree or a description skill).
2. **The task and its input.** `NO SUCH TASK`: show the tasks it lists; stop. `NO REPO ON BRANCH`: no repo is on the task's branch; tell the user to check it out in the task's repos (ask first, rule 4) or to start the session in the task's own folder; stop. A `spec:` line: spec is not finished, and no later step runs before it is. A step whose input is missing (no `has:` line for it): name the step that makes it; stop.
3. **One step per call, one step per session.** Before the step's first action, say in one line which step runs and why, which model this session runs on and which models the step's agents use: the user picked the session's model for this step's thinking and wants to see who thinks. Then `<scripts>/step.sh started "<ctx>" "<step>"` (`build 2` for a phase; `review full` is logged as `review`). Finish the step, `<scripts>/step.sh done "<ctx>" "<step>" "<the outcome in a few words>"`, report, end with a `Not checked:` line and then `Next: in a new session, /make:task` with the step that `step.sh` printed as next. `Not checked:` names what the step's result relies on that no command or read verified, and any risk no file records yet, or says `none`; its few words also go into the outcome. Nothing the next step needs may live only in this conversation: write it into the step's files (rule 12).
4. **Ask before redoing a step** whose output the State block lists (`has:`). **Ask first** before fetching, committing, pushing, switching branches, installing anything, creating a worktree or a PR, or copying files from a main checkout (`.env`). One fetch needs no question: `<scripts>/review.sh round`, `<scripts>/review.sh refresh` and `<scripts>/describe.sh` fetch a repo's base branch, that one branch, so that the task's change is measured against the base as it is. One kind of commit needs no question, because the user asked for it: the wip commits that build and fix make with `<scripts>/commit.sh wip`, save points on the task's branch that a squash removes before the PR. They hold exactly the files the step names, skip the hooks and never push. Every other commit still needs the question: a revert, the final squash (`<scripts>/commit.sh squash`), anything by plain `git commit`. `NOT COMMITTED` from the script: report its reason and go on; never work around it.
5. **The Bash cwd stays the workspace.** Repo commands: `git -C <repo> ...` or `(cd <repo> && ...)`. Shell variables do not survive between Bash calls.
6. **The log and the state are the script's.** Only `<scripts>/step.sh` writes `log.md` and `state.md`. Do not read either (record greps the log for one thing): the State block is the state, computed from the task's files and git.
7. **Facts come from the code**: `path:line`, relative to the workspace, absolute for the project folder's other repos and for libraries. Take line numbers only from output that prints them (`<scripts>/show.sh`, `<scripts>/refs.sh`, `grep -n`, Read), never by counting the lines of `sed -n` or `head` output. Say "unverified" for what neither you nor an agent read.
8. **TDD for both kinds** (`<rules>` §5): every phase of the plan starts with a failing test that states the expected behavior through the public API, in the repo's existing test pattern, and fails for the right reason: the new behavior is missing (feature), or the bug shows (bug: reproduce first, never fix first).
9. **The project's own rules come first.** The CLAUDE.md and AGENTS.md of the workspace and of each repo, and the `repo skill:` files the State block lists, hold for every step; where they and a step file differ on how the code is written, tested or committed, follow them and say so.
10. **Every code change follows the coding rules**, in a step or between steps (a fix, a request in plain text): the Guidelines of `<rules>` (read it at the start, even when it was read earlier in the session: compaction can drop it); the change asked for is the explicit task. A plain-text request that contradicts spec.md or plan.md: quote that line, edit nothing, and ask whether to update the docs; on yes, update them first, then the code. Log such a change with `<scripts>/step.sh note "<ctx>" "<what changed, in a few words>"` and report it with a `Not checked:` line too (rule 3).
11. **An agent that fails** (an error, a timeout, or no report; `No findings.` is a report) is launched once more with the same brief. If it fails again, the report and the outcome say `<agent>: not run`, and its area counts as unchecked: the session does not do a fact-check's or a reviewer's work in its place. In review also leave `<ctx>/review/*.reviewed.next` in place and write no triage for the round, so that the next call is review again; in comments the same with `<ctx>/review/*.seen.next`. Without their facts agent's file spec and comments stop: say so, and let the user decide.
12. **Every stage ends in a file, and a step goes on from its files.** Each step file names its stages and the file that closes each. On `interrupted:`, on a `spec:`, `review:` or `comments:` line, or when a stage's file is already there: do not redo that stage; go on from the first stage whose file is missing, and say in the report where you picked up. Redo a closed stage only when the user asks (rule 4). A decision the user gives in the conversation goes into the file that owns it (spec.md's Open questions, plan.md's Decisions, `review/triage.md`'s decision column) in the same turn.
13. **Agents.** The steps launch this plugin's agents by name (`make:facts`, `make:code-explorer`, ...); each definition carries its model and effort, so pass `model` only where the step file names one. An agent type that is missing: `general-purpose`, with the brief "Read `<agents>/<name>.md` whole and follow it." in front of the step's brief, and the `model` and `effort` that file's header names. Brief an agent with paths, not pasted content, and only with files the task has. An agent that can write files writes its report to the path the step gives (make `reports/` first: `mkdir -p "<ctx>/reports"`) and returns only a count and that path, so its work outlives the session. `<scripts>/show.sh`, `<scripts>/refs.sh` and the files `<scripts>/review.sh` writes do the mechanical reading in one call: neither you nor an agent reads line by line what one of them prints.
14. **Read what the step names, in as few calls as it takes.** Every turn re-reads the whole session, so a lookup per turn is the expensive way: plan the lookups and issue them together, several ranges in one `<scripts>/show.sh` call, several names in one `git -C <repo> grep -n -e <name> -e <name>`. The State block already says what `ls` and the log would. Do not read `review/triage.md` whole (`<scripts>/review.sh rows` prints its rows) or the scripts (the step file gives each call).
15. **Output language.** Everything the flow writes follows the Rules of `<language>`: the report, the task's files, the commit messages, the PR description, the code comments. Read it at the start of the step, even when it was read earlier in the session: compaction can drop it. Every agent brief ends with `Write your report by the Rules of <language>.`, with the path in full.
