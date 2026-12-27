# outside

One more review of the finished change, by two commands of other plugins. `/pr-review-toolkit:review-pr errors` looks for silent failures. The built-in `/code-review xhigh` looks for bugs. The step runs one time for a task: after the last review round and before finish. The user's words run it again. This step finds and judges. It changes no code and takes no decision on a finding: fix does that. It asks no question: the answer of the user on the settings of the task is also the yes to the two commands (the `settings:` line of the State block). The one exception is the live check, when no earlier step offered it. `review/` here is `<ctx>/review/`.

Stages and the files that close each (rule 12): 1 `review/outside.next`; 2 `review/outside-errors.md` and `review/outside-code-review.md`; 4 the heading in `review/triage.md`, then `review.sh done`. Stage 3 writes no file. Except after **A stopped run that has its triage**, always start the stages with the command of stage 1: it says which reports are left to write.

**A stopped run that has its triage.** Do this check first, before the next part and before rule 3. It is for a run that stopped after it wrote its heading. It applies when both of these are true:
- the State block at the start of this call has `interrupted: outside was started at <time>`;
- `review/triage.md` has an outside heading of that time or later. `grep -n 'outside)$' "<ctx>/review/triage.md"` prints the outside headings.

Then close the stopped run, also when the brief has the words "run the outside review again": a second launch repeats the brief, so the words are not a new request. Log no new `started` line and launch nothing. Run `<scripts>/review.sh done "<ctx>" outside`, go to stage 5 with the rows and the lines under that heading, and then run `step.sh done`. A new `started` line is later than the heading, so after one more stop this check does not find the heading. The report and the outcome say that the stopped run is closed and that this run started no command. The report also says that the words "run the outside review again" run both commands.

**On the user's words.** When the user's words started this step (a `redirect:` line names it, or `next:` names a different step), look for these lines in the State block:
- an `interrupted:` or `asks:` line of a different step. One exception: a pr-check or a proof with no `agent:` line. The user stopped it, so outside goes first. The report says that the stopped step runs again when the user asks for it. When `reports/pr-check.md` has a `## Failure <n>` with no commit, the files that `git -C <repo> status --short` shows can be its half-done repair. Then name them under `For the user:`, and say that this run read them;
- a `review:` line that says that a round is started or was started;
- a `comments:` line.

With one of them, do rule 3, A run with nothing to do now, and end with `STEP STOPPED: <its step> goes first`. Else run `<scripts>/step.sh next "<ctx>" outside "<the user's words>"`, so that an interrupted outside step stays next. Then follow rule 3.

**The live check.** When the State block has a `live check:` line, no earlier step ended the offer. For example, the first review kept no finding, so no fix session ran. Read `<skill>/live-check.md` and do it before stage 1. On `asks: outside`, the set is the question of the live check: go on in that file. A problem that it finds is fixed first: then this step runs no stage and launches nothing. After the fix comes a review of the whole change, and then this step comes again.

1. **The change.**

   ```bash
   <scripts>/review.sh outside "<workspace>" "<ctx>" <the State block's base: line, else -> <each repo: line's path, quoted>
   ```

   It fetches each repo's base branch with no question (rule 4). For each repo with a change it prints the absolute path, the first and the last commit, and the files that are not committed. It also writes `review/known.md`. Its other lines:
   - `goes on, the code did not change`: a report that is there stays valid;
   - `starts again, the code changed after its start:`: the lines under it name each difference. Keep them for the report, because a command can have caused them. Both commands run again;
   - `this start is closed, triage.md has its heading: ...`: an earlier call stopped before `done`. Run `<scripts>/review.sh done "<ctx>" outside`. When the note asks for the outside review again, run the command of stage 1 again: both commands run. Else launch nothing, go to stage 5 with the rows and the lines under that heading, and say in the report that the earlier run is closed.
   - `nothing changed against the base`: launch nothing. Both commands are `not run`. Go to stage 4;
   - `not started, a repo has no merge base`: log no done, and end with `STEP STOPPED: <the line>`;
   - `<repo>: FETCH FAILED: ...`: go on, and say in the report that the base may be stale.
2. **The commands.** For each file that `reports to write:` names, launch one `general-purpose` agent with `model: opus`. Launch them in one message, so that they run at the same time, and wait for both. Put no other agent between this step and them.

   `<the change>` is, for each repo, `<first commit>...<last commit> in the repository <absolute path>`. With files that are not committed, add: `, together with its files that are not committed: the changes that git diff HEAD shows there and the new files <names>`. Join several repos with `and`.

   `<the end>` of both briefs is: `When it returns, write its findings, complete and with their wording unchanged, to <report>. Start each finding with its place from <workspace>, for example "api/rates.py:8". With no finding, write "No findings." Reply with only the number of findings and that path. When the Skill tool refuses the call, write no file and reply with its exact error text. Do not review anything yourself. Commit nothing.`

   The brief for `outside-errors.md`, with `<report>` = `<ctx>/review/outside-errors.md` and each other `<...>` filled in, paths absolute:

   > Call the Skill tool one time with skill `pr-review-toolkit:review-pr` and args `errors`, and do what it tells you. The change under review is <the change>. There is no pull request. Read only these repositories, and open nothing in <workspace>/context. Change, add and delete no file in the repositories, also when you run the code. Put a probe file in a new temporary folder. Give these rules to each agent that you start. <the end>

   The brief for `outside-code-review.md`, with `<report>` = `<ctx>/review/outside-code-review.md` and each other `<...>` filled in, paths absolute:

   > Call the Skill tool one time with skill `code-review` and args `xhigh <the change>. Read only these repositories, and open nothing in <workspace>/context. Change, add and delete no file in the repositories, also when you run the code. Give these rules to each agent that you start`. There is no pull request. When it runs in the background, wait for its findings. <the end>

   - Add nothing to the briefs: no spec, no plan and no earlier finding. The commands give an independent look. The language line of rule 15 stays out: the findings keep the wording of the command.
   - The args are exactly these. Never add an option that posts comments, applies fixes or sets the number of findings. Use a higher level than `xhigh` only when the user's words name it.
   - An agent that fails, or that leaves no report, is launched once more with the same brief. After a second failure, its command is `not run`, with the error. The findings of the other command count. When both fail, go on in the same way: the step ends, and it does not come again by itself.
   - `Unknown skill: pr-review-toolkit:review-pr`: do not launch it again, and ask nothing. The command is `not run`. Run `<scripts>/plugin.sh state pr-review-toolkit` for the reason: `not installed`; `off` is `switched off`; `on` is `not loaded in this session`; a `not checked:` line is the reason as it is. When the `plugins:` line of the State block has a no for the plugin, the reason names that no.
3. **The traces.** When no agent of stage 2 runs any more:

   ```bash
   <scripts>/review.sh traces "<workspace>" "<ctx>" - <each repo: line's path, quoted>
   ```

   It compares each repo with its state before the commands: the branch, the last commit, the changed files and the new files. Report each line with its path. Do not delete, revert or commit anything that it names. The line `traces: no review/outside.next, ...` says that stage 1 did not run: go back to stage 1.
4. **The triage.** Read step 3 of `<skill>/steps/review.md`, and do it with these changes:
   - the reports are `review/outside-errors.md` and `review/outside-code-review.md`. The first call is `<scripts>/refs.sh "<workspace>" "<ctx>/review/outside-errors.md" "<ctx>/review/outside-code-review.md"`, with the reports that are there;
   - each finding of the two reports gets one row. Its place starts at the workspace, for example `api/rates.py:8`. Its reviewer is `review-pr errors` or `code-review xhigh`;
   - a finding that an earlier row settled is carried, with the decision that **Carry** gives it. This round is a later round there;
   - each kept `high` and `medium` row gets its `run` cell, as **The run** says. The commands do not know the user, so take the run from the callers and from spec.md;
   - a finding that the change did not cause gets the route `defer`, also when the command calls it `pre_existing`;
   - the heading is `## <date> <time> (round <n>, outside)`, with the `<n>` of stage 1;
   - the first line under the heading is `reviewers: review-pr errors <n>, code-review xhigh <n>`, with `not run` in place of a number. Then one line `not run: <command>: <the reason>` for each command that did not run, one line `traces: <the lines of stage 3, or none>`, and `commits: the whole change`;
   - then `<scripts>/review.sh done "<ctx>" outside`.

   Write the heading also with no finding and with no command that ran: it closes the step.
5. **End.** The outcome names the findings, the kept rows and each command that is `not run`. Report the kept findings as step 4 of `<skill>/steps/review.md` says, and the traces. Without `review-pr errors`, the outcome and the report have `not checked: silent failures (<the reason>)`. The report then also says how to add the plugin:
   - `not installed`: `claude plugin install pr-review-toolkit@claude-plugins-official`, then a new session or `/reload-plugins`;
   - `switched off`: `claude plugin enable pr-review-toolkit@claude-plugins-official`, then a new session or `/reload-plugins`;
   - `not loaded in this session`: a new session or `/reload-plugins`.

   After that, the words "run the outside review again" run the step with both commands.

   A run is early when the State block at the start of this call has one of these lines:
   - a `next:` line that names spec, plan, build, review or fix;
   - a `redirect:` line that names one of these steps after `not`.

   The report of an early run says that it counts as the one run, and that the step does not come again by itself. It also says that the words "run the outside review again" run the step after the last review round. The report of a stopped run that this call only closes always says the same, because the State block does not show if that run was early.
