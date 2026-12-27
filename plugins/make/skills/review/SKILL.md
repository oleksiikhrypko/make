---
name: review
description: Review the PR or MR of another developer by the review rules of make:task - check out the PR head in a worktree under context/ext_reviews/<branch>/, write the facts and the numbered claims of the PR, run review rounds until a round finds no new high or medium finding, and write review_result_v<X>.md with links to the code and the comments to leave. The threads of the colleagues count as known. Only a typed slash command starts it; a plain-text request does not.
argument-hint: "[PR or MR number or URL]"
disable-model-invocation: true
allowed-tools: Bash(${CLAUDE_PLUGIN_ROOT}/scripts/ext.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/pr.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/review.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/refs.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/show.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/staleness.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/memory.sh *)
---

# make:review

One review of a PR or MR that another developer made. The command puts the PR head in a worktree and writes the facts of the PR. Then it runs the reviewers of make:task, round after round. A run ends after a round with no new `high` or `medium` finding. Then the command writes `review_result_v<X>.md`: the comments to leave, each with links to the code. Only the user starts this command, with a typed `/make:review`.

## Values

- `<project>` is the session's folder.
- `<scripts>` is `${CLAUDE_PLUGIN_ROOT}/scripts`, and `<agents>` is `${CLAUDE_PLUGIN_ROOT}/agents`. A script with no folder before its name, for example `ext.sh state`, is in `<scripts>`.
- `<rules>` is `${CLAUDE_PLUGIN_ROOT}/skills/apply_coding_rules/SKILL.md`, and `<language>` is `${CLAUDE_PLUGIN_ROOT}/skills/apply_language_rules/SKILL.md`.
- `<review step>` is `${CLAUDE_PLUGIN_ROOT}/skills/task/steps/review.md`.
- `<workspace>` in `<review step>` is `<ctx>`. So `refs.sh "<workspace>"` of the triage reads the cited lines in `<worktree>`, at the PR head, and not in the user's checkout.
- The lines of `ext.sh plan` give `<ctx>` (`ctx=`), `<worktree>` (`worktree=`), `<repo>` (`repo=`), `<number>` (`number=`), `<name>` (`name=`: `pr-<N>` or `mr-<N>`), `<head>` (`head=`), `<head oid>` (`head_oid=`) and `<base>` (`base=`).
- `<wt>` is the base name of `<worktree>`. review.sh and `ext.sh link` take it as the repo path.
- The lines of `ext.sh open` give `<X>` (`run=`), `<merge base>` (`merge_base=`) and, from run 2 on, `<previous head>` (`previous_head=`).
- `<n>` is the first round of the run: the `from round <n>` part of the `run:` line of `ext.sh state`.

Read `<language>` at the start and follow its Rules for all output: the chat, the files, the drafts of the comments.

The files in `<ctx>`, which is `<project>/context/ext_reviews/<head branch with / as _>`:

| File | Written by | Holds |
|---|---|---|
| `<wt>/` | `ext.sh open` | the worktree, with a detached HEAD at the PR head |
| `runs` | ext.sh only | one line for each run, and `facts <X>` after the facts of run X |
| `review/<name>.threads.md`, `review/<name>.body.md` | `pr.sh fetch` | the threads and the PR description |
| `claims.md` | stage 3 | the claims of the PR description, `C1.`, `C2.`, ... |
| `facts.md` | the `make:facts` agent | the facts, each checked at its lines |
| `review/` | review.sh, the reviewers, the triage | the diffs, the reports, `known.md`, `triage.md` |
| `review_result_v<X>.md` | stage 5 | the result of run X |

## Stages

Each stage ends in a file. A call goes on from the first stage whose file is not there, and does not do a finished stage again. Stages 1 and 2 run at each call. After them, `ext.sh state` names the next stage.

1. **The PR and the checkout.** No argument: ask for the PR. The argument is the number or the URL of a PR or MR.
   - Run `<scripts>/ext.sh plan "<project>" <number or URL>`. It creates nothing.
   - A `STOP:` line: report it and stop. Create nothing. For example: no PR, no login to gh or glab, or a host that pr.sh sends to glab and that glab does not know.
   - `STOP: SEVERAL PRS` is the exception: show its list, and ask for the URL of one PR. Then run `ext.sh plan` again with that URL.
   - One or more `ASK:` lines: ask one question for all of them. On no, stop. `ASK: CLOSED` names a closed or merged PR. `ASK: NOT IGNORED` says that the worktree will show in the `git status` of the user's repo.
   - A draft PR gets no question: review it.
   - Then run `<scripts>/ext.sh open "<project>" "<repo>" "<head>" "<base>" <number> <head oid>`. It fetches the head and the base branch into their remote-tracking refs. It stops when the fetched head is not `<head oid>`, for example for a PR from a fork. It also stops when the base branch already holds the PR head, for example after a merge with a merge commit: the PR then has no change to review. It puts the PR head in `<worktree>` with a detached HEAD. The user's checkout keeps its branch, HEAD and changes.
   - `run <X> continues at <sha>`: the run has no result yet, so it continues. ext.sh fetched and moved nothing.
   - `NOTHING NEW`: the last run reviewed this PR head. Report that line and the path of its result, and stop.
   - A `STOP:` line: report it and stop.

   The `run` line in `<ctx>/runs` closes this stage.
2. **The threads.** Run `<scripts>/pr.sh fetch "<ctx>" "<ctx>" <number> "<wt>"`. It reads all threads of the PR, open and resolved, and writes `review/<name>.threads.md` and `review/<name>.body.md`. A `NO PR` or `FETCH FAILED` line: report it and stop.
   - Each thread has a `## T<k>` heading. Each comment line ends with the URL of that comment.
   - A thread keeps its first 50 comments. Add up the numbers of the lines `<n> more comment(s) of this thread were not fetched`. The result gives that sum as the count of comments that the review did not read.
   - Fetch the threads at each call, before the next stage, so that the states of the threads are current.

   Then run `<scripts>/ext.sh state "<ctx>"`. Its `run:` line names the run, its first round, its head and its base. Its `next:` line names the stage:
   - `next: facts`: stage 3;
   - `next: round <m>, ...` or `next: round <m> is started; ...`: stage 4;
   - `next: ask: ...`: the question of stage 4;
   - `next: result review_result_v<X>.md`: stage 5;
   - `next: none, ...`: the run has its result. Report the path of the result, and stop.
3. **The claims and the facts** (`next: facts`).
   - Write `<ctx>/claims.md`: the PR URL, the title and the head SHA. Then write one line `C1. <claim>` for each statement of the PR description that the code can show as true or false. Quote the claim.
   - In a later run, keep the earlier claims. Add claims only for new text of the description, with the next numbers.
   - If the description is short, it gives few claims. Write that in claims.md.
   - Run `<scripts>/staleness.sh "<project>"` once, and `<scripts>/memory.sh "<project>" "<worktree>" "<each other repo of the project folder>"` once. Keep their lines for the brief.
   - Launch one `make:facts` agent and wait for its report. Use the brief of step 2 of `${CLAUDE_PLUGIN_ROOT}/skills/task/steps/spec.md`, each `<...>` filled in, paths absolute:

     > Task file: <ctx>/claims.md; it links: <ctx>/review/<name>.body.md, the PR description. Kind: <bug or feature>. Workspace: <ctx>. Repo folders: <worktree>, <the other repos of the project folder>. Project folder: <project>. Go module cache: <... or none>. Staleness: <the staleness.sh lines>. Memory: <the memory.sh lines, or none>. Scripts: <scripts>. Write the facts to <ctx>/facts.md. The change is `git -C <worktree> diff <merge base> HEAD`. Questions, group A: <...>. Questions, group B: <...>.

   - The kind is bug when the PR says that it fixes a defect. Else the kind is feature.
   - Group A: the change site and its tests; the consumers and the limits of what the PR changes, also in the other repos of the project folder.
   - Group B: the flow that the PR names, hop by hop, at the merge base and at the PR head. `<scripts>/show.sh <worktree>@<merge base>:<path> <from> <to>` reads the merge base. For a bug, the base lines where the flow goes wrong. For each `C<n>` of claims.md, its base lines and its head lines.
   - In a later run, start the brief with "Round <X>.": the agent then adds facts to the facts.md of the earlier runs. Ask only about the files that `git -C <worktree> diff --name-only <previous head> HEAD` names.
   - Do not read the material of the explorers, and do not check the facts yourself.
   - If the facts agent fails two times, stop and say so. The user decides.
   - Then run `ext.sh mark "<ctx>" facts`. The `facts <X>` line in `runs` closes this stage.
4. **The rounds** (`next: round <m> ...`). Read `<review step>` and do its steps 1-3, with the changes below. The first round of `<review step>` is round 1 of the run: round `<m>` when `<m>` is `<n>`.
   - Round 1 of each run runs simplicity, conventions, spec coverage, edge cases and verification gaps, then the sweep. A later round runs edge cases, verification gaps and the sweep. In each round whose `rollout:` line says `due`, the rollout reviewer runs too, before the sweep.
   - Step 1: `<scripts>/review.sh round "<ctx>" "<ctx>" <auto or full> "origin/<base>" "<wt>"`. Use `auto` for `next: round <m>, first of the run: auto`, and `full` for `next: round <m>, later: full`.
   - An "ahead" line of review.sh: do not merge or rebase, and do not ask. Write the line in the result.
   - `NO MERGE BASE`, or `round: nothing to review` in run 1: report the line and stop.
   - `round: nothing to review` from run 2 on: no new commit of the PR needs a review, for example after a merge of the base or a rebase. Report the line, and go to stage 5.
   - `round: nothing changed`, in each run: the diff against the merge base has no changed text line (a rename, a mode change and a binary file count as none). For example, the target already holds the PR head after a merge with a merge commit, or the commits of the PR cancel out. Report the line, write it in the header of the result, and go to stage 5.
   - `next: round <m> is started; this round's reports: <names>`: the files of step 1 are there. Launch only the reviewers of the round whose report is not there, the sweep last. One exception is a request of the user for breaks: step 2 of `<review step>`, verification gaps, says what to do. Launch the rollout reviewer only when the `rollout:` line of `ext.sh state` ends with `review/rollout.md is missing`. Its `round:` line gives the kind of the round for the heading. A `delta` round is from an earlier version of make: `<review step>` says how it goes on. When the round has all its reports, go to the triage.
   - Step 2, the briefs:
     - "Task files" of the two `make:diff-reviewer` agents and of spec coverage: claims.md, `review/<name>.body.md` and facts.md.
     - Edge cases: the kind of stage 3, and these claims files under the line "Claims files: do not read them before step 4": claims.md, `review/<name>.body.md` and facts.md.
     - "Decision files" of the rollout reviewer: claims.md, `review/<name>.body.md` and facts.md.
     - "Known findings" of each reviewer: `review/known.md` when it is there, and `review/<name>.threads.md`.
     - "Rules files": the CLAUDE.md and AGENTS.md of `<project>` and of `<worktree>`, the `.claude/skills/*/SKILL.md` files and the `.md` files under `.claude/commands/` of `<worktree>`, and `<rules>`.
     - "Repo folders": `<worktree>`.
     - Add "Workspace: <ctx>." to each brief. The reviewers write each path from the workspace, so a path in the PR code starts with `<wt>/`.
   - Step 3, the triage:
     - claims.md, the PR description and facts.md take the place of spec.md and plan.md.
     - The routes are `patch`, `intent` and `defer`. Do not use `plan`. Write nothing to deferred.md.
     - If a thread already holds a finding, start the evidence of its row with `raised T<k>`, the number of that thread. Such a row is not new.
     - Each kept `high` and `medium` row gets its `run` cell, as **The run** of `<review step>` says. The user there is the user of the PR's code.
     - The decision column stays empty. "After a fix" does not apply, because no fix step runs here.
     - Then run `<scripts>/review.sh done "<ctx>"`.
   - If a reviewer fails, launch it one more time with the same brief. After a second failure, the reviewer is `not run`. Write no triage for the round, keep `review/*.reviewed.next`, report it and stop.
   - After each round, run `ext.sh state "<ctx>"` again, and go on with its `next:` line.
   - `next: ask: ...`: 4 rounds of this run ran, and the last round found new `high` or `medium` findings. Show that line and the open rows (`<scripts>/review.sh rows "<ctx>"`). Ask: one more round, or the result now. For one more round, run step 1 with `full`. For the result now, go to stage 5.
5. **The result** (`next: result review_result_v<X>.md`, the answer "the result now", `round: nothing to review` from run 2 on, or `round: nothing changed`). Write `<ctx>/review_result_v<X>.md` from the rows of the run, facts.md, `review/spec-coverage.md` and the threads file.
   - The rows of the run are the rows of round `<n>` and later. `<scripts>/review.sh rows "<ctx>"` prints the kept rows, one line each, and `review.sh rows "<ctx>" r<r> <k>` prints a row whole. Do not read triage.md whole.
   - The header: the PR URL and title, the head SHA that the run reviewed, the merge base, the run and its rounds, the count of threads, and the count of comments that the review did not read (stage 2). With an "ahead" line of review.sh, also how far the target moved on. The header always has the line `silent failures: not checked`: this command does not run the outside review.
   - `## Earlier comments`, from run 2 on: mark each comment of `review_result_v<X-1>.md` as fixed, not fixed or thread resolved. Read its lines at the new head, and its thread in the threads file.
   - `## Before and after`: a Before and an After mermaid `sequenceDiagram` of the flow in facts.md. Then a table `| C<n> | claim | delivered, in part or absent | file:line |`, from `review/spec-coverage.md`. A claim of claims.md that has no line in `review/spec-coverage.md` gets a line under the table: `C<n>: not checked, no round of this run reviewed it`. If the first round of the run gave `round: nothing changed`, write no table: `review/spec-coverage.md` is then from an earlier run. Each claim of claims.md then gets the line `C<n>: not checked, no round of this run reviewed it`. If triage confirmed a claim that is `in part` or `absent`, that claim is also a comment under High or Medium.
   - `## High: critical bugs and blockers`, then `## Medium`: each `high` and `medium` row of the run whose evidence does not start with `raised`. Each comment has:
     - a relative link `[<wt>/<path>:<line>](<wt>/<path>#L<line>)`;
     - the link on the host at the PR head, from `<scripts>/ext.sh link "<ctx>" <wt>/<path>:<line>...`, all links in one call;
     - a draft of 1-3 sentences in Simplified Technical English, for the user to post;
     - the checked facts, each with its `file:line`.
   - If a group has no row, write under its heading that the run found none.
   - `## Already raised`: the `raised` rows, each with the URL of the first comment of its thread `T<k>`.
   - `## Not confirmed: do not post`: the `maybe-false` rows that would be `high` or `medium` if true, each with what would settle it.
   - No `low` row goes into the result.

   The result file closes the run: `ext.sh state` then prints `next: none`.

## Rules

- Post, resolve or edit nothing on the host. pr.sh only reads from it.
- Change nothing in the user's checkout: its branch, HEAD, index and working tree stay. Run no git command that writes, except through ext.sh and review.sh.
- Change no code in the worktree. The review finds and judges; the author fixes.
- `context/ext_reviews/` is no task of make:task. Run no script of make:task that this file does not name: no step.sh, no resolve.sh and no `review.sh low`.
- Launch each agent by its name, for example `make:facts` or `make:sweep`. Its definition gives its model and effort. If an agent type is not there, use `general-purpose`, with "Read `<agents>/<name>.md` whole and follow it." in front of the brief, and the model and effort of that file's header.
- Brief each agent with paths, not with pasted text. End each brief with `Write your report by the Rules of <language>.`, with the full path.
- Facts come from the code, as `path:line`. Write "unverified" for what you or an agent did not read.

## The report

Give the path of the result, the count of comments in each group and the PR head SHA that the run reviewed. End with a `Not checked:` line: what the result relies on that no command or read verified, or `none`.
