# pr-check

Watch the CI checks of the task's open pull request (on GitLab, the pipeline of its merge request), fix a failure that the PR causes, and tell the user when the checks end. pr-check runs only when the user asks for it. It is never the `next:` step, and it never runs in auto mode. Only its own wait for the answer of step 2 (rule 16) makes it `next:`, until the user answers. It runs no review: after a fix, the State block gives review for the new commit. `reports/` here is `<ctx>/reports/`.

The state of the step is in `<ctx>/reports/pr-check.md` (rule 12), so that a later call goes on from it. The file starts with `# PR check: <task>`. Its sections: `## Start` (the PR, the answers of step 2, the count of comments and reviews), one `## Wait <n>` for each wait, one `## Failure <n>` for each failed check, and `## End`. On `interrupted: pr-check` or `asks: pr-check`, or a file with no `## End`: read the file and go on from its last section. Only the yes to the commits and the pushes does not hold in a later call (step 2). Else start the file again.

A question that this step waits on goes to `<ctx>/questions.md`, with an `asks` line in the log (rule 16). On `asks: pr-check`, the note is the answer to the question of step 2.

1. **Find the PR**, per repo: line. The State block's `pr:` line names it. Else find it as step 1 of `<skill>/steps/pr.md` does: `gh pr list --head <branch> --state open --json number,url` or `glab mr list --source-branch <branch> -F json`, in the repo. Given no open PR, say so, run `<scripts>/step.sh done "<ctx>" pr-check "no open PR"`, and stop. `gh` or `glab` missing or not signed in: say which, and stop the same way.
2. **Ask once.** Ask once: may it commit and push its fixes with no further question, and how many fix attempts (3, the default; 1; 5). Write the questions to questions.md first (rule 16). The question about the commits and the pushes has the mark `permission`. Write the answers under `## Start`. Also write the count of comments and reviews at the start:
   - GitHub: `gh pr view <N> --json comments,reviews --jq '(.comments | length) + (.reviews | length)'`;
   - GitLab: the `user_notes_count` field of `glab mr view <N> -F json`. If the field is not there, write `unknown`, and say in the report at the end that the count of new threads is not known.

   A no to the commits: pr-check still waits and fixes, but it asks before each commit and before each push (rule 4).

   A yes to the commits and the pushes holds until the end of the call in which the user gave it, also after `ask.sh used`. A later call that goes on from the file asks this one question again, before its first commit:
   - first write the fix and its test under `## Failure <n>`, because the call can end at the question;
   - then ask as `<ask>` says for a permission. The question names the PR, the failed check and what the fix changes. It also says that a yes covers each further fix of this call. A no also holds for this fix: do not ask about it again in this call;
   - write the new answer under `## Start` in the place of the old one, with its date. The number of attempts and all else there stay.
3. **Wait.** Start the watch in the background (Bash with `run_in_background`), in the repo:
   - GitHub: `gh pr checks <N> --watch --interval 30`;
   - GitLab: `glab ci status --live`.

   Wait for it with Monitor. Each wait lasts at most 30 minutes. At the start and at the end of each wait, write the state of each check under `## Wait <n>`: `gh pr checks <N> --json name,state,bucket,link`, or `glab ci status -F json`.
   - All checks ended: go to step 4 for each failed check; with no failed check, end (step 5).
   - A check still runs at the deadline: wait again.
   - A whole wait in which no check changed its state: report the checks that hang, and end (step 5).
   - No checks: report that the PR has no checks, and end (step 5).
4. **A failed check.** Read its log: `gh run view <the run id of its link> --log-failed` on GitHub, `glab ci trace <the job>` on GitLab. Write the failed line under `## Failure <n>`.

   Fix a failed check only when the failure reproduces on the PR's code and the same check passes on the base. Check both:
   - reproduce: run the command of the failed step locally, on the PR's HEAD;
   - the base: `gh run list --branch <the base branch> --workflow "<the workflow name>" --status completed --json conclusion,headSha --limit 1`, or `glab ci list --ref <the base branch> --scope finished -F json`; its newest completed run must be `success`.

   Given both, fix it as fix does:
   - follow the Guidelines of `<rules>`;
   - write a failing test first, where a test can show the failure;
   - make the smallest change that makes the check pass locally;
   - take the answer of this call to the question of step 2:
     - a yes: the commit and the push below need no further question;
     - no answer: ask now, as step 2 says for a later call. After a no, do not commit this fix and do not push it;
     - a no that came before this fix: ask before this commit, and again before its push;
   - commit with `git -C <repo> commit`, which runs the repo's hooks, as `<task>: fix <the check's name>`;
   - push with no force: `git -C <repo> push origin <its branch>`;
   - write the change, the test, the commit and the push under `## Failure <n>`, and go to step 3. With no push, no check runs again: go to the next failed check, and after the last one end (step 5).

   Count each such fix as one attempt. At the attempt limit of step 2, with a check still failed, end (step 5). Never push with `--force` or `--force-with-lease` unless the user asks for it in words.

   Given a failure that the PR did not cause (it does not reproduce, or the base fails too, or the base has no green run), change no code. Tell the user the cause, with the failed line. Rerun the failed job once: `gh run rerun <the run id> --failed`, or `glab ci retry <the job>`. Then go to step 3. If the same check fails again after the rerun, end (step 5).
5. **End.** At every end (the checks passed, a failure that the PR did not cause, a fix with no push, the attempt limit, checks that hang, no checks):
   - send a notification with PushNotification, with the PR and the end in one line; if the session has no such tool, say so in the report;
   - count the comments and reviews again as step 2 does, and say whether new comments or reviews came; if they did, say that the comments step reads them;
   - write `## End` with the end and the counts;
   - run `<scripts>/step.sh done "<ctx>" pr-check "<the end in a few words>"`.

   Report the PR, each wait, each failed check with its cause, each fix with its commit and its push, each rerun, and the end. `Not checked:` (rule 3) names, for example, a fix that only the CI checked, or a failure whose cause stays unknown.
