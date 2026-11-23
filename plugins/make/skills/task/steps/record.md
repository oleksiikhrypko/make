# record

Write the task's outcome and the description of its pull request. Changes no code. Writes `<ctx>/record.md` and `<ctx>/description.md` (`description.<repo>.md` for each repo when several have work).

Stages and the file that closes each (rule 12): 1 `record.md`; 2 the description; 3 `<ctx>/reports/record.at`, which `step.sh mark` writes. A `record: stale` line in the State block: commits came after the record was written; update both files for them (an existing record.md or description: update it, do not start over), then stage 3 again.

A question that this step waits on goes to `<ctx>/questions.md`, with an `asks` line in the log (rule 16).

1. **Record.** First `<scripts>/review.sh refresh "<workspace>" "<ctx>" <the State block's base: line, else -> <each repo: line's path, quoted>`: `review/<repo>.diff` is then the change as it is now, also after a fix no round has seen. It fetches each repo's base branch first; `FETCH FAILED`: go on, and say in the report that the base may be stale. This session starts with nothing but the files, so the facts come from them: the code, the diffs in `<ctx>/review/`, `<ctx>/reports/build.md` (the tests, their red lines, the commands and results, the mutations, the deviations, the review fixes), `review/triage.md` (the rows it needs, not the file whole: `grep -n -e '| leave |' -e '| later |' "<ctx>/review/triage.md"`) and `<ctx>/deferred.md`. A test run or a result that none of them records: mark it unverified, or run it now. Keep it short:

   ````markdown
   # <task>: <the change, or the bug, in one line>

   ## Done
   What changed, per repo and file, and why; for a bug, why it removes the root cause in spec.md. Which requirement of spec.md each part delivers (`R2`).

   ## Tests
   The tests written first (repo/path, names) and the failure each showed, the related tests and commands run, their results; tests not run and why.

   ## Deviations and open
   Where the code differs from plan.md and why; what stays open: the items of deferred.md, the rows of review/triage.md whose decision is leave, the `not checked` notes in the steps' outcomes that no later step settled (`grep -i 'not checked' "<ctx>/log.md"`, the one thing a step reads in the log), and, when delta rounds followed the last full review round, that no full pass has seen the final code.
   ````
2. **Description.** Read `<skill>/steps/description.md` and follow it: it collects the material with one script call and writes the description for the reviewers of the PR.
3. **Mark.** `<scripts>/step.sh mark "<ctx>" <each repo: line's path>` remembers the change these two files describe. A later commit that changes it makes the State block say `record: stale`, and the next call is record again.
4. **Squash.** The State block's `wip commits:` lines count the save points that build and fix left in each repo. Before the PR they become one commit: ask the user whether to squash now and for the commit message (rule 4: this one needs the question), then per repo `<scripts>/commit.sh squash "<workspace>" <the repo: line's path> "<message>" <the State block's base: line, else ->`. It runs the repo's hooks, puts the branch back if the commit fails, and refuses when commits of the branch are already on its upstream (a force-push is the user's call). No push here. A squash keeps what the record describes and what review has seen: it changes hashes, not the change. One that also holds a commit no round has reviewed (the State block's `review: stale` line names it) is reviewed whole by the next round: say so before the squash.
5. Report the two files' paths, what is unverified in them, and the squash's result. The next call offers to push the branch and open the PR with this description.
