# make

A plugin for Claude Code with three commands. `/make:show` writes a web page that explains a task's problem and solution, its open questions, or what you ask for. `/make:task` takes one task, a feature or a bug, from its text to a reviewed change with its record and PR description. `/make:review` reviews the PR or MR of another developer with the reviewers of `/make:task` and writes the comments to leave.

You type no step name. Each call runs the next step, and you start each step in a session of its own, with the model you want for it. Every step works from files and ends in files, so a step that died goes on in a new session. After spec, auto mode can run plan to record in one session, with a model and an effort for each step.

## Install

```
/plugin install make --marketplace oleksiikhrypko/make
```

This one-step form needs Claude Code 2.1.275 or later. Or in two steps:

```
/plugin marketplace add oleksiikhrypko/make
/plugin install make@ai
```

The plugin installs as `make@ai`: `make` is the plugin, `ai` is the name of the marketplace this repository declares, and `oleksiikhrypko/make` is the repository on GitHub. Use that id afterwards, for example `claude plugin update make@ai`. The version is pinned in the plugin's manifest, so an installed copy changes only when that version does.

One option, set with `/plugin configure make@ai`: `worktree_root`, the folder that holds task worktrees as `<root>/<project>/<task>/<repo>`. Left unset, it is a `worktree` folder next to the project folder.

To try it from a clone without installing: `claude --plugin-dir ./plugins/make`.

It needs `git` and `bash`. The `pr`, `pr-check` and `comments` steps and `/make:review` need `gh` (GitHub) or `glab` (GitLab), and `comments` and `/make:review` need `jq`. The offer of a plugin needs `python3`.

## The flow

| Step | What it does | Where it waits for you |
|---|---|---|
| `start` | Asks whether to work here or in a new worktree, sets that up, writes `task.md` | Where to work, or, with an earlier plan, redo or a new block |
| `spec` | Gathers the facts at the code, lays out the options and the questions; after your answers writes the decision and the requirements, and has an agent check it | Your answers |
| `plan` | Decides what changes where and splits it into phases of test-first tasks; an agent checks the plan against the code | The first call after spec: auto mode or by hand, the set, the review round limit and who answers the questions of the steps |
| `build <N>` | One phase: failing test, code, checks, a wip commit | A deviation from the plan |
| `review` | Fetches the base branch; reviewers find and judge; no code changes | — |
| `fix` | Your decision; then all `low` findings of the review in one session, or one other finding, and last all findings that need only a test in one session; for each: a failing test, the fix, a commit; in this last session: the test, a mutation that it fails for, a commit | Your decision |
| `outside` | One time, after the last clean review round: two commands of other plugins look for silent failures and bugs in the finished change; each finding is checked at the code and goes to `fix` | — |
| `finish` | Squashes the wip commits, rebases onto the base or merges it in by one rule, resolves conflicts, runs the task's tests and the build | By hand: one question at its start |
| `record` | The outcome and the PR description, on the final history | — |
| `pr` | Opens the PR or MR with the description, or pushes the new commits and updates the open one | Always asks |
| `pr-check` | Only when you ask: watches the CI of the PR, fixes what the PR breaks, notifies you | One question at its start |
| `proof` | Only when you ask, after a build phase: runs the change for real and keeps each run in `proofs/<date_time>/` | One question before a run |
| `comments` | Fetches the review threads, checks each comment at the code, writes a report with options | — |

`review` and `fix` alternate while findings are open or commits are not reviewed.

What you write after the command is input for the step (`/make:task 1: A, 2: defaults`) or a change of course (`/make:task skip the review`, `/make:task the decision changes to B`).

`/make:task` with no words shows the state, the next step and whether that step needs your input. It also shows what the step will do, for example the tasks of a build phase or the rows that fix takes. Then it asks: Continue, or Not now. At `finish` and `pr`, when no step is interrupted, it runs the step at once, because the step asks its own question. In auto mode, finish is a step of the run.

A step that waits for you writes its questions to `context/<task>/questions.md`. You can end the session and answer later, for example after `/make:show`: `/make:task 2 later`.

When a change has a UI and the session has no screenshot tool, `proof` offers to install `playwright` or `chrome-devtools-mcp`.

## The outside review

After the last clean review round and before `finish`, the `outside` step runs one time for a task. It runs two commands of other plugins at the same time:
- `/pr-review-toolkit:review-pr errors` looks for silent failures;
- the built-in `/code-review xhigh` looks for bugs.

make checks each finding at the code, as in a review round. On the two real changes of a trial, the two commands took 11 and 18 minutes.

The first command needs the plugin `pr-review-toolkit`. When it is not installed, `start` offers to install it. A no holds for this task. Without the plugin, the step runs `/code-review` alone, and its report says `not checked: silent failures`.

`/make:task without outside review` drops the step. `/make:task without review` drops the review rounds and this step. `/make:task run the outside review again` runs it again.

Use the permission mode `auto` for this step. In `default` and `acceptEdits`, the commands ask for approval, and an auto run waits there.

## Auto mode

When spec ends, it sends you to a new session, so that the run does not start in the context that spec filled. There, the first `/make:task` asks: auto mode or by hand, the set of values, the review round limit, and who answers the questions of the steps. On auto mode, that session runs plan, build, review, fix, outside, finish and record. On by hand, it runs plan. Each step runs as a subagent with its own model and effort. outside runs on the values of review. finish runs on the values of record. The session stops only when a step needs you: a question, a decision, or the approval of a tool call. A yes to auto mode approves every wip commit of the run, also when the project's CLAUDE.md or AGENTS.md asks for an approval per commit.

In auto mode, fix takes the `low` (cosmetic) findings of a review round without a question, and those of the outside review:
- it fixes the `patch` and `plan` findings;
- it sets the `defer` findings to later;
- it decides the `intent` findings itself.

It asks you about `medium` and `high` findings and about the PR's comments, as before. When a function already has two fixes of such findings, fix itself decides whether to rewrite it. It asks you before a rewrite that changes spec.md or plan.md, or the option that you chose for a comment. The report at the end lists each decision with no question.

The fourth question is "Ask me" (the default) or "By recommendation". With "By recommendation", the session answers the questions of the steps itself, the open findings included. It takes the recommended answer that keeps the decision and the requirements of the spec, and logs each answer with its reason. It still asks you when an answer changes the decision or a requirement of the spec, when it pushes, or when no answer keeps the requirements. record lists these answers too.

| Set | plan | build | review | fix | record |
|---|---|---|---|---|---|
| Light | opus high | sonnet high | opus high | opus high | opus medium |
| Normal | opus high | opus high | opus xhigh | opus high | opus medium |
| Heavy | opus high | opus high | opus xhigh | opus xhigh | opus medium |

With "Edit each value", it asks one question per step, with the current value first.

The review line sets the model and the effort of the agent that runs the review step and its triage. All the reviewers run on opus. `make:edge-case-hunter`, `make:verification-gap`, `make:spec-coverage`, `make:rollout` and `make:sweep` run at their own effort, high.

The values go to `context/<task>/options`, a file that you can read and edit. Here it has the Normal values:

```text
auto: true
plan: opus high
build: opus high
review: opus xhigh
fix: opus high
record: opus medium
review_rounds: 4
decide: ask
```

The models are `sonnet`, `opus`, `haiku` and `fable`. The efforts are `low`, `medium`, `high`, `xhigh` and `max`. `review_rounds` is a whole number from 0 to 99, 4 by default. It is the number of review rounds that run without a question; 0 asks before every round. After the outside review, the count starts again from zero. `decide` is `ask` or `recommendation`; with no `decide` line, the steps ask you. With a different value, the call stops before the step and names the value.

The run stops:
- after record: auto mode turns off (`auto: false`), and you run `pr` by hand. It also turns off when you drop record;
- at a step that auto mode does not run: spec, pr, pr-check, proof and comments run by hand;
- before each review round after the `review_rounds` limit: it shows the findings of each round by verdict, and you pick one more round, no more review, or a stop. No more review also drops the outside review, when it did not run yet;
- when a step fails two times, when a review step leaves its round unfinished, when a fix step leaves as many open findings as before, or when no step is left.

To turn it on later, or off at any time, say it after the command: `/make:task auto mode on`, `/make:task auto mode off`. It starts only when the next step is plan, build, review, fix, outside, finish or record.

It costs more than the steps by hand may suggest. It runs the steps with no pause. Review can run as many rounds as `review_rounds` allows, each with three to seven reviewers. After the outside review, the count starts again, so a run can have up to two times that number with no question.

This auto mode is not the `auto` permission mode of Claude Code. That mode is about the approval of tool calls. This one runs the next steps without a new session.

## A task's files

Everything is in one folder, `context/<task>/`, next to the task's repos:

| File | Holds |
|---|---|
| `task.md` | The task as given, its kind and branch |
| `facts.md` | The facts the decision rests on, each checked at its lines |
| `spec.md` | The problem, the options, your answers, the decision, the requirements, the tests to write first |
| `plan.md`, `tasks.md` | What changes where; the phases and their tasks |
| `review/`, `reports/` | Review rounds and their findings; the evidence of test runs and checks; the reports of finish and pr-check |
| `proofs/` | Each proof run: `summary.md` and `data/`, one folder per run |
| `record.md`, `description.md` | The outcome; the PR description |
| `questions.md` | The questions of a step that waits for you |
| `questions.html` | The open questions of spec as a page, with a reply to copy |
| `state.md`, `log.md` | The state as a table; one line per step start and end |

`state.md` is for you to read. The plugin computes the state from the other files and git on every call.

## /make:show

It writes one web page that explains what you pick, visual and interactive where the content allows. With no input it asks what to show and offers what the task's files hold: the problem and its solution once spec has a decision, the problem and its open questions while spec waits for your answers, the plan's own choices, the PR's story from `description.md`, or something else you describe. Or say it after the command: `/make:show the open questions of <task>`.

The page goes to `context/show/<name>/index.html`. `<name>` is the task's id for its problem and solution, otherwise a few words from your request. It asks before it replaces a page. Everything is in that one file, except the libraries a page may load from a CDN when you open it; those parts need the network. It prints the path and opens the page only when you ask. Only the typed command starts it.

## /make:review

`/make:review <number or URL>` reviews the PR or MR of another developer with the reviewers of `/make:task`. It needs no task: the PR description, its numbered claims and the facts take the place of spec.md and plan.md.

- It puts the PR head in a worktree with a detached HEAD, under `context/ext_reviews/<head branch, / as _>/`. Your checkout keeps its branch, HEAD and changes.
- It reads all threads of the PR, open and resolved. A finding that a thread already holds goes under "Already raised".
- It runs review rounds until a round finds no new `high` or `medium` finding. After 4 rounds of a run, it asks: one more round, or the result now.
- It writes `review_result_v<X>.md`: Before and After diagrams, a table of the PR's claims, and the comments to leave. Each comment has a link to the line in the worktree, a link on the host and a draft for you to post.
- It posts, resolves and edits nothing on the host.
- After a new push to the PR, the next call starts run X+1 and marks each earlier comment as fixed or not. The same head again gives `NOTHING NEW`.

A PR from a fork, and a PR whose target already holds its head, stop with a reason. Only the typed command starts it.

## What is in the repository

- `plugins/make/`: the plugin. `skills/task/` is the `/make:task` command and its step files, `skills/show/` the `/make:show` command, `skills/review/` the `/make:review` command, `skills/apply_coding_rules/` the coding rules every code change follows, `skills/apply_language_rules/` the language rules for all output (ASD-STE100 Simplified Technical English), `agents/` the twelve agents the steps launch, `scripts/` the shell scripts behind them.
- `tests/`: the pytest tests. They run the scripts against throwaway git projects.

## Tests

The tests need [uv](https://docs.astral.sh/uv/), git 2.36 or newer, ssh-keygen and jq. The first run downloads pytest.

- One test, by a part of its name: `uv run pytest tests/test_state.py -k open_phase_1`
- One topic: `uv run pytest tests/test_state.py`
- The whole set, in parallel: `uv run pytest -n auto --dist worksteal`

While you develop, run only the tests of your change. Run the whole set one time, at the end.

pytest keeps the folder of a failed test. When a fixture fails, pytest deletes the folder. To keep it, run the test again with `-o tmp_path_retention_policy=all`.

## Status

The scripts pass the tests in `tests/`. The flow is in use on real tasks.

## License

MIT, see [LICENSE](LICENSE). The parts taken from other projects keep their own licenses: [plugins/make/NOTICE.md](plugins/make/NOTICE.md).

## Sources

The plugin builds on these projects; [plugins/make/NOTICE.md](plugins/make/NOTICE.md) says which file comes from where.

| Source | Version | License | What comes from it |
|---|---|---|---|
| [GitHub Spec Kit](https://github.com/github/spec-kit) | specify-cli 1.1.3 | MIT, Copyright GitHub, Inc. | The plan and tasks templates are adapted from its templates. The flow used to run its `speckit-*` skills and no longer does. |
| [feature-dev](https://github.com/anthropics/claude-plugins-official) plugin | 1.0.1 | Apache-2.0, Anthropic | The `code-explorer` agent, copied unchanged. |
| [BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD) | commit 022be93 | MIT, Copyright (c) 2025 BMad Code, LLC | The `edge-case-hunter` and `verification-gap` agents are adapted from its review prompts. |
| [mattpocock/skills](https://github.com/mattpocock/skills) | commit abeeaf9 | MIT, Copyright (c) 2026 Matt Pocock | The `spec-coverage` agent is adapted from the Spec sub-agent of its `code-review` skill. |
| [andrej-karpathy-skills](https://github.com/forrestchang/andrej-karpathy-skills) | main | MIT | Guidelines 1, 2, 4 and 6 of `apply_coding_rules`. |
| [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail) | commit ebd8654 | MIT, Copyright (c) 2026 DietrichGebert | The never-cut list and four rules of `apply_coding_rules`, and the rules of the simplicity lens of the `diff-reviewer` agent. |
| The built-in `/code-review` of Claude Code | 2.1.326 | unverified | The `sweep` agent and its focus list, and the language pitfalls, the wrapper check and the wasted work of `edge-case-hunter`, written in our own words: no text copied. |
