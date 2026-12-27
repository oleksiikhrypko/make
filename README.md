# make

A plugin for Claude Code with four commands. `/make:show` draws a web page that explains a task's problem and solution, its open questions, or what you ask for, and the page can take your answers. `/make:task` leads one task, a feature or a bug, from its text to its pull request and the comments of the reviewers. `/make:review` reviews the PR or MR of another developer with the reviewers of `/make:task` and writes the comments to leave. `/make:research` finds the cause of a bug or explains how a flow works, and changes no code.

One session leads one task, and you type no step name. The session decides what runs, shows you the questions and the results, and opens the PR after your yes. An agent of its own does each other step, with the model and the effort that you choose. Every step works from files and ends in files. So you can close the session at any time, and `/make:task` in a new one goes on from there.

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

`/make:task` and `/make:research` need Claude Code 2.1.292 or newer: an older version cannot set the effort of an agent. The plugin needs `bash` and `git` 2.38 or newer. With an older `git`, each rebase or merge that takes in a new base in finish brings one more review of the whole change. The `pr`, `pr-check` and `comments` steps and `/make:review` need `gh` (GitHub) or `glab` (GitLab), and `comments` and `/make:review` need `jq`. The offer of a plugin, the questions as cards and the pages need `python3` 3.9 or newer. With no `python3`, a step asks its questions in the chat, and a research has no page.

A page with questions opens by itself as a tab of VS Code 1.134 or newer. For that, the user settings of VS Code need two lines:

```json
"workbench.editorAssociations": {
  "**/context/*/questions.html": "workbench.editor.browser",
  "**/context/show/*/index.html": "workbench.editor.browser"
}
```

When a line is missing, `start` offers one time to add it. It changes nothing else in the file, and a no holds for this computer. Without the lines, or outside VS Code, you get a link to the page. The copy that draws a page needs Claude Code 2.1.302 or newer. In an older version, the session itself draws the page.

In the permission modes `default` and `acceptEdits`, Claude Code asks before each script of make and before each read of its files. Two lines in `permissions.allow` of your `~/.claude/settings.json` end that, also after an update of make. `<home>` is the full path of your home folder:

```json
"Bash(<home>/.claude/plugins/cache/ai/make/*/scripts/*)",
"Read(/<home>/.claude/plugins/cache/ai/make/**)"
```

The `Read` line has two slashes at its start, because `<home>` starts with one: this is the form of an absolute path. The first line also covers the scripts of make that install a plugin or change the settings of VS Code and of Claude Code: Claude Code then asks nothing before them, and only make itself asks you. When your settings say `default` or `acceptEdits`, `start` offers one time to add the lines. It changes nothing else in the file, and a no holds for this computer. After your yes, Claude Code itself asks one time more, because its own settings change. When a project or VS Code sets one of these modes, no offer comes: add the lines by hand. In the mode `auto`, Claude Code ignores such lines and does not need them.

## The flow

| Step | What it does | Where it waits for you |
|---|---|---|
| `start` | Asks whether to work here or in a new worktree, sets that up, writes `task.md` | Where to work, and the model of `spec`; with an earlier plan, redo or a new block |
| `spec` | Gathers the facts at the code, lays out the options and the questions; after your answers writes the decision and the requirements, and has an agent check it | Your answers; directly after them the settings of the next steps |
| `plan` | Decides what changes where and splits it into phases of test-first tasks; an agent checks the plan against the code | A changed decision |
| `build <N>` | One phase: failing test, code, checks, a wip commit | A deviation from the plan |
| `review` | Fetches the base branch; reviewers read the whole change in each round, find and judge; no code changes | — |
| `fix` | Your decision, after a later review and after `outside` one for the whole round; then all `low` findings and all simple `high` and `medium` ones in one session, or one other finding, for example one that changes the plan, and last all findings that need only a test in one session; for each: a failing test, the fix, a commit; in this last session: the test, a mutation that it fails for, a commit. After the fixes of the first review, one time: 3 to 5 steps to try by hand | Your decision; the result of the steps |
| `outside` | One time, after the last review round: two commands of other plugins look for silent failures and bugs in the finished change; each finding is checked at the code and goes to `fix` | The result of the steps to try by hand, when no earlier step offered them |
| `finish` | Squashes the wip commits, rebases onto the base or merges it in by one rule, resolves conflicts, runs the task's tests and the build. The squash brings no new review; a conflict in a file that is not a test brings one | — |
| `record` | The outcome and the PR description, on the final history | — |
| `pr` | Opens the PR or MR with the description, or pushes the new commits and updates the open one | Always, unless you said it in the chat of this session before, for example "open the PR yourself" |
| `pr-check` | Only when you ask: watches the CI of the PR, fixes what the PR breaks, notifies you | One question at its start; each push without a yes |
| `proof` | Only when you ask, after a build phase: runs the change for real and keeps each run in `proofs/<date_time>/` | One question before a run |
| `comments` | Fetches the review threads, checks each comment at the code, writes a report with options | — |
| `change` | A change of the code that you asked for in words between the steps; a review comes after it | Words against spec.md or plan.md |

`start` and `pr` are the work of the session itself. When you choose a new worktree, `start` ends with the folder to open. One session there leads the task to its end.

`review` and `fix` alternate while findings are open or commits are not reviewed. Each review reads the whole change, and each change of the code brings a review, also a small one. The reviews end when no code changed after the last one.

The findings of the first review are all fixed, except those that you put off. After each later review and after `outside`, one decision covers the whole round, before any code changes:
- **Fix**: all findings of the round are fixed, and then one more review reads the whole change.
- **Stop**: only the missing tests are written, with no new review. Each other finding goes to `deferred.md`, and the report names it. `/make:task r3 #2` still fixes one of them.

The step gives an advice. It is "fix" when a finding is `high`, or when a normal run of the user meets a `medium` one. Each such finding says in words which run meets it, or which rare case does. Else the advice is "stop". A defect that your change did not cause does not bring "fix", also when it is `high`. The advice and the question name each such `high` or `medium` one, and you can still choose to fix it.

The reviewer of missing tests only reads the code and the tests. The review drops a missing test when its break changes only the look of a result. It keeps each missing test for new behavior that the task asks for. To let this reviewer break a copy of the code and run the tests, write for example "in the next review, check the tests with breaks". This holds for one review, and it can take more than an hour: the longest run took 101.7 minutes.

When a person sees the change, for example on a screen or in the output of a command, `spec` writes so into spec.md. After the findings of the first review are fixed, make then prepares an example and gives you 3 to 5 steps to try by hand: what to do, and what must come. When a step shows something else, write what you saw: it is fixed before the next review. The offer comes one time. When the first review leaves nothing to fix, the offer comes at the start of the next review or of `outside`. When the session answers the questions by the recommendation, the run does not wait, and its report has the steps.

### What you can write

You can write at any time, also while an agent works:
- **A question or a new fact** for the step: "explain question 2". The agent of the step gets your words unchanged, and you get its answer unchanged. A picture works too.
- **A wish for a later step**: "say in the PR description that there is no migration". The log keeps it until that step is done, also for a new session.
- **A stop**: "stop after plan", or "stop" for now. "Stop" ends the agent and the agents that it launched.
- **A change of the code**: "correct the text of the button". An agent makes it when the step ends, and a review comes after it. When you stop the agent and take the change back, the session names what stays of it in the code, and asks whether to take it out. When the PR is already merged or closed, a change here gets no PR. So the session changes nothing, and asks if it is a new task.
- **A setting**: "review on sonnet high".
- **A different course**: "the decision changes to B", "skip the review", "comments", "check the CI". "Skip the review" stops a review that works at once, and the session names the commits that nobody reviewed. To keep that round, write "let this round end, then skip the reviews". When you name two steps while an agent works, only the last one comes. The session tells you which words it replaced.

After the command, the same words work: `/make:task 1: A, 2: defaults`, `/make:task skip the review`.

`/make:task` with no words goes on with the task. It goes on at once when a step waits for you. It also goes on at once when the next step is `spec` or `pr`, or needs a setting. Else it first shows what will run, for example each step with its model or the tasks of a build phase, and asks: Continue, or Not now. While an agent of this chat works, it says so and starts no second one.

When a different chat started a step and the step has no end, `/make:task` first asks if that chat is closed. It cannot see if the agent there still works, and two agents would write into the same files. After "yes", the step goes on from its files. After "no", nothing starts. With `/make:task that chat is closed, go on`, no question comes.

After the PR is open, the session waits for your words. "Comments" checks the threads of the reviewers. Then the run goes on with the fixes and a review, up to the question of `pr`.

### When a step asks you

A step that waits for you shows a simple scheme and all its questions in the chat. Each question says what is wrong now, which answers there are, and which one the step recommends. The cards and the page also say what each answer changes and costs. Then a card asks how you want to answer:
- **Page with an explanation**: an intro, a scheme, one real example and the questions, for a person who does not know the task. It is ready in about five minutes: it opens by itself, or you get a link. You can answer in the chat before that. When each open question asks for a push, a PR, a deletion or an installation, "Explain it in the chat" stands here in place of the page.
- **Wizard in the chat**: the questions as cards, one after another, for a person who knows the task. On the last card you can still ask for a page: it shows your answers, and you can change them there. When the cards ask only for a push, a PR, a deletion or an installation, "Explain it in the chat" stands there in place of the page.
- **Other**: your own words, for example `1B, the rest by the recommendation`, `explain the third` or `later`.

One to three short questions come at once as cards. The last item is always "What else should we take into account?", for your comment.

On the page, you choose the answers and press the button. It says what goes: your answers, those by the recommendation, and the comment. The session that asked then goes on by itself. "Not clear?" gives you another explanation on the same page. The page takes answers only from this computer, and only while the session is open, for at most 24 hours after the page opens. Then run `/make:task`: the open page works again, and your choices are still there. The page never asks for a push, a PR, a deletion or an installation: the chat asks for it.

You can end the session and answer later: `/make:task 1A, 2: only in the summer`. No step asks again for an answer that is saved. A yes to a push, a PR, a deletion or an installation is the exception: it counts only in the call in which you give it, because the branch can change before the next one. The yes to the pushes of `pr-check` holds until that run ends. Only the session itself runs such a command, after your yes: no agent does. Before you go back to version 0.1.23 or older of the plugin, answer the questions that wait: these versions do not read the saved answers and the deadline. Versions 0.1.25 and older also do not read the wishes, the stops and the changes in words that still wait. Before you go back, wait until their steps are done, or write them again there.

In the permission modes `default` and `acceptEdits`, an answer in words can bring a permission prompt for a script of make, because a skill permits its commands only until your next message. The mode `auto` prevents it, and so do the two lines of Install.

When a change has a UI and the session has no screenshot tool, `proof` offers to install `playwright` or `chrome-devtools-mcp`.

## The outside review

After the last review round and before `finish`, the `outside` step runs one time for a task. It runs two commands of other plugins at the same time:
- `/pr-review-toolkit:review-pr errors` looks for silent failures;
- the built-in `/code-review xhigh` looks for bugs.

make checks each finding at the code, as in a review round. On the two real changes of a trial, the two commands took 11 and 18 minutes.

The first command needs the plugin `pr-review-toolkit`. When it is not installed, `start` offers to install it. A no holds for this task. Without the plugin, the step runs `/code-review` alone, and its report says `not checked: silent failures`.

`/make:task without outside review` drops the step. `/make:task without review` drops the review rounds and this step. `/make:task run the outside review again` runs it again.

Use the permission mode `auto` for this step. In `default` and `acceptEdits`, the commands ask for approval, and the run waits there.

## The settings

The session asks for the model of `spec` with the questions of `start`: `opus max` is the first option. Directly after your answers to `spec`, while its agent writes the decision, it asks for the rest: the models, the review round limit, and who answers the questions of the steps. After that you can leave. Your answer approves every wip commit of the run, also when the project's CLAUDE.md or AGENTS.md asks for an approval per commit. It also approves the two commands of the outside review.

| Set | plan | build | review | fix | record |
|---|---|---|---|---|---|
| Light | opus high | sonnet high | opus high | opus high | opus medium |
| Normal | opus high | opus high | opus xhigh | opus high | opus medium |
| Heavy | opus high | opus high | opus xhigh | opus xhigh | opus medium |

With "Edit each value", it asks one question per step, with the current value first. `outside` and `comments` run on the values of review, `finish` on those of record, and `change`, `proof` and `pr-check` on those of fix.

The review line sets the model and the effort of the agent that runs the review step and its triage. All the reviewers run on opus. `make:edge-case-hunter`, `make:verification-gap`, `make:spec-coverage`, `make:rollout` and `make:sweep` run at their own effort, high.

**Who answers** the questions of the steps from `plan` to `record`:
- **Ask me** (the default): you.
- **Ask me until a time**: you until that time, 08:00 when you name no other. Before it no card comes: you answer with your own words, or on the page. After it, the session answers what is still open, and also the later questions of this run.
- **By recommendation**: the session, at once, the open findings included.

You always answer the questions of `spec`, those of `change` and `proof`, and those of each step after `record`. For example, `change` asks when your words go against spec.md or plan.md. The session takes the recommended answer when it keeps the decision and the requirements of the spec, else another answer of the list that keeps them. It never takes an answer that no step checked at the code. It logs each answer with its reason. It still asks you when no answer keeps the requirements, and before a push, a PR, a deletion or an installation. The card then offers "Only question 5": you answer that one, and the session answers the others. The report at the end of `record` lists what the session decided, each with a link to the kept questions.

`fix` takes the `low` (cosmetic) findings of the first review without a question:
- it fixes the `patch` and `plan` findings;
- it sets the `defer` findings to later;
- it decides the `intent` findings itself.

When a later review or the outside review has only `low` findings and missing tests, the run stops the reviews with no question: it writes the tests, puts the findings off and logs each one. Else it asks for the decision, fix or stop. It also asks about the `medium` and `high` findings and about the PR's comments. When a function already has two fixes of such findings, fix itself decides whether to rewrite it. It asks before a rewrite that changes spec.md or plan.md, or the option that you chose for a comment.

The values are in `context/<task>/options`, a file that you can read and edit. Here it has the Normal values:

```text
spec: opus max
plan: opus high
build: opus high
review: opus xhigh
fix: opus high
record: opus medium
review_rounds: 4
decide: ask
```

The models are `sonnet`, `opus`, `haiku` and `fable`. The efforts are `low`, `medium`, `high`, `xhigh` and `max`. `review_rounds` is a whole number from 0 to 99, 4 by default. It is the number of review rounds that run without a question; 0 asks before every round, also the first one. After the outside review, the count starts again from zero. `decide` is `ask` or `recommendation`; with no `decide` line, the steps ask you. A line `deadline: 2026-12-25 08:00` is the time of "Ask me until a time". When a value is missing or wrong, the session asks only for that one. A file of an earlier version with `auto: true` works as it is, and with `auto: false` the session asks for the values again.

The run stops:
- at a question of a step, when you answer it;
- at the `review_rounds` limit, also when the session answers the questions of the steps. It shows the findings of each round by verdict:
  - when a review has findings to fix, it asks before the fixes: fix and one more round, or stop. After "fix", that round needs no second question;
  - when the code changed with no such decision, for example by a conflict in finish, it asks before the round: one more round, no more review, or a stop of the run. No more review also drops the outside review, when it did not run yet;
- at the question of `pr`, and after the PR is open or updated;
- when a step fails two times, when a review step leaves its round unfinished, or when a fix step leaves as many open findings as before;
- after the step that you named, or at once when you write "stop".

The run has no pause between the steps. Review can run as many rounds as `review_rounds` allows, each with three to seven reviewers that read the whole change. After the outside review, the count starts again, so a run can have up to two times that number with no question.

The permission mode `auto` of Claude Code is about the approval of tool calls. It is no part of these settings.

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
| `questions.md`, `answers.md` | The questions of the last step that waited for you, and your answers |
| `options` | The settings of the task |
| `questions/` | A copy of each set of questions, `<time>-<step>.md`, the time in UTC |
| `questions.html`, `explain.html` | The page of the questions, and the explanation that it is made from |
| `state.md`, `log.md` | The state as a table; one line per step start and end |

`state.md` is for you to read. The plugin computes the state from the other files and git on every call.

## /make:show

It draws one web page that explains what you pick to a person who does not know the system: a short intro, a simple scheme, one real example. There are two kinds:
- **The page only explains.** It is in `context/show/<name>/index.html`. It opens only with your yes. The page of `/make:research` is the exception: it opens by itself.
- **The page explains and takes your answer**, when a step or the conversation waits for one. For a step, it is `questions.html` in the task's folder. For a question in a conversation, it is in `context/show/<name>/`. One set of questions has one page.

It starts in four ways:
- You type it: `/make:show how the booking works`, or `/make:show the open questions of <task>`. A session where `/make:task` did not run saves your answers to these questions, and `/make:task` goes on with them. With no input it asks what to show, and offers what the task's files hold.
- A step starts it when you choose the page.
- `/make:research` starts it for the page of its report, with no question.
- In a conversation, the agent offers a page in one line when you say that something is not clear, ask for detail, or have a hard choice. It draws after your yes. After a no, it does not offer a page again on that topic.

A copy of the agent draws the page. It knows the whole conversation, and the conversation stays small. The copy follows `skills/show/guide.md`, the rules of how to explain. Then a fresh reader, an agent that sees only the page, says what is not clear, and the copy corrects it. A script makes the page from the explanation and the questions, so the questions on the page are the same as in the chat.

A page needs no network. The one exception is a mermaid diagram, which loads its library from a CDN. The command asks before it replaces a page. Only the page of a research that goes on is replaced with no question.

## /make:review

`/make:review <number or URL>` reviews the PR or MR of another developer with the reviewers of `/make:task`. It needs no task: the PR description, its numbered claims and the facts take the place of spec.md and plan.md.

- It puts the PR head in a worktree with a detached HEAD, under `context/ext_reviews/<head branch, / as _>/`. Your checkout keeps its branch, HEAD and changes.
- It reads all threads of the PR, open and resolved. A finding that a thread already holds goes under "Already raised".
- It runs review rounds until a round finds no new `high` or `medium` finding. After 4 rounds of a run, it asks: one more round, or the result now.
- It writes `review_result_v<X>.md`: Before and After diagrams, a table of the PR's claims, and the comments to leave. Each comment has a link to the line in the worktree, a link on the host and a draft for you to post.
- It posts, resolves and edits nothing on the host.
- After a new push to the PR, the next call starts run X+1 and marks each earlier comment as fixed or not. The same head again gives `NOTHING NEW`.

A PR from a fork, and a PR whose target already holds its head, stop with a reason. Only the typed command starts it.

## /make:research

`/make:research <a text, a link or a file>` answers one question: why does this occur, or how does this flow work. For example: `/make:research ABC-123 the customer sees a wrong order total`. For the report of a customer, the first line of the answer says one of four things:
- a bug;
- the expected behavior;
- not the code: a setting, the data or a different system;
- not settled.

How a research works:
- An agent of its own works in the background, on opus max. The words of the call can name another model: "on sonnet high". The chat stays free: you can add a fact or ask a question at any time.
- The agent reads the notes in the memory of the project first, then the rows of the reported record, then the code. For a customer, it reads the newest code of the default branch, or the version that you name. Your checkout stays as it is.
- A second agent tries to refute the cause before you get the answer.
- It reads with no question. When only a run can prove the cause, the chat shows the commands and waits for your yes. The run works in a copy of the code.
- It changes no code and no data, and it posts nothing.
- The answer comes in the chat, then a page opens by itself. The memory of the project gets a short note, when the answer is settled.
- For a bug, the chat names the next command: `/make:task <the path of report.md>`.

Each research has a folder, `context/research/<ticket or words>-<date>_<time>/`:

| File | Holds |
|---|---|
| `request.md` | Your words as they came. Only this file can hold personal data: the others name each record by its id |
| `report.md` | The answer, its proofs, the other causes, since when and who else, what the customer can do now, facts for a reply |
| `facts.md`, `check.md` | The facts, each with its place or its command; the problems that the second agent found |
| `differs/` | For each repo, the files that differ between your folder and the code that the agent read |

`/make:research` with no words offers to go on with a research that has no checked report. When Claude Code ends during a run, a `copy/` folder can stay there. A call that goes on with this research deletes it. Else delete it yourself. Only the typed command starts a research.

## What is in the repository

- `plugins/make/`: the plugin. `skills/task/` is the `/make:task` command: `SKILL.md`, `settings.md` and `showing.md` for the session, `agent.md`, `asking.md` and `steps/` for the agent of a step, `skills/show/` the `/make:show` command, `skills/review/` the `/make:review` command, `skills/research/` the `/make:research` command, `skills/apply_coding_rules/` the coding rules every code change follows, `skills/apply_language_rules/` the language rules for all output (ASD-STE100 Simplified Technical English), `agents/` the fifteen agents that the steps, `/make:show` and `/make:research` launch, `scripts/` the shell and Python scripts behind them, `hooks/` the hooks that set the title of the session, ask how you want to answer and wait for the page.
- `tests/`: the pytest tests. They run the scripts against throwaway git projects.

## Tests

The tests need [uv](https://docs.astral.sh/uv/), git 2.38 or newer, ssh-keygen and jq. The tests of the page need Google Chrome or Chromium, and pytest skips them without it. The first run downloads pytest.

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

The guide of `/make:show`, `skills/show/guide.md`, takes ideas from these articles and studies, and copies no text:

| Source | What comes from it |
|---|---|
| [Mayer, Research-Based Principles for Designing Multimedia Instruction](https://www.unh.edu/teaching-learning-resource-hub/sites/default/files/media/2023-06/itow-research-based-principles-for-designing-multimedia-instruction-mayer.pdf), 2023 | A picture with words, words before the story, labels at their place, few marks, nothing extra, the tone of a talk, step by step |
| [Butcher, Learning from Text with Diagrams](https://eric.ed.gov/?id=EJ734393), 2006 (the abstract); [Seven Process Modeling Guidelines](https://www.vdaalst.com/publications/p574.pdf); [C4 model, Notation](https://c4model.com/diagrams/notation) | A simple scheme, and labels that say who does what |
| [Nicky Case, How I Make an Explorable Explanation](https://blog.ncase.me/how-i-make-an-explorable-explanation/), 2017; [Communicating with Interactive Articles](https://distill.pub/2020/communicating-with-interactive-articles/), 2020 | One real example first; the reader tries an answer |
| [NN/g, How Users Read on the Web](https://www.nngroup.com/articles/how-users-read-on-the-web/), [Tooltip Guidelines](https://www.nngroup.com/articles/tooltip-guidelines/), [Progressive Disclosure](https://www.nngroup.com/articles/progressive-disclosure/), [Comparison Tables](https://www.nngroup.com/articles/comparison-tables/); [GOV.UK, Use clear language](https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/writing-guidelines/clear-language/); [Archie Tse of the New York Times, told by Mario Garcia](https://garciamedia.com/?p=2509) | Text that the eye can go over; the important things with no click; answers side by side |
| [IPDAS, Criteria for Patient Decision Aids](https://decisionaid.ohri.ca/IPDAS/ipdas_checklist.pdf), 2005; [Cochrane review CD001431](https://decisionaid.ohri.ca/docs/develop/Evidence%20Bulletin-%20Decision%20aids%20August%202024.pdf), 2024; [Amazon, letter to shareholders for 2015](https://www.sec.gov/Archives/edgar/data/1018724/000119312516530910/d168744dex991.htm) | The same rows for each answer, what stays if nothing is done, how easy a later change is |
| Barbara Minto, [SCQA](https://slidemodel.com/scqa-framework-guide/); AHRQ, [Teach-back](https://www.ahrq.gov/health-literacy/improve/precautions/tool5.html) (both only from search excerpts) | First the usual, then the problem, then the question; explain in another way, do not repeat |
