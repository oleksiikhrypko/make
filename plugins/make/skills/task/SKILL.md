---
name: task
description: Take one task, a feature or a bug, from its text to a reviewed change with its record and PR description, one step per call - start, spec, plan, build per phase, review, fix, outside, finish, record, pr, comments, and pr-check and proof only on the user's word. No step name is typed - the task's state in context/<task>/ decides what runs, and plain words after the command are input for that step or change the course. After spec, an auto mode can run plan to record in one session, each step as a subagent with its own model and effort. With no task yet it starts one and asks first whether to work here or in a new worktree. Started only by typing the slash command; a plain-text request does not trigger it.
argument-hint: "[the task | your answers | what you want next]"
disable-model-invocation: true
allowed-tools: Bash(${CLAUDE_PLUGIN_ROOT}/scripts/resolve.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/preview.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/step.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/show.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/staleness.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/memory.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/refs.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/review.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/commit.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/pr.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/describe.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/proofs.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/plugin.sh state *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/ask.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/vscode.sh check *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/vscode.sh no *) mcp__claude-vscode__renameSession
---

# make:task

One task, a feature or a bug, from its text to a reviewed change, its record and its PR description. Each call runs one step. The user starts every step in a session of its own and picks its model, so a step works from files and leaves files. After spec, auto mode (the section below) runs plan to record in one session, each step as a subagent with its own model and effort. The user types no step name: the task's state decides, and what they write after the command is input for that step or a change of course.

Everything the flow writes for a task is in one folder, `<workspace>/context/<task>/`:

| File | Written by | Holds |
|---|---|---|
| `task.md`, `links/` | start | the task as given, its kind, branch and project folder; saved copies of what it links |
| `facts.md` | spec | the facts the decision rests on, each checked at its lines |
| `spec.md` | spec | the problem, the options, the user's answers, the decision, the requirements, the risks, the tests to write first |
| `questions.html`, `explain.html` | make:show, when the user chose the page | the questions of a step that waits, with an explanation, in the page language of task.md; the explanation that the page is built from |
| `plan.md`, `tasks.md` | plan | what changes where; phases of test-first tasks |
| `reports/` | spec, plan, build, review, fix, outside, finish, pr-check, comments | the check agents' reports; `build.md`, the evidence of every test run; `cases.md`, the tables of all cases of a state that an earlier fix broke; `finish.md`, the preview, the squash, the base and the check of finish; `live-check.md`, the 3 to 5 steps that the user tries by hand, with the result; `pr-check.md`, the state of pr-check |
| `proofs/` | proof | each run of proof: `<YYYY-MM-DD_HH-MM-SS>/summary.md` and `data/` |
| `review/` | review, outside, finish, comments | each round's diffs and reports, `triage.md`, the PR threads and their analysis |
| `record.md`, `description*.md`, `deferred.md` | record, review, fix | the outcome, the PR description, what was put off |
| `questions.md` | a step that waits for the user (rule 16) | the scheme and the questions it waits on, each with its options and its recommendation |
| `questions/` | `step.sh asks` | a copy of each set of questions: `<YYYY-MM-DD_HH-MM-SS>-<step>.md`, the time in UTC |
| `answers.md` | `ask.sh answer`, the page | the user's answers and comment, word for word, until the next set |
| `asking/` | the scripts and the hooks | the marks of the wait; nobody edits them |
| `options` | the offer of auto mode; `step.sh` sets `auto: false` | auto mode on or off, the model and effort of each step it runs, the number of review rounds that run without a question, who answers the questions of the step agents, and a deadline for the user |
| `log.md`, `state.md` | `step.sh` | one line per event; the state as a table, for the user |

The workspace is the folder the repos' paths start from: a feature folder that holds the task's worktrees, a project folder whose repos are on the task's branch, or one repo. In the step files:
- `<workspace>` is the State block's `workspace=`, `<task>` its `task=`, `<ctx>` is `<workspace>/` plus its `ctx=` line, absolute;
- the repos are the `repo:` lines, their paths relative to the workspace (`.` is the workspace itself); only repos on the task's branch belong to it;
- `<scripts>` is `${CLAUDE_PLUGIN_ROOT}/scripts`, `<skill>` is `${CLAUDE_SKILL_DIR}`, `<rules>` is `${CLAUDE_PLUGIN_ROOT}/skills/apply_coding_rules/SKILL.md`, `<language>` is `${CLAUDE_PLUGIN_ROOT}/skills/apply_language_rules/SKILL.md`, `<ask>` is `<skill>/asking.md`, `<data>` is `${CLAUDE_PLUGIN_DATA}`, `<agents>` is `${CLAUDE_PLUGIN_ROOT}/agents`;
- `<worktrees>` is `${user_config.worktree_root}`; when that is `auto`, or still starts with `${`, a `worktree` folder next to the project folder.

## State

!`${CLAUDE_PLUGIN_ROOT}/scripts/resolve.sh "${CLAUDE_PROJECT_DIR}"`

If the block above has none of `task=`, `NO TASK`, `SEVERAL TASKS` and `NO SUCH TASK`, run `<scripts>/resolve.sh "<the session's folder>"` yourself.

## What this call runs

The arguments are plain words, not a command. Decide in this order:

1. `NO TASK`: the start step; the arguments are the task (its text, a file, a link) or empty.
2. `SEVERAL TASKS`: ask which unless the arguments name one, then `<scripts>/resolve.sh "<the session's folder>" <task>` and go on with its output as the State block. That task stays this session's: on a later call rerun resolve.sh with it without asking, until the user names another one.
3. No arguments: show the state in a few lines and the step that `next:` names. Say whether that step needs the user's input:
   - the answers of spec (a `spec:` line at stage 3);
   - rows with no decision (the `review:` line); in auto mode the `low` rows of the first review round need none, and a later round or outside with only `low` findings and missing tests needs none. With an `advice:` line, one decision covers the whole round: fix, or stop;
   - a step that waits (an `asks:` line);
   - an `interrupted:` step (the question whether to go on with it).

   With an `asks:` line, read `<ask>`, and do its item 3: it shows the scheme and the questions that are still open, and asks how the user will answer. With an `answers:` line and no `asks:` line, do its items 2 and 3: the step stopped, maybe before its set was kept. When a question has the mark `permission`, do "A permission in a later call" of `<ask>` first. In these cases run no preview.sh, and do not ask "Continue" or "Not now". When item 3 says that each question has an answer, the step that waits takes them from `<ctx>/answers.md` with no new question. With an `auto: on` line and a step of the run that waits, item 3.6 of Auto mode says who answers. Else, with no `interrupted:` line, at `next: finish` with no `auto: on` line, and at `next: pr`, run the step with no question. Its own question comes before it acts. Else run `<scripts>/preview.sh "<workspace>" <task>`: it prints what the `next:` step will do, and it writes nothing. Then ask one question: "Continue" or "Not now" (AskUserQuestion when the session has it). These rules apply to the question and its answers:
   - The lines of preview.sh are the `preview` of the first answer. When the options of AskUserQuestion have no `preview` field, as in a terminal, these lines stand at the end of its `description`. Without AskUserQuestion, show them as text above the question.
   - At `next: comments` the first answer is "analyze the PR's comments".
   - With an `auto: on` line and no `auto: stop:` line, preview.sh prints the run. On Continue, the run starts (Auto mode, item 3) and asks no question between the steps. With an `auto: stop: options has a bad value` line, ask for a value with no preview.
   - On Continue: the step that `next:` names.
   - On Not now: run nothing and write nothing. Say what the next call runs.
   - Words in the Other field, or a plain reply, become the call's arguments, and the decision goes on from item 4.

   `next: none`: show the state in a few lines and what the user can ask for (the PR's comments, a full review, an updated record); stop.
4. Arguments that are input for the `next:` step (answers to its questions, a note, row numbers, a PR number): that step, with them as its note. With an `asks:` or an `answers:` line, words that answer the questions of `<ctx>/questions.md` are such input: save them first, as `<ask>` says (An answer), and ask only what is still open. Such words go to the step that waits, also when a `redirect:` line names another step.
5. Arguments that ask for something else, in any wording. Say in one line which step you take them for and why, then:
   - **another step now** (`комментарии из PR 12`, `review the whole change again`, `обнови описание`, `проверь CI`, `докажи, что фикс работает`): run it. Its input must exist (rule 2); pr-check runs only on the user's words, and never in auto mode. proof runs only on the user's words, also with auto mode on, and never in an auto run. outside can run again at any time on the user's words; outside.md says which step goes first.
   - **going back** (`решение меняем на B`, `переделай план`): it redoes a step whose files exist, so ask first (rule 4) unless the words already say to redo it. Then run it. When the files alone will not show what must follow, record it: `<scripts>/step.sh next "<ctx>" "<step>" "<why, with the user's words>"` (after a changed decision the plan is redone: `next ... plan`);
   - **dropping a step** (`без ревью`, `без внешнего ревью`, `PR создам сам`): `<scripts>/step.sh skip "<ctx>" "<step>" "<the user's words>"` for `review`, `outside`, `finish`, `record`, `pr` or `comments`; no other step can be dropped: say so. A skip of `review` also drops outside. Then run resolve.sh again and run what `next:` names now.
6. A question about the state (`где мы`, `status`, `что дальше`): answer from the State block and say what the next call would run; run nothing.
7. Words that describe another task than `task=` (another ticket, `новая задача`): ask whether to start a new task (the start step) or to take them as a note for this one. A new task from a task with a `has:` line for plan.md gets the `**Related**` line, with this task's plan.md and record.md (start.md, stage 3).
8. A request to change code outside the steps (`поправь X`): rule 10.
9. Still unclear: ask once, naming the two or three readings.

This paragraph is for a call that selects spec on a task with a `has:` line for plan.md and no `spec:` line. Before the step, ask one question with two answers:
- "redo the spec: a new spec and the process from the start";
- "a new block of work".

This question takes the place of rule 4's question for spec. These three cases need no question:
- words that already say to redo the spec;
- words that change an answer of spec.md's Open questions;
- a `redirect:` line that names spec, because the earlier call asked.

On a new block, run the start step in this call with the call's words. Its task.md gets the `**Related**` line with this task's plan.md and record.md (start.md, stage 3).

A call first asks the offer of auto mode (Auto mode, item 2) when all three are true:
- the State block has `next: plan` and no `has:` line for plan.md;
- the State block has no `auto: on` line;
- items 3 or 4 select plan.

These rules apply to this offer:
- The offer comes in place of item 3's preview and of its question "Continue" or "Not now". With an `interrupted:` plan, it comes in place of the question whether to go on with it.
- Both "Auto mode" and "By hand" go on with plan. The note of this call goes to plan in both modes.
- On an "Other" answer to the first question, its words become the call's arguments, and the decision goes on from item 4. The offer does not come again in this call.

An `auto: on` line in the State block changes items 3 to 5 (Auto mode):
- the step that they select is spec, pr, pr-check, proof or comments: it runs as today, in this call; an `auto: stop: <step> runs by hand` line says the same for `next:`;
- else, an `auto: stop: options has a bad value` line: quote it, run nothing, and ask for a value from the lists, or for `review_rounds` a whole number from 0 to 99 (Auto mode, item 2);
- else, that step is the first step of a run (Auto mode, item 3), and the note of this call goes to that step.

Words that turn auto mode on or off select no step: Auto mode, items 2 and 3, says what to do. A step agent ignores the `auto:` lines and this paragraph: its brief names its step. Its State block still gives the approval of the wip commits by the `auto: on` line (Auto mode, item 5).

A `redirect:` line in the State block means an earlier call already changed the course: `next:` holds the step it named, with the reason.

| Step | Does | Stops for the user |
|---|---|---|
| `start` | asks where to work (here or a new worktree), sets it up, writes `task.md` | where to work; with an earlier plan, redo or a new block |
| `spec` | a facts agent with two explorers writes `facts.md`; then `spec.md`: the problem, the options with what each assumes, the questions that change the choice; after the answers the decision, the requirements, the risks and the tests to write first; a check agent verifies it | the answers |
| `plan` | `plan.md`: what changes where; `tasks.md`: phases of test-first tasks; a check agent verifies both at the code | with no plan.md: auto mode or by hand, the set and the limit; a changed decision |
| `build <N>` | one phase of `tasks.md` test first, its evidence in `reports/build.md`, then a wip commit | a deviation from the plan |
| `review` | each round reads the whole change: the first with six reviewers, a later one with three; in both, the rollout reviewer when the round needs it; one verdict per finding in `review/triage.md`; no code changes, no decisions on findings; says when the base moved on | a repo with no merge base: its base; the live check, when fix did not offer it |
| `fix` | the user's decision on the open rows, after a later review and after outside one for the whole round: fix, or stop; then all open `low` rows and all `high` and `medium` rows with the route `patch` in one session, or one other row, and last all rows that need only a test in one session; each fix a failing test first and a wip commit of its own; for a row of this last session, the proof is a test that a mutation fails; one time, after the fixes of the first review, 3 to 5 steps to try by hand, when spec.md says that a person sees the change | the decision; the live check |
| `outside` | one time, after the last review round: two commands of other plugins look for silent failures and bugs in the finished change; each finding is checked at the code and becomes a row for fix; no code changes | the live check, when no earlier step offered it |
| `finish` | after the last review round: the wip commits squashed into one; a rebase onto the base, or a merge of it when a commit of the branch is on the remote; conflicts resolved; the task's tests and the build run; a failed check is a row for fix | by hand: one question at its start |
| `record` | `record.md`, the outcome, and the PR description, on the final history after finish; no squash | — |
| `pr` | shows the description; offers to push the branch and open the PR or MR, or, with an open PR, to push the new commits with no force and update its title and body | always |
| `pr-check` | only on the user's words, never in auto mode: watches the CI checks of the open PR; fixes a failure that the PR causes, a failing test first, and pushes it; reruns a failure that the PR did not cause once; notifies the user at the end; its state in `reports/pr-check.md` | one question at its start; in a later call, the yes to its pushes again |
| `proof` | only on the user's words, after a build phase: finds how the project checks a change, runs it for real after one question, and keeps each run in `proofs/<date_time>/` with `summary.md` and `data/`; a failed requirement is a row for fix; or lists the earlier runs | one question before a run |
| `comments` | the reviewers' threads: each comment checked at the code, how right it is and the options in `review/<pr or mr>-<N>-comments.md`, one `triage.md` row per comment for fix; posts nothing | — |

## Auto mode

1. **What it is.** After spec, this session runs plan, build, review, fix, outside, finish and record. Each step runs as one subagent, a step agent, with the model and effort of `<ctx>/options`. The session runs no step itself and stops only for the user's input. Auto mode turns off when record ends or when the user drops record: `step.sh` then writes `auto: false`. pr, pr-check, proof and comments run by hand, as today. This is not the `auto` permission mode of Claude Code.
2. **The offer.** Offer auto mode at the first call after spec: a call at `next: plan` with no plan.md and no `auto: on` line (What this call runs). Offer it also when plain words ask for auto mode and `next:` is plan, `build <N>`, review, fix, outside, finish or record. At another `next:`, say that auto mode starts after spec and ends after record, and run nothing. Ask in one AskUserQuestion call with four questions. The first is "Auto mode or by hand?", with the yes "Auto mode" and the no "By hand: plan in this session". Except at the first call after spec, "By hand" ends the call. The text of the first question says: "A yes approves every wip commit of the run." The text also says: "After the last review round, the run starts two commands of other plugins one time: `/pr-review-toolkit:review-pr errors` and `/code-review xhigh`." The second is the set (Light, Normal, Heavy, Edit each value). Each set option has a `preview` with its five step lines. When the options of AskUserQuestion have no `preview` field, as in a terminal, these lines stand at the end of the `description`. The description of each set gives its use: a small task, a normal task or a hard task. The third is the review round limit (below). The fourth is who answers the questions of the step agents (below). Without AskUserQuestion, ask the same four questions in plain text, with the table of the sets.

   | Set | plan | build | review | fix | record |
   |---|---|---|---|---|---|
   | Light | opus high | sonnet high | opus high | opus high | opus medium |
   | Normal | opus high | opus high | opus xhigh | opus high | opus medium |
   | Heavy | opus high | opus high | opus xhigh | opus xhigh | opus medium |

   The review line sets the model and the effort of the agent that runs the review step and its triage. The outside step takes the model and the effort of the review line. All the reviewers run on opus. `make:edge-case-hunter`, `make:verification-gap`, `make:spec-coverage`, `make:rollout` and `make:sweep` run at their own effort, high. Say so in the offer.
   - On no: when `<ctx>/options` says `auto: true`, change that line to `auto: false`; else write nothing. The set answer is not used. The limit answer is also not used. The fourth answer is also not used. Then, at the first call after spec, plan runs by hand in this call (What this call runs); else end as rule 3 says.
   - On yes and a set: write the lines of that set, the `review_rounds` line and the `decide` line to `<ctx>/options` in the form below. Then start the run (item 3) in this call.
   - On yes and an "Other" answer to the set: go on as "Edit each value". When its text names a set, the values of that set are the current values. When its text names valid values, they replace the current values of their steps. A valid value that names no step changes no current value.
   - On yes and "Edit each value": ask one question per step in two AskUserQuestion calls.
     - The first call asks for plan, build, review and fix, and the second call asks for record.
     - The current values are Normal, or the values of an existing `<ctx>/options`, unless an "Other" answer to the set gave them. A bad value in `<ctx>/options` as a current value gives the Normal value of that step.
     - Each question has four options: the current value first, then three near values.
     - The near values are the same model one effort up, the same model one effort down, and the same effort on a different model.
     - The different model is opus, or sonnet when the current model is opus.
     - At an end of the effort list, take the two efforts on the other side.
     - "Other" takes any value. Without AskUserQuestion, ask the same in plain text.
   - A value from "Other" is valid when it is exactly two lowercase words from the lists. The models are sonnet, opus, haiku and fable. The efforts are low, medium, high, xhigh and max. For a value that is not valid, ask that step again. No file is written before all five values are valid. Then write the five values, the `review_rounds` line and the `decide` line to `<ctx>/options` in the form below, and start the run (item 3) in this call.
   - The third question is the review round limit: the number of review rounds that auto mode runs without a question. After that number, the run asks the user before the fixes that bring one more round, or before the round when no such question came (item 3.4). 0 asks from the first round on. The limit is a whole number from 0 to 99. The default is 4. The text of the question says: "After the outside review, the count starts again from zero."
     - The question has four options: the current value first, then three near values: the current value minus 2, plus 2 and plus 4.
     - The current value is a valid `review_rounds` of an existing `<ctx>/options`, else 4.
     - Replace a near value outside 0 to 99 with the next value on the other side, in steps of 2. At 0, the options are 0, 2, 4 and 6. At 99, they are 99, 97, 95 and 93.
     - "Other" takes any value. A value is valid when it is a whole number in that range, digits only. For a value that is not valid, ask the limit again. No file is written before the limit is valid.
     - "Edit each value" does not ask for the limit again.
   - The fourth question is who answers the questions of the step agents: "Ask me", "Ask me until a time" or "By recommendation". "Ask me" is the default, with no deadline.
     - "Ask me" writes `decide: ask`: the run shows the questions to the user (item 3.6).
     - "Ask me until a time" also writes `decide: ask`, and it sets a deadline. Before the deadline the user answers. After it the main session answers to the end of the run, as with "By recommendation". The description says: "Until 08:00, or write another time in Other. Then the agent answers by the recommendation."
       - The time is the one that the user names, else 08:00. Do not ask for it when the user names none.
       - A valid time is from 00:00 to 23:59. For a time such as `25:00`, ask the time again. No file is written before the time is valid.
       - After you write `<ctx>/options`, run `<scripts>/step.sh deadline "<ctx>" <HH:MM>`. It adds the line `deadline: <YYYY-MM-DD HH:MM>`, the next time that the clock shows this time. When it fails, say why, and say that the run asks the user with no deadline.
     - "By recommendation" writes `decide: recommendation`: the main session answers them, with the stops of item 3.6.
     - The current value comes first: the answer of a valid `decide` line of an existing `<ctx>/options`, else "Ask me". With `decide: ask` and a `deadline:` line, it is "Ask me until a time" with the time of that line.
     - An "Other" answer that names a time is "Ask me until a time". For a different "Other" answer, ask this question again. "Edit each value" does not ask it again.
     - An options file with no `decide` line, from an earlier version, gives `ask`.
   - The form of `<ctx>/options`, one line each, here with the Normal values and the default limit. Write the file whole, so that no deadline of an earlier run stays:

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
3. **The run.** Do these steps again and again, until one of them stops the run:
   1. Get the State block: `<scripts>/resolve.sh "<workspace>" <task>`.
   2. Stop and report when the State block has no `auto: on` line, an `auto: stop:` line (quote it), or `next: none`. After record, say that auto mode is off and pr runs by hand. End the report with `Next: in a new session, /make:task`. The report is in the page language (`<ask>`, The language). It lists each decision with no question, from `grep -F ' note: no question: ' "<ctx>/log.md"`:
      - One line for each decision says what had to be decided, what was chosen and why. Use plain words, so that a person who read no file of the task understands the line.
      - A name such as `D3`, `r1 #2` or `R7` stands in brackets after its content, and never in its place. When a log line has only such a name, read what it names first: `<scripts>/review.sh rows "<ctx>" r1 2` prints a finding, and `grep -n` finds the others in spec.md and plan.md.
      - The line ends with a link to the kept set of the question, the path at the end of the log line. A decision with no set, for example a wip commit, has no link.

      Then it names in words each finding that was put off, from `<ctx>/deferred.md`, those of a stop first: nobody fixed them. When the `Result` line of `<ctx>/reports/live-check.md` says `not run`, the report also gives the steps of this file and the path of the example: nobody tried the change by hand.
   3. At the start of a call, an `interrupted:` line: ask first whether to go on with that step. The question of an empty call (item 3) is this question.
   4. An `auto: ask:` line: the user answers here, also with `decide recommendation`. Show that line, its round lines and the open rows (`<scripts>/review.sh rows "<ctx>"`). The end of the line says which question comes:
      - **`before the fixes`.** The last review has findings to fix, and no code changed yet. Ask one question: fix and one more round, stop, or a stop of the run. The recommended answer is fix, as the `advice:` line says. Name each `high` and `medium` finding in words, with its run, and the number of `low` findings and of missing tests. Say which findings this change did not cause: the line names them after `not caused by this change:`. "Fix": all findings of the round are fixed, and then one more review reads the whole change, with no second question. "Stop": only the missing tests are written, each other finding goes to `<ctx>/deferred.md`, and no new review comes. For "Fix" and "Stop", run `<scripts>/review.sh settle "<ctx>" <fix|stop>`, then go to 1. The fix step asks about each row that `settle` prints as `to decide:`. Words of this call that say to fix or to stop the reviews are the answer.
      - **`before one more`.** Before the round, give a recommendation from the verdicts. Let the user pick one more round, no more review, or a stop of the run. Say in the question that no more review also drops the outside review, when it did not run yet. For no more review: `<scripts>/step.sh skip "<ctx>" review "<the user's words>"`, then go to 1. Words of this call that ask for one more round are the answer.
   5. Say in one line the step, its model and its effort. Rename the session to `<task>: <step>` as rule 3 says, before the launch. Launch one `general-purpose` agent with the `model` and `effort` of that step from the `auto: on` line, and the brief of item 4. outside takes the values of review, `build <N>` those of build, and finish takes those of record. Wait for it.
   6. Its last line is `STEP ASKS`: the questions are in `<ctx>/questions.md`, checked and kept (rule 16). Read `<ask>` whole. Get the State block again: its `auto: on` line says who answers. With `decide recommendation` there, you answer. Else the user answers.

      **You stand between the user and the step agent**, whoever answers:
      - **To the user.** The user reads only your messages. Start your next message that ends a turn with the lines that stand under `For the user:` in the message of the agent, also with `STEP DONE`. Take them word for word, in the page language. Tell nothing else that the agent said about the questions.
      - **To the agent.** Send the answers, the choice of the page and each request to explain on the page with SendMessage to the same agent. Then end your turn with a short message for the user: what comes now. The next message of the agent has a new last line.
      - **With no agent**, in a new session or when SendMessage fails, do `make:show` yourself: draw the page and explain again. A launch of the step ends the wait of the open page. So launch it again only with answers, with an option to check, or for a permission of an earlier call.

      **The user answers.** Do `<ask>` from its item 3 in this session, as for a step by hand, with these differences:
      - The scheme and the questions are the text of `ask.sh chat`. Do not tell them in other words.
      - Where `<ask>` says "After the answers", send all the answers in one message: "The user's answer, verbatim: <each number with its letter, the user's own words and the comment, word for word>". Your message for the user then says what you took, one line for each question (item 1 there). The agent does the other items.
      - When the user chooses the page, run `<scripts>/ask.sh choose "<ctx>"`. The agent draws the page with a copy of itself, because it asked the questions. When its line says that the page is ready, end the turn with it, and do not show the set again: this session opens the page and waits for the answers. When its line says that no page comes, put the text of `<scripts>/ask.sh chat "<ctx>"` under it.
      - With `deadline <time>` on the `auto: on` line, the user answers until then, and you after it: `<ask>` says how.

      **You answer.** The user chose this and can be asleep. Show no scheme, no question and no card. Do not start `make:show`. Read `<ctx>/questions.md`, and the Decision and the Requirements of spec.md.
      - Choose only an option of the file. Take the recommended one when it keeps the Decision and the Requirements. Else take a different option of the file that keeps them.
      - Nobody checked an option of your own, so never answer with it. When no option keeps the requirements, or when you see a better one, send it to the step agent first, one time per stop: "Check this option at the code and add it to question <number> with the next letter: <the option>." The agent ends with `STEP ASKS` again. Then read the file again and choose from it.
      - Two cases need the user. In the first, no option of the file keeps the Decision and the Requirements after that check. In the second, an answer permits a push, a PR, a deletion or an installation: the mark `permission` is there, or you see it in an option. Do "Only the user" below.
      - Save your answers, one line for each question that is still open: `<scripts>/ask.sh answer "<ctx>" --by agent`, with the form of `<ask>`. It prints the path of the kept set. When it prints `not saved, because the user answered`, the answer of the user in `<ctx>/answers.md` counts for those questions, and not yours.
      - Log each answer, in English and in plain words: `<scripts>/step.sh note "<ctx>" "no question: <step>: <what had to be decided>: <the answer in words> — <why> (<the path of the kept set>)"`.
      - Then send all the answers in one message to the agent: "The main session's answer by recommendation: <number>: <letter>, <the answer in words> — <why>" for each question.

      **Only the user.** Do this when one question of the stop needs the user. Answer no question before the user does.
      - Run `<scripts>/ask.sh chat "<ctx>" --only <number>`, with a comma between two numbers. End the turn with its text.
      - In front of the scheme, write two or three sentences in the page language: which question needs the user, why, and that you answer the others. For example: "Question 5 is yours. The recommended answer sends the branch to the shared repository, and nobody can undo that. You can answer only this one: I answer the others by the recommendation."
      - When `chat` says to ask the cards at once, put these sentences at the start of the `question` text of that card: text before a card can be lost.
      - When the user answered this question, on the card, in the chat or on the page, answer what is still open, as "You answer" says. Send all the answers in one message: those of the user after "The user's answer, verbatim:", and yours after "The main session's answer by recommendation:".
   7. Its last line is `STEP DONE`: get the State block again. Its `last:` line must be the `done` line of that step, and must differ from `last:` before the launch. Else stop and report. After a fix step with `next: fix` again, the `review:` line must show fewer open rows (decided fix now plus without a decision) than before the launch. Do not count the rows of a problem that the live check of this step found: its outcome names them. Else stop and report. After a review step, a `review:` line that says the round is started and its triage is not written stops the run with a report: a reviewer did not run. Print one or two lines: the step, its outcome and its `Not checked:` line. Then go to 2.
   8. `STEP STOPPED: <why>`, an error, a stop at the stall timeout, or no status line: launch the step once more with the same brief (rule 11), and ask no `interrupted:` question for this launch. After a second failure, stop and report.

   Words that turn auto mode off, in any call or in a reply during the run: Edit `<ctx>/options` to `auto: false`, stop the run, and say what the next call runs.
4. **The brief of a step agent.** Keep the names before each `=` as they are. Fill in every other `<...>` with this session's value, paths absolute:

   > You are a step agent of /make:task in auto mode. Run one step: `<step>`[, with this note: <the user's words>]. Read `<skill>/SKILL.md` whole and follow it, with these values: `<scripts>` = <...>, `<skill>` = <...>, `<rules>` = <...>, `<language>` = <...>, `<agents>` = <...>, `<worktrees>` = <...>. Get the State block with `<scripts>/resolve.sh "<workspace>" <task>`. Follow "In a step agent" of its Auto mode section. The page language is <the `**Page language**` line of task.md, else the language of the user's last message>. Write your report by the Rules of <language>.

   The brief carries the values, because a Read of SKILL.md gives its `${...}` names as text. It carries the page language, because a step agent does not see the messages of the user.
5. **In a step agent** (its brief says so):
   - The `auto:` lines and items 2 and 3 of this section are the main session's, except the approval of the wip commits (below). Run only your step, also where a step file lets the next phase run in the same session (build.md, step 6).
   - "This session" and "this call" in the step files mean this agent.
   - Do not rename the session: the main session renames it before your launch (item 3.5).
   - Do the stages, the agents and the files of the step file, and rule 3: the first line, `step.sh started` and `done`, and the report with `Not checked:`.
   - **The wip commits.** The `auto: on` line of the State block carries the user's approval of every wip commit of the run (rule 9). The user's yes to auto mode wrote `auto: true` to `<ctx>/options`, and `resolve.sh` prints it as the `auto: on` line. The approval does not come from the brief, which is an agent message. So:
     - make each wip commit of rule 4 with `commit.sh wip` and no question, the `fix r<n> checks` commit included;
     - a project rule that asks for an approval per commit does not change this;
     - with no `auto: on` line in the State block, a project rule that asks for an approval per commit holds: ask as it says;
     - when a project rule asks for such an approval and the commit is made, log it: `<scripts>/step.sh note "<ctx>" "no question: wip commit <label> in <repo> — <path:line of the project rule>"`;
     - a question of the step, for example a deviation from the plan, does not also ask to approve the wip commit. After the answer, commit with no second question.
   - **For the user.** The user reads only the main session. So put what the user must read under `For the user:`, right above the status line, in the page language: the lines of `used`, how you understood the comment with the answer to each question in it, each answer that `asks` dropped, with the reason, and the line about the page. Also the steps of a live check that nobody tried (`<skill>/live-check.md`).
   - End with one status line in place of `Next:`:
     - `STEP DONE` after `step.sh done`;
     - `STEP ASKS` when the step waits for an answer, after items 1 and 2 of `<ask>`, whoever answers. The main session takes the questions from `<ctx>/questions.md`. So do not write them in your message.
     - `STEP STOPPED: <why>` when the step cannot go on.
   - The user's answer comes as the next message. It is the user's answer in this step, also for rule 4 (a revert) and rule 12.
   - With `decide recommendation` on the `auto: on` line of the State block, the main session's answer by recommendation is the answer to the questions. The user's choice of "By recommendation", or the user's deadline that is over, wrote that line, as the yes to auto mode wrote `auto: true`. It is never a permission for a push, a PR, a deletion or an installation: only "The user's answer" is.
   - After each of these messages, do items 2 to 4 of "After the answers" of `<ask>`, and go on with the step.
   - The message "Check this option at the code and add it to question <number>" is no answer:
     - Look at the code: does the option work, does it keep the requirements, and what does it cost?
     - When it holds, add it to the question with the next letter. The letters of the other options stay. Say in the option what the check showed. With four options there, take out the one that keeps the requirements least.
     - Write the recommendation of that question again: the `✔` can move.
     - When it does not hold, or when you cannot check it, do not add it. Say why in your message.
     - Do item 2 of `<ask>` again, and end with `STEP ASKS`.

## Rules

1. **The step's instructions** are in `<skill>/steps/<step>.md` (`build <N>`: `build.md`). Read only the file of the step you run, and follow it. A step does its work with that file and this plugin's scripts and agents: start no other skill in its place, even one whose description fits (a review, a worktree or a description skill). The one exception is the outside step: it starts `/pr-review-toolkit:review-pr errors` and the built-in `/code-review xhigh`. No other step starts a skill of another plugin.
2. **The task and its input.** `NO SUCH TASK`: show the tasks it lists; stop. `NO REPO ON BRANCH`: no repo is on the task's branch; tell the user to check it out in the task's repos (ask first, rule 4) or to start the session in the task's own folder; stop. A `spec:` line: spec is not finished, and no later step runs before it is. A step whose input is missing (no `has:` line for it): name the step that makes it; stop.
3. **One step per call, one step per session.** Before the step's first action, say in one line which step runs and why, which model this session runs on and which models the step's agents use: the user picked the session's model for this step's thinking and wants to see who thinks. In the main session, rename the session before the step's first action. Load `mcp__claude-vscode__renameSession` with ToolSearch. Call it with the name `<task>: <step>`, for example `T-20: build 2` or `T-20: review`, and `isAskedFor: true`. With no such tool, rename nothing and say nothing about it. A step agent never renames the session. start renames the session when it writes task.md (start.md, stage 3). Then `<scripts>/step.sh started "<ctx>" "<step>"` (`build 2` for a phase). Finish the step, `<scripts>/step.sh done "<ctx>" "<step>" "<the outcome in a few words>"`, report, end with a `Not checked:` line and then `Next: in a new session, /make:task` with the step that `step.sh` printed as next. `Not checked:` names what the step's result relies on that no command or read verified, and any risk no file records yet, or says `none`; its few words also go into the outcome. Nothing the next step needs may live only in this conversation: write it into the step's files (rule 12). In auto mode one call runs several steps, each in a step agent of its own: Auto mode says how.
4. **Ask before redoing a step** whose output the State block lists (`has:`). **Ask first** before fetching, committing, pushing, switching branches, installing anything, creating a worktree or a PR, or copying files from a main checkout (`.env`). One fetch needs no question: `<scripts>/review.sh round`, `<scripts>/review.sh outside`, `<scripts>/review.sh refresh`, `<scripts>/commit.sh plan` and `<scripts>/describe.sh` fetch a repo's base branch, that one branch, so that the task's change is measured against the base as it is. One kind of commit needs no question, because the user asked for it: the wip commits that build and fix make with `<scripts>/commit.sh wip`, save points on the task's branch that a squash removes before the PR. They hold exactly the files the step names, skip the hooks and never push. finish needs no question for its fetch, its squash (`<scripts>/commit.sh squash`), its rebase and its merge: by hand it asks once at its start, and in auto mode the yes to auto mode is that answer. pr-check asks once, at its start, whether it may commit and push its fixes; a yes there is the answer for each of its commits and pushes in this call. A later call asks again before its first commit. Every other commit still needs the question: a revert, anything by plain `git commit`. `NOT COMMITTED` from the script: report its reason and go on; never work around it.
5. **The Bash cwd stays the workspace.** Repo commands: `git -C <repo> ...` or `(cd <repo> && ...)`. Shell variables do not survive between Bash calls.
6. **The log and the state are the script's.** Only `<scripts>/step.sh` writes `log.md` and `state.md`. Do not read either (record greps the log for two things: the `not checked` notes and the `no question:` notes; the report at the end of an auto run greps it for the `no question:` notes; fix greps it for the `no question:` note of a `low` finding that the history cannot match): the State block is the state, computed from the task's files and git.
7. **Facts come from the code**: `path:line`, relative to the workspace, absolute for the project folder's other repos and for libraries. Take line numbers only from output that prints them (`<scripts>/show.sh`, `<scripts>/refs.sh`, `grep -n`, Read), never by counting the lines of `sed -n` or `head` output. Say "unverified" for what neither you nor an agent read.
8. **TDD for both kinds** (`<rules>` §5): every phase of the plan starts with a failing test that states the expected behavior through the public API, in the repo's existing test pattern, and fails for the right reason: the new behavior is missing (feature), or the bug shows (bug: reproduce first, never fix first).
9. **The project's own rules come first.** The CLAUDE.md and AGENTS.md of the workspace and of each repo, and the `repo skill:` files the State block lists, hold for every step; where they and a step file differ on how the code is written, tested or committed, follow them and say so. The one exception is for a step agent of auto mode (its brief says so) whose State block has an `auto: on` line. There, a project rule that asks for an approval per commit does not stop a wip commit of rule 4. The user's yes to auto mode is that approval, for every wip commit of the run (Auto mode, item 5).
10. **Every code change follows the coding rules**, in a step or between steps (a fix, a request in plain text): the Guidelines of `<rules>` (read it at the start, even when it was read earlier in the session: compaction can drop it); the change asked for is the explicit task. A plain-text request that contradicts spec.md or plan.md: quote that line, edit nothing, and ask whether to update the docs; on yes, update them first, then the code. Log such a change with `<scripts>/step.sh note "<ctx>" "<what changed, in a few words>"` and report it with a `Not checked:` line too (rule 3).
11. **An agent that fails** (an error, a timeout, or no report; `No findings.` is a report) is launched once more with the same brief. If it fails again, the report and the outcome say `<agent>: not run`, and its area counts as unchecked: the session does not do a fact-check's or a reviewer's work in its place. In review also leave `<ctx>/review/*.reviewed.next` in place and write no triage for the round, so that the next call is review again; in comments the same with `<ctx>/review/*.seen.next`. Without their facts agent's file spec and comments stop: say so, and let the user decide. In outside, a command that fails two times does not hold the step: outside.md says how the step ends.
12. **Every stage ends in a file, and a step goes on from its files.** Each step file names its stages and the file that closes each. On `interrupted:` or `asks:`, on a `spec:`, `review:` or `comments:` line, or when a stage's file is already there: do not redo that stage; go on from the first stage whose file is missing, and say in the report where you picked up. Redo a closed stage only when the user asks (rule 4). A decision the user gives in the conversation goes into the file that owns it (spec.md's Open questions, plan.md's Decisions, `review/triage.md`'s decision column) in the same turn.
13. **Agents.** The steps launch this plugin's agents by name (`make:facts`, `make:code-explorer`, ...); each definition carries its model and effort, so pass `model` only where the step file names one. outside launches `general-purpose` agents, one per command. An agent type that is missing: `general-purpose`, with the brief "Read `<agents>/<name>.md` whole and follow it." in front of the step's brief, and the `model` and `effort` that file's header names. Brief an agent with paths, not pasted content, and only with files the task has. An agent that can write files writes its report to the path the step gives (make `reports/` first: `mkdir -p "<ctx>/reports"`) and returns only a count and that path, so its work outlives the session. `<scripts>/show.sh`, `<scripts>/refs.sh` and the files `<scripts>/review.sh` writes do the mechanical reading in one call: neither you nor an agent reads line by line what one of them prints.
14. **Read what the step names, in as few calls as it takes.** Every turn re-reads the whole session, so a lookup per turn is the expensive way: plan the lookups and issue them together, several ranges in one `<scripts>/show.sh` call, several names in one `git -C <repo> grep -n -e <name> -e <name>`. The State block already says what `ls` and the log would. Do not read `review/triage.md` whole (`<scripts>/review.sh rows` prints its rows) or the scripts (the step file gives each call).
15. **Output language.** Everything the flow writes follows the Rules of `<language>`: the report, the task's files, the commit messages, the PR description, the code comments. The questions to the user and the report of an auto run are the exceptions: `<ask>` gives their language. Read it at the start of the step, even when it was read earlier in the session: compaction can drop it. Every agent brief ends with `Write your report by the Rules of <language>.`, with the path in full.
16. **A step that waits.** Before a step asks the user, read `<ask>` whole, also when it was read earlier in the session: compaction can drop it. It holds the whole rule: the order of the calls, the form of `<ctx>/questions.md`, the language, the scheme, the cards, the answers, the comment and the permissions.
    - The State block then has an `asks:` line, and `next:` is that step, also after the session ends. An `answers:` line names the saved answers that no step used, while their step waits or is interrupted. It counts no permission.
    - A later call goes on from these files. It asks no question again that has an answer. Only a permission is asked again, as `<ask>` says.
    - The next `started` or `done` line of any step clears the `asks:` line. A `skip` line of the waiting step also clears it. Such a `skip` also ends the `answers:` line of that step: a later stop asks again.
