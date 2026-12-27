# change

Do a change of the code that the user asked for in words, for example `поправь текст кнопки`. The words are the `wish: change` lines of the State block, all of them, and the note. This step does only what they say. It needs plan.md and tasks.md: before them, no code of the task is there to change.

What was done is in `<ctx>/reports/build.md` (rule 12), under one heading `## Change, <date>` for each run. `reports/` here is `<ctx>/reports/`. On `interrupted: change` or `asks: change`, read the newest `## Change` heading and what stands under it: a wish with a `- commit` line is done. For the others, go on from the first part that is missing.

A question that this step waits on goes to `<ctx>/questions.md`, with an `asks` line in the log (rule 16).

1. **Read.** Follow the Guidelines of `<rules>`; the words of the user are the explicit task. Read spec.md and plan.md, and the code that the words name. Write the heading, and under it each wish in the words of the user.
   - With an `interrupted: finish` line, short words such as `почини` can be about what stopped finish. Read `reports/finish.md`: a commit hook can refuse the squash, and its output stands there. A wip commit skips the hooks. So run the check of this hook in item 4.
   - With an `interrupted: pr-check` line, `reports/pr-check.md` can have a `## Failure <n>` with no commit. Then the files that `git -C <repo> status --short` shows before your first edit can be its half-done repair. Write their names under the heading.
2. **Words against the files.** Compare each wish with the Decision, the Requirements and the Out of scope of spec.md, and with the Design and the Decisions of plan.md. When a wish goes against one of these lines, change no file yet. Ask, with the line quoted and explained in plain words. The answers say what each one gives the user of the product: change it as you said, with spec.md and plan.md updated first; or leave it as it is. Also ask when the words leave open what to change, or when the change is much bigger than they sound.

   On a yes, update spec.md first, then plan.md, and spec.md's After diagram when the path changes. On a no, write `- left as it is, <date>: <the words of the user>` under the heading.
3. **The change.** Per wish, test first (rule 8): the failing test, then the smallest change that makes it pass. Some changes have no behavior that a test can hold, for example the wording of a text. A project rule can also forbid such a test. In both cases, say so in the evidence. Append the evidence with `cat >>`, in the form of item 2 of `<skill>/steps/build.md`. It has the test with its red line, the files, the command and its green line.
   - For a new comparison, limit, guard or branch, do the mutations of item 4 of `<skill>/steps/build.md`, with their `trying` lines.
   - This rule is for a change that removes or narrows a check, a guard, a validation, a fallback, error handling or a branch. Name each input that the removed code acts on. Name also the test that shows what happens to it now.
4. **The checks.** Run the tests, the lint or build and the type check, as item 4 of `<skill>/steps/build.md` says. Write each command with its result line under the heading.
5. **The commit.** Per repo, with no question (rule 4), once the runs are green:

   ```bash
   <scripts>/commit.sh wip "<workspace>" <task> "change" <the repo: line's path> <each file this change edited, created or deleted in that repo>
   ```

   Write `- commit <repo> <sha>: <the wishes>` under the heading.
6. **The end.** Run `<scripts>/resolve.sh "<workspace>" <task>` again. A `wish: change` line that came during the work is work of this run too: write it under the heading, and do items 2 to 5 for it. More words can come in this time. So run `resolve.sh` again after each such work, until it shows no `wish: change` line that this run does not know. Then, as the next command, run `<scripts>/step.sh done "<ctx>" change "<what changed, in a few words>"`: it ends each open wish, also one that you did not read. Report each wish with what the user sees now, its test, its commit, and the lines of spec.md and plan.md that changed. When the State block of the start had an `interrupted: pr-check` or `interrupted: proof` line and no `redirect:` line to that step, the state does not name this step any more. So say under `For the user:` that it did not end, and that they can ask for it again. When item 1 found files of a half-done repair, name them under `For the user:` too, because they are still in the code. When this change edited one of them, its commit holds both parts: say so.
