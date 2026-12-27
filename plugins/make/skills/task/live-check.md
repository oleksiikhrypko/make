# The live check

One time in a task, after the fixes of the first review, the user tries the change by hand. This file is for a step whose State block has a `live check:` line. The line comes from the Overview of spec.md, and it says where a person sees the change. The step that reads this file is fix, at its end, or review or outside, at its start. `<step>` is that step.

The live check changes no code. It installs nothing, pushes nothing, and touches no shared environment and no remote service.

On `asks: <step>`, when the `Result` of `<ctx>/reports/live-check.md` is `waiting for the user`: the offer is there already. Go on at item 4 with the answer. With this `Result` and no `asks:` line, an earlier session stopped before its question. What it saw is not in the file. So do the steps of the file yourself, as item 1 says, and prepare the example again when its folder is gone. Then go on at item 3.

1. **The example.** Read the Overview and the Requirements of spec.md. Choose 3 to 5 steps that show what the task asks for, the example of the task first. Prepare what these steps need: a sample input, a small project or a data file.
   - Put it in a new folder outside the repos: `mktemp -d "${TMPDIR:-/tmp}/<task>-live-XXXXXX"`. Write nothing into a repo, and take no data of real people.
   - The steps run the code of the branch. When this needs a server or a build, its command is the first step: start nothing that must stay alive.
   - Do each step that you can do yourself, on a copy of the example. Correct a step that does not start. What must come is what spec.md says, and not what you saw. When you saw something else, it is a problem (item 5).
   - When the steps need no input, make no folder, and say so in the file.
   - When you cannot prepare an example, for example because the steps need an account of the user, write the steps with no example, and say what the user needs.
2. **The file.** Write `<ctx>/reports/live-check.md` (`mkdir -p "<ctx>/reports"` first). Write it when the example is ready, and go on with item 3 at once. The steps are for a person who did not read spec.md, in the page language (`<ask>`, The language). Keep the names of the lines and the words of the `Result` line as they are here: the State block reads that line, and the offer ends when it no longer says `waiting for the user`.

   ```markdown
   # Live check: <task>

   - **Where**: <the text of the `live check:` line>
   - **Example**: <the full path of the folder, and what is in it; or `none`, with the reason>
   - **Result**: waiting for the user

   ## Steps

   1. <what to do, with the full command or the screen> → <what must come>
   ```

3. **Who tries it.** With `who answers: recommendation` in the State block, nobody is there to try it: ask nothing and do not wait. Get the State block again for this line, because a deadline can be over now.
   - Set `**Result**: not run`.
   - Log it: `<scripts>/step.sh note "<ctx>" "no question: <step>: the live check: not run, because no person was there to try it (reports/live-check.md)"`.
   - Put the steps with the path of the example under `For the user:`, word for word.
   - Then go to item 5.

   Else ask one time, as a step that waits (rule 16). The set has one question and the last item. It comes as a card, and text before a card can be lost. So the text of the question holds the path of the example and each step, with what to do and what must come. It ends with this request: when a step shows something else, write the number of the step and what you saw. Its tab label says "live check" in the page language, in at most 12 characters. It has two options:
   - "Go on without it" ✔: nobody tried the steps, and they stay in the report. The quote says why this one is recommended: it is the only answer that is true when nobody tried the steps;
   - "Each step is right": the work goes on.
4. **The answer.** Write it to the `Result` line, with the date: `each step is right`, `not run`, or the words of the user, word for word. Then do "After the answers" of `<ask>`. A sentence of the comment that names a wrong result is a problem too.
5. **A problem.** It is each wrong result that the user names, and each one that you saw in item 1. With no problem, go to item 6. Find the place of each in the code. Then append to `<ctx>/review/triage.md` with `cat >>`, and do not read the file:
   - one heading `## <date> <time> (round <n>, proof)`, where `<n>` is one more than `grep -c '^## 20' "<ctx>/review/triage.md"` prints;
   - the table header `| # | file:line (symbol) | reviewer | claim | verdict | route | decision | evidence | fix |` and its separator line;
   - one row for each problem. The cells have the form of item 6 of `<skill>/steps/proof.md`, with these differences: the reviewer is `live check`, the claim is `<what the step showed>, not <what must come>`, the decision is `fix now`, and the evidence is `reports/live-check.md, step <k>: <the words of the user, or your own run>`. The route is `plan` when the fix changes what spec.md or plan.md says.
6. **The end.** Do not fix a problem here: its row waits for a fix, before the next review.
   - In fix: the question and the note stand after the `done` line in the log. So run `<scripts>/step.sh done "<ctx>" fix "<the outcome of this session>; live check: <the result in a few words>[; new rows: r<n> #<k>, ...]"` again. Then report.
   - In review, with a problem: start no round. Run `<scripts>/step.sh done "<ctx>" review "no round: live check: <the result in a few words>; new rows: r<n> #<k>, ..."`, and report.
   - In outside, with a problem: run no stage of outside.md, and write no outside heading. Run `<scripts>/step.sh done "<ctx>" outside "no outside review: live check: <the result in a few words>; new rows: r<n> #<k>, ..."`. The report says that the outside review did not run, and that it comes after the fix and a review of the whole change.
   - In review and in outside, with a problem, keep the first words of the outcome as they are here. The State block reads them: the wishes and the stop of the user for this step then wait for its next run.
   - In review and in outside, with no problem: go on with the step. Its outcome names the result.
   - `new rows` names each row of item 5. The main session counts the open rows after a fix. It leaves out only the rows that the outcome names, and with a row that is not named it can stop the run.

   After `not run`, the `Not checked:` line and the outcome say `not checked: the live check`. The report gives the steps, the path of the example and each problem with its row.
