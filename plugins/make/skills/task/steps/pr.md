# pr

Offer to publish the task's branch and open its pull request (on GitLab, its merge request) with the description the record step wrote. With an open PR, offer to push the new commits and update the PR's title and body from the description. Changes no code. The main session does this step itself.

Nothing leaves this machine without a yes of the user. There are two:
- the answer to the question of step 2 or 3, in this call;
- words that the user wrote before in the chat of this session, not beside answers, and that name the action, for example "open the PR yourself" or "push it and open a draft". They permit only what they name. A PR needs its branch on the remote, so a yes to the PR is also a yes to this push. Then ask no question for that action: do step 1, say in one line what goes out, and go on with step 3 or 4. Ask all the same when wip commits are still there, or when the branch and its remote have diverged, because the user did not know that.

These are no yes:
- "By recommendation";
- a comment on a page or a card;
- a yes to a different step;
- a `wish: pr` line from an earlier session. It can say how to do it, for example as a draft, but the question still comes;
- the fact that this step is next.

It needs a `has:` line for a description file and no `record: stale` line; otherwise name the record step; stop.

1. **Look**, per repo: line, in one call:

   ```bash
   repo="<workspace>/<repo>"
   git -C "$repo" remote get-url origin
   git -C "$repo" status -sb | head -n 1
   base=$(git -C "$repo" symbolic-ref -q --short refs/remotes/origin/HEAD || echo origin/main)
   git -C "$repo" log --format='%h %s' "$base..HEAD"
   # GitHub
   (cd "$repo" && gh pr list --head "$(git branch --show-current)" --state open --json number,url,title,isDraft)
   # GitLab
   (cd "$repo" && glab mr list --source-branch "$(git branch --show-current)" -F json)
   ```

   Use the task's `base:` line in place of `origin/HEAD` when the State block has one. A repo with no commit after its base has no work: leave it out. `gh` or `glab` missing or not signed in: say which, and that the user can open the PR by hand from the description file; stop.

   An open PR or MR of the branch is already there: create no second one, and go to step 3 for that repo.
2. **Show and ask**, all repos with work in one message. The question follows rule 16: one question per repo, marked `permission`. When the report of the run stands in the same message, show the question as text, with no card (SKILL.md). The choices below are its options. The question itself names the branch, the base, the number of commits, the title and the description file:
   - the description file's path (its markdown preview shows the diagrams), and that it becomes the PR's body as it is: the user reads it before answering;
   - the branch that would be pushed, with its commits, and the base branch the PR would target;
   - the title: `<task>: <the rest of record.md's first line>`;
   - wip commits that are still there (the State block's `wip commits:` line): say how many, and that finish did not squash them. A count in brackets, `(<n> that finish can squash)`, means that finish keeps the other wip commits: they are on the remote or under a merge of the base. A count of 0 with `: the branch and <ref> have diverged` means that `<ref>` holds commits that the branch does not have. Say so, and say that the user must bring in those commits before finish can squash. With no count in brackets, or a count above 0, offer to run finish first. With a count of 0, offer no finish;
   - the choices: create, create as a draft, not now. Several repos with work: one PR each; the user may take some and leave others.

   `not now`: the outcome is `not created: the user said not now`, and the run ends. The next call offers again when no other repo of this call has or got a PR (step 3, step 5). When another repo of this call has or got a PR, this repo does not get its create offer on the next call. The create offer comes again on the user's words, or after the next record while the other PR is open. Tell the user so in the report. The user will open it themselves: `<scripts>/step.sh skip "<ctx>" pr "<their words>"`. On yes, go to step 4.
3. **An open PR: show and ask**, by rule 16 as in step 2, all repos with an open PR in one message, together with step 2 when other repos have no PR:
   - the PR's number and link;
   - the commits that the remote branch does not have: `git -C "$repo" log --format='%h %s' "origin/<its branch>..HEAD"`;
   - the description file's path, and that it becomes the PR's body as it is, with the title `<task>: <the rest of record.md's first line>`;
   - wip commits that are still there: as in step 2;
   - the choices: push and update, or not now.

   `not now`: the outcome names each open PR: `not updated: the user said not now — <#N or !N> <url>`. So the flow knows the PR, and comments is next. The offer comes again after the next record, or on the user's words. On yes, per repo the user took:
   - push with no force: `git -C "$repo" push origin "<its branch>"`;
   - then, in the repo, update the title and the body: `gh pr edit <N> --title "<title>" --body-file "<the description file>"` on GitHub, or `glab mr update <N> --title "<title>" --description-file "<the description file>"` on GitLab.

   The flow rewrites no pushed commit, so a push needs no force. A push that the remote refuses: show its message and stop. Never push with `--force` or `--force-with-lease` unless the user asks for it in words.
4. **On yes to create**, per repo the user took:

   ```bash
   repo="<workspace>/<repo>" branch="<its branch>"
   git -C "$repo" push -u origin "$branch"
   # GitHub; add --draft for a draft
   (cd "$repo" && gh pr create --base "<the base branch, without origin/>" --head "$branch" --title "<title>" --body-file "<the description file>")
   # GitLab; add --draft for a draft
   (cd "$repo" && glab mr create --target-branch "<the base branch, without origin/>" --source-branch "$branch" --title "<title>" --description "$(cat "<the description file>")" --yes)
   ```

   A push or a create that fails: show the tool's message and stop. Never retry with `--force`, another branch or another base without asking.
5. The outcome names what was created or updated: `created <#N or !N> <url>`, or `updated <#N or !N> <url>` (several repos: each). Report the PR's link per repo, what was pushed, and what stays local. The run ends here. With an open PR, say what the user can write in this session, in the page language:
   - "comments": an agent reads the threads of the reviewers and checks each one at the code. Then the run goes on up to the next question of this step;
   - "check the CI": an agent watches the checks, and fixes what the PR broke;
   - a change in words, for example "correct the text of the button".
