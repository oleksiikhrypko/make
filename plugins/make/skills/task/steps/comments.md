# comments

The reviewers' comments on the task's pull request (on GitLab, its merge request), taken as a review round whose reviewers are people: a script fetches the threads, a facts agent checks each comment at the code, you judge how right each one is and what could be done about it, a check agent verifies the result. Changes no code, sends nothing and asks for no decisions: no answer is posted and no thread is resolved; answering the reviewers is the user's, and what to change is decided later, with the code in view. Writes `review/<name>-comments.md`, the document the user decides from and answers from, and the round's rows in `review/triage.md`. `<name>` is `pr-<N>` on GitHub and `mr-<N>` on GitLab; the script prints it. `review/` and `reports/` here are `<ctx>/review/` and `<ctx>/reports/`.

It needs a `repo:` line whose branch has a PR, and nothing else: a task with no spec.md has no files of its own to check a comment against (say so in the file's How to read paragraph).

Five stages, each closed by a file (rule 12):

| Stage | Who | Closed by |
|---|---|---|
| 1 threads | `<scripts>/pr.sh fetch` | `review/<name>.threads.md`, `<name>.seen.next` |
| 2 facts | one facts agent (opus) with up to three explorers (sonnet) | `review/<name>.facts.md` |
| 3 analysis | you | every thread's section in `review/<name>-comments.md`, then `**Status**: not checked` |
| 4 check | one check agent (opus) | `**Status**: checked <date>` |
| 5 triage | you | the round's heading and rows in `review/triage.md`, then `pr.sh done` |

A `comments:` line in the State block: a round is started. Its threads file is still this round's material: read it first, and do not fetch again unless the user asks for the newest comments (a fetch starts the round over; the sections already written stay). Go on from the first stage whose file the line does not list: no `<name>.facts.md`: stage 2, or stage 4 when the threads file's `To analyze:` count is 0; the facts but no comments file, or one with `Status: analysis`: stage 3, at the first thread to analyze whose link the file lacks; `not checked`: stage 4; `checked`: stage 5. A `review:` line saying that a review round is started: end with `STEP STOPPED: the started review round goes first`, because both would take the same round number. A round the user wants to drop: remove `review/<name>.seen.next`, and end with `<scripts>/step.sh done "<ctx>" comments "dropped: <the user's words>"`.

1. **Threads.**

   ```bash
   <scripts>/pr.sh fetch "<workspace>" "<ctx>" <the PR's number or URL from the note, else -> <each repo: line's path, quoted>
   ```

   It reads the host through `gh` (GitHub) or `glab` (GitLab) and changes nothing there or in git, so it needs no question. `NO PR`: an early end (below); say which repos and branches it looked at. `SEVERAL PRS`: ask which; one PR per call. `FETCH FAILED`: run the script one more time. When it fails again, this is an early end too; report its line. A `Code:` line saying that the PR head is not in the local repo: ask to fetch it (rule 4), then run the script again; one saying that the checkout is behind the PR head or has diverged from it: go on, and say so in the report.

   Its first line gives the PR's state. `merged` or `closed`: `<scripts>/step.sh done "<ctx>" pr "<merged or closed> <#N or !N> <url>"`, so that later calls know the PR is finished. `round: nothing to do`: an early end; report the `Threads:` line and the PR's state, review decision and checks. Otherwise the last line names the round: `round <n>: pr <N>`.

   **An early end** is no failure. Run `<scripts>/step.sh done "<ctx>" comments "<nothing new, no open PR, or fetch failed>: <the line that says so>"`, report, and end with `STEP DONE`. With no `done` line, each later call starts this step again, and a change in words waits for it. When the State block has a `wish: comments` line, say that its words ended with this run. With a `comments:` line, a failed fetch is no early end: say so, and go on with the files of the started round.

   Read `review/<name>.threads.md` whole. Its marks say what this round covers:
   - `new`, `<k> new comment(s)`: stages 2 and 3;
   - `in the comments file, no finished round`: the thread has its section (the file was written outside this step, or a round died after stage 3): no stage 2 or 3 for it; read the section, stage 4 checks it and stage 5 writes its row. A file without a `**Status**` line gets one first, under its PR line: `not checked`;
   - `resolved`, `seen` and the PR author's own: context, nothing to do.

   A comment that asks for nothing and states nothing to check (thanks, an approval, a bot's report on CI, coverage, a deploy preview or a linked issue) gets no section and no row: one line in the file's State paragraph. A bot's review finding is a comment like any other.
2. **Facts.** Group the threads to analyze by the code they are about, up to three groups: threads on one function, one flow or one rule together, so that one explorer reads that code once. Run `<scripts>/memory.sh "<workspace>" "<the project folder: line, if there is one>" "<each repo folder>"` once, for the memory indexes. Launch one `make:comment-facts` agent and wait for its report, with this brief, each `<...>` filled in, paths absolute:

   > Threads file: <path>. Threads to cover, group A: <T numbers, and in a few words what they are about>; group B: <...>; group C: <...>. The task's files: <the task file, spec.md, facts.md, plan.md, tasks.md, record.md, deferred.md, review/triage.md: those that exist>. PR body: <review/<name>.body.md>. Workspace: <...>. Repo folders: <...>. Project folder: <... or none>. Go module cache: <... or none>. Memory: <the memory.sh lines, or none>. Scripts: <scripts>. Write the facts to <review/<name>.facts.md>.

   When the facts file exists from an earlier round, add: "round <k>: add to the existing file and keep its numbers". It returns the path, the counts, the facts that refute a statement of a comment and what it could not settle. Do not read the explorers' material and do not check the facts yourself: that is the agent's work, and keeping it out of this session is what leaves the session's context for the judgment.

   At most two threads to analyze: no agent. Read `<agents>/comment-facts.md`, do its list yourself in at most three `<scripts>/show.sh` calls, and write the facts file in its format, the marks `verified (session)`.
3. **Analysis.** Read the facts file whole. The facts are the ground: an `unverified` fact is a guess, and nothing may rest on one without saying so. A fact you still miss:
   - at most five line ranges: read them yourself in one `<scripts>/show.sh` call, and add each one you rely on to the facts file as the next `F` item, marked `verified (session)`;
   - anything bigger: new questions for the facts agent. Continue it with SendMessage, and wait for its reply in the foreground, as `<skill>/agent.md` says (The wait for a helper). If it is gone, launch it again with the brief above, the questions in place of the groups, and "round 2: add to the existing file and keep its numbers". At most two more rounds.

   Write `review/<name>-comments.md` in English (rule 15); the reviewers' words stay verbatim, and the names from the code stay as they are. A new file starts with the header, its status `analysis`; then each section goes into the file as soon as it is done (Edit, not a rewrite), so that a session that died goes on from the first thread without one; the Summary, the relations and the decisions table come last, and with them `**Status**: not checked`. A file from an earlier round: set its status back to `analysis`, add the new sections after the last one, and bring the State paragraph, the Summary, the relations and the decisions table up to date; its older sections stay as they are.

   ````markdown
   # <PR or MR> <sign><N>: review comments

   <PR or MR>: [<owner>/<repo><sign><N>](<url>) — `<title>`
   **Status**: analysis | not checked | checked <date>

   State on <date>: from the threads file's header: open or merged, the head commit, the review decision, the checks; who commented and how many threads are open, resolved and outdated; each comment left without a section, in a line. When the header says that the PR body differs from the description file: say so, and that a new description written from the local copy would undo what was changed on the host.

   How to read: where the `file:line` links point (the checkout) and how the checkout differs from the PR head, naming each cited file that differs; that each fact was checked on <date> by reading the code or by a command's output, and that what was not is marked "not verified"; that the code was not changed and nothing was sent to the host.

   ## Summary
   | # | Where | The comment | How correct | Recommendation |
   |---|---|---|---|---|

   ## <k>. <the comment's point in a few words>
   - **Link:** <the thread's first comment's URL; each one, when threads share the section>
   - **Where:** `<path>:<line>`, <author>, <date>, the thread is open, outdated, or answered by <whom>

   > <the comment, verbatim; a thread of several: each comment in order, under its author and its link>

   **The point.** What the reviewer says, asks or asks for, in one or two sentences.

   **Check at the code.** One bullet per fact, each with its link: what the code does at the commented lines and past them, whether the reviewer's example happens, what spec.md, plan.md, tasks.md and the earlier review rounds say about it, and for a comment about a convention the rule and the precedent.

   **How correct.** Per statement: right, partly right or wrong, and why; a question gets its answer. Then what this is: a defect of this change, a decision made earlier (where), a gap the spec left, code this change did not touch, or taste.

   **Options.** **A (recommended)**, B, C: what changes and where, the test that comes first, what follows from it (spec.md, plan.md, tasks.md, docs, the PR description), its cost. The last one: leave the code as it is, with the facts an answer would stand on.

   **Not verified.** What no read and no command settled, and what would settle it. Leave the heading out when there is nothing.

   ## How they are related
   The sections that share a root cause or a fix, the order to work in, and what must change in the PR description, once for all sections.

   ## Decisions needed
   | # | Question | Recommendation | Decision |
   |---|---|---|---|
   ````

   - **Sections.** One per thread; threads that make one point about copies of the same code share one, with each link. Numbers go on from the file's last one and never change: the triage rows, the fixes and the user's notes cite them. A thread with new comments keeps its section: add `### <date>: new comments` under it with the new comments verbatim, each under its author and its link, and what they change in the check, the judgment and the options. The link of every comment a section covers stands in the file: until a round is finished, the script takes a comment whose link the file lacks for one it does not cover. An outdated thread: say where the commented code is now, or which commit removed it.
   - **Links.** Every fact carries its link, `[<file>:<line>](<path from this file's folder>#L<line>)`: the text is the file's name and the line or range, the target the path from `review/`. No `path:line` stands in a section that the facts file does not hold. A fact from a command names the command and its result.
   - **How correct.** Judge the comment, not its author: a reviewer's certainty, role or tone does not count, and neither does a bot's. Judge each statement by itself: a true fact about the code does not make the conclusion drawn from it right, and a wrong detail does not make the point wrong. A comment that goes against spec.md, plan.md or an earlier round's decision questions that decision: cite it, and let the options say what reversing it costs. Taste is settled by a rule or a precedent: cite it, or say that there is none.
   - **Options.** One to three, the recommended one first, each concrete enough that the fix step can do it in a session that has not seen this one: the files and functions, the failing test first (rule 8), the lines of the task's files and of the PR description that then change. A reviewer's own suggestion is an option like any other, checked against the code before it is recommended. A sketch of code only where a name or a signature is the point. For a comment that is wrong, leaving the code is the only option.
   - **No ready answers.** The file gives the user the checked facts to answer with; a paste-ready reply only when the user asks for one.
4. **Check.** Launch one `make:comments-check` agent and wait for its report, with this brief, each `<...>` filled in, paths absolute (make `reports/` first):

   > Comments file: <...>. Threads file: <...>. Facts file: <..., or "no facts file">. Sections to check: <their numbers, or all>. Workspace: <...>. Repo folders: <...>. Project folder: <... or none>. Go module cache: <... or none>. Scripts: <scripts>. Report: <ctx>/reports/<name>-check.md.

   Read the report. Check its problems yourself, all of them in one `<scripts>/show.sh` call, then fix the comments file with Edit on the affected lines only: correct what is wrong, mark unsupported statements "not verified" or remove them, and correct a wrong fact in the facts file too. A correction that changes a section's judgment or its recommended option: redo that section's Options and its lines in the tables, and put it first in the report to the user. Append `## Outcome` to the report file: the date, how many fixed, how many marked not verified, and each problem you did not confirm with the path:line or output that refutes it. Set `**Status**: checked <date>`.
5. **Triage.** Append the round to `review/triage.md` (a new file starts with `# Review triage`): the heading `## <date> <time> (round <n>, <pr or mr> <N>)`, `<n>` one more than the `## <date>` headings triage.md holds now (the threads file's `Round:` line, unless a review round was written since), one line `comments: <login> <n>, <login> <n>; review/<name>-comments.md`, then one row per section of this round, in English like the other rounds' rows, `| # | file:line (symbol) | reviewer | claim | verdict | route | decision | evidence | fix |` (a `|` inside a cell is written `\|`):
   - `#`: the section's number, the same one again for a section with new comments; a section headed with several numbers: one row for each;
   - `file:line (symbol)`: the thread's place, the path from the workspace, each place when threads share the section; a general comment: `<pr or mr> <N>`. On code, the brackets of the place hold only function names, with commas between them, for example `api/rates.py:8 (load, Rates.get)`;
   - `reviewer`: the login; `claim`: the comment's point in one line;
   - `verdict`, for the defect the comment names, or suspects when it only asks: `high` (intolerable), `medium` (tolerable) or `low` (cosmetic) when it is real, unsure how bad: the higher grade; `false` when it is not: what the comment says does not hold, or what it asks about is as intended and breaks nothing; `maybe-false` when the code leaves it open;
   - `route`: `patch`: right, caused by this change, the smallest fix trivial and without new public surface; `plan`: right, and the fix changes what spec.md, plan.md or tasks.md say, or they should have prevented it; `intent`: the user's call: the options differ in what the product does, in scope (another PR) or in a decision made earlier, or the product owner has to answer first; `defer`: right, but about code this change did not touch: append it to `<ctx>/deferred.md` now, `- <date> comments: <summary> — <file:line> — <the thread's link>`; `reply`: nothing to change, the thread needs only an answer (a `false` comment, a question the facts answer, something already done);
   - `decision`: empty: fix asks for it;
   - `evidence`: `§<k>` of the comments file, then the one fact that carries the verdict, with its path:line; for `false` what disproves the comment, for `maybe-false` what would settle it;
   - `fix`: the recommended option in one line that starts with its letter, written so that a session that has not seen this one can do it; empty for a `reply` row.

   Nothing is dropped: a reviewer waits for an answer on every thread. A comment an earlier round's row already holds (the same file, symbol and claim): no carry here; name that row in the evidence (`known: r<n> #<k>, decided <decision>`), because the reviewer asks again what was decided there.

   Then `<scripts>/pr.sh done "<ctx>" <name>`: the round is finished, and the next fetch offers only what came after it. Not after a check agent that did not run (rule 11): leave `<name>.seen.next` in place, so that the round stays open.
6. **Report.** The outcome names the round, the counts per route and the check's counts. Report in at most 30 lines: the PR and the round; the rows that need a decision, the `intent` ones first, each with its `r<n> #<k>`, its place, the point, how correct it is in one line and the recommended option; the `reply` rows, one line each with what the answer is; the check's result (fixed, marked not verified, not confirmed); what is not verified; then that the file's markdown preview (⇧⌘V) shows the links. Ask for no decisions and wait for none: the user reads the file first. Say that the user can decide in words, for example `r<n> #<k> B` for a row and its option, or `5 leave, 7 later`. With only `reply` rows, say that what is left is the user's: to answer the threads from the sections.

   A decision that the user gives during this step anyway is written at once (rule 12): `<scripts>/review.sh decide "<ctx>" "<fix now, later or leave>" r<n> <k>...` (the State block counts exactly these words); another option than the recommended one: `<scripts>/review.sh fixcell "<ctx>" "<that option in one line, its letter first>" r<n> <k>`; the answer with its date in the file's Decisions needed table; each `later` appended to `<ctx>/deferred.md` in the format above. If record.md exists, add the `later` and `leave` items to its Deviations and open section. Change no code here.
