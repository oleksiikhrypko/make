# build <N>

Phase N is the `## Phase N:` section of tasks.md; the State block's `next:` names it. A note that names another phase (`фаза 3`, `build 3`): that one. An earlier phase with open tasks: say so and ask before starting.

What the phase did is kept in two files (rule 12): the ticks in tasks.md, and `<ctx>/reports/build.md`, the evidence that record and a later session read. What is not in that file did not happen. Start it with `# Build evidence: <task>`; each phase gets a `## Phase <N>, <date>` heading.

On `interrupted: build <N>` or `asks: build <N>`, or when the phase has ticked tasks: read `reports/build.md` and tasks.md first. A ticked task is done. An open task whose files already show its change: run its check and go on from there; do not write it again. A `trying` line with no result, under the newest phase or fix heading: a run stopped in the middle of a mutation. Before all other work, look at that line of the file. When it has the old text, only add the result. When it has the new text, put the old text back with Edit. Then check that the `shasum` of the file is the one of the `trying` line, and add the result `put back, not tried` to the line. When the sum differs, other work changed the file after the mutation: compare the whole file with `git -C <repo> diff`, and leave that work as it is. Every task ticked and no `### Checks` under the phase's heading: step 4 is what is left, without the mutations that have a result; with `### Checks` and no `commit` line under it: step 5.

A question that this step waits on goes to `<ctx>/questions.md`, with an `asks` line in the log (rule 16).

1. Follow the Guidelines of `<rules>` (read it at the start, even when it was read earlier in the session: compaction can drop it); the phase is the explicit task. Read plan.md's Design and Tests, the phase's tasks and the code they name.

   Before the first task, check whether the base came into the branch since spec (a rebase or merge), which can move or change the code the facts describe; the task's own commits do not count. The `**Code at**` line is in facts.md (none at all: skip).

   ```bash
   workspace=<workspace> ctx=<ctx>
   sed -n 's/^\*\*Code at\*\*: *//p' "$ctx/facts.md" | tr ',' '\n' | while IFS=@ read -r name sha; do
     name=$(printf '%s' "$name" | tr -d ' ') sha=$(printf '%s' "$sha" | tr -d ' ')
     r="$workspace/$name"
     [ -e "$r/.git" ] || { echo "$name: NOT IN THE WORKSPACE"; continue; }
     b=$(git -C "$r" symbolic-ref -q --short refs/remotes/origin/HEAD || echo origin/main)
     mb=$(git -C "$r" merge-base HEAD "$b") || { echo "$name: NO MERGE BASE with $b"; continue; }
     if git -C "$r" merge-base --is-ancestor "$mb" "$sha" 2>/dev/null; then echo "$name: base unchanged since $sha"; continue; fi
     echo "$name: base moved from $sha to $(git -C "$r" rev-parse --short "$mb")"
     # the workspace itself (.): its paths have no repo prefix, so any word:number counts; words that are no file of
     # it, the other repos' paths included, match nothing in git diff; -0: a stray quote must not stop xargs
     if [ "$name" = . ]; then pat='[A-Za-z0-9_.][^] :`()["]*:[0-9]+' pre=; else pat="$name/[^ :\`()]+:[0-9]+" pre="$name/"; fi
     command grep -ohE "$pat" "$ctx/facts.md" "$ctx/spec.md" "$ctx/plan.md" 2>/dev/null |
       cut -d: -f1 | sed "s|^$pre||" | sort -u | tr '\n' '\0' | xargs -0 git -C "$r" diff --stat "$sha" "$mb" --
   done
   ```

   `base moved` with changed files listed: `<scripts>/refs.sh <workspace> <ctx>/facts.md <ctx>/plan.md` prints what every citation shows now. Find each claim on the changed files by its function or type with `grep -n`, correct moved line numbers in facts.md and plan.md with Edit, and report what no longer holds (step 3 applies). Once the claims hold, write the new sha on the Code at line.
2. Work through the phase's open tasks in order. For each: do it, check it, append its evidence line to `reports/build.md`, then tick it (`- [ ] T012` → `- [X] T012`):
   - a test task: write the test in the repo's existing style, run it, and confirm it fails for the stated reason: the missing behavior, or the bug itself, never a compile, import or setup error. Evidence: `- T012 test <TestName> in <file> — <command> — red: <the failing line it printed>`;
   - an implementation task: the minimum code that makes its tests pass; run them. With no test task for it, write its failing test first or say why it cannot be tested. Evidence: `- T013 <files> — <command> — green: <the result line>`.

   Tests that cannot run (no `.env`, `node_modules` or venv in the worktree, a service is down): name what is missing and ask (rule 16). An installation is a command for the main session: `STEP RUNS:`.
3. If the code has to differ from spec.md or plan.md, stop, and ask with what differs and why (rule 16). On the user's OK update spec.md, plan.md and the affected tasks first, and spec.md's After diagram when the path changes; write the deviation and its reason under `### Deviations` in `reports/build.md`; then go on.
4. When the phase adds a comparison, a limit, money, a security check, a guard or a branch, test the tests first: for at most three new comparisons, bounds, guards or branches, do these steps, one mutation at a time:
   - before the Edit, append one line to `reports/build.md`, under the heading of the phase and before `### Checks` is there: `- trying <file>:<line>: <old line> → <new line>, shasum <sum of the file>`. So a run that stops here leaves no broken line that nobody finds. For more than one line, give the first and the last line and the change in words;
   - change the code with Edit: flip the comparison, move the bound by one, or delete the guard or the branch;
   - run the phase's single-test command, and strengthen the test while it still passes;
   - Edit the code back, check the `shasum`, and then add the result at the end of the `trying` line: ` — caught by <test>`, or ` — the test strengthened: <test>`.

   When the phase adds a guard (an early return or an error on a condition) or a branch, one of the mutations deletes it. A mutation that does not compile is not caught: make it compile, for example with `_ = err` in Go, and run the test again. Never restore with git: the phase's work is not committed. Then run the tests of the touched packages, plus the lint or build the repo's CLAUDE.md asks for (never a command it forbids), and type-check all of each changed repo, tests included (Go: `go vet ./...`), or without a type checker `git -C <repo> grep -nw` each function or type the phase removed or renamed; fix what this change broke, report what it did not. Report only runs made after the last edit.

   When each `trying` line has its result and the runs are done, write `### Checks` in `reports/build.md`: each command with its result line, and under `### Files outside the plan` each changed file that plan.md's Source Code tree does not name (generated files aside), with why it was needed.
5. Commit the phase, once step 4's runs are green; a red run is reported, not committed. Per repo:

   ```bash
   <scripts>/commit.sh wip "<workspace>" <task> "build <N>" <the repo: line's path> <each file this phase changed, created or deleted in that repo>
   ```

   It needs no question (rule 4). It commits exactly the named files as `<task>: wip build <N>`, and prints the commit and what it left uncommitted. Write `- commit <repo> <sha>` under `### Checks`. A file it left uncommitted that is this phase's work: commit it too; one that is not: name it in the report.
6. Report the ticked tasks, the commands with their results, the mutations tried and caught, the phase's commit per repo and the files left uncommitted, the changed files per repo, marking each one plan.md's Source Code tree does not name with why it was needed, and any deviation; `Not checked:` (rule 3) names, for example, a CLAUDE.md command not run or a path no test runs.
