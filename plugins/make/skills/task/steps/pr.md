# pr

Offer to publish the task's branch and open its pull request (on GitLab, its merge request) with the description the record step wrote. Changes no code. Nothing leaves this machine before the user says yes in this call: a yes from an earlier call or step does not count, and neither does the fact that this step is next.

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

   An open PR or MR of the branch is already there: create no second one. `<scripts>/step.sh done "<ctx>" pr "found <#N or !N> <url>"`, say so, and when the branch has commits the remote lacks, ask whether to push them (`git -C "$repo" push`); stop.
2. **Show and ask**, all repos with work in one message:
   - the description file's path (its markdown preview shows the diagrams), and that it becomes the PR's body as it is: the user reads it before answering;
   - the branch that would be pushed, with its commits, and the base branch the PR would target;
   - the title: `<task>: <the rest of record.md's first line>`;
   - wip commits that are still there (the State block's `wip commits:` line): say how many, and that squashing them after the push needs a force-push; offer to squash first (record's step 4);
   - the choices: create, create as a draft, not now. Several repos with work: one PR each; the user may take some and leave others.

   `not now`: the outcome is `not created: the user said not now`, and the next call offers again. The user will open it themselves: `<scripts>/step.sh skip "<ctx>" pr "<their words>"`.
3. **On yes**, per repo the user took:

   ```bash
   repo="<workspace>/<repo>" branch="<its branch>"
   git -C "$repo" push -u origin "$branch"
   # GitHub; add --draft for a draft
   (cd "$repo" && gh pr create --base "<the base branch, without origin/>" --head "$branch" --title "<title>" --body-file "<the description file>")
   # GitLab; add --draft for a draft
   (cd "$repo" && glab mr create --target-branch "<the base branch, without origin/>" --source-branch "$branch" --title "<title>" --description "$(cat "<the description file>")" --yes)
   ```

   A push or a create that fails: show the tool's message and stop. Never retry with `--force`, another branch or another base without asking.
4. The outcome names what was created: `created <#N or !N> <url>` (several repos: each). Report the PR's link per repo, what was pushed, and what stays local. Once a PR is known, the next call checks it for review comments.
