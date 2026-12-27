# record

Write the task's outcome and the description of its pull request. Changes no code and makes no commit. record runs after finish, on the final history: the squash and the base are already in the branch. Writes `<ctx>/record.md` and `<ctx>/description.md` (`description.<repo>.md` for each repo when several have work).

Stages and the file that closes each (rule 12): 1 `record.md`; 2 the description; 3 `<ctx>/reports/record.at`, which `step.sh mark` writes. A `record: stale` line in the State block: commits or proof runs came after the record was written; update both files for them (an existing record.md or description: update it, do not start over), then stage 3 again.

A question that this step waits on goes to `<ctx>/questions.md`, with an `asks` line in the log (rule 16).

1. **Record.** First `<scripts>/review.sh refresh "<workspace>" "<ctx>" <the State block's base: line, else -> <each repo: line's path, quoted>`: `review/<repo>.diff` is then the change as it is now, also after a fix no round has seen. It fetches each repo's base branch first; `FETCH FAILED`: go on, and say in the report that the base may be stale. You start with nothing but the files, so the facts come from them: the code, the diffs in `<ctx>/review/`, `<ctx>/reports/build.md` (the tests, their red lines, the commands and results, the mutations, the deviations, the review fixes), `review/triage.md` (the rows it needs, not the file whole: `grep -n -e '| leave |' -e '| later |' "<ctx>/review/triage.md"`) and `<ctx>/deferred.md`. Run `<scripts>/proofs.sh "<ctx>"`: it lists the proof runs. A test run or a result that none of them records: mark it unverified, or run it now. Keep it short:

   ````markdown
   # <task>: <the change, or the bug, in one line>

   ## Done
   What changed, per repo and file, and why; for a bug, why it removes the root cause in spec.md. Which requirement of spec.md each part delivers (`R2`).

   ## Tests
   The tests written first (repo/path, names) and the failure each showed, the related tests and commands run, their results; tests not run and why.

   ## Proof runs
   Each line of proofs.sh: the date, the result and the summary path; or `none`.

   ## Deviations and open
   Where the code differs from plan.md and why; what stays open: the items of deferred.md, with the findings that a stop of the reviews put off, the rows of review/triage.md whose decision is leave, the `not checked` notes in the steps' outcomes that no later step settled (`grep -i 'not checked' "<ctx>/log.md"`), and each `rollout: not checked` line of the State block. Then each decision that an agent took in place of the user, from `grep -F ' note: no question: ' "<ctx>/log.md"`: one line each, in English and in plain words, with what had to be decided, what was chosen and why. A name such as `D3` or `r1 #2` stands in brackets after its content. A decision with a kept set has a link to it: `[the questions](questions/<name>.md)`. These two greps are the only reads of the log.
   ````
2. **Description.** Read `<skill>/steps/description.md` and follow it: it collects the material with one script call and writes the description for the reviewers of the PR. A `wish: record` line of the State block holds words of the user for the description or for the record, for example "say that there is no migration". Do what it says, and check it against the final change first: when the change shows something else, write what is true, and say so in the report. Given a description that exists, check each of its claims against the final change, and write again the parts that no longer hold. The final change is `review/<repo>.diff` after the refresh of stage 1.
3. **Mark.** `<scripts>/step.sh mark "<ctx>" <each repo: line's path>` remembers the change these two files describe. A later commit that changes it, or a later proof run, makes the State block say `record: stale`, and the next call is record again.
4. Report the two files' paths, where each wish of the user stands, and what is unverified in the files.
