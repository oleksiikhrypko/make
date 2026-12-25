# finish

Make the reviewed change ready for record: squash the wip commits into one, take in the base by one rule, and run the task's tests. This step asks no question, except one by hand before its first action (step 1). It changes no code, except the resolution of a conflict (step 3). `review/` and `reports/` here are `<ctx>/review/` and `<ctx>/reports/`.

The rule for the base: a rebase onto the base when no commit of the branch is on the remote, and a merge of the base when a commit is. So no pushed commit is rewritten, and no push needs force. A choice other than this rule comes only from words of the user.

Stages and the sections of `reports/finish.md` that close each (rule 12): 1 `## Preview`; 2 `## Squash`; 3 `## Base`; 4 `## Check`. The file starts with `# Finish: <task>`. A section does not close its stage when it holds a `STOP`, `NOT SQUASHED` or `NOT COMMITTED` line. A `STOP` line under `## Base` also opens `## Squash` again: the abort of step 3 puts the branch back before the squash. On `interrupted: finish` or `asks: finish`, read the file and go on from the first stage that has no section, or that its section does not close. Write that section and the sections after it again. Else start the file again.

A question that this step waits on goes to `<ctx>/questions.md`, with an `asks` line in the log (rule 16). On `asks: finish`, the note is the answer to the question of step 1.

1. **Preview.** Per repo, run `<scripts>/commit.sh plan "<workspace>" <the repo: line's path> <the State block's base: line, else ->`. It fetches the base branch with no question (rule 4) and changes nothing. It prints the commits to squash, how far the base moved on, the action (`rebase`, `merge` or `none`) and why, and the tracked files changed and not committed. `FETCH FAILED`: go on, and say in the report that the base may be stale. `STOP`: write the line under `## Preview`, and stop as step 2 says for `NOT SQUASHED`.

   Write under `## Preview`:
   - the lines of each repo;
   - each `rollout: not checked` line of the State block, as it is: after the squash the script cannot tell this work apart. A finish that goes on after its squash keeps these lines of `## Preview`.
   - the squash message: `<task>: <the title of task.md after the id>`, a blank line, and the What we change line of spec.md's Overview;
   - the commands of the check (step 4): the command of each evidence line of a test task in `reports/build.md` (`- T<n> test ... — <command> — red: ...`) and of each `## Review fix` heading, each command once, and the lint or build under `### Checks` that the repo's CLAUDE.md asks for. Run only these commands, and no full suite of the repo.

   By hand, show the preview and ask one question: go, or something else. Words of the user can change the action, for example a merge in place of a rebase, or no squash. Write the answer under `## Preview`, and do what it says in the stages below. In a step agent, ask nothing, and write the preview into the report.
2. **Squash.** Per repo with commits to squash, with no question (rule 4):

   ```bash
   <scripts>/commit.sh squash "<workspace>" <the repo: line's path> "<the squash message>" <the State block's base: line, else ->
   ```

   Give the message as one argument, with its blank line. The script squashes only the commits after the branch's commits on the remote, and after a merge that comes after them. It runs the repo's hooks. Write its lines under `## Squash`, with the hash that it prints as before the squash. `nothing to squash`: go on. `NOT SQUASHED` or `NOT COMMITTED`: write the line, report it, and log no done. In a step agent, end with `STEP STOPPED: <the line>`.
3. **Base.** Per repo, do the action of the preview, or of the user's words:
   - `rebase`: `git -C <repo> rebase <base>`;
   - `merge`: `git -C <repo> merge --no-edit <base>`;
   - `none`: nothing.

   Before a rebase or a merge, stop when tracked files are changed and not committed: write `STOP: <n> tracked file(s) changed and not committed` under `## Base`, report it, and log no done. In a step agent, end with `STEP STOPPED: <the line>`. Never stash, never push, and never force-push.

   A conflict:
   - Resolve each file in conflict so that the Requirements of spec.md and the change of the base both hold.
   - Then `git -C <repo> add <file>`, and `GIT_EDITOR=true git -C <repo> rebase --continue` or `git -C <repo> commit --no-edit`.
   - Write each file, its two sides and the resolution under `## Base`. Say for each file if it is a test. A conflict in a file that is not a test brings a review, also for one version line.
   - When the State block has a `skip: review` line, no round reads the resolution. After the rebase or the merge ends, run `<scripts>/resolve.sh "<workspace>" <task>`. Under `## Base`, write the `rollout: not checked` line of each commit that holds a resolution. After a rebase, this line also names the signs of reviewed work.
   - If the resolution needs a decision that spec.md does not give, abort it (`git -C <repo> rebase --abort` or `git -C <repo> merge --abort`). Then put the branch back where it was before the step: `git -C <repo> reset -q --keep <the hash before the squash>`, when step 2 squashed. Check that `git -C <repo> rev-parse --short HEAD` prints that hash. Write `STOP: <why>` under `## Base`, report it, and log no done. In a step agent, end with `STEP STOPPED: <why>`.

   After a rebase or a merge, run `<scripts>/step.sh note "<ctx>" "<rebased onto, or merged> <base> <its short hash> in finish"`. Write the result under `## Base`, or `none`.
4. **Check.** Run each command of the preview. Write each command and its result line under `## Check`.

   A failure becomes a row for fix. Append to `review/triage.md` (a new file starts with `# Review triage`) with `cat >>`, and do not read the file (rule 14):
   - a heading `## <date> <time> (round <n>, finish)`, where `<n>` is one more than `grep -c '^## 20' "<ctx>/review/triage.md"` prints;
   - the table header `| # | file:line (symbol) | reviewer | claim | verdict | route | decision | evidence | fix |` and its separator line;
   - one row per failure (a `|` inside a cell is written `\|`): reviewer `finish check`, verdict `high`, the route `patch` when the smallest fix is trivial and adds no public surface, else `plan`, an empty decision, the command and its failing line as evidence, and the smallest fix in one line. On code, the brackets of the place hold only function names, with commas between them, for example `api/rates.py:8 (load, Rates.get)`.
5. Run `<scripts>/step.sh done "<ctx>" finish "<the outcome in a few words>"`. It prints the next step:
   - record, when each code change is reviewed. Commits that change only tests, and a conflict only in tests, bring no review;
   - review, after a conflict in a file that is not a test, after a hook that changed code, or when the squash holds code that no round read;
   - fix, after a failed check.

   After the answer "no squash" of step 1, run `<scripts>/step.sh skip "<ctx>" finish "<the user's words>"` after the done line. Then the wip commits that stay do not make finish the next step again. Words of the user can ask for finish again.

   Report the preview, the squash of each repo, the action, each file that had a conflict with its resolution, the check commands and their results, and the rows that a failure added. `Not checked:` (rule 3) names, for example, a resolution that no test covers, or a check command that did not run. It also names each `rollout: not checked` line of `## Preview` and `## Base`. Put these lines also into the outcome of item 5, because record finds them there.
