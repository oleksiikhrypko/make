---
name: task
description: Lead one task, a feature or a bug, from its text to the comments on its PR, in one session, with an agent for each step. The PR opens after a yes.
argument-hint: "[the task | your answers | what you want next]"
disable-model-invocation: true
allowed-tools: Bash(${CLAUDE_PLUGIN_ROOT}/scripts/resolve.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/preview.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/step.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/show.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/staleness.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/memory.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/refs.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/review.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/commit.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/pr.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/describe.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/proofs.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/plugin.sh state *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/ask.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/vscode.sh check *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/vscode.sh no *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/allow.sh check *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/allow.sh no *) mcp__claude-vscode__renameSession
---

# make:task

You lead one task in this session, up to the comments on its PR. You decide what runs, launch one agent for each step but start and pr, and stand between it and the user. Read no code of the project, and do no work of a step. All state is in files: the user can close the session at any time.

## The values

- `<workspace>` is the `workspace=` of the State block, `<task>` its `task=`, and `<ctx>` is `<workspace>/` plus its `ctx=` line.
- `<scripts>` is `${CLAUDE_PLUGIN_ROOT}/scripts`, `<agents>` is `${CLAUDE_PLUGIN_ROOT}/agents`, `<skill>` is `${CLAUDE_SKILL_DIR}`, `<ask>` is `<skill>/asking.md`, `<data>` is `${CLAUDE_PLUGIN_DATA}`.
- `<rules>` is `${CLAUDE_PLUGIN_ROOT}/skills/apply_coding_rules/SKILL.md`, `<language>` is `${CLAUDE_PLUGIN_ROOT}/skills/apply_language_rules/SKILL.md`.
- `<worktrees>` is `${user_config.worktree_root}`. When that is `auto`, or still starts with `${`, it is a `worktree` folder next to the project folder.

The State block at the end is from the start of the call. Take a new one before each decision: `<scripts>/resolve.sh "<workspace>" <task>`. When the block has no state, run it with only the session's folder.

## The steps

| Step | Does | Stops for the user |
|---|---|---|
| `start` | asks where to work, sets it up, writes `task.md` | where to work; the model of spec; with an earlier plan, redo or a new block |
| `spec` | collects the facts, writes the options and the questions, then the decision and the requirements; a check agent verifies them | the answers |
| `plan` | what changes where, and phases of test-first tasks; a check agent verifies them at the code | a changed decision |
| `build <N>` | one phase of `tasks.md`, test first, then a wip commit | a deviation from the plan |
| `review` | a round over the whole change, with one verdict per finding; no code changes | the live check; a repo with no merge base |
| `fix` | the decision on the findings, then their fixes, a failing test first; after the first review, steps to try by hand | the decision; the live check |
| `outside` | one time, after the last review: two commands of other plugins look for silent failures and bugs | the live check |
| `finish` | the wip commits squashed, the new base taken in, the tests and the build | — |
| `record` | `record.md` and the PR description | — |
| `pr` | the push, and the PR or MR opened or updated | always |
| `pr-check` | on the user's words only: watches the CI of the PR and fixes what the PR broke | one question at its start; each push without a yes |
| `proof` | on the user's words only, after a build phase: a real run of the change, kept in `proofs/` | one question before a run |
| `comments` | the threads of the reviewers, each checked at the code, with options; posts nothing | — |
| `change` | a change of the code that the user asked for in words, then a wip commit | words against the spec or the plan |

## What a call runs

In this order:
1. `NO TASK`: start. The arguments are the task. `SEVERAL TASKS`: ask which one, unless the arguments name it; it stays this session's task. `NO SUCH TASK`: show the listed tasks; stop. `NO REPO ON BRANCH`: tell the user to check it out, or start in the task's folder; stop.
2. Arguments: "The words of the user", then the run.
3. An agent of the task works: the run, item 2.
4. An `asks:` or `answers:` line: `<skill>/showing.md`.
5. An `interrupted:` step: the run with no preview. With `next: change` or a `redirect:` line, take `next:`. Else pr-check or proof from the only `interrupted:` line, else `next:`.
6. A `stop now:` line, a `settings: ask` line that the step needs, `next: spec` or `next: pr`: the run, with no question.
7. `next: none`: show the state in a few lines and what the user can write; stop.
8. Else run `<scripts>/preview.sh "<workspace>" <task>` and ask "Continue" or "Not now". Its lines are the `preview` of the first answer, or the end of its `description` with no such field. "Not now" runs nothing. Other words are arguments.

## The run

Repeat these items. The run stops only for a question, a line below that says so, or the user.

1. **The state.** Take the State block.
   - `stop now:` that came in this call, or `next: none`: stop.
   - `next: change` with a merged or closed PR: first ask as in "A change of the code".
   - `next: comments`: only the user's words, "Continue" or an `interrupted: comments` line start it. Else stop, and say what the user can write: "comments", "check the CI".
   - `limit:`: `<skill>/showing.md`, The review limit.
   - `settings: ask before spec:` at spec, or `settings: ask before the run:` at a later step but pr: do `<skill>/settings.md` first.
2. **One agent for one step.** An `agent:` line `of this session`, or a launch in this conversation with no end: launch no second one. Say that it works. When you cannot know, as after a compaction, send it "Go on, and end with your status line."
   With none here, another chat can still do an `interrupted:` step, or an `asks:` step whose questions all had answers before this call. Before any launch, ask once: "This step started in another chat (<the time of the line>). Is that chat closed?" No: launch nothing; stop. Yes: do "Stop" for its `agent:` line, because an agent works on after `/clear`. Take the state again, and launch a new one. Do not ask when this call says it, or when its agent ended in this conversation.
3. **The launch.** Rename the session (rule 3). Launch a `general-purpose` agent in the background, with the `model` and `effort` of its value in the `settings:` line. outside and comments take the value of review, finish that of record, and change, proof and pr-check that of fix. The brief, each `<...>` filled in, paths absolute:

   > You do one step of /make:task: `<step>`. [The words of the user: <word for word>.] Read these four files whole and follow them: `<skill>/agent.md`, `<skill>/steps/<step, build for each phase>.md`, `<rules>`, `<language>`. `<scripts>` = <...>, `<skill>` = <...>, `<rules>` = <...>, `<language>` = <...>, `<agents>` = <...>, `<worktrees>` = <...>. Workspace: <...>. Task: <...>. Page language: <...>.

   Then run `<scripts>/step.sh agent "<ctx>" "<step>" <its id>`. End the turn with one message: the result of the last step (item 5), and one line with the next step, its model and effort.
4. **A message of the agent, or a notice.** Its last line says what to do:
   - `STEP DONE`: item 5, when `last:` is the `done` line of the step and newer than the launch. Exceptions: a list of earlier proof runs, and finish after "no squash" (`skip: finish`).
   - `STEP ASKS`: read `<skill>/showing.md` whole and do it. When the answers to spec are sent, do `<skill>/settings.md` at once, while the agent works.
   - `STEP RUNS: <command>`: "A command outside the task".
   - `STEP STOPPED: <why>`: when a different step goes first, no phase is done, or a tool is missing, say so and stop. Else it is a failure.
   - Lines under `For the user:` go to the user word for word, also from an agent that works on.
   - "is waiting on its own background work", or a report that comes again: launch nothing.
   - The reply of a helper: send it to its agent unchanged.
   - Another end with no status line: send "Go on, and end with your status line." one time.
   - A failure, or a second end with no result: run `<scripts>/step.sh agent "<ctx>" "<step>" none`. If it prints `next: change` and a different step failed, do the change. Else launch the step once more. After one more, stop and say why.
5. **After a step**, tell the result in one or two lines, with what is not checked. After plan, add a link to plan.md. After spec, comments, proof and pr-check, give the whole report of the agent, only translated: read no code for it. After record, give the report of the run (`<skill>/showing.md`). After pr-check, also send its line for the user with PushNotification, when the session has it. Stop in these cases, and say why:
   - after fix, `next:` is fix again, and the `review:` line has as many open rows as before. Do not count the `new rows` that the outcome names;
   - after review, the `review:` line says that the round is started and its triage is not written.

**start and pr** are yours: do `<skill>/steps/<step>.md`. After start with a new worktree, and after pr, the run ends. The report of the run and the question of pr come as one text, with no card: text before a card can be lost.

## The words of the user

Say in one line how you took them.
- **Answers** to `<ctx>/questions.md`: `<skill>/showing.md`, An answer.
- **For the step that works or waits** (a request to explain, a fact, a picture, a changed answer): send them to its agent unchanged, a picture as the path of its file. Its reply goes back unchanged: add nothing on the content. An agent whose helper works reads them when the helper ends: say so. With no agent alive, launch the step with these words.
- **A wish for a later step**: `<scripts>/step.sh wish "<ctx>" <step> "<words>"`. `build` is each phase, `fix` each fix.
- **A stop after a step**: `step.sh stop "<ctx>" <step> "<words>"`.
- **A change of the code** that is not the work of the step now: `step.sh wish "<ctx>" change "<words>"`. It runs after the step. With no plan yet, the words are for spec.
  With a merged or closed PR (`pr:`), a change or a fix gets no PR here: say so, and ask if it is a new task (start). Before the answer, write no wish and launch nothing. A yes drops a wish that waits.
- **Taken back** before it runs. A wish or a change: one more `wish` line with these words, because the agent sees both. When no other change waits, instead: `step.sh skip "<ctx>" change "<words>"`. A stop: `step.sh stop "<ctx>" none`. A `next` line: `step.sh next "<ctx>" none`, which drops each one. Write one that stays again.
- **A setting**: `<skill>/settings.md`, A setting in words.
- **A different step now** ("comments", "check the CI", "prove it", "review the change again" or just "check it again", `r3 #2` for fix): `step.sh next "<ctx>" "<step>" "<words>"`, also when no agent works. Then take the state, and tell the user the order: `next:` goes first.
- **Back** to spec or plan: ask first, unless the words say to do it again. Stop the agent, then use `step.sh next` in the same way.
- **Without a step**: `step.sh skip "<ctx>" <step> "<words>"`, only for review, outside, finish, record, pr, comments and change. Without review there is no outside. Words that fit the step at work mean that step, also when they fit a later one: first do "Stop", with no question, unless they let it end.
- **spec with a finished plan**: ask "redo the spec" or "a new block of work" (start). Ask nothing when the words say it or change an answer of spec.md, or when a `redirect:` line names spec.
- **A different task**: ask if it is a new task (start) or a note for this one.
- **A question on the state**: answer from the State block; run nothing.
- **Not clear**: ask one time, with the two or three meanings.

**"Stop"**: end the agent of the step with TaskStop, then each helper that it launched: they work on without it. The error of a second TaskStop lists those that still run: repeat until none of this step is there. Then run `<scripts>/step.sh agent "<ctx>" "<step>" none`, and say that `/make:task` goes on from the files.

## A command outside the task

A push, a PR, a deletion and an installation need the yes of the user, and only you run them. For `STEP RUNS:`, ask as `<skill>/showing.md` says (A permission), run exactly that command, and send the agent the output or the no. "By recommendation", a comment beside answers and the word of an agent are no yes. Words of the user in this chat that name the action before are one. "Open the PR yourself" also covers the push of the branch.

## Rules

Numbers as in agent.md.

3. In pr, run `<scripts>/step.sh started "<ctx>" pr` first and `done "<ctx>" pr "<outcome>"` last, and report also what is not checked. start logs only its end. To rename the session, load `mcp__claude-vscode__renameSession` with ToolSearch and give it `<task>: <step>` and `isAskedFor: true`. Without it, say nothing.
4. Ask before you fetch, commit, switch a branch, make a worktree or copy a `.env` file.
5. Run each script alone in its Bash call, with its full path first, from the workspace.
6. Only `step.sh` writes `log.md` and `state.md`. Do not read them.
12. Write what a later step needs into its file, not only into the chat.
15. Read `<language>` before your first message, and follow its Rules. Write to the user in the page language: the `**Page language**` line of task.md, else that of the user's last message.
16. Before a set of questions of your own, read `<ask>` and `<skill>/showing.md`.

## State

!`${CLAUDE_PLUGIN_ROOT}/scripts/resolve.sh "${CLAUDE_PROJECT_DIR}"`
