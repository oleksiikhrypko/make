#!/bin/bash
# Runs the task scripts against a throwaway project: tests/scripts.sh
# Each check greps a script's output, or a skill's frontmatter or text, for what it must say; the exit code is the number of failed checks.
S=$(cd "$(dirname "$0")/../plugins/make/scripts" && pwd)
T=$(mktemp -d "${TMPDIR:-/tmp}/make-test.XXXXXX")
T=$(cd "$T" && pwd -P)
trap 'rm -rf "$T"' EXIT
pass=0 fail=0
check() {
  if printf '%s\n' "$out" | grep -qF -- "$2"; then pass=$((pass + 1))
  else fail=$((fail + 1)); echo "FAIL: $1: expected: $2"; printf '%s\n' "$out" | sed 's/^/    | /' | head -n 40
  fi
}
check_line() {
  if printf '%s\n' "$out" | grep -qxF -- "$2"; then pass=$((pass + 1))
  else fail=$((fail + 1)); echo "FAIL: $1: expected the line: $2"; printf '%s\n' "$out" | sed 's/^/    | /' | head -n 40
  fi
}
check_not() {
  if printf '%s\n' "$out" | grep -qF -- "$2"; then fail=$((fail + 1)); echo "FAIL: $1: unexpected: $2"; printf '%s\n' "$out" | sed 's/^/    | /' | head -n 40
  else pass=$((pass + 1))
  fi
}
g() { git -c user.name=t -c user.email=t@t -c commit.gpgsign=false "$@"; }
# git settings a user's config may hold, set in a fixture repo: no script may depend on any of them. Signing needs
# ssh-keygen; older git than 2.45 ignores the two prefixes.
printf '#!/bin/sh\necho "external diff of $1"\n' > "$T/difft" && chmod +x "$T/difft"
printf '*.go diff=upper\n*.py diff=upper\n' > "$T/attributes"
ssh-keygen -q -t ed25519 -N '' -C t@t -f "$T/key" && printf 't@t %s\n' "$(cut -d' ' -f1,2 "$T/key.pub")" > "$T/signers"
user_settings() {
  while read -r key value; do git config "$key" "$value"; done <<EOF
color.ui always
diff.external $T/difft
core.attributesFile $T/attributes
diff.upper.textconv tr a-z A-Z <
gpg.format ssh
user.signingKey $T/key
gpg.ssh.allowedSignersFile $T/signers
commit.gpgSign true
log.showSignature true
status.showUntrackedFiles no
submodule.recurse true
diff.srcPrefix old/
diff.dstPrefix new/
EOF
}

# a project folder with one repo, its remote and its setup
git init -q --bare -b main "$T/origin.git"
mkdir -p "$T/proj/.claude"
git clone -q "$T/origin.git" "$T/proj/app" 2>/dev/null
cd "$T/proj/app" || exit 99
user_settings
printf 'package calc\n\nfunc Add(a, b int) int {\n\treturn a + b\n}\n' > calc.go
printf 'package calc\n\nimport "testing"\n\nfunc TestAdd(t *testing.T) {\n\tif Add(1, 2) != 3 {\n\t\tt.Fatal("add")\n\t}\n}\n' > calc_test.go
printf '.env\n' > .gitignore
g add -A && g commit -q -m init && g push -q origin main 2>/dev/null && git remote set-head origin main >/dev/null
echo 'KEY=1' > .env
echo '# project rules' > "$T/proj/CLAUDE.md"
echo '{}' > "$T/proj/.claude/settings.json"
echo 'ROOTKEY=1' > "$T/proj/.env"

out=$("$S/resolve.sh" "$T/proj")
check "no task" "NO TASK: $T/proj has no context/<task>/task.md"
check "no task repo" "repo: app (branch main, default main, 0 changed files)"
check "no task setup" "setup: CLAUDE.md"
check_not "no task: no earlier plan" "earlier plan:"
O="$T/older"
mkdir -p "$O/specs/a" "$O/specs/b"
: > "$O/specs/a/plan.md"
: > "$O/specs/b/plan.md"
out=$("$S/resolve.sh" "$O")
check "older plans: no task" "NO TASK: $O has no context/<task>/task.md"
check_line "older plans: a" "earlier plan: specs/a/plan.md"
check_line "older plans: b" "earlier plan: specs/b/plan.md"

out=$("$S/worktree.sh" plan launch="$T/proj" repo="$T/proj/app" task=T-1)
check "plan feature" "feature=$T/worktree/proj/T-1"
check "plan root" "root=$T/proj"
check "plan base" "base=origin/main"
check "plan env" "env files: project folder 1, main checkout 1"
check_not "plan stop" "STOP"
out=$("$S/worktree.sh" plan launch="$T/proj" repo="$T/proj/app" task=T-1 dest='${user_config.worktree_root}')
check "plan unsubstituted dest" "feature=$T/worktree/proj/T-1"
out=$("$S/worktree.sh" plan launch="$T/proj" repo="$T/proj/app" task=T-1 dest="$T/elsewhere")
check "plan dest" "feature=$T/elsewhere/proj/T-1"

F="$T/worktree/proj/T-1"
mkdir -p "$F"
out=$("$S/worktree.sh" create main="$T/proj/app" worktree="$F/app" branch=T-1 base=origin/main 2>&1)
check "create" "## T-1...origin/main"
out=$("$S/worktree.sh" setup root="$T/proj" feature="$F" main="$T/proj/app")
check "setup claude.md" "copied  CLAUDE.md"
check "setup settings" "copied  .claude/settings.json"
check "setup env" "copied  .env"
out=$("$S/worktree.sh" setup root="$T/proj" feature="$F" main="$T/proj/app")
check "setup again keeps" "kept    CLAUDE.md"
out=$("$S/worktree.sh" env main="$T/proj/app" worktree="$F/app" root="$T/proj")
check "env" "copied  .env (from $T/proj/app/.env)"
check_not "env ignored" "UNIGNORED"
out=$("$S/worktree.sh" plan launch="$T/proj" repo="$T/proj/app" task=T-1)
check "plan again stops" "STOP: branch T-1 exists in app"

C="$F/context/T-1"
mkdir -p "$C"
printf '# T-1: Add returns the wrong sum\n\n- **Kind**: bug\n- **Source**: the user\n- **Branch**: T-1\n- **Project**: %s\n\n## Task\n\nAdd(2, 2) gives 5.\n' "$T/proj" > "$C/task.md"
out=$("$S/resolve.sh" "$F/app")
check "workspace from a repo inside" "workspace=$F"
check "task" "task=T-1"
check "kind" "kind: bug"
check "repo" "repo: app (branch T-1, 0 changed files)"
check "project" "project folder: $T/proj"
check "next spec" "next: spec"
check "task text" "Add(2, 2) gives 5."

out=$("$S/step.sh" started "$C" spec)
check "started" "state: T-1, next: spec"
out=$("$S/resolve.sh" "$F")
check "interrupted" "interrupted: spec was started at"
out=$("$S/step.sh" started "$C" nonsense 2>&1)
check "bad step" "not a step: nonsense"

echo '# Facts' > "$C/facts.md"
out=$("$S/resolve.sh" "$F"); check "stage facts" "spec: stage 2 is done (facts.md)"
printf '# Spec: x\n**Status**: options: waiting for the user%s answers\n' "'s" > "$C/spec.md"
out=$("$S/resolve.sh" "$F"); check "stage options" "spec: stage 3 is done"; check "still spec" "next: spec"; check_not "no task text now" "--- end of task.md ---"
printf '# Spec: x\n**Status**: checked 2026-11-19\n' > "$C/spec.md"
"$S/step.sh" done "$C" spec "option B, checked" >/dev/null
out=$("$S/resolve.sh" "$F"); check "next plan" "next: plan"; check_not "not interrupted" "interrupted:"
check_not "no plan, no has line for plan.md" "has: context/T-1/plan.md"

echo '# Plan' > "$C/plan.md"
printf '# Tasks\n\n## Phase 1: R1 the sum\n\n- [ ] T001 [R1] test\n- [ ] T002 [R1] fix\n\n## Phase 2: R2 guard\n\n- [ ] T003 [R2] test\n' > "$C/tasks.md"
out=$("$S/resolve.sh" "$F"); check "next build 1" "next: build 1"; check "phase line" "Phase 1: R1 the sum: 0 of 2 done"
check_line "a has line for plan.md" "has: context/T-1/plan.md"
sed -i.bak 's/- \[ \] T001/- [X] T001/; s/- \[ \] T002/- [X] T002/' "$C/tasks.md" && rm -f "$C/tasks.md.bak"
out=$("$S/resolve.sh" "$F"); check "next build 2" "next: build 2"
"$S/step.sh" started "$C" "build 2" >/dev/null
sed -i.bak 's/- \[ \] T003/- [X] T003/' "$C/tasks.md" && rm -f "$C/tasks.md.bak"
out=$("$S/resolve.sh" "$F"); check "halted build stays" "next: build 2"
"$S/step.sh" done "$C" "build 2" "1 task, green" >/dev/null

printf 'package calc\n\nfunc Add(a, b int) int {\n\tif a == 0 {\n\t\treturn b\n\t}\n\treturn a + b\n}\n' > "$F/app/calc.go"
printf 'package calc\n' > "$F/app/notes.go"
out=$(cd "$F" && GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t "$S/commit.sh" wip "$F" T-1 "build 1" app app/calc.go)
check "wip commit" "T-1: wip build 1"
check "wip: a new file it was not given is named" "?? notes.go"
check_not "wip: no signature line" "signature"
out=$("$S/resolve.sh" "$F"); check "wip count" "wip commits: 1"; check "next review" "next: review"
check "a new file counts as changed" "repo: app (branch T-1, 1 changed files)"
rm -f "$F/app/notes.go"

mkdir -p "$C/review" && echo '## Add' > "$C/review/app.symbols"
out=$("$S/review.sh" round "$F" "$C" auto - app)
check "round 1" "round 1: full (first round)"
check_line "round 1: the rollout reviewer" "rollout: due, reads the whole change: no finished round had this reviewer"
[ ! -e "$C/review/app.symbols" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: a map of changed names that an earlier version left is still in review/"; }
[ -s "$C/review/app.diff" ] && [ -f "$C/review/app.reviewed.next" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: round files"; }
out=$("$S/resolve.sh" "$F"); check "round started" "review: round 1 is started and its triage is not written; this round's reports: none"
check_line "round started: the rollout reviewer has no report" "rollout: due, reads the whole change: no finished round had this reviewer; review/rollout.md is missing"
out=$("$S/review.sh" done "$C"); check_line "done: the rollout reviewer has no report" "done: the round stays open: the rollout reviewer is due and review/rollout.md is missing"
[ -f "$C/review/app.reviewed.next" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: done: a round with no report of the rollout reviewer is closed"; }
# an agent writes "No findings." when it has none: an empty report is a write that failed
: > "$C/review/rollout.md"
out=$("$S/resolve.sh" "$F"); check_line "round started: the report of the rollout reviewer is empty" "rollout: due, reads the whole change: no finished round had this reviewer; review/rollout.md is missing"
out=$("$S/review.sh" done "$C"); check_line "done: the report of the rollout reviewer is empty" "done: the round stays open: the rollout reviewer is due and review/rollout.md is missing"
[ -f "$C/review/app.reviewed.next" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: done: a round with an empty report of the rollout reviewer is closed"; }
for r in simplicity conventions edge-cases verification-gaps spec-coverage rollout sweep; do echo 'No findings.' > "$C/review/$r.md"; done
out=$("$S/resolve.sh" "$F"); check "round's reports" "this round's reports: simplicity.md conventions.md edge-cases.md verification-gaps.md spec-coverage.md rollout.md sweep.md"
check_line "round's reports: the rollout reviewer has its report" "rollout: due, reads the whole change: no finished round had this reviewer"
printf '# Review triage\n\n## 2026-11-19 10:00 (round 1, full)\nreviewers: simplicity 0, conventions 0, edge cases 1, verification gaps 0\ncommits: the whole change\n\n| # | file:line (symbol) | reviewer | claim | verdict | route | decision | evidence | fix |\n|---|---|---|---|---|---|---|---|---|\n| 1 | app/calc.go:4 (Add) | edge cases | zero is special-cased \\| odd | medium | patch |  | app/calc.go:4 | drop the branch |\n' > "$C/review/triage.md"
"$S/review.sh" done "$C"
out=$("$S/resolve.sh" "$F"); check "next fix" "next: fix"; check "row listed" "r1 #1 [no decision] medium, patch: app/calc.go:4 (Add)"
out=$("$S/review.sh" rows "$C" r1 1); check "row whole" "claim: zero is special-cased | odd"
out=$("$S/review.sh" decide "$C" "fix now" r1 1); check "decide" "r1 #1 [fix now]"
out=$("$S/resolve.sh" "$F"); check "fix now counted" "1 finding(s) decided fix now"
out=$("$S/review.sh" decide "$C" "did not hold 2026-11-24: TestAdd fails after the change" r1 1); check "decide: a failed proof" "r1 #1 [did not hold 2026-11-24: TestAdd fails after the change]"
out=$("$S/resolve.sh" "$F"); check "the last row is closed, the outside review is next" "next: outside"
printf '\n## 2026-11-19 10:30 (round 2, outside)\nreviewers: review-pr errors 0, code-review xhigh 0\ncommits: the whole change\n' >> "$C/review/triage.md"
out=$("$S/resolve.sh" "$F"); check "a failed proof closes its row" "next: finish"
out=$("$S/review.sh" rows "$C"); check_not "a failed proof: rows leaves out its row" "r1 #1"
"$S/review.sh" decide "$C" "fixed 2026-11-19 abc1234" r1 1 >/dev/null
out=$("$S/resolve.sh" "$F"); check "next finish" "next: finish"

printf 'package calc\n\nfunc Add(a, b int) int {\n\treturn a + b\n}\n\nfunc Sub(a, b int) int {\n\treturn a - b\n}\n' > "$F/app/calc.go"
(cd "$F" && GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t "$S/commit.sh" wip "$F" T-1 "fix r1 #1" app app/calc.go >/dev/null)
out=$("$S/resolve.sh" "$F"); check "review stale" "review: stale, not reviewed yet: app: 1 commit"; check "next review again" "next: review"
check "review stale: the commit's subject" "T-1: wip fix r1 #1)"
out=$("$S/review.sh" round "$F" "$C" auto - app); check "delta or full round" "round 3:"
printf '\n## 2026-11-19 11:00 (round 3, delta)\nreviewers: simplicity not in this round, conventions not in this round, edge cases 0, verification gaps 0\ncommits: app x\n' >> "$C/review/triage.md"
"$S/review.sh" done "$C"
out=$("$S/resolve.sh" "$F"); check "closing full pass" "next: review full"
"$S/step.sh" asks "$C" review >/dev/null
out=$("$S/resolve.sh" "$F"); check_line "asks: a waiting review keeps the closing full pass" "next: review full"
sed -i.bak '/ asks: review$/d' "$C/log.md" && rm -f "$C/log.md.bak"
"$S/step.sh" skip "$C" "review full" "the user: not needed" >/dev/null
out=$("$S/resolve.sh" "$F"); check "skip line" "skip: review full — the user: not needed"; check "next finish after skip" "next: finish"
check_not "a commit and a clean round do not bring the outside review back" "next: outside"
"$S/step.sh" skip "$C" finish "the user: no finish" >/dev/null
out=$("$S/resolve.sh" "$F"); check "skip finish" "next: record"

echo '# T-1: record' > "$C/record.md"
out=$("$S/step.sh" mark "$C" app); check "mark" "app "
out=$("$S/resolve.sh" "$F"); check "next pr" "next: pr"
echo '// more' >> "$F/app/calc.go"
(cd "$F" && GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t "$S/commit.sh" wip "$F" T-1 "fix more" app app/calc.go >/dev/null)
"$S/step.sh" skip "$C" review "the user: no more review" >/dev/null
out=$("$S/resolve.sh" "$F"); check "record stale" "record: stale, the change in app is not the one record.md describes"; check "next record (stale)" "next: record"
"$S/step.sh" mark "$C" app >/dev/null
# a squash keeps the change id, so the record stays current
out=$(cd "$F" && GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t "$S/commit.sh" squash "$F" app "T-1: fix the sum"); check "squash" "T-1: fix the sum"
check_not "squash: no signature line" "signature"
out=$("$S/resolve.sh" "$F"); check "record current after squash" "next: pr"; check_not "no wip after squash" "wip commits"
# a proof run makes no commit, so only the time of its summary.md shows that record.md does not list it (review r4 #2)
mkdir -p "$C/proofs/2026-01-01_00-00-00" "$C/proofs/2026-01-03_00-00-00" "$C/proofs/notes"
echo '- **Result**: passed' > "$C/proofs/2026-01-01_00-00-00/summary.md" && touch -t 202601010000 "$C/proofs/2026-01-01_00-00-00/summary.md"
touch -t 202601020000 "$C/reports/record.at"
out=$("$S/resolve.sh" "$F"); check_line "a proof run before the record keeps it current" "next: pr"
echo '- **Result**: passed' > "$C/proofs/2026-01-03_00-00-00/summary.md" && touch -t 202601030000 "$C/proofs/2026-01-03_00-00-00/summary.md"
echo '- **Result**: passed' > "$C/proofs/notes/summary.md"
out=$("$S/resolve.sh" "$F"); check_line "a proof run after the record makes it stale" "record: stale, record.md does not list these proof runs: proofs/2026-01-03_00-00-00"
check_line "next record (a proof run after it)" "next: record"
"$S/step.sh" mark "$C" app >/dev/null
out=$("$S/resolve.sh" "$F"); check_line "the mark after a proof run: the record is current" "next: pr"
rm -rf "$C/proofs"

"$S/step.sh" done "$C" pr "not created: the user said not now" >/dev/null
out=$("$S/resolve.sh" "$F"); check "pr not created keeps the offer" "next: pr"
if printf '%s\n' "$out" | grep -q '^pr: '; then fail=$((fail + 1)); echo "FAIL: a pr: line for a PR that was not created"; else pass=$((pass + 1)); fi
"$S/step.sh" done "$C" pr "created #12 https://example.test/pr/12" >/dev/null
out=$("$S/resolve.sh" "$F"); check "pr line" "pr: done — created #12"; check "next comments" "next: comments"
"$S/step.sh" next "$C" plan "the user: the decision changed" >/dev/null
out=$("$S/resolve.sh" "$F"); check "redirect" "redirect: next is plan, not comments: the user: the decision changed"; check "next redirected" "next: plan"
"$S/step.sh" done "$C" plan "redone" >/dev/null
out=$("$S/resolve.sh" "$F"); check "redirect consumed" "next: comments"; check_not "redirect gone" "redirect:"
"$S/step.sh" done "$C" pr "merged #12" >/dev/null
out=$("$S/resolve.sh" "$F"); check "merged" "next: none: the PR is merged"

out=$(cat "$C/state.md")
check "state title" "# T-1: Add returns the wrong sum"
check "state table" "| spec | done | 1 |"
check "state build" "| build 2 | done |"
check "state next" "**Next**: none: the PR is merged"
check_not "state: no proof row before a proof" "| proof |"
out=$(cat "$C/log.md"); check "log line" "spec: done — option B, checked"

out=$("$S/describe.sh" "$F" "$C" - app)
check "describe task" "=== task ==="
check "describe commit" "commit: "
check_not "describe: no signature line" "signature"
check "describe diff" "+func Sub(a, b int) int {"
check "describe from" "from="
out=$("$S/show.sh" "$F/app/calc.go" 3 4); check "show" "3: func Add(a, b int) int {"
printf 'See `app/calc.go:3` and calc.go:7-8.\n' > "$C/x.md"
out=$("$S/refs.sh" "$F" "$C/x.md"); check "refs" ">3: func Add(a, b int) int {"; check "refs total" "2 citations in 1 files, 0 paths not resolved"
out=$("$S/staleness.sh" "$F"); check "staleness" "behind origin/HEAD"; check_not "staleness: no signature line" "signature"

# the memory index of a folder, and of a worktree's main checkout; the folder names follow ~/.claude/projects
MH="$T/home"
mkdir -p "$T/mem/my_app.v2"
mem_index() { printf '%s/.claude/projects/%s/memory/MEMORY.md' "$MH" "$(printf '%s' "$1" | sed 's|[/_.]|-|g')"; }
for p in "$T/mem/my_app.v2" "$T/proj/app"; do mkdir -p "$(dirname "$(mem_index "$p")")" && echo '- [a note](a.md)' > "$(mem_index "$p")"; done
out=$(HOME="$MH" "$S/memory.sh" "$T/mem/my_app.v2" "$F/app" "$T/none")
check_line "memory: the index of a folder" "memory: $(mem_index "$T/mem/my_app.v2")"
check_line "memory: the index of a worktree's main checkout" "memory: $(mem_index "$T/proj/app")"
check_not "memory: no line for a folder with no index" "none"
out=$(cd "$F/app" && HOME="$MH" "$S/memory.sh" "" "$T/none")
check_not "memory: an empty or missing folder is not the current folder" "memory:"

# the workspace is the repo itself: context/ is inside it and is never the task's code
W="$T/single"
git clone -q "$T/origin.git" "$W" 2>/dev/null
git -C "$W" switch -q -c T-2
mkdir -p "$W/context/T-2"
printf '# T-2: single\n\n- **Kind**: feature\n- **Branch**: T-2\n' > "$W/context/T-2/task.md"
out=$("$S/resolve.sh" "$W"); check "single repo" "repo: . (branch T-2, 0 changed files)"; check "single kind" "kind: feature"
echo '// x' >> "$W/calc.go"
out=$(cd "$W" && GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t "$S/commit.sh" wip "$W" T-2 "build 1" . calc.go context/T-2/task.md)
check "context left out" "ROOT: left out, not the task's code: context/T-2/task.md"; check "single wip" "T-2: wip build 1"
out=$("$S/review.sh" round "$W" "$W/context/T-2" auto - .); check "single round" "round 1: full (first round)"
out=$(cat "$W/context/T-2/review/ROOT.diff" "$W/context/T-2/review/ROOT.untracked"); check_not "context not in the diff" "context/"
printf '# Review triage\n\n## 2026-12-21 15:30 (round 1, proof)\n\n| # | file:line (symbol) | reviewer | claim | verdict | route | decision | evidence | fix |\n|---|---|---|---|---|---|---|---|---|\n| 1 | calc.go:1 (Add) | proof run | R2 failed: the sum is wrong | high | patch | | proofs/2026-12-21_15-30-05/summary.md: seen 3 | fix Add |\n' > "$W/context/T-2/review/triage.md"
out=$("$S/review.sh" round "$W" "$W/context/T-2" auto - .); check_line "a proof row before the first review round: the first round" "round 2: full (first round)"
rm -f "$W/context/T-2/review/triage.md"
out=$("$S/review.sh" round "$W" "$W/context/T-2" full - .); check_line "a full round asked for at the first review: the first round" "round 1: full (first round)"

# two tasks in one workspace: the checked-out branch picks one
mkdir -p "$W/context/T-3"
printf '# T-3: other\n\n- **Kind**: bug\n- **Branch**: T-3\n' > "$W/context/T-3/task.md"
out=$("$S/resolve.sh" "$W"); check "branch picks the task" "task=T-2"; check "others" "other tasks: T-3"
out=$("$S/resolve.sh" "$W" t-3); check "named task" "task=T-3"; check "named task has no repo" "NO REPO ON BRANCH T-3"
out=$("$S/resolve.sh" "$W" 3); check "short name" "task=T-3"
git -C "$W" stash -q 2>/dev/null; git -C "$W" switch -q main
out=$("$S/resolve.sh" "$W"); check "several tasks" "SEVERAL TASKS in $W/context: T-2 (branch T-2, not checked out); T-3 (branch T-3, not checked out)"

# a repo with the git settings of user_settings: the round's files keep git's own format, and describe.sh finds a
# squash of the branch on the base
M="$T/settings"
git init -q -b main "$M"
cd "$M" || exit 99
user_settings
mkdir -p svc tests context/T-9
awk 'BEGIN { for (i = 1; i <= 20; i++) printf "def plan_step_%02d(day):\n    return day + %d\n\n\n", i, i }' > svc/plan.py
g add -A && g commit -q -m init
git switch -q -c T-9
printf '# T-9: steps\n\n- **Kind**: feature\n- **Branch**: T-9\n' > context/T-9/task.md
sed -i.bak 's/return day + \([0-9]*\)$/return day - \1/' svc/plan.py && rm -f svc/plan.py.bak
printf 'def run(day):\n    return plan_step_01(day)\n' > svc/commands.py
printf 'def test_plan_step():\n    assert plan_step_01(1) == 0\n' > tests/test_plan.py
g add svc tests && g commit -q -m "T-9: steps"
out=$("$S/review.sh" round "$M" "$M/context/T-9" auto main . 2>&1)
check "settings: round" "round 1: full (first round)"
check "settings: the round counts the changed files" "ROOT: 3 changed, 0 untracked"
out=$(cat "$M/context/T-9/review/ROOT.diff"); check_not "settings: no color codes in the round's diff" $'\x1b'
check "settings: the diff is git's own, not a textconv or an external tool's" "+    return day - 1"
mkdir -p "$M/web"
printf 'export const $scope = {};\nexport const user$ = load();\n' > "$M/web/store.js"
git switch -q main && git checkout -q T-9 -- svc tests && g commit -q -m "T-9: steps, squashed" && git switch -q T-9
out=$("$S/describe.sh" "$M" "$M/context/T-9" main . 2>&1)
check "describe: a squash of the branch on the base is found" "merged: the branch up to $(git rev-parse --short T-9) is already on main"
check "describe: a new file's diff" '+export const $scope = {};'

# a merge on the task's branch: what it changed by hand is a section of the delta; when git cannot show that, the
# merge stays to review
G="$T/merge"
git init -q -b main "$G"
cd "$G" || exit 99
user_settings
mkdir -p context/T-8
printf 'package conf\n\nconst Mode = "a"\n' > conf.go
awk 'BEGIN { print "package conf\n"; for (i = 1; i <= 12; i++) printf "func Step%02d() int {\n\treturn %d\n}\n\n", i, i }' > steps.go
g add conf.go steps.go && g commit -q -m init
git switch -q -c T-8
printf '# T-8: merge\n\n- **Kind**: feature\n- **Branch**: T-8\n' > context/T-8/task.md
sed -i.bak 's/return \([0-9]*\)$/return \1 + 1/' steps.go && rm -f steps.go.bak
printf 'package conf\n\nconst Mode = "task"\n' > conf.go
g commit -q -am "T-8: steps"
"$S/review.sh" round "$G" "$G/context/T-8" auto main . >/dev/null 2>&1
printf '# Review triage\n\n## 2026-11-21 10:00 (round 1, full)\nreviewers: simplicity 0, conventions 0, edge cases 0, verification gaps 0\ncommits: the whole change\n' > "$G/context/T-8/review/triage.md"
echo 'No findings.' > "$G/context/T-8/review/rollout.md"
out=$("$S/review.sh" done "$G/context/T-8"); check_not "done: counts agree" "done:"
git switch -q main
printf 'package conf\n\nconst Mode = "main"\n' > conf.go
g commit -q -am "main: mode"
git switch -q T-8
g merge -q main >/dev/null 2>&1
printf 'package conf\n\nconst Mode = "both"\n' > conf.go
g add conf.go && g commit -S -q --no-edit
out=$("$S/review.sh" round "$G" "$G/context/T-8" auto main . 2>&1)
check "merge round" "round 2: delta"
out=$(cat "$G/context/T-8/review/ROOT.delta.diff")
check "merge section" "=== merge"
check_not "merge section: no signature line" "signature"
# git older than 2.36 cannot show what a merge changed by hand: the section then names the command that shows the merge
if git -C "$G" show --remerge-diff --format= HEAD > /dev/null 2>&1; then check "merge resolution" '+const Mode = "both"'
else check "merge resolution: this git cannot show it" "show --cc"
fi
# a git that fails one of its options, first on PATH
mkdir -p "$T/shim"
real_git=$(command -v git)
shim() { printf '#!/bin/bash\nfor a in "$@"; do [ "$a" = %s ] && %s; done\nexec "%s" "$@"\n' "$1" "$2" "$real_git" > "$T/shim/git"; chmod +x "$T/shim/git"; }
shim --remerge-diff 'exit 128'
out=$(PATH="$T/shim:$PATH" "$S/review.sh" round "$G" "$G/context/T-8" auto main . 2>&1)
check "failed remerge: the merge stays to review" "ROOT: not reviewed yet: 1 commit"
check "failed remerge: said" "git show --remerge-diff failed"
check_not "failed remerge: not left out" "left out"
out=$(cat "$G/context/T-8/review/ROOT.delta.diff" 2>/dev/null)
check "failed remerge: the section says how to read it" "show --cc"

# done warns when the round's table has fewer rows than its reviewers returned findings
printf '\n## 2026-11-21 11:00 (round 2, delta)\nreviewers: simplicity not in this round, conventions not run, edge cases 2, verification gaps 1\ncommits: ROOT x\n\n| # | file:line (symbol) | reviewer | claim | verdict | route | decision | evidence | fix |\n|---|---|---|---|---|---|---|---|---|\n| 1 | conf.go:3 (Mode) | edge cases | both is not a mode | medium | patch |  | conf.go:3 | pick one |\n' >> "$G/context/T-8/review/triage.md"
out=$("$S/review.sh" done "$G/context/T-8")
check "done: rows missing" "done: the reviewers: line counts 3 finding(s) and the round's table has 1 row(s)"
[ -f "$G/context/T-8/review/ROOT.reviewed" ] && [ ! -e "$G/context/T-8/review/ROOT.reviewed.next" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: done with a warning did not finish the round"; }

# a delta round's commit and uncommitted sections, after a signed merge that changed nothing by hand
git switch -q main && printf 'package conf\n\nconst Other = 1\n' > other.go && g add other.go && g commit -q -m "main: other"
git switch -q T-8 && g merge -S -q --no-edit main
sed -i.bak 's/return 1 + 1$/return 1 + 2/' steps.go && rm -f steps.go.bak
g commit -S -q -am "T-8: step one"
printf 'package conf\n\nconst Mode = "both"\n\nconst Level = 2\n' > conf.go
out=$("$S/review.sh" round "$G" "$G/context/T-8" auto main . 2>&1)
check "round 3" "round 3: delta"
check "round 3: a signed commit's subject" "T-8: step one), 1 uncommitted file"
if git -C "$G" show --remerge-diff --format= HEAD > /dev/null 2>&1; then check "round 3: the signed clean merge is left out" "ROOT: 1 commit(s) left out"; fi
out=$(cat "$G/context/T-8/review/ROOT.delta.diff")
check "delta: the commit's section" $'+\treturn 1 + 2'
check "delta: the uncommitted section" "+const Level = 2"
check_not "delta: no color codes" $'\x1b'

# the base moves on the remote: a round fetches it and says when it is ahead of the branch; what the branch took from
# it is not the task's change, also when the remote rebased the branch and this clone pulled the branch alone
git init -q --bare -b main "$T/base.git"
B="$T/based"
git clone -q "$T/base.git" "$B" 2>/dev/null
cd "$B" || exit 99
user_settings
mkdir -p context/T-7
awk 'BEGIN { print "package conf\n"; for (i = 1; i <= 12; i++) printf "func Step%02d() int {\n\treturn %d\n}\n\n", i, i }' > steps.go
g add steps.go && g commit -q -m init && g push -q origin main 2>/dev/null && git remote set-head origin main >/dev/null
git switch -q -c T-7
printf '# T-7: base\n\n- **Kind**: feature\n- **Branch**: T-7\n' > context/T-7/task.md
sed -i.bak 's/return \([0-9]*\)$/return \1 + 1/' steps.go && rm -f steps.go.bak
g commit -q -am "T-7: steps" && g push -q -u origin T-7 2>/dev/null
"$S/review.sh" round "$B" "$B/context/T-7" auto - . >/dev/null 2>&1
printf '# Review triage\n\n## 2026-11-21 10:00 (round 1, full)\nreviewers: simplicity 0, conventions 0, edge cases 0, verification gaps 0\ncommits: the whole change\n' > "$B/context/T-7/review/triage.md"
echo 'No findings.' > "$B/context/T-7/review/rollout.md"
"$S/review.sh" done "$B/context/T-7"
git clone -q "$T/base.git" "$T/mate" 2>/dev/null
mate() { (cd "$T/mate" && "$@") >/dev/null 2>&1; }
printf 'package conf\n\nconst FromMain = 1\n' > "$T/mate/main1.go"
mate g add main1.go; mate g commit -q -m "main: one"; mate g push -q origin main
printf 'package conf\n\nconst Level = 2\n' > level.go && g add level.go && g commit -q -m "T-7: level"
echo '// note' >> steps.go
out=$("$S/review.sh" round "$B" "$B/context/T-7" auto - . 2>&1)
check "base ahead: said" "ROOT: origin/main is 1 commit(s) ahead of the branch, newest "
check "base ahead: what a rebase would meet" "main: one; 1 of the branch's commits are on its upstream; 1 tracked file(s) changed and not committed"
git checkout -q steps.go
g merge -q --no-edit origin/main >/dev/null 2>&1
out=$("$S/review.sh" round "$B" "$B/context/T-7" auto - . 2>&1)
check_not "base merged: not ahead any more" "ahead of the branch"
check "base merged: the round is the task's commit" "T-7: level); "
g push -q origin T-7 2>/dev/null
printf 'package conf\n\nconst FromMain = 2\n' > "$T/mate/main2.go"
mate g add main2.go; mate g commit -q -m "main: two"; mate g push -q origin main
mate git fetch -q origin; mate git switch -q T-7; mate g rebase -q origin/main; mate g push -q -f origin T-7
g fetch -q origin T-7 2>/dev/null && git reset -q --hard FETCH_HEAD
out=$("$S/review.sh" round "$B" "$B/context/T-7" auto - . 2>&1)
check "rebased on the remote: the round is the task's commit" "ROOT: not reviewed yet: 1 commit ("
check_not "rebased on the remote: the base's commit is not to review" "main: two"
out=$(cat "$B/context/T-7/review/ROOT.diff"); check_not "rebased on the remote: the base's file is not in the change" "main2.go"
git remote set-url origin "$T/gone.git"
out=$("$S/review.sh" round "$B" "$B/context/T-7" auto - . 2>&1)
check "no remote: said" "ROOT: FETCH FAILED: origin/main may be stale"

# squash: a branch cut from origin/main tracks it until its first push with -u. The base's new commits are not the
# branch's, and the branch's own commits that the upstream has stay as they are: the squash takes the commits after them
Q="$T/sq"
git clone -q "$T/base.git" "$Q" 2>/dev/null
cd "$Q" || exit 99
user_settings
git switch -q -c T-6 --track origin/main
echo '// one' >> steps.go && g commit -q -am "T-6: wip build 1"
echo '// two' >> steps.go && g commit -q -am "T-6: wip build 2"
printf 'package conf\n\nconst FromMain = 3\n' > "$T/mate/main3.go"
mate git switch -q main; mate g add main3.go; mate g commit -q -m "main: three"; mate g push -q origin main
g fetch -q origin main
squash() { (cd "$T" && GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t "$S/commit.sh" squash "$T" sq "$@" 2>&1); }
out=$(squash "T-6: steps")
check "squash: the base moved on, and the branch tracks it" "sq: squashing 2 commit(s)"
check_not "squash: the base's new commit is not the branch's" "NOT SQUASHED"
[ "$(git rev-list --count origin/main..HEAD)" = 1 ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: squash: the branch holds $(git rev-list --count origin/main..HEAD) commits after it"; }
g push -q -u origin T-6 2>/dev/null
echo '// three' >> steps.go && g commit -q -am "T-6: wip fix 1"
echo '// four' >> steps.go && g commit -q -am "T-6: wip fix 2"
out=$(squash "T-6: steps again")
check "squash: only the commits after the upstream" "sq: squashing 2 commit(s)"
[ "$(git rev-parse HEAD^)" = "$(git rev-parse '@{u}')" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: squash: the new commit is not on top of the upstream"; }
mate git fetch -q origin; mate git switch -q T-6; (cd "$T/mate" && echo '// mate' >> steps.go); mate g commit -q -am "T-6: mate"; mate g push -q origin T-6; mate git switch -q main
g fetch -q origin
echo '// five' >> steps.go && g commit -q -am "T-6: wip fix 3"
out=$(squash "T-6: diverged"); check "squash: refused when the upstream diverged" "sq: NOT SQUASHED, the branch and its upstream origin/T-6 have diverged"
# a task branched from another ref names it: the squash stops there and leaves that ref's own commits alone
git switch -q -c staging origin/main 2>/dev/null
echo '// staging' >> steps.go && g commit -q -am "staging: one" && g push -q origin staging 2>/dev/null
git switch -q -c T-5 --no-track staging
echo '// five' >> steps.go && g commit -q -am "T-5: wip build 1"
echo '// six' >> steps.go && g commit -q -am "T-5: wip build 2"
out=$(squash "T-5: steps" origin/staging)
check "squash: a named base" "sq: squashing 2 commit(s)"
git merge-base --is-ancestor origin/staging HEAD && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: squash: the named base's own commit is no longer under the branch"; }

# finish: the squash, the rule of a rebase or a merge, and no review when the change stays the reviewed one
FN="$T/fin" FC="$T/fin/context/T-14"
git clone -q "$T/base.git" "$FN" 2>/dev/null
cd "$FN" || exit 99
user_settings
git switch -q -c T-14 --no-track origin/main
mkdir -p "$FC"
printf '# T-14: finish\n\n- **Kind**: feature\n- **Branch**: T-14\n' > "$FC/task.md"
printf '# Spec: x\n**Status**: checked 2026-12-12\n' > "$FC/spec.md"
echo '# Plan' > "$FC/plan.md"
printf '# Tasks\n\n## Phase 1: R1 finish\n\n- [X] T001 [R1] test\n' > "$FC/tasks.md"
fin() { (cd "$FN" && GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t "$S/commit.sh" "$@" 2>&1); }
fin_round() {
  "$S/review.sh" round "$FN" "$FC" "$1" - . >/dev/null 2>&1
  printf '\n## 2026-12-12 1%s:00 (round %s, full)\nreviewers: simplicity 0, conventions 0, edge cases 0, verification gaps 0\ncommits: the whole change\n' "$2" "$2" >> "$FC/review/triage.md"
  echo 'No findings.' > "$FC/review/rollout.md"
  "$S/review.sh" done "$FC" >/dev/null
}
out=$(fin squash "$FN" . "T-14: x"); check "finish: no wip commit" "nothing to squash"
check_not "finish: no wip commit, no stop" "NOT SQUASHED"
[ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: squash: no wip commit, and HEAD moved"; }
echo '// a' >> steps.go && fin wip "$FN" T-14 "build 1" . steps.go >/dev/null
echo '// b' >> steps.go && fin wip "$FN" T-14 "build 2" . steps.go >/dev/null
fin_round auto 1
out=$("$S/resolve.sh" "$FN"); check_line "finish: the outside review comes first" "next: outside"
printf '\n## 2026-12-12 12:00 (round 2, outside)\n' >> "$FC/review/triage.md"
out=$("$S/resolve.sh" "$FN"); check_line "finish: after the review" "next: finish"
echo '# T-14: record' > "$FC/record.md"
"$S/step.sh" skip "$FC" pr "the user: no PR" >/dev/null
out=$("$S/resolve.sh" "$FN"); check_line "finish: an old task with wip commits keeps its step" "next: none: the PR is the user's to open (pr was skipped)"
rm -f "$FC/record.md"; sed -i.bak '/ skip: pr — /d' "$FC/log.md" && rm -f "$FC/log.md.bak"
# "no squash" keeps the wip commits: a done line alone brings finish back, a skip after it does not
"$S/step.sh" done "$FC" finish "no squash" >/dev/null
out=$("$S/resolve.sh" "$FN"); check_line "finish: the wip commits that stay bring finish back" "next: finish"
"$S/step.sh" skip "$FC" finish "the user: no squash" >/dev/null
out=$("$S/resolve.sh" "$FN"); check_line "finish: no squash, then a skip of finish" "next: record"
# the user's words run finish again after the skip; a stop before its done line keeps finish next
"$S/step.sh" started "$FC" finish >/dev/null
out=$("$S/resolve.sh" "$FN"); check_line "finish: a skip, then a finish that started again and logged no outcome" "next: finish"
"$S/step.sh" skip "$FC" finish "the user: no finish" >/dev/null
out=$("$S/resolve.sh" "$FN"); check_line "finish: a finish that started, then a skip" "next: record"
sed -i.bak -e '/ finish: done — no squash$/d' -e '/ skip: finish — /d' -e '/ finish: started$/d' "$FC/log.md" && rm -f "$FC/log.md.bak"
out=$(fin plan "$FN" . -)
check "finish plan: the squash" "ROOT: squash: 2 commit(s)"
check "finish plan: a base that did not move" "ROOT: action: none, the base did not move"
printf 'package conf\n\nconst FromMain = 4\n' > "$T/mate/main4.go"
mate g add main4.go; mate g commit -q -m "main: four"; mate g push -q origin main
out=$(fin plan "$FN" . -)
check "finish plan: the base moved on" "ROOT: origin/main is 1 commit(s) ahead of the branch"
check "finish plan: rebase" "ROOT: action: rebase, no commit of the branch is on its upstream"
fin squash "$FN" . "T-14: steps" >/dev/null
g rebase -q origin/main >/dev/null 2>&1
"$S/step.sh" done "$FC" finish "squashed 2, rebased" >/dev/null
out=$("$S/resolve.sh" "$FN")
check_line "finish: no review after a squash and a rebase" "next: record"
check_not "finish: no review line" "review:"
echo '# T-14: record' > "$FC/record.md"
"$S/step.sh" mark "$FC" . >/dev/null
"$S/step.sh" done "$FC" record "recorded" >/dev/null
out=$("$S/resolve.sh" "$FN"); check_line "finish then record then pr" "next: pr"
g push -q origin T-14 2>/dev/null
echo '// c' >> steps.go && fin wip "$FN" T-14 "fix r1 #1" . steps.go >/dev/null
echo '// d' >> steps.go && fin wip "$FN" T-14 "fix r1 #2" . steps.go >/dev/null
out=$("$S/resolve.sh" "$FN"); check_line "finish: a new commit is reviewed" "next: review"
fin_round full 3
out=$("$S/resolve.sh" "$FN"); check_line "finish: a wip commit after finish brings it back" "next: finish"
check_line "resolve: no squash count when finish can squash all wip commits" "  wip commits: 2"
printf 'package conf\n\nconst FromMain = 5\n' > "$T/mate/main5.go"
mate g add main5.go; mate g commit -q -m "main: five"; mate g push -q origin main
out=$(fin plan "$FN" . -)
check "finish plan: merge" "ROOT: action: merge, 1 of the branch's commits are on the remote"
# the review line and the plan count the same way: a push with no -u, and a dirty submodule, which a rebase ignores
cp -R "$FN" "$T/fin2"
out=$("$S/review.sh" round "$T/fin2" "$T/fin2/context/T-14" full - . 2>&1)
check "base ahead: the commits of a branch pushed with no -u" "1 of the branch's commits are on its upstream"
check "base ahead: a full round asked for in a later round" "full (asked for)"
(cd "$T/fin2" && g -c protocol.file.allow=always submodule add -q "$T/base.git" sub && g commit -q -m sub && echo '// dirty' >> sub/steps.go) >/dev/null 2>&1
out=$("$S/commit.sh" plan "$T/fin2" . - 2>&1)
check "finish plan: the merge, with a submodule" "ROOT: action: merge"
check_not "finish plan: a dirty submodule is not a changed file" "tracked file(s) changed and not committed"
"$S/step.sh" started "$FC" finish >/dev/null
out=$(fin squash "$FN" . "T-14: fix"); check "finish: a squash after the pushed commit" "squashing 2 commit(s)"
# the squash left no wip commit, so only the halted line keeps finish next until it takes in the base
out=$("$S/resolve.sh" "$FN"); check_line "finish: a finish that stopped after its squash stays next" "next: finish"
# the base's files staged by a merge that is not done are not the task's change to review
g merge -q --no-ff --no-commit origin/main >/dev/null 2>&1
out=$("$S/resolve.sh" "$FN"); check_line "finish: a finish that stopped inside a merge stays next" "next: finish"
g merge --abort >/dev/null 2>&1
g merge -q --no-edit origin/main >/dev/null 2>&1
"$S/step.sh" done "$FC" finish "squashed 2, merged" >/dev/null
out=$("$S/resolve.sh" "$FN")
check_not "finish: no review after a clean merge" "review:"
check_line "finish: record after a clean merge" "next: record"
git reset -q --hard HEAD^
g merge -q --no-commit origin/main >/dev/null 2>&1
echo '// by hand' >> steps.go && git add steps.go && g commit -q --no-edit
out=$("$S/resolve.sh" "$FN"); check_line "finish: a merge with a change by hand is reviewed" "next: review"
echo '// e' >> steps.go && fin wip "$FN" T-14 "fix r2 #1" . steps.go >/dev/null
fin squash "$FN" . "T-14: after the merge" >/dev/null
[ "$(git rev-list --merges -n 1 HEAD)" = "$(git rev-parse HEAD^)" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: squash: the merge is gone"; }
# a wip commit before a merge of the base stays after the squash, so it does not bring finish back
echo '// f' >> steps.go && fin wip "$FN" T-14 "fix r2 #2" . steps.go >/dev/null
printf 'package conf\n\nconst FromMain = 6\n' > "$T/mate/main6.go"
mate g add main6.go; mate g commit -q -m "main: six"; mate g push -q origin main
g fetch -q origin main && g merge -q --no-edit origin/main >/dev/null 2>&1
echo '// g' >> steps.go && fin wip "$FN" T-14 "fix r2 #3" . steps.go >/dev/null
fin_round full 4
out=$(fin squash "$FN" . "T-14: after the second merge"); check "finish: the squash stops at the newest merge" "squashing 1 commit(s)"
"$S/step.sh" done "$FC" finish "squashed 1, merged" >/dev/null
out=$("$S/resolve.sh" "$FN"); check_line "finish: a wip commit before a merge does not bring finish back" "next: record"
# a merged or closed PR: a wip commit after finish does not bring finish back
fin_round full 5
printf 'package conf\n' > steps_test.go && fin wip "$FN" T-14 "fix r3 #1" . steps_test.go >/dev/null
"$S/step.sh" mark "$FC" . >/dev/null
"$S/step.sh" done "$FC" record "recorded" >/dev/null
"$S/step.sh" done "$FC" pr "merged #9" >/dev/null
out=$("$S/resolve.sh" "$FN"); check_line "finish: not on the branch of a merged PR" "next: none: the PR is merged"
"$S/step.sh" done "$FC" pr "closed #9" >/dev/null
out=$("$S/resolve.sh" "$FN"); check_line "finish: not on the branch of a closed PR" "next: none: the PR is closed"

# a remote branch with no commit of the branch: the squash goes back to the base, through a merge, so a wip commit
# before the merge brings finish back
F3="$T/fin3" F3C="$T/fin3/context/T-18"
git clone -q "$T/base.git" "$F3" 2>/dev/null
cd "$F3" || exit 99
user_settings
git switch -q -c T-18 --no-track origin/main && g push -q origin T-18 2>/dev/null
mkdir -p "$F3C"
printf '# T-18: finish\n\n- **Kind**: feature\n- **Branch**: T-18\n' > "$F3C/task.md"
printf '# Spec: x\n**Status**: checked 2026-12-12\n' > "$F3C/spec.md"
echo '# Plan' > "$F3C/plan.md"
printf '# Tasks\n\n## Phase 1: R1 finish\n\n- [X] T001 [R1] test\n' > "$F3C/tasks.md"
"$S/step.sh" skip "$F3C" review "the user: no review" >/dev/null
"$S/step.sh" done "$F3C" finish "nothing to squash" >/dev/null
echo '// a' >> steps.go && g commit -q -am "T-18: wip fix r1 #1"
printf 'package conf\n\nconst FromMain = 7\n' > "$T/mate/main7.go"
mate g add main7.go; mate g commit -q -m "main: seven"; mate g push -q origin main
g fetch -q origin main && g merge -q --no-edit origin/main >/dev/null 2>&1
out=$("$S/resolve.sh" "$F3"); check_line "finish: a wip commit before a merge, and no commit of the branch on the remote" "next: finish"
# wip commits on the remote stay after the squash, so they do not bring finish back
g push -q origin T-18 2>/dev/null
echo '// b' >> steps.go && g commit -q -am "T-18: wip fix r1 #2"
out=$(cd "$F3" && GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t "$S/commit.sh" squash "$F3" . "T-18: fix" 2>&1)
check "finish: the squash keeps the pushed wip commits" "squashing 1 commit(s)"
"$S/step.sh" done "$F3C" finish "squashed 1" >/dev/null
out=$("$S/resolve.sh" "$F3"); check_line "finish: pushed wip commits do not bring finish back" "next: record"
check_line "resolve: the wip commits that finish cannot squash" "  wip commits: 1 (0 that finish can squash)"
# a remote branch that diverged: a merge does not hide the wip commit under it, so finish comes back
g push -q origin T-18 2>/dev/null
mate git fetch -q origin; mate git switch -q T-18; (cd "$T/mate" && echo '// mate' >> steps.go); mate g commit -q -am "T-18: mate"; mate g push -q origin T-18; mate git switch -q main
g fetch -q origin
echo '// c' >> steps.go && g commit -q -am "T-18: wip fix r2 #1"
printf 'package conf\n\nconst FromMain = 8\n' > "$T/mate/main8.go"
mate g add main8.go; mate g commit -q -m "main: eight"; mate g push -q origin main
g fetch -q origin main && g merge -q --no-edit origin/main >/dev/null 2>&1
out=$("$S/resolve.sh" "$F3"); check_line "finish: a wip commit under a merge, on a branch that diverged from its remote" "next: finish"
check_line "resolve: no wip commit that finish can squash on a branch that diverged" "  wip commits: 2 (0 that finish can squash: the branch and origin/T-18 have diverged)"
# a remote branch that holds none of the branch's commits: the squash starts at the base, so the wip commits bring finish back
mate git switch -q -C T-18 origin/main; (cd "$T/mate" && echo '// other' >> steps.go); mate g commit -q -am "T-18: other"; mate g push -q -f origin T-18; mate git switch -q main
g fetch -q origin
out=$("$S/resolve.sh" "$F3"); check_line "finish: a remote branch with none of the branch's commits" "next: finish"
out=$(cd "$F3" && "$S/commit.sh" plan "$F3" . - 2>&1); check "finish plan: a remote branch with none of the branch's commits" "commit(s) after $(git rev-parse --short "$(git merge-base HEAD origin/main)") (the base)"

# an upstream that is gone (the remote branch was deleted, then pruned): no commit of the branch is on the remote
F4="$T/fin4" F4C="$T/fin4/context/T-19"
git clone -q "$T/base.git" "$F4" 2>/dev/null
cd "$F4" || exit 99
user_settings
git switch -q -c T-19 --no-track origin/main
echo '// a' >> steps.go && g commit -q -am "T-19: wip build 1" && g push -q -u origin T-19 2>/dev/null
g push -q origin --delete T-19 2>/dev/null && g fetch -q --prune origin
mkdir -p "$F4C"
printf '# T-19: finish\n\n- **Kind**: feature\n- **Branch**: T-19\n' > "$F4C/task.md"
printf '# Spec: x\n**Status**: checked 2026-12-12\n' > "$F4C/spec.md"
echo '# Plan' > "$F4C/plan.md"
printf '# Tasks\n\n## Phase 1: R1 finish\n\n- [X] T001 [R1] test\n' > "$F4C/tasks.md"
"$S/step.sh" skip "$F4C" review "the user: no review" >/dev/null
"$S/step.sh" done "$F4C" finish "no squash" >/dev/null
out=$("$S/resolve.sh" "$F4" 2>&1)
check_line "finish: a wip commit, and an upstream that is gone" "next: finish"
check_not "resolve: an upstream that is gone is no error" "fatal"
echo '// b' >> steps.go
out=$("$S/commit.sh" plan "$F4" . - 2>&1)
check "finish plan: an upstream that is gone, the squash from the base" "ROOT: squash: 1 commit(s) after $(git rev-parse --short origin/main) (the base)"
check "finish plan: an upstream that is gone, the changed files" "ROOT: 1 tracked file(s) changed and not committed"
check_not "finish plan: an upstream that is gone is no error" "fatal"

# a hook that changes the content at the squash: the change is not the reviewed one, and review follows
H="$T/hook" HC="$T/hook/context/T-15"
git clone -q "$T/base.git" "$H" 2>/dev/null
cd "$H" || exit 99
user_settings
git switch -q -c T-15 --no-track origin/main
mkdir -p "$HC"
printf '# T-15: hook\n\n- **Kind**: feature\n- **Branch**: T-15\n' > "$HC/task.md"
printf '# Spec: x\n**Status**: checked 2026-12-12\n' > "$HC/spec.md"
echo '# Plan' > "$HC/plan.md"
printf '# Tasks\n\n## Phase 1: R1 hook\n\n- [X] T001 [R1] test\n' > "$HC/tasks.md"
echo '// a' >> steps.go
(cd "$H" && GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t "$S/commit.sh" wip "$H" T-15 "build 1" . steps.go >/dev/null)
"$S/review.sh" round "$H" "$HC" auto - . >/dev/null 2>&1
printf '# Review triage\n\n## 2026-12-12 10:00 (round 1, full)\nreviewers: simplicity 0, conventions 0, edge cases 0, verification gaps 0\ncommits: the whole change\n' > "$HC/review/triage.md"
echo 'No findings.' > "$HC/review/rollout.md"
"$S/review.sh" done "$HC" >/dev/null
printf '#!/bin/sh\necho "// hooked" >> steps.go && git add steps.go\n' > .git/hooks/pre-commit && chmod +x .git/hooks/pre-commit
(cd "$H" && GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t "$S/commit.sh" squash "$H" . "T-15: hook" >/dev/null)
"$S/step.sh" done "$HC" finish "squashed" >/dev/null
out=$("$S/resolve.sh" "$H"); check_line "finish: a hook that changes the content gives review" "next: review"

# the rollout reviewer: each round says if it is due, what it reads and why. The clone is below a folder with the name
# tests: that name must not make a new file of the repo a test
RO="$T/tests/rollout" ROC="$T/tests/rollout/context/T-40"
git clone -q "$T/base.git" "$RO" 2>/dev/null
cd "$RO" || exit 99
user_settings
git switch -q -c T-40 --no-track origin/main
mkdir -p "$ROC/review" docs tests
printf '# T-40: rollout\n\n- **Kind**: feature\n- **Branch**: T-40\n' > "$ROC/task.md"
printf '# Spec: x\n**Status**: checked 2026-12-12\n' > "$ROC/spec.md"
echo '# Plan' > "$ROC/plan.md"
printf '# Tasks\n\n## Phase 1: R1 note\n\n- [X] T001 [R1] test\n' > "$ROC/tasks.md"
ro_state() { out=$("$S/resolve.sh" "$RO"); }
ro_ask() { out=$("$S/review.sh" rollout "$ROC" ask 2>&1); }
ro_open() {
  out=$("$S/review.sh" done "$ROC"); check_line "$1" "done: the round stays open: the rollout reviewer is due and review/rollout.md is missing"
  [ -f "$ROC/review/ROOT.reviewed.next" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: $1: the round is closed"; }
}
ro_round() { out=$("$S/review.sh" round "$RO" "$ROC" "$1" - . 2>&1); }
# ro_kind <round> <kind>: the state names the kind as the round starts, and after record refreshes the diffs of the round
ro_kind() {
  ro_state; check_line "rollout: the state names the kind of $1" "round: $2"
  touch -c -t 202601010000 "$ROC/review/ROOT.reviewed.next" "$ROC/review/round.next"
  "$S/review.sh" refresh "$RO" "$ROC" - . >/dev/null 2>&1
  ro_state; check_line "rollout: the state names the kind of $1, after a refresh" "round: $2"
}
ro_done() {
  printf '\n## 2026-12-23 1%s:00 (round %s, full)\nreviewers: simplicity 0, conventions 0, edge cases 0, verification gaps 0\ncommits: the whole change\n' "$1" "$1" >> "$ROC/review/triage.md"
  "$S/review.sh" done "$ROC" >/dev/null
}
for f in README.md docs/notes.txt tests/test_note.py logo.png note.pb.go package-lock.json; do echo 'note' > "$f"; done
g add README.md docs tests logo.png note.pb.go package-lock.json && g commit -q -m "T-40: no code"
ro_round auto
check_line "rollout: a first round with no code" "rollout: not needed: only documents, tests, images or generated files changed"
printf 'package note\n\nconst Kind = 1\n' > note.go
ro_round auto
check_line "rollout: a new file of code that is not committed" "rollout: due, reads the whole change: no finished round had this reviewer"
rm -f note.go
ro_round auto
ro_state; check_line "rollout: the state of a round that does not need the reviewer" "rollout: not needed: only documents, tests, images or generated files changed"
printf 'caf\xe9\n' >> README.md && printf 'package note\n\nconst Kind = 1\n' > note.go && g add README.md note.go && g commit -q -m "T-40: bytes in a document"
out=$(LC_ALL=en_US.UTF-8 "$S/review.sh" round "$RO" "$ROC" auto - . 2>&1)
check_line "rollout: a first round, bytes that are not UTF-8" "rollout: due, reads the whole change: no finished round had this reviewer"
git reset -q --hard HEAD^
ro_round auto
"$S/step.sh" state "$ROC" >/dev/null
out=$(cat "$ROC/state.md"); check_line "rollout: state.md has the line" "rollout: not needed: only documents, tests, images or generated files changed"
ro_ask; check_line "rollout: the user asks in a round of documents" "rollout: due, reads the whole change: the user asks for it; review/rollout.md is missing"
ro_open "rollout: the user asked, and there is no report"
rm -f "$ROC/review/rollout.ask"
ro_round auto
ro_done 1
[ -f "$ROC/review/ROOT.reviewed" ] && [ ! -e "$ROC/review/ROOT.reviewed.next" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: rollout: a round that does not need the reviewer stays open"; }
ro_ask; check_line "rollout: the user asks with no started round" "rollout: no started round"
echo 'more' >> README.md && g commit -q -am "T-40: more documents"
ro_round auto; check "rollout: a later round of documents" "round 2: delta"
ro_ask; check_line "rollout: the user asks in a later round, and no finished round had the reviewer" "rollout: due, reads the whole change: the user asks for it; review/rollout.md is missing"
echo 'one more' >> README.md && g commit -q -am "T-40: one more document"
ro_round auto; check_line "rollout: the user asked, and the round of documents starts again" "rollout: due, reads the whole change: the user asks for it"
printf 'package note\n\nconst Kind = 1\n' > note.go && g add note.go && g commit -q -m "T-40: note"
ro_round auto
check_line "rollout: the finished round did not have the reviewer" "rollout: due, reads the whole change: no finished round had this reviewer"
out=$(printf '%s\n' "$out" | tail -n 1); check "rollout: the last line names the round" "round 2: "
# a round that an earlier version started has none of the two files
rm -f "$ROC/review/rollout.next" "$ROC/review/rollout.done"
ro_state; check_line "rollout: a round of an earlier version" "rollout: due, reads the whole change: no finished round had this reviewer; review/rollout.md is missing"
echo 'No findings.' > "$ROC/review/rollout.md"
ro_done 2
while IFS='|' read -r sign file line; do
  mkdir -p "$(dirname "$file")"
  printf '%s\n' "$line" > "$file"
  g add "$file" && g commit -q -m "T-40: $sign"
  ro_round auto
  check_line "rollout: a later round, $sign ($file)" "rollout: due, reads the new commits: $sign ($file)"
  git reset -q --hard HEAD^
done <<'EOF'
migration|db/migrations/0002_note.sql|ALTER TABLE note ADD kind text;
data schema|store/tables.go|const create = "CREATE TABLE note (id int)"
data schema|store/report.sql|select 1;
background job|jobs/clean.py|schedule_id="clean-old-notes",
background job|cron/clean.py|x = 1
background job|ci/clean.yaml|cron: "0 3 * * *"
setting|cmd/main.go|limit := os.Getenv("NOTE_LIMIT")
setting|conf/port.go|Port string `env:"PORT"`
setting|deploy/values.yaml|limit: 1
flag|notes/list.py|if FeatureFlag("fast_list"):
flag|notes/fast.py|FAST_LIST_ENABLED = True
API contract|api/note.proto|string kind = 3;
API contract|api/openapi.yaml|title: note
API contract|docs/openapi.yaml|title: note
external call|notes/send.py|httpx.post(url, json=note)
external call|web/send.ts|axios.post(url)
EOF
mkdir -p jobs && printf 'schedule_id="clean-old-notes",\nhttpx.post(url, json=note)\n' > jobs/clean.py && g add jobs && g commit -q -m "T-40: two signs"
ro_round auto
check_line "rollout: a later round, two signs" "rollout: due, reads the new commits: background job (jobs/clean.py), external call (jobs/clean.py)"
check "rollout: a later round, two signs, is a delta round" "round 3: delta"
ro_kind "a delta round" delta
# an earlier version writes no round.next. It can leave the one of the round before it behind, and the list of a repo
# that left the task
rm -f "$ROC/review/round.next"
ro_kind "a delta round of an earlier version" delta
echo full > "$ROC/review/round.next" && touch -t 202601010000 "$ROC/review/round.next" "$ROC/review/APP.reviewed.next" && touch "$ROC/review/ROOT.reviewed.next"
ro_state; check_line "rollout: a kind that an earlier round left" "round: delta"
git reset -q --hard HEAD^
printf '// \xff\xfe\nlimit := os.Getenv("NOTE_LIMIT")\n' > limit.go && g add limit.go && g commit -q -m "T-40: bytes"
ro_round auto
check_line "rollout: a later round, bytes that are not UTF-8" "rollout: due, reads the new commits: setting (limit.go)"
git reset -q --hard HEAD^
printf '// micron, crony\nFAST_ENABLED_AT = 1\n' >> note.go && g commit -q -am "T-40: sign words in longer words"
ro_round auto
check_line "rollout: a later round, a sign word in a longer word" "rollout: not needed: no sign in the new commits"
git reset -q --hard HEAD^
echo '// plain' >> note.go && g commit -q -am "T-40: plain"
ro_round auto
check_line "rollout: a later round, plain code" "rollout: not needed: no sign in the new commits"
printf 'package note\n\nvar limit = os.Getenv("NOTE_LIMIT")\n' > note_test.go && g add note_test.go && g commit -q -m "T-40: test"
ro_round auto
check_line "rollout: a later round, a sign only in a test" "rollout: not needed: no sign in the new commits"
echo 'due, reads the new commits: flag (old.go)' > "$ROC/review/rollout.next" && touch -t 202601010000 "$ROC/review/rollout.next"
ro_state; check_line "rollout: a decision that an earlier round left" "rollout: not needed: no sign in the new commits"
touch -t 202601010000 "$ROC/review/rollout.md"
ro_ask; check_line "rollout: the user asks in a later round, and the report is older" "rollout: due, reads the new commits: the user asks for it; review/rollout.md is missing"
ro_open "rollout: the user asked in a later round, and the report is older"
echo 'No findings.' > "$ROC/review/rollout.md"
ro_done 3
[ ! -e "$ROC/review/round.next" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: rollout: a closed round leaves round.next"; }
mkdir -p "$T/mate/db/migrations" && echo 'CREATE TABLE base (id int);' > "$T/mate/db/migrations/0001_base.sql"
mate g add db; mate g commit -q -m "main: a migration"; mate g push -q origin main
g fetch -q origin main && g merge -q --no-edit origin/main >/dev/null 2>&1
[ -f db/migrations/0001_base.sql ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: rollout: the merge did not bring the migration of the base"; }
echo '// more' >> note.go && g commit -q -am "T-40: more"
ro_round auto
check_line "rollout: a merge of a base with a migration" "rollout: not needed: no sign in the new commits"
ro_done 4
mv "$ROC/review/rollout.done" "$T/rollout.done"
ro_round full
check_line "rollout: a full round with no new commit, and no finished round had the reviewer" "rollout: due, reads the whole change: no finished round had this reviewer"
mv "$T/rollout.done" "$ROC/review/rollout.done"
ro_round full
check_line "rollout: a full round with no new commit" "rollout: not needed: no new commit since the last round"
[ ! -e "$ROC/review/ROOT.delta.diff" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: rollout: a full round with no new commit has a ROOT.delta.diff"; }
rm -f "$ROC/review/rollout.md"
ro_ask; check_line "rollout: the user asks in a full round with no new commit" "rollout: due, reads the whole change: the user asks for it; review/rollout.md is missing"
rm -f "$ROC/review/rollout.ask"
mkdir -p db/migrations && echo 'ALTER TABLE note ADD kind text;' > db/migrations/0002_note.sql
g add db && g commit -q -m "T-40: a migration"
ro_round full
check_line "rollout: a full round with a new migration" "rollout: due, reads the new commits: migration (db/migrations/0002_note.sql)"
check "rollout: a full round with a new migration is full" "round 5: full (asked for)"
out=$(cat "$ROC/review/ROOT.delta.diff" 2>&1)
check "rollout: a full round keeps the new commits" "+ALTER TABLE note ADD kind text;"
check_not "rollout: a full round keeps only the new commits" "+const Kind = 1"
ro_state; check_line "rollout: the state of a full round with a new migration" "rollout: due, reads the new commits: migration (db/migrations/0002_note.sql); review/rollout.md is missing"
ro_kind "a full round that keeps the new commits" full
rm -f "$ROC/review/rollout.next" "$ROC/review/round.next" "$ROC/review/ROOT.delta.diff"
ro_state; check "rollout: a full round of an earlier version, which keeps no delta file" "rollout: due, reads the whole change: migration ("
check_line "rollout: the state names the kind of a full round of an earlier version" "round: full"
echo '// late' >> note.go && g commit -q -am "T-40: late"
ro_state; check "rollout: the code changed after the start" "the round starts again"
check_not "rollout: the code changed after the start, no decision" "rollout:"

# after a dropped review the State block names each commit with a sign that no finished round reviewed
RO_SKIP="the user: no more review"
ro_line() { echo "rollout: not checked: ROOT: $(git log -1 --no-show-signature --format=%H | cut -c1-10) $1"; }
ro_round auto
echo 'No findings.' > "$ROC/review/rollout.md"
ro_done 5
echo '// after' >> note.go && g commit -q -am "T-40: after the review"
"$S/step.sh" skip "$ROC" review "$RO_SKIP" >/dev/null
ro_state; check_line "rollout: a dropped review and plain code, next" "next: finish"
check_not "rollout: a dropped review and plain code" "rollout:"
printf 'package note\n\nvar limit = os.Getenv("NOTE_LIMIT")\n' > limit.go
ro_round auto
check_line "rollout: a later round, a sign that is not committed" "rollout: due, reads the new commits: setting (limit.go)"
echo 'No findings.' > "$ROC/review/rollout.md"
ro_done 6
echo '// plain' >> limit.go && g add limit.go && g commit -q -m "T-40: limit"
ro_state; check_not "rollout: a dropped review and a sign that a round saw uncommitted" "rollout: not checked"
echo 'var most = os.Getenv("NOTE_MOST")' >> limit.go && g commit -q -am "T-40: most"
ro_state; check_line "rollout: a dropped review and a new sign in that file" "$(ro_line "T-40: most: setting (limit.go)")"
g reset -q --hard HEAD^
mkdir -p jobs && echo 'schedule_id="clean-old-notes",' > jobs/clean.py && g add jobs && g commit -q -m "T-40: clean old notes"
job=$(ro_line "T-40: clean old notes: background job (jobs/clean.py)")
ro_state; check_line "rollout: a dropped review and a later job" "$job"
check_line "rollout: a dropped review and a later job, next" "next: finish"
echo '// base' > "$T/mate/main9.go"
mate g add main9.go; mate g commit -q -m "main: nine"; mate g push -q origin main
main_before=$(git rev-parse origin/main)
ro_state
[ "$(git rev-parse origin/main)" = "$main_before" ] && [ "$(git ls-remote origin refs/heads/main | cut -f1)" != "$main_before" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: rollout: a dropped review, the State block fetches the base"; }
ro_round auto
ro_state; check_line "rollout: a dropped review and a started round with no triage" "$job"
rm -f "$ROC/review/ROOT.reviewed.next"
"$S/step.sh" state "$ROC" >/dev/null
out=$(cat "$ROC/state.md"); check_line "rollout: state.md names the later job" "$job"
printf 'auto: true\nplan: opus high\nbuild: opus high\nreview: opus xhigh\nfix: opus high\nrecord: opus medium\nreview_rounds: 4\n' > "$ROC/options"
ro_state; check_line "rollout: a later job in auto mode" "$job"
check_not "rollout: a later job does not stop auto mode" "auto: stop:"
check_not "rollout: a later job does not make auto mode ask" "auto: ask:"
rm -f "$ROC/options"
echo 'CREATE TABLE other (id int);' > "$T/mate/db/migrations/0003_other.sql"
mate g add db; mate g commit -q -m "main: one more migration"; mate g push -q origin main
g fetch -q origin main && g merge -q --no-commit --no-ff origin/main >/dev/null 2>&1
echo 'schedule_id="merge-notes",' > jobs/merge.py && g add jobs && g commit -q -m "T-40: a merge by hand"
ro_state; check_line "rollout: a job that a merge commit adds by hand" "$(ro_line "T-40: a merge by hand: background job (jobs/merge.py)")"
shim --remerge-diff 'exit 128'
out=$(PATH="$T/shim:$PATH" "$S/resolve.sh" "$RO"); check_line "rollout: a merge that git cannot show, the other commits keep their line" "$job"
sed -i.bak '/ skip: review — /d' "$ROC/log.md" && rm -f "$ROC/log.md.bak"
ro_state; check_line "rollout: a later job with no dropped review, next" "next: review"
check_not "rollout: a later job with no dropped review" "rollout: not checked"
# a finish that ended while the review was not dropped named no commit
cp "$ROC/log.md" "$T/before-finish.md"
"$S/step.sh" done "$ROC" finish "squashed, a conflict resolved by hand" >/dev/null
"$S/step.sh" skip "$ROC" review "$RO_SKIP" >/dev/null
ro_state; check_line "rollout: a review that is dropped after finish ended" "$job"
cp "$T/before-finish.md" "$ROC/log.md"
"$S/step.sh" skip "$ROC" review "$RO_SKIP" >/dev/null
"$S/step.sh" done "$ROC" review "round 7, delta" >/dev/null
"$S/step.sh" done "$ROC" finish "squashed, a conflict resolved by hand" >/dev/null
"$S/step.sh" skip "$ROC" review "$RO_SKIP" >/dev/null
ro_state; check_line "rollout: a review that is dropped again after finish ended" "$job"
cp "$T/before-finish.md" "$ROC/log.md"
"$S/step.sh" skip "$ROC" "review full" "the user: no closing pass" >/dev/null
"$S/step.sh" done "$ROC" finish "squashed, a conflict resolved by hand" >/dev/null
"$S/step.sh" skip "$ROC" review "$RO_SKIP" >/dev/null
ro_state; check_line "rollout: only the closing pass was dropped before finish ended" "$job"
mv "$T/before-finish.md" "$ROC/log.md"
"$S/step.sh" skip "$ROC" review "$RO_SKIP" >/dev/null
"$S/step.sh" done "$ROC" finish "squashed" >/dev/null
ro_state; check_not "rollout: finish ended and named the later job" "rollout: not checked"
echo 'schedule_id="count-notes",' > jobs/count.py && g add jobs && GIT_COMMITTER_DATE="$(($(date +%s) + 86400)) +0000" g commit -q -m "T-40: count notes"
job=$(ro_line "T-40: count notes: background job (jobs/count.py)")
ro_state; check_line "rollout: a job after finish" "$job"
check_not "rollout: a job after finish, not the earlier one" "jobs/clean.py"
"$S/step.sh" started "$ROC" finish >/dev/null
mkdir -p "$ROC/reports" && printf '# Finish: T-40\n\n## Preview\n\nSTOP: x\n' > "$ROC/reports/finish.md" && touch -t "$(git log -1 --no-show-signature --date=format-local:%Y%m%d%H%M --format=%cd)" "$ROC/reports/finish.md"
ro_state; check_line "rollout: a finish that stopped keeps the line" "$job"
cp "$ROC/log.md" "$T/one-finish.md"
printf -- '- %s finish: done — squashed again\n' "$(git log -1 --no-show-signature --date=format-local:'%Y-%m-%d %H:%M' --format=%cd)" >> "$ROC/log.md"
ro_state; check_not "rollout: a second finish ended and named the job" "rollout: not checked"
# a commit made in UTC half an hour after finish: its own clock shows a time before finish
printf -- '- %s finish: done — squashed again\n' "$(TZ=Etc/GMT-2 git log -1 --no-show-signature --date=format-local:'%Y-%m-%d %H:%M' --format=%cd)" >> "$ROC/log.md"
echo 'schedule_id="sum-notes",' > jobs/sum.py && g add jobs && GIT_COMMITTER_DATE="$(($(git log -1 --no-show-signature --format=%ct) + 1800)) +0000" g commit -q -m "T-40: sum notes"
out=$(TZ=Etc/GMT-2 "$S/resolve.sh" "$RO"); check_line "rollout: a job after finish, in another time zone" "$(ro_line "T-40: sum notes: background job (jobs/sum.py)")"
git reset -q --hard HEAD^
mv "$T/one-finish.md" "$ROC/log.md"
"$S/step.sh" done "$ROC" pr "PR #7 https://example.com/pull/7" >/dev/null
ro_state; check_line "rollout: an open PR keeps the line" "$job"
"$S/step.sh" done "$ROC" pr "PR #7 merged" >/dev/null
ro_state; check_not "rollout: a merged PR, no line" "rollout: not checked"
"$S/step.sh" done "$ROC" pr "PR #7 closed" >/dev/null
ro_state; check_line "rollout: a closed PR" "pr: done — PR #7 closed"
check_not "rollout: a closed PR, no line" "rollout: not checked"

# a task with two repos: the signs of each repo count
RT="$T/two-repos" RTC="$T/two-repos/context/T-43"
# built_task <ctx> <task> [<base>]
built_task() {
  mkdir -p "$1"
  printf '# %s: x\n\n- **Kind**: feature\n- **Branch**: %s\n' "$2" "$2" > "$1/task.md"
  [ -z "$3" ] || printf -- '- **Base**: %s\n' "$3" >> "$1/task.md"
  printf '# Spec: x\n**Status**: checked 2026-12-12\n' > "$1/spec.md"
  echo '# Plan' > "$1/plan.md"
  printf '# Tasks\n\n## Phase 1: R1 x\n\n- [X] T001 [R1] test\n' > "$1/tasks.md"
}
built_task "$RTC" T-43
rt_round() { out=$("$S/review.sh" round "$RT" "$RTC" auto - "$@" 2>&1); }
for r in app svc; do
  git clone -q "$T/base.git" "$RT/$r" 2>/dev/null
  cd "$RT/$r" || exit 99
  user_settings
  git switch -q -c T-43 --no-track origin/main
  for i in 1 2 3 4 5 6 7 8 9; do echo "// note $i"; done > note.go && g add note.go && g commit -q -m "T-43: note"
done
rt_round app svc
echo 'No findings.' > "$RTC/review/rollout.md"
printf '# Review triage\n\n## 2026-12-23 10:00 (round 1, full)\nreviewers: simplicity 0, conventions 0, edge cases 0, verification gaps 0, rollout 0\ncommits: the whole change\n' > "$RTC/review/triage.md"
"$S/review.sh" done "$RTC" >/dev/null
cd "$RT/app" && echo '// plain' >> note.go && g commit -q -am "T-43: plain"
cd "$RT/svc" && mkdir jobs && echo 'schedule_id="clean-old-notes",' > jobs/clean.py && g add jobs && g commit -q -m "T-43: clean old notes"
rt_round app svc
check_line "rollout: two repos, the sign is in the second one" "rollout: due, reads the new commits: background job (jobs/clean.py)"
rt_round app
check_line "rollout: a repo that left the task" "rollout: not needed: no sign in the new commits"
"$S/step.sh" skip "$RTC" review "$RO_SKIP" >/dev/null
out=$("$S/resolve.sh" "$RT")
check_line "rollout: a dropped review, the later job is in the second repo" "rollout: not checked: svc: $(git log -1 --no-show-signature --format=%H | cut -c1-10) T-43: clean old notes: background job (jobs/clean.py)"

# a repo that leaves the task while a round is started leaves none of its files to the next start
LR="$T/left-repo" LRC="$T/left-repo/context/T-46"
built_task "$LRC" T-46
lr_round() { out=$("$S/review.sh" round "$LR" "$LRC" auto - "$@" 2>&1); }
for r in docs svc; do
  git clone -q "$T/base.git" "$LR/$r" 2>/dev/null
  cd "$LR/$r" || exit 99
  user_settings
  git switch -q -c T-46 --no-track origin/main
  echo 'note' > README.md && g add README.md && g commit -q -m "T-46: readme"
done
echo '// note' > note.go && g add note.go && g commit -q -m "T-46: note"
echo '// new' > new.go
lr_round docs svc
check_line "left repo: a repo with code is in the round" "rollout: due, reads the whole change: no finished round had this reviewer"
lr_round docs
check_line "left repo: only the documents of the other repo stay" "rollout: not needed: only documents, tests, images or generated files changed"
# a start that stops in the fetch of a repo leaves no list of the start before it
lr_stop() { shim fetch '[ "$2" = "'"$LR/$1"'" ] && kill $PPID'; shift; (PATH="$T/shim:$PATH"; lr_round "$@") 2>/dev/null; }
for r in "docs svc" "docs"; do
  lr_round docs svc
  lr_stop docs $r
  out=$("$S/review.sh" rollout "$LRC" 2>&1); check_line "stopped start: no started round, repos of the call: $r" "rollout: no started round"
done
lr_round docs svc
lr_stop svc docs svc
out=$("$S/resolve.sh" "$LR"); check "stopped start: a repo with no new files, no started round" "review: stale, not reviewed yet: "
lr_round docs svc
lr_round docs
printf '# Review triage\n\n## 2026-12-23 10:00 (round 1, full)\nreviewers: edge cases 0\ncommits: the whole change\n' > "$LRC/review/triage.md"
"$S/review.sh" done "$LRC" >/dev/null
lr_round docs svc
check "left repo: no finished round read its commits, so they are to review when it comes back" "svc: not reviewed yet: 2 commits"

# a start that stops before its end, or that finds a repo with no merge base, changes no step of the task and leaves the
# old diffs whole. A start with nothing to review replaces the diffs and leaves no started round
SR="$T/stopped-round" SRC="$T/stopped-round/context/T-47" SR_OPEN='| 1 | app/note.go:1 | edge cases | x | low | patch | fix now | x | x |'
SR_CLOSING="review: 1 delta round(s) since the only full one: a closing full pass is next"
built_task "$SRC" T-47
sr_round() { out=$("$S/review.sh" round "$SR" "$SRC" "$@" 2>&1); }
sr_commit() { echo "// $2" >> "$SR/$1/note.go"; git -C "$SR/$1" add note.go; (cd "$SR/$1" && g commit -q -m "T-47: $2"); }
sr_close() {
  echo 'No findings.' > "$SRC/review/rollout.md"
  printf '\n## 2026-12-23 10:0%s (round %s, %s)\nreviewers: edge cases 0\ncommits: x\n' "$1" "$1" "$2" >> "$SRC/review/triage.md"
  "$S/review.sh" done "$SRC" >/dev/null
}
sr_files() { (cd "$SRC/review" && cksum ./*.diff ./*.untracked); }
sr_state() { out=$("$S/resolve.sh" "$SR"); }
for r in app svc; do
  git clone -q "$T/base.git" "$SR/$r" 2>/dev/null
  (cd "$SR/$r" && user_settings && git switch -q -c T-47 --no-track origin/main)
  sr_commit "$r" "$(for i in 1 2 3 4 5 6 7 8 9; do echo "// note $i"; done)"
done
sr_round auto - app svc && sr_close 1 full
for r in app svc; do sr_commit "$r" two; done
sr_round auto - app svc && sr_close 2 delta
sr_state; check_line "stopped round: before the start" "$SR_CLOSING"
cp -R "$SR" "$T/stopped-round.before"
sr_reset() { rm -rf "${SR:?}" && cp -Rp "$T/stopped-round.before" "$SR"; }
while IFS='|' read -r code open line next; do
  for at in "fetch app" "fetch svc" "diff app" "diff svc"; do
    sr_reset
    [ -z "$code" ] || sr_commit "$code" three
    [ -z "$open" ] || printf '\n%s\n' "$SR_OPEN" >> "$SRC/review/triage.md"
    before=$(sr_files) name="stopped round: new code in ${code:-no repo}, ${open:-no open row}, stop at the $at"
    shim "${at% *}" '[ "$2" = "'"$SR/${at#* }"'" ] && kill $PPID'
    (PATH="$T/shim:$PATH"; sr_round "$([ -n "$code" ] && echo auto || echo full)" - app svc) 2>/dev/null
    sr_state; check "$name, the State block" "$line"; check_line "$name, next" "next: $next"
    out=$(sr_files); [ "$out" = "$before" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: $name, the old diffs"; }
  done
done <<EOF
||$SR_CLOSING|review full
|an open row|review: 1 finding(s) decided fix now|fix
app||review: stale, not reviewed yet: app: 1 commit|review
app|an open row|review: 1 finding(s) decided fix now|fix
svc|an open row|review: 1 finding(s) decided fix now|fix
EOF
sr_reset
git -C "$SR/app" remote remove origin
sr_round full - app; check "stopped round: no merge base" "round: not started, a repo has no merge base"
sr_state; check_line "stopped round: no merge base, next" "next: review full"
# an early end of a start leaves no list of the start before it
sr_early() { out=$("$S/review.sh" rollout "$SRC" 2>&1); check_line "early end: $1, no started round" "rollout: no started round"; }
sr_reset; sr_round full - app svc; git -C "$SR/svc" remote remove origin
sr_round full - app svc; check "early end: no merge base" "round: not started, a repo has no merge base"; sr_early "no merge base"
sr_reset; sr_round full - app svc
sr_round auto - app svc; check "early end: each commit is reviewed" "round: nothing to review since round 2"; sr_early "each commit is reviewed"
sr_reset; sr_round full - app svc
for r in app svc; do git -C "$SR/$r" reset -q --hard origin/main; done
sr_round full - app svc; check "early end: no change" "round: nothing changed against the base"; sr_early "no change"

# a repo folder whose name starts with a dot, as make:review can pass it: the patterns that read review/ skip a file
# whose name starts with one. The other names stay, because the lists of earlier rounds have them
while IFS='|' read -r dir name; do
  DRC="$T/dot-repo/$name"
  mkdir -p "$DRC/$dir" && printf 'run 1 round 1 head aaaaaaaaaaaa base origin/main\nfacts 1\n' > "$DRC/runs"
  git clone -q "$T/base.git" "$DRC/$dir" 2>/dev/null
  (cd "$DRC/$dir" && user_settings && git switch -q -c T-48 --no-track origin/main && echo '// note' > note.go && g add note.go && g commit -q -m "T-48: note")
  dr_round() { out=$("$S/review.sh" round "$DRC" "$DRC" auto origin/main "$dir" 2>&1); }
  dr_round; check_line "repo $dir: the rollout reviewer is due" "rollout: due, reads the whole change: no finished round had this reviewer"
  out=$(ls -A "$DRC/review" 2>&1); check_line "repo $dir: the diff" "$name.diff"; check_line "repo $dir: the list of new files" "$name.untracked"
  out=$("$S/ext.sh" state "$DRC" 2>&1); check_line "repo $dir: the round is started" "next: round 1 is started; this round's reports: none"
  echo 'No findings.' > "$DRC/review/rollout.md"
  printf '# Review triage\n\n## 2026-12-23 10:00 (round 1, full)\nreviewers: edge cases 0\ncommits: the whole change\n' > "$DRC/review/triage.md"
  "$S/review.sh" done "$DRC" >/dev/null
  dr_round; check "repo $dir: the finished round is known" "round: nothing to review since round 1"
done <<EOF
.github|_github
.infra/app|_infra_app
svc/.github|svc_.github
my.app|my.app
EOF

# the user's request for the rollout reviewer: a new start of the round keeps it, with what the reviewer reads, until a
# round with a report of the reviewer is closed
RQ="$T/request" RQC="$T/request/context/T-44" RQ_SIGN='limit := os.Getenv("NOTE_LIMIT")'
RQ_NEW="rollout: due, reads the new commits: the user asks for it"
RQ_WHOLE="rollout: due, reads the whole change: the user asks for it"
git clone -q "$T/base.git" "$RQ" 2>/dev/null
cd "$RQ" || exit 99
user_settings
git switch -q -c T-44 --no-track origin/main
built_task "$RQC" T-44
rq_commit() { echo "$2" >> "$1"; g add "$1" && g commit -q -m "T-44: $1"; }
rq_round() { out=$("$S/review.sh" round "$RQ" "$RQC" "$1" - . 2>&1); }
rq_ask() { out=$("$S/review.sh" rollout "$RQC" ask 2>&1); }
rq_close() {
  echo 'No findings.' > "$RQC/review/rollout.md"
  printf '\n## 2026-12-23 10:0%s (round %s, full)\nreviewers: edge cases 0\ncommits: x\n' "$1" "$1" >> "$RQC/review/triage.md"
  "$S/review.sh" done "$RQC" >/dev/null
}
rq_commit note.go "$(for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do echo "// note $i"; done)"
rq_round auto
rq_close 1
rq_commit limit.go "$RQ_SIGN"
rq_round auto
rq_ask; check "request: in a round that is due by itself" "rollout: due, reads the new commits: setting (limit.go)"
rq_commit note.go '// one'
rq_round auto; check_line "request: the round starts again and the sign is still there" "rollout: due, reads the new commits: setting (limit.go)"
g reset -q --hard HEAD^^ && rq_commit note.go '// two'
rq_round auto; check_line "request: the round starts again and the sign is gone" "$RQ_NEW"
rm -f "$RQC/review/rollout.md"
out=$("$S/resolve.sh" "$RQ"); check_line "request: the state of the round that started again" "$RQ_NEW; review/rollout.md is missing"
out=$("$S/review.sh" done "$RQC"); check "request: the round that started again waits for the report" "done: the round stays open"
rq_close 2
rq_commit note.go '// three'
rq_round auto; check_line "request: a closed round ends it" "rollout: not needed: no sign in the new commits"
rq_ask; check "request: in a round that does not need the reviewer" "$RQ_NEW"
rq_commit note.go '// four'
rq_round auto; check_line "request: the round starts again" "$RQ_NEW"
rq_commit limit.go "$RQ_SIGN"
rq_round auto; check_line "request: the round starts again with a sign" "rollout: due, reads the new commits: setting (limit.go)"
g reset -q --hard HEAD^
rq_round auto
touch -t 202601010000 "$RQC/review/rollout.next"
echo '// not committed' >> note.go
echo '// new' > new.go
"$S/review.sh" refresh "$RQ" "$RQC" - . >/dev/null 2>&1
out=$(cat "$RQC/review/ROOT.diff"); check_line "refresh: the diff has the change made after the start of the round" "+// not committed"
out=$(cat "$RQC/review/ROOT.untracked"); check_line "refresh: the list of new files too" "$RQ/new.go"
out=$("$S/review.sh" rollout "$RQC"); check "request: record refreshes the diffs of the started round" "$RQ_NEW"
rm -f new.go
g reset -q --hard HEAD^^
rq_round auto; check "request: a round that ends early" "round: nothing to review"
[ ! -e "$RQC/review/round.next" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: request: a round that ends early leaves round.next"; }
rq_commit note.go '// five'
rq_round auto; check_line "request: the round after one that ended early" "$RQ_NEW"
rq_round full; check_line "request: a full round after it" "$RQ_WHOLE"
rq_close 3
rq_round auto; check "request: each commit is reviewed" "round: nothing to review"
rq_ask; check_line "request: each commit is reviewed, and no round is started" "rollout: no started round"
rq_round full
rq_ask; check "request: in a full round with no new commit" "$RQ_WHOLE"
g commit -q --amend -m "T-44: a new message"
rq_round auto; check "request: in a full round, and a new start finds each commit reviewed" "round: nothing to review"
rq_round full; check_line "request: the full round after it answers the request" "$RQ_WHOLE"
rq_commit note.go '// six'
rq_round auto; check_line "request: for the whole change, and the round starts again" "$RQ_WHOLE"
rq_ask; check "request: for the whole change, and the user asks again" "$RQ_WHOLE"
rq_commit limit.go "$RQ_SIGN"
rq_round auto; check_line "request: for the whole change, and the round starts again with a sign" "$RQ_WHOLE"
rq_close 4
# a full round that an earlier version started is due by itself and reads the whole change
rq_commit limit.go "$RQ_SIGN"
rq_round full
rm -f "$RQC/review/rollout.next" "$RQC/review/ROOT.delta.diff"
rq_ask; check "request: in a full round that is due by itself" "rollout: due, reads the whole change: setting (limit.go)"
rq_commit limit.go "$RQ_SIGN"
rq_round auto; check_line "request: that round starts again with a sign" "$RQ_WHOLE"
g reset -q --hard HEAD^^ && rq_commit note.go '// seven'
rq_round auto; check_line "request: that round starts again and the sign is gone" "$RQ_WHOLE"

# a commit that only removes a line with a sign: the removed line counts, the header and the conflict markers of a diff
# do not
RM="$T/removed" RMC="$T/removed/context/T-45"
git clone -q "$T/base.git" "$RM" 2>/dev/null
cd "$RM" || exit 99
user_settings
git switch -q -c T-45 --no-track origin/main
built_task "$RMC" T-45
rm_round() { out=$("$S/review.sh" round "$RM" "$RMC" auto - . 2>&1); }
rm_line() { grep -vF "$1" note.go > "$T/note.go"; mv "$T/note.go" note.go; g commit -q -am "$2"; }
printf 'package note\n\nconst create = "CREATE TABLE note (id int)"\ntick := time.NewTicker(hour)\nlimit := os.Getenv("NOTE_LIMIT")\nfast := FeatureFlag("fast_list")\nclient := http.Client{}\n' > note.go
printf 'package note\n\n// one\n' > cron.go
g add note.go cron.go && g commit -q -m "T-45: note"
rm_round
echo 'No findings.' > "$RMC/review/rollout.md"
printf '# Review triage\n\n## 2026-12-23 10:00 (round 1, full)\nreviewers: edge cases 0\ncommits: the whole change\n' > "$RMC/review/triage.md"
"$S/review.sh" done "$RMC" >/dev/null
while IFS='|' read -r sign word; do
  rm_line "$word" "T-45: no $sign"
  rm_round
  check_line "rollout: a commit that only removes a line, $sign" "rollout: due, reads the new commits: $sign (note.go)"
  git reset -q --hard HEAD^
done <<'EOF'
data schema|CREATE TABLE
background job|time.NewTicker
setting|os.Getenv
flag|FeatureFlag
external call|http.Client
EOF
echo '// two' >> cron.go && g commit -q -am "T-45: plain"
rm_round; check_line "rollout: a plain change of a file with the word cron in its name" "rollout: not needed: no sign in the new commits"
git switch -q -c T-45-side HEAD^
echo 'retry := os.Getenv("NOTE_RETRY")' >> note.go && g commit -q -am "T-45: a cron word"
git switch -q T-45
echo '// plain' >> note.go && g commit -q -am "T-45: behind the feature flag"
g merge -q T-45-side >/dev/null 2>&1
grep -vE '^(<<<<<<<|=======|>>>>>>>)' note.go > "$T/note.go"; mv "$T/note.go" note.go; g commit -q -am "T-45: a merge that keeps both sides"
rm_round; check_line "rollout: a conflict that keeps both sides, signs in the subjects of its commits" "rollout: not needed: no sign in the new commits"
git reset -q --hard HEAD^
g merge -q T-45-side >/dev/null 2>&1
git checkout -q --ours note.go && g commit -q -am "T-45: a merge that drops a setting"
rm_round; check_line "rollout: a conflict that drops a setting by hand" "rollout: due, reads the new commits: setting (note.go)"
git reset -q --hard HEAD^
rm_line os.Getenv "T-45: no limit"
"$S/step.sh" skip "$RMC" review "$RO_SKIP" >/dev/null
out=$("$S/resolve.sh" "$RM"); check_line "rollout: a dropped review and a commit that only removes a setting" "$(ro_line "T-45: no limit: setting (note.go)")"

# a review that is dropped before its first round
RF="$T/no-round" RFC="$T/no-round/context/T-41"
git clone -q "$T/base.git" "$RF" 2>/dev/null
cd "$RF" || exit 99
user_settings
git switch -q -c T-41 --no-track origin/main
built_task "$RFC" T-41
mkdir jobs && echo 'schedule_id="clean-old-notes",' > jobs/clean.py && g add jobs && g commit -q -m "T-41: clean old notes"
"$S/step.sh" skip "$RFC" review "$RO_SKIP" >/dev/null
out=$("$S/resolve.sh" "$RF"); check_line "rollout: a review dropped before the first round" "$(ro_line "T-41: clean old notes: background job (jobs/clean.py)")"

# a task that starts from another branch than the base: the commits of that branch are not the task's
git switch -q -c T-42
built_task "$RF/context/T-42" T-42 T-41
echo 'package plain' > plain.go && g add plain.go && g commit -q -m "T-42: plain"
"$S/step.sh" skip "$RF/context/T-42" review "$RO_SKIP" >/dev/null
out=$("$S/resolve.sh" "$RF" T-42); check_line "rollout: a task with a base of its own" "base: T-41"
check_line "rollout: a task with a base of its own, the review is dropped" "next: finish"
check_not "rollout: a commit of the base branch is not named" "rollout: not checked"

# auto mode: <ctx>/options at auto: true adds auto: lines to the State block; with no file or auto: false it is as before
A="$T/auto" AC="$T/auto/context/T-4"
mkdir -p "$AC"
printf '# T-4: auto\n\n- **Kind**: feature\n- **Branch**: T-4\n' > "$AC/task.md"
printf '# Spec: x\n**Status**: checked 2026-11-22\n' > "$AC/spec.md"
echo '# Plan' > "$AC/plan.md"
printf '# Tasks\n\n## Phase 1: R1 auto\n\n- [ ] T001 [R1] test\n' > "$AC/tasks.md"
no_auto() {
  if printf '%s\n' "$out" | grep -q '^auto:'; then fail=$((fail + 1)); echo "FAIL: $1: an auto: line"; printf '%s\n' "$out" | sed 's/^/    | /' | head -n 40
  else pass=$((pass + 1))
  fi
}
presets() { printf 'auto: %s\nplan: opus high\nbuild: sonnet high\nreview: opus high\nfix: opus high\nrecord: opus medium\nreview_rounds: %s\n' "$1" "${2-4}" > "$AC/options"; }
out=$("$S/resolve.sh" "$A"); no_auto "auto: no options file"; check "auto: no options file, next" "next: build 1"
manual=$out
presets false
out=$("$S/resolve.sh" "$A"); no_auto "auto: false"
[ "$out" = "$manual" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: auto: false changes the State block"; }
presets true
out=$("$S/resolve.sh" "$A")
check_line "auto: on, the options" "auto: on (plan opus high, build sonnet high, review opus high, fix opus high, record opus medium, review rounds 4)"
check "auto: on, next" "next: build 1"
check_not "auto: on, the presets and build 1 do not stop" "auto: stop:"
printf 'auto: true\nplan: haiku low\nbuild: fable xhigh\nreview: opus max\nfix: sonnet medium\nrecord: opus high\nreview_rounds: 4\n' > "$AC/options"
out=$("$S/resolve.sh" "$A")
check_line "auto: each model and effort, the options" "auto: on (plan haiku low, build fable xhigh, review opus max, fix sonnet medium, record opus high, review rounds 4)"
check_not "auto: each model and effort is valid" "auto: stop:"
printf 'auto: true\nplan: opus high\nbuild: opus high\nreview: opus xhigh\nfix: opus xhigh\nrecord: opus medium\nreview_rounds: 4\n' > "$AC/options"
out=$("$S/resolve.sh" "$A")
check_line "auto: the Heavy set, the options" "auto: on (plan opus high, build opus high, review opus xhigh, fix opus xhigh, record opus medium, review rounds 4)"
check_not "auto: the Heavy set is valid" "auto: stop:"
presets true; echo 'decide: recommendation' >> "$AC/options"
out=$("$S/resolve.sh" "$A")
check_line "auto: the flag in the line" "auto: on (plan opus high, build sonnet high, review opus high, fix opus high, record opus medium, review rounds 4, decide recommendation)"
check_not "auto: decide recommendation is valid" "auto: stop:"
presets true; echo 'decide: ask' >> "$AC/options"
out=$("$S/resolve.sh" "$A")
check_line "auto: ask is the line of today" "auto: on (plan opus high, build sonnet high, review opus high, fix opus high, record opus medium, review rounds 4)"
check_not "auto: decide ask is valid" "auto: stop:"
presets true; echo 'decide: maybe' >> "$AC/options"
out=$("$S/resolve.sh" "$A"); check "auto: a bad decide" "auto: stop: options has a bad value: decide maybe"
presets true
mv "$AC/plan.md" "$T/plan.md"
out=$("$S/resolve.sh" "$A"); check_line "auto: no plan, next" "next: plan"
check_not "auto: plan does not stop" "auto: stop:"
mv "$T/plan.md" "$AC/plan.md"
sed -i.bak 's/^plan: opus/plan: gpt/' "$AC/options" && rm -f "$AC/options.bak"
out=$("$S/resolve.sh" "$A"); check "auto: a bad model" "auto: stop: options has a bad value: plan model gpt"
presets true
sed -i.bak 's/^build: sonnet high/build: sonnet huge/' "$AC/options" && rm -f "$AC/options.bak"
out=$("$S/resolve.sh" "$A"); check "auto: a bad effort" "auto: stop: options has a bad value: build effort huge"
presets true
sed -i.bak '/^fix:/d' "$AC/options" && rm -f "$AC/options.bak"
out=$("$S/resolve.sh" "$A"); check "auto: a missing value" "auto: stop: options has a bad value: fix model none"
presets true
sed -i.bak '/^review_rounds:/d' "$AC/options" && rm -f "$AC/options.bak"
out=$("$S/resolve.sh" "$A"); check "auto: a missing review_rounds" "auto: stop: options has a bad value: review_rounds none"
check_line "auto: a missing review_rounds in the line" "auto: on (plan opus high, build sonnet high, review opus high, fix opus high, record opus medium, review rounds none)"
presets true
printf '# Spec: x\n**Status**: options: waiting for the user%s answers\n' "'s" > "$AC/spec.md"
out=$("$S/resolve.sh" "$A"); check "auto: spec runs by hand" "auto: stop: spec runs by hand"
printf '# Spec: x\n**Status**: checked 2026-11-22\n' > "$AC/spec.md"
sed -i.bak 's/- \[ \] T001/- [X] T001/' "$AC/tasks.md" && rm -f "$AC/tasks.md.bak"
presets true 0
out=$("$S/resolve.sh" "$A"); check_line "auto: review_rounds 0, next" "next: review"
check "auto: review_rounds 0 asks before the first round" "auto: ask: 0 review rounds ran, and auto mode runs 0 without a question"
presets true
mkdir -p "$AC/review" && : > "$AC/review/ROOT.diff"
presets true
printf '# Review triage\n\n## 2026-11-22 10:00 (round 1, full)\n\n| # | file:line (symbol) | reviewer | claim | verdict | route | decision | evidence | fix |\n|---|---|---|---|---|---|---|---|---|\n| 1 | a.sh:1 (a) | edge cases | zero is special-cased \\| odd | high | patch | leave | a.sh:1 | y |\n| 2 | a.sh:2 (b) | edge cases | x | medium | patch | fixed 2026-11-22 abc1234 | a.sh:2 | y |\n\n## 2026-11-22 11:00 (round 2, delta)\n\n## 2026-11-22 12:00 (round 3, delta)\n' > "$AC/review/triage.md"
out=$("$S/resolve.sh" "$A"); check_line "auto: 3 review rounds, the closing pass" "next: review full"
check_not "auto: 3 review rounds do not ask" "auto: ask:"
check_not "auto: review full does not stop" "auto: stop:"
presets true 3
out=$("$S/resolve.sh" "$A"); check "auto: review_rounds 3, 3 review rounds ask" "auto: ask: 3 review rounds ran, and auto mode runs 3 without a question"
presets true
sed -i.bak 's/| leave |/| fix now |/' "$AC/review/triage.md" && rm -f "$AC/review/triage.md.bak"
out=$("$S/resolve.sh" "$A"); check_line "auto: a fix now row, next" "next: fix"
check_not "auto: fix does not stop" "auto: stop:"
sed -i.bak 's/| fix now |/| leave |/' "$AC/review/triage.md" && rm -f "$AC/review/triage.md.bak"
printf '\n## 2026-11-22 13:00 (round 4, delta)\n\n## 2026-11-22 14:00 (round 5, pr 12)\n' >> "$AC/review/triage.md"
out=$("$S/resolve.sh" "$A"); check_line "auto: 4 review rounds, the closing pass" "next: review full"
check "auto: 4 review rounds ask" "auto: ask: 4 review rounds ran"
check_line "auto: 4 review rounds, the round line" "  round 1, full: high 1, medium 1, low 0"
check_line "auto: 4 review rounds, a delta round line" "  round 4, delta: high 0, medium 0, low 0"
check_not "auto: 4 review rounds, no line for the comments round" "round 5, pr 12"
for v in abc -1 100 ''; do
  presets true "$v"
  out=$(valid=1 "$S/resolve.sh" "$A")
  check_line "auto: review_rounds ${v:-empty} is bad" "auto: stop: options has a bad value: review_rounds ${v:-none}; review_rounds is a whole number from 0 to 99"
  check_line "auto: review_rounds ${v:-empty} in the line" "auto: on (plan opus high, build sonnet high, review opus high, fix opus high, record opus medium, review rounds ${v:-none})"
  check_not "auto: a bad review_rounds ${v:-empty} does not ask" "auto: ask:"
done
for v in 07 99; do
  presets true "$v"
  out=$("$S/resolve.sh" "$A")
  check_not "auto: review_rounds $v is valid" "auto: stop:"
  check_not "auto: review_rounds $v, 4 rounds do not ask" "auto: ask:"
done
check_line "auto: review_rounds 99 in the line" "auto: on (plan opus high, build sonnet high, review opus high, fix opus high, record opus medium, review rounds 99)"
presets true
mv "$AC/review/ROOT.diff" "$T/ROOT.diff"
out=$("$S/resolve.sh" "$A"); check_line "auto: 4 review rounds, no diff, next" "next: review"
check "auto: 4 review rounds, no diff, ask" "auto: ask: 4 review rounds ran"
check_not "auto: review does not stop" "auto: stop:"
mv "$T/ROOT.diff" "$AC/review/ROOT.diff"
: > "$AC/review/ROOT.reviewed.next"
out=$("$S/resolve.sh" "$A"); check_not "auto: a started round does not ask" "auto: ask:"
presets true 0
out=$("$S/resolve.sh" "$A"); check_not "auto: review_rounds 0, a started round does not ask" "auto: ask:"
presets true
rm -f "$AC/review/ROOT.reviewed.next"
cp "$AC/review/triage.md" "$T/triage.before"
presets true 6
out=$("$S/resolve.sh" "$A"); check_not "auto: review_rounds 6, 4 rounds do not ask" "auto: ask:"
printf '\n## 2026-11-22 16:00 (round 6, delta)\n' >> "$AC/review/triage.md"
out=$("$S/resolve.sh" "$A"); check_not "auto: review_rounds 6, 5 rounds do not ask" "auto: ask:"
printf '\n## 2026-11-22 17:00 (round 7, delta)\n' >> "$AC/review/triage.md"
out=$("$S/resolve.sh" "$A"); check "auto: review_rounds 6, 6 rounds ask" "auto: ask: 6 review rounds ran, and auto mode runs 6 without a question"
check_line "auto: review_rounds 6, the first round line" "  round 1, full: high 1, medium 1, low 0"
check_line "auto: review_rounds 6, the last round line" "  round 7, delta: high 0, medium 0, low 0"
: > "$AC/review/ROOT.reviewed.next"
out=$("$S/resolve.sh" "$A"); check_not "auto: review_rounds 6, a started round does not ask" "auto: ask:"
rm -f "$AC/review/ROOT.reviewed.next"
printf '\n## 2026-11-22 18:00 (round 8, delta)\n' >> "$AC/review/triage.md"
out=$("$S/resolve.sh" "$A"); check "auto: review_rounds 6, 7 rounds ask" "auto: ask: 7 review rounds ran, and auto mode runs 6"
printf '\n## 2026-11-22 19:00 (round 9, delta)\n' >> "$AC/review/triage.md"
presets true 08
out=$("$S/resolve.sh" "$A"); check "auto: review_rounds 08, 8 rounds ask" "auto: ask: 8 review rounds ran, and auto mode runs 08"
presets true 09
out=$("$S/resolve.sh" "$A"); check_not "auto: review_rounds 09, 8 rounds do not ask" "auto: ask:"
cp "$T/triage.before" "$AC/review/triage.md"
mv "$AC/review/ROOT.diff" "$T/ROOT.diff"
presets true
printf '\n## 2026-11-22 16:00 (round 6, outside)\n' >> "$AC/review/triage.md"
out=$("$S/resolve.sh" "$A"); check_line "auto: a round after the outside review, next" "next: review"
check_not "auto: the limit starts again after the outside review" "auto: ask:"
presets true 0
out=$("$S/resolve.sh" "$A"); check "auto: limit 0 asks also after the outside review" "auto: ask: 0 review rounds ran after the outside review, and auto mode runs 0 without a question"
presets true
printf '\n## 2026-11-22 17:00 (round 7, delta)\n\n## 2026-11-22 18:00 (round 8, delta)\n\n## 2026-11-22 19:00 (round 9, delta)\n' >> "$AC/review/triage.md"
out=$("$S/resolve.sh" "$A"); check_not "auto: 3 rounds after the outside review do not ask" "auto: ask:"
printf '\n## 2026-11-22 20:00 (round 10, delta)\n' >> "$AC/review/triage.md"
out=$("$S/resolve.sh" "$A"); check "auto: 4 rounds after the outside review ask" "auto: ask: 4 review rounds ran after the outside review, and auto mode runs 4 without a question"
check_line "auto: the list shows the outside review" "  round 6, outside: high 0, medium 0, low 0"
mv "$T/ROOT.diff" "$AC/review/ROOT.diff"
mv -f "$T/triage.before" "$AC/review/triage.md"
presets true
presets false
out=$("$S/resolve.sh" "$A"); no_auto "auto: false, 4 review rounds"
presets false 0
out=$("$S/resolve.sh" "$A"); no_auto "auto: false, review_rounds 0"
presets true 6
"$S/step.sh" done "$AC" "build 1" "phase 1 built" >/dev/null
grep -qx 'auto: true' "$AC/options" && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: auto: done of build 1 keeps auto: true"; sed 's/^/    | /' "$AC/options"; }
"$S/step.sh" next "$AC" record "the user: record now" >/dev/null
grep -qx 'auto: true' "$AC/options" && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: auto: next record keeps auto: true"; sed 's/^/    | /' "$AC/options"; }
"$S/step.sh" skip "$AC" review "the user: no more review" >/dev/null
grep -qx 'auto: true' "$AC/options" && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: auto: skip of review keeps auto: true"; sed 's/^/    | /' "$AC/options"; }
sed -i.bak '/ skip: review — /d' "$AC/log.md" && rm -f "$AC/log.md.bak"
"$S/step.sh" done "$AC" record "record written" >/dev/null
grep -qx 'auto: false' "$AC/options" && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: auto: done of record sets auto: false"; sed 's/^/    | /' "$AC/options"; }
grep -qx 'record: opus medium' "$AC/options" && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: auto: done of record keeps the step lines"; sed 's/^/    | /' "$AC/options"; }
grep -qx 'review_rounds: 6' "$AC/options" && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: auto: done of record keeps review_rounds"; sed 's/^/    | /' "$AC/options"; }
out=$("$S/resolve.sh" "$A"); no_auto "auto: off after done of record"
check "auto: done of record is the last line" "record: done — record written"
presets false
cp "$AC/options" "$T/options.before"
"$S/step.sh" done "$AC" record "record written" >/dev/null
cmp -s "$AC/options" "$T/options.before" && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: auto: done of record changes an options file at auto: false"; }
rm -f "$AC/options"
"$S/step.sh" done "$AC" record "record written" >/dev/null
[ ! -e "$AC/options" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: auto: done of record creates an options file"; }
presets true
printf '\n## 2026-11-22 15:00 (round 6, full)\n\n## 2026-11-22 15:30 (round 7, outside)\n' >> "$AC/review/triage.md"
out=$("$S/resolve.sh" "$A"); check "auto: a last full round, next" "next: finish"
check_not "auto: finish does not stop" "auto: stop:"
"$S/step.sh" done "$AC" finish "squashed, nothing to rebase" >/dev/null
out=$("$S/resolve.sh" "$A"); check "auto: after finish, next" "next: record"
check_not "auto: record does not stop" "auto: stop:"
check_not "auto: a last full round does not ask" "auto: ask:"
"$S/step.sh" skip "$AC" record "the user: no record" >/dev/null
grep -qx 'auto: false' "$AC/options" && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: auto: skip of record sets auto: false"; sed 's/^/    | /' "$AC/options"; }
out=$("$S/resolve.sh" "$A"); no_auto "auto: off after skip of record"; check "auto: skip of record, next" "next: pr"
presets true
out=$("$S/resolve.sh" "$A"); check "auto: pr runs by hand" "auto: stop: pr runs by hand"
"$S/step.sh" done "$AC" pr "merged #12" >/dev/null
out=$("$S/resolve.sh" "$A"); check "auto: a merged PR, next" "next: none: the PR is merged"
check_not "auto: a merged PR does not stop" "auto: stop:"

# review.sh low: in auto mode the low rows of a review round get the decision of their route; others stay as they are
L="$T/low" LC="$T/low/context/T-11"
mkdir -p "$LC/review"
printf '# T-11: low\n\n- **Kind**: feature\n- **Branch**: T-11\n' > "$LC/task.md"
printf '# Spec: x\n**Status**: checked 2026-11-23\n' > "$LC/spec.md"
echo '# Plan' > "$LC/plan.md"
printf '# Tasks\n\n## Phase 1: R1 low\n\n- [X] T001 [R1] test\n' > "$LC/tasks.md"
: > "$LC/review/ROOT.diff"
low_head='# Review triage\n\n## 2026-11-23 10:00 (round 1, full)\n\n| # | file:line (symbol) | reviewer | claim | verdict | route | decision | evidence | fix |\n|---|---|---|---|---|---|---|---|---|\n'
printf "$low_head"'| 1 | a.sh:1 (a) | simplicity | x | low | patch |  | a.sh:1 | y |\n| 2 | a.sh:2 (b) | simplicity | x | low | plan |  | a.sh:2 | y |\n| 3 | a.sh:3 (c) | simplicity | x | low | defer |  | a.sh:3 |  |\n| 4 | a.sh:4 (d) | simplicity | x | low | intent |  | a.sh:4 |  |\n| 5 | a.sh:5 (e) | edge cases | x | medium | patch |  | a.sh:5 | y |\n| 6 | a.sh:6 (f) | edge cases | x | high | plan |  | a.sh:6 | y |\n| 7 | a.sh:7 (g) | simplicity | x | low | patch | leave | a.sh:7 | y |\n\n## 2026-11-23 11:00 (round 2, pr 12)\n\n| # | file:line (symbol) | reviewer | claim | verdict | route | decision | evidence | fix |\n|---|---|---|---|---|---|---|---|---|\n| 1 | a.sh:8 (h) | reviewer | x | low | patch |  | a.sh:8 | y |\n' > "$LC/review/triage.md"
out=$("$S/review.sh" low "$LC")
check "low: a patch row is fix now" "r1 #1 [fix now] low, patch"
check "low: a plan row is fix now" "r1 #2 [fix now] low, plan"
check "low: a defer row is later" "r1 #3 [later] low, defer"
check "low: an intent row is for the agent" "to decide: r1 #4 [no decision] low, intent"
check_not "low: a medium row stays" "r1 #5"
check_not "low: a high row stays" "r1 #6"
check_not "low: a decided row stays" "r1 #7"
check_not "low: a comments round row stays" "r2 #1"
out=$(cat "$LC/log.md" 2>/dev/null)
check "low: the call logs the note of a patch row" "note: no question: r1 #1 low patch: fix now"
check "low: the call logs the note of a plan row" "note: no question: r1 #2 low plan: fix now"
check "low: the call logs the note of a defer row, with why" "note: no question: r1 #3 low defer: later — route defer, the review step wrote it to deferred.md"
check_not "low: no note for the intent row, the agent decides it" "r1 #4"
check_not "low: no note for a medium row" "r1 #5"
check_not "low: no note for a comments round row" "r2 #1"
out=$("$S/review.sh" rows "$LC")
check "low: rows, a fix now row" "r1 #1 [fix now]"
check_not "low: rows, a later row is not open" "r1 #3"
check "low: rows, the intent row is open" "r1 #4 [no decision]"
check "low: rows, the medium row is open" "r1 #5 [no decision]"
check "low: rows, the high row is open" "r1 #6 [no decision]"
check "low: rows, the comments round row is open" "r2 #1 [no decision]"
out=$("$S/review.sh" rows "$LC" r1 7); check "low: a decided row keeps its decision" "decision: leave"
out=$("$S/resolve.sh" "$L"); check "low: the counts after the call" "review: 2 finding(s) decided fix now and not fixed yet, 4 kept finding(s) without a decision"
cp "$LC/review/triage.md" "$T/triage.before"
"$S/review.sh" low "$LC" >/dev/null
cmp -s "$LC/review/triage.md" "$T/triage.before" && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: low: a second call changes triage.md"; }
out=$(grep -c ' note: no question: ' "$LC/log.md" 2>/dev/null); check_line "low: a second call logs no note" "3"
"$S/review.sh" decide "$LC" "fix now" r1 4 >/dev/null
out=$("$S/review.sh" fixcell "$LC" "the agent's way" r1 4); check_line "fixcell: the way of an intent row" "  fix: the agent's way"
out=$("$S/review.sh" rows "$LC" r1 4); check_line "fixcell: rows shows the new fix cell" "  fix: the agent's way"
check "fixcell: the decision stays" "decision: fix now"
printf "$low_head"'| 1 | a.sh:1 (a) | edge cases | x | medium | patch |  | a.sh:1 | y |\n| 2 | a.sh:2 (b) | edge cases | x | high | intent |  | a.sh:2 |  |\n' > "$LC/review/triage.md"
cp "$LC/review/triage.md" "$T/triage.before"
out=$("$S/review.sh" low "$LC"); check_line "low: no low row" "low: no low row of a review round without a decision"
cmp -s "$LC/review/triage.md" "$T/triage.before" && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: low: a call with no low row changes triage.md"; }
printf "$low_head" | sed 's/(round 1, full)/(round 1, outside)/' > "$LC/review/triage.md"
printf '| 1 | a.sh:1 (a) | review-pr errors | x | low | patch |  | a.sh:1 | y |\n| 2 | a.sh:2 (b) | review-pr errors | x | low | plan |  | a.sh:2 | y |\n| 3 | a.sh:3 (c) | code-review xhigh | x | low | defer |  | a.sh:3 |  |\n| 4 | a.sh:4 (d) | code-review xhigh | x | low | intent |  | a.sh:4 |  |\n' >> "$LC/review/triage.md"
out=$("$S/review.sh" low "$LC"); check "low: an outside patch row is fix now" "r1 #1 [fix now] low, patch"
check "low: an outside plan row is fix now" "r1 #2 [fix now] low, plan"
check "low: an outside defer row is later" "r1 #3 [later] low, defer"
check "low: an outside intent row is for the agent" "to decide: r1 #4 [no decision] low, intent"
printf "$low_head"'| 1 | a.sh:1 (a) | simplicity | x | low | intent |  | a.sh:1 |  |\n' > "$LC/review/triage.md"
cp "$LC/review/triage.md" "$T/triage.before"
out=$("$S/review.sh" low "$LC"); check "low: only an intent row is for the agent" "to decide: r1 #1 [no decision] low, intent"
check_not "low: an intent row is a low row" "low: no low row"
cmp -s "$LC/review/triage.md" "$T/triage.before" && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: low: a call with only an intent row changes triage.md"; }
printf "$low_head"'| 1 | a.sh:1 (a) | simplicity | x | low | patch |  | a.sh:1 | y |\n| 2 | a.sh:2 (b) | simplicity | x | low | patch |  | a.sh:2 | y |\n' > "$LC/review/triage.md"
"$S/review.sh" low "$LC" >/dev/null
out=$("$S/resolve.sh" "$L"); check "low: only low rows leave nothing to ask" "review: 2 finding(s) decided fix now and not fixed yet, 0 kept finding(s) without a decision"
out=$("$S/review.sh" low "$T/low/context/none"); check_line "low: no triage.md" "low: no review/triage.md"
printf "$low_head" | sed 's/(round 1, full)/(round 1, delta)/' > "$LC/review/triage.md"
printf '| 1 | a.sh:1 (a) | simplicity | x | low | patch |  | a.sh:1 | y |\n| 2 | a.sh:2 (b) | simplicity | x | low? | patch |  | a.sh:2 | y |\n' >> "$LC/review/triage.md"
out=$("$S/review.sh" low "$LC"); check "low: a row of a delta round" "r1 #1 [fix now] low, patch"
check_not "low: the verdict must be exactly low" "r1 #2"
printf "$low_head"'| 1 | a.sh:1 (a) | simplicity | x | low | patch |  | a.sh:1 | y |\n| 2 | a.sh:2 (b) | edge cases | x | high | patch |  | a.sh:2 | y |\n' > "$LC/review/triage.md"
out=$("$S/resolve.sh" "$L"); check "low: the counts before the call" "review: 0 finding(s) decided fix now and not fixed yet, 2 kept finding(s) without a decision"
"$S/review.sh" low "$LC" >/dev/null
out=$("$S/resolve.sh" "$L"); check "low: the call keeps the sum of the counts" "review: 1 finding(s) decided fix now and not fixed yet, 1 kept finding(s) without a decision"
"$S/review.sh" decide "$LC" "fixed 2026-11-23 abc1234" r1 1 >/dev/null
out=$("$S/resolve.sh" "$L"); check "low: the fix lowers the sum by one" "review: 0 finding(s) decided fix now and not fixed yet, 1 kept finding(s) without a decision"

# review.sh history: the earlier findings on the functions of a finding, and the number of their patches
H="$T/history" HC="$T/history/context/T-21"
mkdir -p "$HC/review"
printf '# T-21: history\n\n- **Kind**: feature\n- **Branch**: T-21\n' > "$HC/task.md"
printf '# Spec: x\n**Status**: checked 2026-12-01\n' > "$HC/spec.md"
echo '# Plan' > "$HC/plan.md"
printf '# Tasks\n\n## Phase 1: R1 fare\n\n- [X] T001 [R1] test\n' > "$HC/tasks.md"
: > "$HC/review/ROOT.diff"
round_head() { printf '\n## 2026-12-0%s 10:00 (round %s, %s)\n\n| # | file:line (symbol) | reviewer | claim | verdict | route | decision | evidence | fix |\n|---|---|---|---|---|---|---|---|---|\n' "$1" "$1" "$2"; }
{
  echo '# Review triage'
  round_head 1 full
  cat <<'EOF'
| 1 | api/rates.py:4 (`fare`) | sweep | the toll at the start is not counted | medium | plan | fixed 2026-12-01 aaa1111 | api/rates.py:4 | count it |
| 2 | api/rates.py:9 (Rates.get) | edge cases | an empty key \| a blank key is read | medium | patch | fixed 2026-12-01 bbb2222 | api/rates.py:9 | reject it |
| 3 | api/rates.py:12 (Tolls.get) | edge cases | a toll key is not checked | medium | patch | fixed 2026-12-01 ccc3333 | api/rates.py:12 | check it |
| 4 | api/tolls.py:3 (fare) | edge cases | the toll file rounds down | medium | patch | fixed 2026-12-01 ddd4444 | api/tolls.py:3 | round up |
| 5 | api/rates.py:5 (fare) | simplicity | a name is not clear | low | patch | fixed 2026-12-01 eee5555 | api/rates.py:5 | rename it |
EOF
  round_head 2 delta
  cat <<'EOF'
| 1 | api/rates.py:6 (`fare`, `into_zone`) | edge cases | a ride with only an end zone pays two tolls | medium | plan | fixed 2026-12-02 abc2222 | after fix r1 #1 | one toll |
| 2 | api/rates.py:7 (fare) | sweep | the short branch pays two tolls | high | patch | fixed 2026-12-02 abc2222 | after fix r1 #1 | one toll |
| 3 | api/rates.py:14 (get) | verification gaps | no test reads the default | medium | patch | fixed 2026-12-02 | api/rates.py:14 | add it |
EOF
  round_head 3 delta
  echo '| 1 | api/rates.py:6 (`fare`, `into_zone`) | sweep | a ride with only a start zone pays two tolls | medium | plan | fix now | after fix r2 #1 | one toll |'
} > "$HC/review/triage.md"
out=$("$S/review.sh" history "$HC" - r3 1)
check_line "history: a fixed finding of an earlier round" 'r1 #1 [fixed 2026-12-01 aaa1111] medium, plan: api/rates.py:4 (`fare`): the toll at the start is not counted'
check_line "history: patches, two findings with one commit count as one" 'patches: api/rates.py (fare): 2 (aaa1111, abc2222)'
check_line "history: each name of the place has its own number" 'patches: api/rates.py (into_zone): 1 (abc2222)'
check "history: a low finding is in the list" 'r1 #5 [fixed 2026-12-01 eee5555] low, patch'
check_not "history: the same name in a different file" 'the toll file rounds down'
check_not "history: a different function of the file" 'Rates.get'
check_not "history: the finding in work" 'a ride with only a start zone'
out=$("$S/review.sh" history "$HC" - r3 1 | grep '^patches:'); check_not "history: patches, a low fix does not count" 'eee5555'
{
  round_head 4 delta
  cat <<'EOF'
| 1 | api/rates.py:6 (fare) | edge cases | the toll from the start zone is 0 | medium | plan | fixed 2026-12-04 fed4444 | after fix r3 #1 | count it |
| 2 | api/rates.py:6 (fare, the comment at :5) | edge cases | a ride with no zone before it pays 0 | low | drop |  | Dropped: such a ride is rare | |
| 3 | api/rates.py:7 (fare) | sweep | the night toll is not in the sum | medium | defer | later | the night toll is older than this change | |
| 4 | api/rates.py:7 (fare) | sweep | the name of the zone is cut | low | defer | later | the cut is in the print code | |
| 5 | api/rates.py:7 (fare) | simplicity | the zone is a string | low | intent | leave | the zone is an open question | |
| 6 | api/rates.py:7 (fare) | simplicity | the toll has no unit | low | intent | leave | the unit is in the name of the field | |
| 7 | api/rates.py:8, tolls.py:5 (merge) | sweep | the two merges differ | medium | patch | leave | one is for the old file | |
| 8 | api/rates.py:4 (`fare`) | edge cases | the toll at the start is not counted | medium | plan | fixed 2026-12-04 | carried: api/rates.py:4 | count it |
| 9 | api/rates.py:7 (fare) | sweep | the toll can be negative | maybe-false (medium if true) | defer |  | no caller gives a negative toll | |
| 10 | api/rates.py:20 (close) | sweep | the file closes two times | high | patch | fixed 2026-12-04 1234abc | api/rates.py:20 | close it one time |
| 11 | api/rates.py:20 (close) | edge cases | the lock stays | medium | patch | fix now | the open close row | free it |
| 12 | api/rates.py:21 (reclose) | sweep | a second call fails | medium | patch | fixed 2026-12-04 2345abc | api/rates.py:21 | ignore it |
| 13 | api/old_rates.py:20 (close) | sweep | the old file stays open | medium | patch | fixed 2026-12-04 3456abc | api/old_rates.py:20 | close it |
| 14 | api/rates.py:8 (merge) | sweep | the merge keeps a double toll | medium | patch | fixed 2026-12-04 5678abc | api/rates.py:8 | drop it |
| 15 | api/rates.py:40 (open_file and read_file; parse + dump) | sweep | an empty file fails | medium | patch | fixed 2026-12-04 4567abc | api/rates.py:40 | accept it |
| 16 | api/rates.py:50 (round_up) | sweep | a half cent is lost | medium | patch | fixed 2026-12-04, no commit: the task folder is in no repo | api/rates.py:50 | keep it |
| 17 | api/rates.py:51 (round_up) | sweep | a negative toll rounds down | medium | patch | fixed 2026-12-04, no commit: the task folder is in no repo | api/rates.py:51 | round it up |
| 18 | api/rates.py:52 (round_up) | sweep | a big toll loses its cents | maybe-false (medium if true) | patch | fixed 2026-12-04 6789abc | api/rates.py:52 | keep them |
| 19 | api/rates.py:53 (round_up) | sweep | the round is to a cent or to ten cents | medium | intent |  | the open round question | ask |
| 20 | api/rates.py:54 (round_up) | sweep | the old tolls are not round | medium | defer |  | the open old tolls | |
EOF
  round_head 7 'pr 12'
  cat <<'EOF'
| 1 | api/rates.py:6 (fare) | ann | a ride with no zone before it is free | high | plan | fix now | §1. api/rates.py:6 | A: count it |
| 2 | api/rates.py:9 (the key check) | ann | a blank key is read | medium | patch | fix now | §2. api/rates.py:9 | A: reject it |
| 3 | api/tolls.py:5 (merge) | ann | the merge drops a toll | medium | patch | fix now | §3. api/tolls.py:5 | A: keep it |
| 4 | api/rates.py:30 (load) | ann | the file is read two times | medium | patch | fix now | §4. api/rates.py:30 | A: one time |
| 5 | pr 12 | ann | the toll is not in the docs | medium | patch | fix now | §5. | A: add it |
| 6 | api/rates.py:7 (fare) | ann | the short branch is free too | high | patch |  | §6. api/rates.py:7 | A: count it |
| 7 | pr 12 (fare) | ann | the fare has no test | medium | patch | fix now | §7. | A: add it |
EOF
} >> "$HC/review/triage.md"
printf '# Log: T-21\n\n- 2026-12-04 11:00 note: no question: r4 #4 low defer: later — route defer, the review step wrote it to deferred.md\n- 2026-12-04 11:01 note: no question: r4 #6 low intent: leave — the field name has the unit\n' > "$HC/log.md"
"$S/review.sh" decide "$HC" "fixed 2026-12-03 0123abc" r3 1 >/dev/null
out=$("$S/review.sh" history "$HC" - r7 1)
check_line "history: a dropped finding" 'r4 #2 [no decision] low, drop: api/rates.py:6 (fare, the comment at :5): a ride with no zone before it pays 0'
check_line "history: the reason of a dropped finding" '  reason: Dropped: such a ride is rare'
check_line "history: the reason of a finding that was left" '  reason: the zone is an open question'
check_not "history: a fixed finding has no reason line" '  reason: after fix r3 #1'
check_line "history: patches, a carried copy with no commit does not count" 'patches: api/rates.py (fare): 4 (aaa1111, abc2222, 0123abc, fed4444)'
check_line "history: a carried copy is a line with its mark" 'r4 #8 [fixed 2026-12-04] medium, plan: api/rates.py:4 (`fare`): the toll at the start is not counted (carried)'
check_line "history: the reason of a maybe-false finding with no decision" '  reason: no caller gives a negative toll'
check "history: a different open finding is in the list" 'r7 #6 [no decision] high, patch'
check_not "history: an open finding is not rejected" '  reason: §6.'
out=$("$S/review.sh" history "$HC" - r7 1 6)
check_line "history: two findings in work, an open finding is no patch" 'patches: api/rates.py (fare): 4 (aaa1111, abc2222, 0123abc, fed4444)'
check_not "history: two findings in work, the second is not in the list" 'the short branch is free too'
out=$("$S/review.sh" history "$HC" - r7 1 | grep -A 2 '^r4 #3 ')
check "put off: the user put a medium row off" '  put off or left by an answer: ask before a fix closes it'
out=$("$S/review.sh" history "$HC" - r7 1 | grep -A 2 '^r4 #4 ')
check_line "put off: auto mode put a low row off" '  decided by auto mode: route defer, the review step wrote it to deferred.md'
out=$("$S/review.sh" history "$HC" - r7 1 | grep -A 2 '^r4 #5 ')
check_line "put off: the user left a low row" '  put off or left by an answer: ask before a fix closes it'
out=$("$S/review.sh" history "$HC" - r7 1 | grep -A 2 '^r4 #6 ')
check_line "put off: auto mode left a low row" '  decided by auto mode: the field name has the unit'
cp "$HC/log.md" "$HC/log.before"
printf -- '- 2026-12-04 11:02 note: no question: r4 #6 low intent: did not hold — TestUnit\n' >> "$HC/log.md"
out=$("$S/review.sh" history "$HC" - r7 1 | grep -A 2 '^r4 #6 ')
check_line "put off: an old note of auto mode does not count after a newer one" '  put off or left by an answer: ask before a fix closes it'
printf -- '- 2026-12-04 11:03 note: no question: r4 #6 low intent: leave — the unit is in the docs\n' >> "$HC/log.md"
out=$("$S/review.sh" history "$HC" - r7 1 | grep -A 2 '^r4 #6 ')
check_line "put off: the last note of auto mode counts" '  decided by auto mode: the unit is in the docs'
mv "$HC/log.before" "$HC/log.md"
"$S/review.sh" decide "$HC" leave r4 4 >/dev/null
out=$("$S/review.sh" history "$HC" - r7 1 | grep -A 2 '^r4 #4 ')
check_line "put off: an answer changed the decision of auto mode" '  put off or left by an answer: ask before a fix closes it'
out=$("$S/review.sh" history "$HC" - r7 1 | grep -A 2 '^r4 #2 ')
check_line "put off: a dropped finding, its reason" '  reason: Dropped: such a ride is rare'
check_not "put off: a dropped finding needs no question" 'ask before a fix closes it'
out=$("$S/review.sh" history "$HC" - r7 2)
check_line "history: a place with no function name" 'history: r7 #2: no function name in the place: api/rates.py:9 (the key check)'
check_line "history: how to give the name" 'history: give the place with its function, a method as Store.Get: review.sh history <ctx> "<file>:<line> (<name>, <name>)" r<round> <#>'
check_not "history: no number with no name" 'patches:'
out=$("$S/review.sh" history "$HC" - r7 2 1)
check "history: two findings in work, the place with no function name" 'history: r7 #2: no function name'
check_line "history: two findings in work, the readable place keeps its history" 'patches: api/rates.py (fare): 4 (aaa1111, abc2222, 0123abc, fed4444)'
out=$("$S/review.sh" history "$HC" "api/rates.py:9 (Rates.get)" r7 2)
check_not "history: the name given" 'no function name in the place'
check_line "history: a claim with a pipe" 'r1 #2 [fixed 2026-12-01 bbb2222] medium, patch: api/rates.py:9 (Rates.get): an empty key | a blank key is read'
check "history: get is Rates.get" 'r2 #3 [fixed 2026-12-02] medium, patch: api/rates.py:14 (get)'
check_not "history: Tolls.get is not Rates.get" 'a toll key is not checked'
check_line "history: patches, a fix with no commit counts as one" 'patches: api/rates.py (Rates.get): 2 (bbb2222, r2 #3 with no commit)'
out=$("$S/review.sh" history "$HC" - r7 3)
check "history: a place with two files, the second file" 'r4 #7 [leave] medium, patch'
check_not "history: a finding with no readable name on a different file" 'no readable function name'
out=$("$S/review.sh" history "$HC" "api/rates.py:8 (merge)" r7 5)
check "history: a place with two files, the first file" 'r4 #7 [leave] medium, patch'
out=$("$S/review.sh" history "$HC" "api/rates.py:8, tolls.py:5 (merge)" r7 5)
check "history: a finding in work with two files, the first file" 'the merge keeps a double toll'
check "history: a finding in work with two files, the second file" 'the merge drops a toll'
out=$("$S/review.sh" history "$HC" "rates.py:20 (close)" r7 5)
check_line "history: patches, a high fix counts, an open finding does not" 'patches: rates.py (close): 1 (1234abc)'
check "history: a finding that is fix now is in the list" 'r4 #11 [fix now] medium, patch'
check_not "history: a finding that is fix now is not rejected" '  reason: the open close row'
check_not "history: a function name that ends with the name" 'a second call fails'
check_not "history: a file name that ends with the file name" 'the old file stays open'
out=$("$S/review.sh" history "$HC" "api/rates.py:40 (read_file, parse, dump)" r7 5)
check_line "history: a name after the word and" 'patches: api/rates.py (read_file): 1 (4567abc)'
check_line "history: a name after a semicolon" 'patches: api/rates.py (parse): 1 (4567abc)'
check_line "history: a name after a plus" 'patches: api/rates.py (dump): 1 (4567abc)'
out=$("$S/review.sh" history "$HC" "api/rates.py:50 (round_up)" r7 5)
check_line "history: patches, words in place of the commit, and a maybe-false fix is no patch" 'patches: api/rates.py (round_up): 2 (r4 #16 with no commit, r4 #17 with no commit)'
check "history: an open intent finding is in the list" 'r4 #19 [no decision] medium, intent'
check_not "history: an open intent finding is not rejected" '  reason: the open round question'
check "history: an open defer finding is in the list" 'r4 #20 [no decision] medium, defer'
check_not "history: an open defer finding is not rejected" '  reason: the open old tolls'
out=$("$S/review.sh" history "$HC" "api/rates.py:9 ((*Rates).get)" r7 2)
check "history: a name that it cannot read, the form of a method" 'a method as Store.Get'
out=$("$S/review.sh" history "$HC" - r7 5)
check_line "history: a general comment has no function name" 'history: r7 #5: no function name in the place: pr 12'
out=$("$S/review.sh" history "$HC" "load" r7 5); check "history: a name with no brackets" 'history: r7 #5: no function name in the place: load'
out=$("$S/review.sh" history "$HC" - r7 7); check_line "history: a function name with no file" 'history: r7 #7: no file:line in the place: pr 12 (fare)'
out=$("$S/review.sh" history "$HC" - r7 4)
check_line "history: no other finding" 'history: no other finding on this function'
check_line "history: no patch" 'patches: api/rates.py (load): 0'
check_line "history: a finding on the file with no readable name is named" 'history: no readable function name, same file: r7 #2'
out=$("$S/review.sh" history "$HC" - r9 1); check_line "history: no such row" 'history: no row r9 #1 in review/triage.md'
out=$("$S/review.sh" rows "$HC" r9 1); check_line "rows: no such row" 'rows: no row r9 #1 in review/triage.md'
out=$("$S/review.sh" decide "$HC" leave r9 1); check_line "decide: no such row" 'decide: no row r9 #1 in review/triage.md'
out=$("$S/review.sh" fixcell "$HC" "a way" r9 1); check_line "fixcell: no such row" 'fixcell: no row r9 #1 in review/triage.md'
out=$("$S/review.sh" history "$HC" -); check "history: no row given" 'usage: review.sh history'
out=$("$S/review.sh" history "$T/none" - r1 1); check_line "history: no triage.md" 'history: no review/triage.md'
out=$("$S/review.sh"); check "history: the usage line" 'history <ctx> <place|-> r<round> <#>...'
before=$("$S/resolve.sh" "$H" | grep '^review:'); "$S/review.sh" decide "$HC" "fixed 2026-12-07 9876fed" r4 2 >/dev/null
out=$("$S/resolve.sh" "$H" | grep '^review:'); check_line "a dropped row that is fixed keeps the count" "$before"
{ echo '# Review triage'; round_head 1 full
  for i in $(seq 1 28); do echo "| $i | api/rates.py:$i (fare) | sweep | claim $i $(printf 'word %.0s' $(seq 1 60))end $i | medium | patch | $([ "$i" = 28 ] && echo 'fix now' || echo leave) | reason $(printf 'word %.0s' $(seq 1 60))stop $i | |"; done
} > "$HC/review/triage.md"
out=$("$S/review.sh" history "$HC" - r1 28 | grep -c 'word end'); check_line "history: 27 findings, whole" 27
out=$("$S/review.sh" history "$HC" - r1 28 | grep -c 'word stop'); check_line "history: 27 reasons, whole" 27
{ echo '# Review triage'; round_head 1 full
  cat <<'EOF'
| 1 | rates.py:5 (the key check) | sweep | a blank key is read | medium | patch | later | rates.py:5 | |
| 2 | api/tolls.py:3 (the sum) | sweep | the sum rounds down | medium | patch | later | api/tolls.py:3 | |
| 3 | api/rates.py:7 (fare) | sweep | the toll is 0 | medium | patch | fix now | api/rates.py:7 | |
| 4 | api/rates.py:8 (mode day, a ride that is closed) | sweep | a closed ride pays | high | patch | fixed 2026-12-01 aaa1111 | api/rates.py:8 | |
EOF
} > "$HC/review/triage.md"
out=$("$S/review.sh" history "$HC" - r1 3)
check_line "history: two findings with no readable name, in one line" 'history: no readable function name, same file: r1 #1, r1 #4'
{ echo '# Review triage'; round_head 1 full
  cat <<'EOF'
| 1 | api/rates.py:4 (fare) | sweep | the toll is not counted | medium | patch | fixed 2026-12-01 aaa1111 | api/rates.py:4 | |
| 2 | api/tolls.py:3 (fare) | sweep | the toll file rounds down | medium | patch | fixed 2026-12-01 bbb2222 | api/tolls.py:3 | |
EOF
  round_head 2 delta
  cat <<'EOF'
| 1 | api/rates.py:4 (fare) | sweep | the toll is not counted | medium | patch | fix now | carried: api/rates.py:4 | |
| 2 | api/rates.py:7 (fare) | sweep | the toll is 0 | medium | patch | fix now | api/rates.py:7 | |
| 3 | api/rates.py:20 (load) | sweep | the file is read two times | medium | patch | leave | carried from the task T-20, r1 #4 | |
| 4 | api/rates.py:21 (load) | sweep | the file stays open | medium | patch | fix now | api/rates.py:21 | |
| 5 | api/tolls.py:5 (fare) | sweep | the toll file is empty | medium | patch | fix now | api/tolls.py:5 | |
EOF
} > "$HC/review/triage.md"
out=$("$S/review.sh" history "$HC" - r2 2)
check_line "history: a first row has no carried mark" 'r1 #1 [fixed 2026-12-01 aaa1111] medium, patch: api/rates.py:4 (fare): the toll is not counted'
check_line "history: a carried copy that is open again" 'r2 #1 [fix now] medium, patch: api/rates.py:4 (fare): the toll is not counted (carried)'
check_line "history: patches, an open carried copy is no patch" 'patches: api/rates.py (fare): 1 (aaa1111)'
out=$("$S/review.sh" history "$HC" - r2 4)
check_line "history: a carried copy with no first row in the file" 'r2 #3 [leave] medium, patch: api/rates.py:20 (load): the file is read two times (carried)'
check_line "history: the reason of a carried copy" '  reason: carried from the task T-20, r1 #4'
check_line "history: a carried copy that was left" '  put off or left by an answer: ask before a fix closes it'
check_not "history: a carried copy is a different finding" 'no other finding on this function'
out=$("$S/review.sh" history "$HC" - r2 2 5)
check_line "history: patches, one name in two files, the first file" 'patches: api/rates.py (fare): 1 (aaa1111)'
check_line "history: patches, one name in two files, the second file" 'patches: api/tolls.py (fare): 1 (bbb2222)'
out=$("$S/review.sh" history "$HC" "api/rates.py:4, api/tolls.py:3 (fare)" r2 2 | grep '^patches:')
check_line "history: patches, a place with two files, the first file" 'patches: api/rates.py (fare): 1 (aaa1111)'
check_line "history: patches, a place with two files, the second file" 'patches: api/tolls.py (fare): 1 (bbb2222)'
out=$("$S/review.sh" history "$HC" "api/rates.py:4, api/rates.py:7 (fare)" r2 2 | grep -c '^patches:'); check_line "history: patches, two lines of one file are one function" 1
{ echo '# Review triage'; round_head 1 full
  cat <<'EOF'
| 1 | app/(shop)/page.tsx:5 (load_page) | sweep | the shop page is empty | medium | patch | fixed 2026-12-01 aaa1111 | app/(shop)/page.tsx:5 | |
| 2 | app/(admin)/page.tsx:9 (load_page) | sweep | the admin page is empty | medium | patch | fix now | app/(admin)/page.tsx:9 | |
| 3 | app/(shop)/page.tsx:7 (load_page) | sweep | the shop page is slow | medium | patch | fix now | app/(shop)/page.tsx:7 | |
| 4 | app/b/list(old).ts:5 (go) | sweep | the old list is empty | medium | patch | fixed 2026-12-01 bbb2222 | app/b/list(old).ts:5 | |
| 5 | app/b/cart(new).ts:5 (go) | sweep | the new cart is empty | medium | patch | fix now | app/b/cart(new).ts:5 | |
| 6 | app/feed/(.)photo/page.tsx:5 (load) | sweep | the photo in the feed is empty | medium | patch | fixed 2026-12-01 ccc3333 | app/feed/(.)photo/page.tsx:5 | |
| 7 | app/photo/page.tsx:5 (load) | sweep | the photo page is empty | medium | patch | fix now | app/photo/page.tsx:5 | |
| 8 | app/feed/(..)(..)photo/page.tsx:5 (load) | sweep | the photo above the feed is empty | medium | patch | fixed 2026-12-01 ddd4444 | app/feed/(..)(..)photo/page.tsx:5 | |
EOF
} > "$HC/review/triage.md"
out=$("$S/review.sh" history "$HC" - r1 2)
check_not "history: one name in two folders with brackets" 'the shop page is empty'
check_line "history: patches, a path with brackets" 'patches: app/(admin)/page.tsx (load_page): 0'
out=$("$S/review.sh" history "$HC" - r1 3)
check_line "history: patches, a path with brackets, the same file" 'patches: app/(shop)/page.tsx (load_page): 1 (aaa1111)'
out=$("$S/review.sh" history "$HC" - r1 5)
check_line "history: patches, a file name with brackets" 'patches: app/b/cart(new).ts (go): 0'
out=$("$S/review.sh" history "$HC" - r1 7)
check_line "history: patches, a folder name that starts with brackets" 'patches: app/photo/page.tsx (load): 0'
out=$("$S/review.sh" history "$HC" "app/feed/(..)(..)photo/page.tsx:9 (load)" r1 7)
check_line "history: patches, a folder name with two brackets, the same file" 'patches: app/feed/(..)(..)photo/page.tsx (load): 1 (ddd4444)'

# step.sh asks: a step waits for the user's answers; the State block shows the wait, and next: is that step
KW="$T/asks" K="$T/asks/context/T-10"
mkdir -p "$K/review"
printf '# T-10: asks\n\n- **Kind**: feature\n- **Branch**: T-10\n' > "$K/task.md"
printf '# Spec: x\n**Status**: checked 2026-11-23\n' > "$K/spec.md"
echo '# Plan' > "$K/plan.md"
printf '# Tasks\n\n## Phase 1: R1 asks\n\n- [X] T001 [R1] test\n' > "$K/tasks.md"
: > "$K/review/ROOT.diff"
printf '# Review triage\n\n## 2026-11-23 10:00 (round 1, full)\n' > "$K/review/triage.md"
echo '# T-10: record' > "$K/record.md"
out=$("$S/resolve.sh" "$KW"); check_line "asks: the fixture is at pr" "next: pr"
"$S/step.sh" started "$K" record >/dev/null
"$S/step.sh" asks "$K" record >/dev/null
[ "$(grep -c ' asks: record$' "$K/log.md")" = 1 ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: asks: one asks line in the log"; sed 's/^/    | /' "$K/log.md"; }
out=$("$S/resolve.sh" "$KW"); check "asks: the wait line" "asks: record waits for the user's answers: context/T-10/questions.md (asked at "
check_not "asks: no interrupted line" "interrupted:"
check_line "asks: next is the waiting step" "next: record"
out=$(cat "$K/state.md"); check "asks: state.md shows the wait" "asks: record waits for the user's answers"
out=$("$S/step.sh" asks "$K" nonsense 2>&1); check "asks: not a step" "not a step: nonsense"
"$S/step.sh" note "$K" "a note" >/dev/null
out=$("$S/resolve.sh" "$KW"); check "asks: a note keeps the wait" "asks: record waits"
"$S/step.sh" next "$K" plan "the user: plan again" >/dev/null
out=$("$S/resolve.sh" "$KW"); check "asks: a next line keeps the wait" "asks: record waits"
check "asks: a redirect still wins" "redirect: next is plan, not record: the user: plan again"
check_line "asks: next after the redirect" "next: plan"
sed -i.bak '/ next: plan — /d' "$K/log.md" && rm -f "$K/log.md.bak"
"$S/step.sh" skip "$K" review "the user: no more review" >/dev/null
out=$("$S/resolve.sh" "$KW"); check "asks: a skip line keeps the wait" "asks: record waits"
sed -i.bak '/ skip: review — /d' "$K/log.md" && rm -f "$K/log.md.bak"
"$S/step.sh" skip "$K" record "the user: no record" >/dev/null
out=$("$S/resolve.sh" "$KW"); check_not "asks: a skip of the waiting step clears the wait" "waits for the user's answers"
check_line "asks: next after a skip of the waiting step" "next: pr"
"$S/step.sh" asks "$K" review >/dev/null
"$S/step.sh" skip "$K" "review full" "the user: no closing pass" >/dev/null
out=$("$S/resolve.sh" "$KW"); check_not "asks: a skip of review full clears a waiting review" "waits for the user's answers"
sed -i.bak '/ skip: record — /d; / skip: review full — /d' "$K/log.md" && rm -f "$K/log.md.bak"
"$S/step.sh" started "$K" record >/dev/null
out=$("$S/resolve.sh" "$KW"); check_not "asks: started clears the wait" "waits for the user's answers"
"$S/step.sh" asks "$K" record >/dev/null
out=$("$S/resolve.sh" "$KW"); check "asks: a new wait after started" "asks: record waits"
"$S/step.sh" done "$K" record "recorded" >/dev/null
out=$("$S/resolve.sh" "$KW"); check_not "asks: done clears the wait" "waits for the user's answers"
"$S/step.sh" asks "$K" record >/dev/null
out=$("$S/resolve.sh" "$KW"); check "asks: a new wait after done" "asks: record waits"
"$S/step.sh" started "$K" fix >/dev/null
out=$("$S/resolve.sh" "$KW"); check_not "asks: started of another step clears the wait" "waits for the user's answers"
printf 'auto: true\nplan: opus high\nbuild: opus high\nreview: opus xhigh\nfix: opus high\nrecord: opus medium\nreview_rounds: 4\n' > "$K/options"
for s in plan fix record; do
  "$S/step.sh" asks "$K" "$s" >/dev/null
  out=$("$S/resolve.sh" "$KW"); check_line "asks: auto, a waiting $s is next" "next: $s"
  check_not "asks: auto, a waiting $s does not stop" "auto: stop:"
  check "asks: auto, a waiting $s keeps auto on" "auto: on ("
done
"$S/step.sh" asks "$K" proof >/dev/null
out=$("$S/resolve.sh" "$KW"); check_line "asks: auto, a waiting proof is next" "next: proof"
check "asks: auto, proof runs by hand" "auto: stop: proof runs by hand; auto mode runs plan, build, review, fix, outside, finish and record"

# a task of an earlier version: record.md and a PR, no finish line; it keeps its step, and a new record gives pr again
OT="$T/old" OTC="$T/old/context/T-16"
mkdir -p "$OTC/review"
printf '# T-16: old\n\n- **Kind**: feature\n- **Branch**: T-16\n' > "$OTC/task.md"
printf '# Spec: x\n**Status**: checked 2026-11-23\n' > "$OTC/spec.md"
echo '# Plan' > "$OTC/plan.md"
printf '# Tasks\n\n## Phase 1: R1 old\n\n- [X] T001 [R1] test\n' > "$OTC/tasks.md"
: > "$OTC/review/ROOT.diff"
printf '# Review triage\n\n## 2026-11-23 10:00 (round 1, full)\n' > "$OTC/review/triage.md"
echo '# T-16: record' > "$OTC/record.md"
sed 's/^- \*\*Branch.*/&\
- **Plugins**: pr-review-toolkit: no (2026-12-22)/' "$OTC/task.md" > "$OTC/task.new" && mv "$OTC/task.new" "$OTC/task.md"
out=$("$S/resolve.sh" "$OT"); check_line "a kept no" "plugins: pr-review-toolkit: no (2026-12-22)"
"$S/step.sh" done "$OTC" pr "created #3 https://example.test/pr/3" >/dev/null
out=$("$S/resolve.sh" "$OT"); check_line "old task: no finish line, next" "next: comments"
"$S/step.sh" done "$OTC" record "updated" >/dev/null
out=$("$S/resolve.sh" "$OT"); check_line "pr after a new record" "next: pr"
"$S/step.sh" done "$OTC" pr "updated #3 https://example.test/pr/3" >/dev/null
out=$("$S/resolve.sh" "$OT"); check_line "comments after the update" "next: comments"
out=$("$S/step.sh" started "$OTC" pr-check 2>&1); check_not "pr-check is a step" "not a step"
"$S/step.sh" done "$OTC" pr-check "the CI passed" >/dev/null
out=$("$S/resolve.sh" "$OT"); check_line "pr-check keeps next" "next: comments"
"$S/step.sh" done "$OTC" record "updated again" >/dev/null
"$S/step.sh" done "$OTC" pr "not updated: the user said not now — #3 https://example.test/pr/3" >/dev/null
out=$("$S/resolve.sh" "$OT"); check_line "comments after not now to the update" "next: comments"
out=$("$S/step.sh" started "$OTC" proof 2>&1); check_not "proof is a step" "not a step"
out=$("$S/resolve.sh" "$OT"); check "proof started and not done" "interrupted: proof was started"
"$S/step.sh" done "$OTC" proof "passed: proofs/2026-12-21_15-30-05/summary.md" >/dev/null
out=$("$S/resolve.sh" "$OT"); check_line "proof keeps next" "next: comments"
"$S/step.sh" asks "$OTC" proof >/dev/null
out=$("$S/resolve.sh" "$OT"); check_line "proof: a waiting proof is next" "next: proof"
out=$("$S/preview.sh" "$OT" T-16)
check "preview: the proof row" "proof: only on the user's words, after a build phase"
check_line "preview: proof stops for one question" "stops for you: one question before a run"
"$S/step.sh" done "$OTC" proof "not run: the user said no" >/dev/null
out=$("$S/resolve.sh" "$OT"); check_line "proof: done clears the wait" "next: comments"
out=$(cat "$OTC/state.md"); check "state: a proof row after a proof" "| proof | done |"

# a PR that only the fetched threads name: a record after its comments round gives pr, so pr pushes the new commits
OT3="$T/old3" OT3C="$T/old3/context/T-18"
mkdir -p "$OT3C/review"
printf '# T-18: threads\n\n- **Kind**: feature\n- **Branch**: T-18\n' > "$OT3C/task.md"
printf '# Spec: x\n**Status**: checked 2026-11-23\n' > "$OT3C/spec.md"
echo '# Plan' > "$OT3C/plan.md"
printf '# Tasks\n\n## Phase 1: R1 threads\n\n- [X] T001 [R1] test\n' > "$OT3C/tasks.md"
: > "$OT3C/review/ROOT.diff"
printf '# Review triage\n\n## 2026-11-23 10:00 (round 1, full)\n' > "$OT3C/review/triage.md"
echo '# T-18: record' > "$OT3C/record.md"
out=$("$S/resolve.sh" "$OT3"); check_line "another task: its state" "task=T-18"; check_not "another task keeps no answer" "plugins:"
"$S/step.sh" done "$OT3C" record "recorded" >/dev/null
: > "$OT3C/review/pr-12.threads.md"
"$S/step.sh" done "$OT3C" comments "round 2: pr 12" >/dev/null
out=$("$S/resolve.sh" "$OT3"); check_line "threads: comments before a new record" "next: comments"
"$S/step.sh" done "$OT3C" record "updated" >/dev/null
out=$("$S/resolve.sh" "$OT3"); check_line "threads: pr after a record after comments" "next: pr"
"$S/step.sh" done "$OT3C" pr "updated #12 https://example.test/pr/12" >/dev/null
out=$("$S/resolve.sh" "$OT3"); check_line "threads: comments after the update" "next: comments"

# a failed check of finish is a row under a finish heading: fix takes it, and the heading is no review round
OT2W="$T/old2" OT2C="$T/old2/context/T-17"
mkdir -p "$OT2C/review"
printf '# T-17: finish row\n\n- **Kind**: feature\n- **Branch**: T-17\n' > "$OT2C/task.md"
printf '# Spec: x\n**Status**: checked 2026-11-23\n' > "$OT2C/spec.md"
echo '# Plan' > "$OT2C/plan.md"
printf '# Tasks\n\n## Phase 1: R1 finish row\n\n- [X] T001 [R1] test\n' > "$OT2C/tasks.md"
: > "$OT2C/review/ROOT.diff"
printf '# Review triage\n\n## 2026-12-12 10:00 (round 1, full)\n\n## 2026-12-12 11:00 (round 2, delta)\n\n## 2026-12-12 12:00 (round 3, finish)\n\n| # | file:line (symbol) | reviewer | claim | verdict | route | decision | evidence | fix |\n|---|---|---|---|---|---|---|---|---|\n| 1 | a.sh:1 (t) | finish check | the test fails after the rebase | high | patch | | bash t.sh: FAIL | fix t |\n' > "$OT2C/review/triage.md"
out=$("$S/resolve.sh" "$OT2W"); check_line "a finish row is to fix" "next: fix"
"$S/review.sh" decide "$OT2C" "fixed 2026-12-12 abc1234" r3 1 >/dev/null
out=$("$S/resolve.sh" "$OT2W"); check_line "a finish heading is no review round" "next: review full"
printf '\n## 2026-12-21 15:30 (round 4, proof)\n\n| # | file:line (symbol) | reviewer | claim | verdict | route | decision | evidence | fix |\n|---|---|---|---|---|---|---|---|---|\n| 1 | a.sh:1 (t) | proof run | R2 failed: the title stays | high | patch | | proofs/2026-12-21_15-30-05/summary.md: seen x | fix t |\n' >> "$OT2C/review/triage.md"
out=$("$S/resolve.sh" "$OT2W"); check_line "a proof row is to fix" "next: fix"
"$S/review.sh" decide "$OT2C" "leave" r4 1 >/dev/null
out=$("$S/resolve.sh" "$OT2W"); check_line "a proof heading is no review round" "next: review full"
printf '\n## 2026-12-21 16:30 (round 5, outside)\n\n| # | file:line (symbol) | reviewer | claim | verdict | route | decision | evidence | fix |\n|---|---|---|---|---|---|---|---|---|\n| 1 | a.sh:1 (t) | review-pr errors | the error is lost | high | patch | | a.sh:1 | fix t |\n' >> "$OT2C/review/triage.md"
out=$("$S/resolve.sh" "$OT2W"); check_line "an outside row is to fix" "next: fix"
"$S/review.sh" decide "$OT2C" "leave" r5 1 >/dev/null
out=$("$S/resolve.sh" "$OT2W"); check_line "an outside heading is no review round" "next: review full"

# the outside review: one time, after the last clean round and before finish; the user's words drop it and repeat it
OSW="$T/outside-state" OS="$T/outside-state/context/T-22"
mkdir -p "$OS/review"
printf '# T-22: outside\n\n- **Kind**: feature\n- **Branch**: T-22\n' > "$OS/task.md"
printf '# Spec: x\n**Status**: checked 2026-11-23\n' > "$OS/spec.md"
echo '# Plan' > "$OS/plan.md"
printf '# Tasks\n\n## Phase 1: R1 outside\n\n- [X] T001 [R1] test\n' > "$OS/tasks.md"
: > "$OS/review/ROOT.diff"
printf '# Review triage\n\n## 2026-12-22 10:00 (round 1, full)\n' > "$OS/review/triage.md"
drop_log() { sed -i.bak "/ $1/d" "$OS/log.md" && rm -f "$OS/log.md.bak"; }
out=$("$S/resolve.sh" "$OSW"); check_line "outside: after a clean round" "next: outside"
outside_options() { printf 'auto: true\nplan: opus high\nbuild: opus high\nreview: opus xhigh\nfix: opus high\nrecord: opus medium\nreview_rounds: 4\n' > "$OS/options"; }
outside_options
out=$("$S/resolve.sh" "$OSW"); check_line "outside: auto, next" "next: outside"
check_not "outside: auto does not stop" "auto: stop:"
check_not "outside: auto does not ask" "auto: ask:"
out=$("$S/preview.sh" "$OSW" T-22)
check_line "preview: run, the outside review has the values of review" "outside: opus xhigh (the values of review)"
check_line "preview: run from outside, finish" "finish: opus medium (the values of record)"
check_not "preview: run from outside, no review step" "review: opus xhigh"
sed -i.bak 's/^review_rounds: 4$/review_rounds: 0/' "$OS/options" && rm -f "$OS/options.bak"
out=$("$S/resolve.sh" "$OSW"); check "outside: auto, the limit 0" "review rounds 0"
check_not "outside: auto does not ask at the limit 0" "auto: ask:"
"$S/step.sh" next "$OS" review "the test" >/dev/null
out=$("$S/preview.sh" "$OSW" T-22); check_line "preview: run, the outside review after a full round" "outside: opus xhigh (the values of review)"
drop_log "next: review"
rm -f "$OS/options"
out=$("$S/preview.sh" "$OSW" T-22); check "preview: the outside row" "outside: one time, after the last clean review round"
check_line "preview: outside, no stop" "stops for you: none"
out=$("$S/step.sh" skip "$OS" outside "the user: without outside review" 2>&1); check_not "outside: skip takes the step" "not a step"
out=$("$S/resolve.sh" "$OSW"); check_line "outside: dropped" "next: finish"
check "outside: the log has the words" "skip: outside — the user: without outside review"
drop_log 'skip: outside — '
"$S/step.sh" skip "$OS" review "the user: without review" >/dev/null
out=$("$S/resolve.sh" "$OSW"); check_line "outside: dropped with the review" "next: finish"
drop_log 'skip: review — '
"$S/step.sh" skip "$OS" "review full" "the user: no closing pass" >/dev/null
out=$("$S/resolve.sh" "$OSW"); check_line "outside: a skip of review full keeps it" "next: outside"
drop_log 'skip: review full — '
for step in outside "review full"; do
  "$S/step.sh" next "$OS" "$step" "the user: run it" >/dev/null
  "$S/step.sh" skip "$OS" review "the user: without review" >/dev/null
  out=$("$S/resolve.sh" "$OSW"); check_line "outside: a skip of review clears a next line of $step" "next: finish"
  check_not "outside: no redirect to $step after a skip of review" "redirect:"
  drop_log "next: $step — "; drop_log 'skip: review — '
done
"$S/step.sh" next "$OS" plan "the user: decision B" >/dev/null
"$S/step.sh" skip "$OS" review "the user: without review" >/dev/null
out=$("$S/resolve.sh" "$OSW"); check_line "outside: a skip of review keeps a next line of another step" "next: plan"
"$S/step.sh" next "$OS" outside "the user: run the outside review" >/dev/null
out=$("$S/resolve.sh" "$OSW"); check_line "outside: the user's words after a skip of review" "next: outside"
drop_log 'next: plan — '; drop_log 'next: outside — '; drop_log 'skip: review — '
"$S/step.sh" started "$OS" outside >/dev/null 2>&1
out=$("$S/resolve.sh" "$OSW"); check "outside: interrupted" "interrupted: outside was started at"
check_line "outside: an interrupted stage stays next" "next: outside"
out=$(cat "$OS/state.md"); check "outside: a row in state.md" "| outside |"
printf '\n## 2026-12-22 11:00 (round 2, outside)\n' >> "$OS/review/triage.md"
"$S/step.sh" done "$OS" outside "0 findings" >/dev/null 2>&1
out=$("$S/resolve.sh" "$OSW"); check_line "outside: one time" "next: finish"
outside_options
"$S/step.sh" next "$OS" review "the test" >/dev/null
out=$("$S/preview.sh" "$OSW" T-22)
check_line "preview: run, a review after the outside review" "review: opus xhigh"
check_not "preview: run, no outside review after its heading" "outside: "
drop_log "next: review"
rm -f "$OS/options"
"$S/step.sh" next "$OS" outside "the user: run the outside review again" >/dev/null 2>&1
out=$("$S/resolve.sh" "$OSW"); check_line "outside: again on the user's words" "next: outside"
outside_options
out=$("$S/preview.sh" "$OSW" T-22); check_line "preview: run, the outside review again" "outside: opus xhigh (the values of review)"
rm -f "$OS/options"
"$S/step.sh" skip "$OS" outside "the user: no" >/dev/null 2>&1
out=$("$S/resolve.sh" "$OSW"); check_line "outside: a skip clears its next line" "next: finish"
check_not "outside: no redirect after the skip" "redirect:"
drop_log 'skip: outside — '; drop_log 'next: outside — '
"$S/step.sh" next "$OS" outside "the user: run the outside review again" >/dev/null 2>&1
"$S/step.sh" done "$OS" outside "0 findings" >/dev/null 2>&1
out=$("$S/resolve.sh" "$OSW"); check_line "outside: again, then finish" "next: finish"
# the words that run the outside review keep an earlier change of course: it is next again after the stage
plan_then_outside() {
  drop_log 'next: '; drop_log 'skip: '
  "$S/step.sh" next "$OS" plan "the user: decision B" >/dev/null
  "$S/step.sh" next "$OS" outside "the user: run the outside review again" >/dev/null
}
plan_is_next() {
  out=$("$S/resolve.sh" "$OSW"); check_line "outside: plan is next again after $1" "next: plan"
  check "outside: plan keeps its reason after $1" "redirect: next is plan, not finish: the user: decision B"
}
plan_then_outside
"$S/step.sh" started "$OS" outside >/dev/null
out=$("$S/resolve.sh" "$OSW"); check_line "outside: an interrupted stage goes before the kept step" "next: outside"
"$S/step.sh" next "$OS" outside "the user: go on with the outside review" >/dev/null
"$S/step.sh" done "$OS" outside "0 findings" >/dev/null
plan_is_next "a done of outside"
"$S/step.sh" done "$OS" plan "redone" >/dev/null
out=$("$S/resolve.sh" "$OSW"); check_line "outside: a done of plan clears it" "next: finish"
for dropped in outside review; do
  plan_then_outside
  "$S/step.sh" skip "$OS" "$dropped" "the user: no" >/dev/null
  plan_is_next "a skip of $dropped"
done
plan_then_outside
"$S/step.sh" next "$OS" review "the user: one more round" >/dev/null
out=$("$S/resolve.sh" "$OSW"); check_line "outside: a newer change of course replaces both" "next: review"
"$S/step.sh" done "$OS" review "clean" >/dev/null
out=$("$S/resolve.sh" "$OSW"); check_line "outside: a replaced step does not come back" "next: finish"
plan_then_outside
"$S/step.sh" done "$OS" plan "redone" >/dev/null
"$S/step.sh" done "$OS" outside "0 findings" >/dev/null
out=$("$S/resolve.sh" "$OSW"); check_line "outside: a kept step that ended does not come back" "next: finish"
drop_log 'next: '; drop_log 'skip: '
"$S/step.sh" next "$OS" "review full" "the user: review it all" >/dev/null
"$S/step.sh" next "$OS" outside "the user: run the outside review again" >/dev/null
"$S/step.sh" skip "$OS" review "the user: without review" >/dev/null
out=$("$S/resolve.sh" "$OSW"); check_line "outside: a skip of review also drops a kept review full" "next: finish"
drop_log 'next: '; drop_log 'skip: '
# a task past finish, with a PR or with a record does not get the stage
printf '# Review triage\n\n## 2026-12-22 10:00 (round 1, full)\n' > "$OS/review/triage.md"
"$S/step.sh" done "$OS" finish "squashed" >/dev/null
out=$("$S/resolve.sh" "$OSW"); check_line "outside: a task past finish" "next: record"
drop_log 'finish: done — '
: > "$OS/review/pr-9.threads.md"
out=$("$S/resolve.sh" "$OSW"); check_line "outside: a task with a PR" "next: finish"
rm -f "$OS/review/pr-9.threads.md"
echo '# T-22: record' > "$OS/record.md"
out=$("$S/resolve.sh" "$OSW"); check_line "outside: a task with a record" "next: pr"
rm -f "$OS/record.md"

# the outside review's material: the exact commits, paths and files of each repo, and what the commands left in them
OW="$T/outside" OC="$T/outside/context/T-23"
mkdir -p "$OC/review"
for r in api web; do
  git init -q --bare -b main "$T/o$r.git"
  git clone -q "$T/o$r.git" "$OW/$r" 2>/dev/null
  cd "$OW/$r" || exit 99
  user_settings
  printf 'package calc\n\nfunc Add(a, b int) int { return a + b }\n' > calc.go
  g add calc.go && g commit -q -m init
  printf 'package calc\n\nconst Base = 1\n' > base.go
  g add base.go && g commit -q -m "main: base" && g push -q origin main 2>/dev/null && git remote set-head origin main >/dev/null
  git switch -q -c T-23
done
git -C "$OW/api" branch -q -f main 'main~1'
cd "$OW/api" || exit 99
for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14; do
  printf 'package calc\n\nconst Step = %s\n' "$i" > step.go && g add step.go && g commit -q -m "T-23: wip build $i"
done
printf 'package calc\n\nfunc Add(a, b int) int { return a + b + 0 }\n' > calc.go
printf 'package calc\n\nconst Refund = 1\n' > refund.go
cd "$OW/web" || exit 99
for i in 1 2; do printf 'package calc\n\nconst Page = %s\n' "$i" > page.go && g add page.go && g commit -q -m "T-23: wip build $i"; done
git clone -q "$T/oapi.git" "$T/omate" 2>/dev/null
(cd "$T/omate" && printf 'package calc\n\nconst Foreign = 1\n' > foreign.go && g add foreign.go && g commit -q -m "main: foreign" && g push -q origin main) >/dev/null 2>&1
cd "$T" || exit 99
printf '# T-23: outside\n\n- **Kind**: feature\n- **Branch**: T-23\n' > "$OC/task.md"
printf '# Review triage\n\n## 2026-12-22 10:00 (round 1, full)\nreviewers: simplicity 1\n\n| # | file:line (symbol) | reviewer | claim | verdict | route | decision | evidence | fix |\n|---|---|---|---|---|---|---|---|---|\n| 1 | api/calc.go:3 (Add) | simplicity | the sum is odd | low | patch | leave | api/calc.go:3 | drop the zero |\n' > "$OC/review/triage.md"
out=$("$S/review.sh" outside "$OW" "$OC" - api web 2>&1)
ab=$(git -C "$OW/api" merge-base HEAD origin/main) ah=$(git -C "$OW/api" rev-parse HEAD)
wb=$(git -C "$OW/web" merge-base HEAD origin/main) wh=$(git -C "$OW/web" rev-parse HEAD)
check_line "outside: the round" "outside: round 2"
check_line "outside: api's absolute path" "api: $OW/api"
check_line "outside: api's commits, from where the task's change starts" "  commits: $ab...$ah"
check_line "outside: a changed file that is not committed" "  not committed, changed: calc.go"
check_line "outside: a new file that is not committed" "  not committed, new: refund.go"
check_line "outside: web's absolute path" "web: $OW/web"
check_line "outside: web's commits" "  commits: $wb...$wh"
check_line "outside: both reports are to write" "reports to write: outside-errors.md outside-code-review.md"
out=$(git -C "$OW/api" log --no-show-signature --format=%s origin/main); check_line "outside: the base was fetched" "main: foreign"
[ ! -e "$OC/review/api.diff" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: outside: a .diff file would hide the first review round"; }
out=$(cat "$OC/review/known.md" 2>&1); check "outside: known.md has the last round" "api/calc.go:3 (Add) — the sum is odd [low patch, r1 #1, leave]"

out=$("$S/review.sh" traces "$OW" "$OC" - api web 2>&1); check_line "traces: none" "traces: none"
rm "$OW/api/base.go"
out=$("$S/review.sh" traces "$OW" "$OC" - api web 2>&1); check_line "traces: a deleted file" "changed: api/base.go"
git -C "$OW/api" checkout -q -- base.go
echo 'No findings.' > "$OC/review/outside-errors.md"
out=$("$S/review.sh" outside "$OW" "$OC" - api web 2>&1)
check_line "outside: goes on" "outside: round 2 goes on, the code did not change"
check_line "outside: goes on, only the other report is to write" "reports to write: outside-code-review.md"
echo '// more' >> "$OW/api/refund.go"
echo 'probe' > "$OW/web/probe.js"
pending=$("$S/review.sh" pending "$OW" "$OC" - web 2>&1)
ln -s /tmp "$OW/web/node_modules"
ln -s nowhere "$OW/web/broken"
git init -q "$OW/web/sub"
(cd "$OW/web/sub" && user_settings)
(cd "$OW/api" && g commit -q -m "T-23: calc" calc.go)
out=$("$S/review.sh" traces "$OW" "$OC" - api web 2>&1)
check "traces: a moved HEAD" "api: HEAD was $ah, is "
check_line "traces: a changed file" "changed: api/refund.go"
check_line "traces: a new file" "new: web/probe.js"
check_line "traces: a new symlink to a folder" "new: web/node_modules"
check_line "traces: a new broken symlink" "new: web/broken"
check_line "traces: a new repo in a repo" "new: web/sub/"
out=$("$S/review.sh" pending "$OW" "$OC" - web 2>&1)
[ "$out" = "$pending" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: traces: a symlink or a repo in a repo is work for a review round: $out"; }
out=$("$S/review.sh" traces "$OW" "$OC" - api web 2>&1)
check_line "traces: a file that is committed now" "gone, or as in HEAD again: api/calc.go"
git -C "$OW/web" switch -q -c other
out=$("$S/review.sh" traces "$OW" "$OC" - api web 2>&1); check_line "traces: another branch" "web: the branch was T-23, is other"
out=$("$S/review.sh" traces "$OW" "$OC" - api 2>&1); check_line "traces: a started repo that is not on the task's branch any more" "web: the branch was T-23, is other"
git -C "$OW/web" switch -q T-23
out=$("$S/review.sh" outside "$OW" "$OC" - api web 2>&1)
check_line "outside: starts again" "outside: round 2 starts again, the code changed after its start:"
check_line "outside: starts again, the difference" "  new: web/probe.js"
check_line "outside: starts again, both reports are to write" "reports to write: outside-errors.md outside-code-review.md"
[ ! -e "$OC/review/outside-errors.md" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: outside: a report on the code before the change is still there"; }
out=$("$S/review.sh" traces "$OW" "$OC" - api web 2>&1); check_line "outside: starts again, from the changed code" "traces: none"
echo new > "$OW/web/sub/new.txt"
out=$("$S/review.sh" traces "$OW" "$OC" - api web 2>&1); check_line "traces: a new file in a repo in a repo" "changed: web/sub/"
rm "$OW/web/sub/new.txt"
ln -s nowhere "$OW/web/sub/broken"
out=$("$S/review.sh" traces "$OW" "$OC" - api web 2>&1); check_line "traces: a new broken symlink in a repo in a repo" "changed: web/sub/"
rm "$OW/web/sub/broken"
ln -sfn / "$OW/web/node_modules"
ln -sfn elsewhere "$OW/web/broken"
out=$("$S/review.sh" traces "$OW" "$OC" - api web 2>&1)
check_line "traces: a symlink to a folder with another target" "changed: web/node_modules"
check_line "traces: a broken symlink with another target" "changed: web/broken"
ln -sfn /tmp "$OW/web/node_modules"
ln -sfn nowhere "$OW/web/broken"
echo 'No findings.' > "$OC/review/outside-errors.md"
out=$("$S/review.sh" outside "$OW" "$OC" - api web 2>&1)
check_line "outside: goes on after a new start" "outside: round 2 goes on, the code did not change"
check_line "outside: goes on after a new start, only the other report is to write" "reports to write: outside-code-review.md"
mkdir -p "$OW/context/T-24"
out=$("$S/review.sh" traces "$OW" "$OW/context/T-24" - api web 2>&1); check_line "traces: no start" "traces: no review/outside.next, the outside step has not started"

OM="$T/outmod" OMC="$T/outmod/context/T-25"
mkdir -p "$OMC/review"
git init -q --bare -b main "$T/olib.git"
git clone -q "$T/olib.git" "$T/olib" 2>/dev/null
(cd "$T/olib" && user_settings && echo 1 > lib.txt && g add lib.txt && g commit -q -m one && g commit -q --allow-empty -m two && g commit -q --allow-empty -m three && g push -q origin main) 2>/dev/null
git init -q --bare -b main "$T/oapp.git"
git clone -q "$T/oapp.git" "$OM/app" 2>/dev/null
(cd "$OM/app" && user_settings && git -c protocol.file.allow=always submodule --quiet add "$T/olib.git" lib && g commit -q -m init && g push -q origin main &&
  git switch -q -c T-25 && echo x > x.txt && g add x.txt && g commit -q -m "T-25: x") 2>/dev/null
(cd "$OM/app/lib" && user_settings)
"$S/review.sh" outside "$OM" "$OMC" - app >/dev/null 2>&1
out=$("$S/review.sh" traces "$OM" "$OMC" - app 2>&1); check_line "traces: a submodule as it was" "traces: none"
echo new > "$OM/app/lib/new.txt"
out=$("$S/review.sh" traces "$OM" "$OMC" - app 2>&1); check_line "traces: a new file in a submodule" "changed: app/lib"
GIT_TRACE="$T/pending.trace" "$S/review.sh" pending "$OM" "$OMC" - app >/dev/null 2>&1
out=$(cat "$T/pending.trace" 2>&1); check "pending: git writes the trace" "ls-files --others"
check_not "pending: no look for changes in a submodule, it runs on every call" "status --porcelain"
rm "$OM/app/lib/new.txt"
git -C "$OM/app/lib" checkout -q 'HEAD~1'
out=$("$S/review.sh" traces "$OM" "$OMC" - app 2>&1); check_line "traces: a submodule at another commit" "changed: app/lib"
"$S/review.sh" outside "$OM" "$OMC" - app >/dev/null 2>&1
git -C "$OM/app/lib" checkout -q 'HEAD~1'
out=$("$S/review.sh" traces "$OM" "$OMC" - app 2>&1); check_line "traces: a moved submodule moves again" "changed: app/lib"
echo 2 >> "$OM/app/lib/lib.txt"
rm "$OM/app/x.txt" && mkdir "$OM/app/x.txt"
"$S/review.sh" outside "$OM" "$OMC" - app >/dev/null 2>&1
(cd "$OM/app" && echo y > y.txt && g add y.txt && g commit -q -m "T-25: y" -- y.txt)
out=$("$S/review.sh" traces "$OM" "$OMC" - app 2>&1); check "traces: a commit of another file" "app: HEAD was "
check_not "traces: a folder in the place of a file stays as it was" "app/x.txt"
check_not "traces: a changed submodule stays as it was" "app/lib"
echo 3 >> "$OM/app/lib/lib.txt"
out=$("$S/review.sh" traces "$OM" "$OMC" - app 2>&1); check_line "traces: a second change of a file in a submodule" "changed: app/lib"
echo 1 > "$OM/app/lib/new.txt"
"$S/review.sh" outside "$OM" "$OMC" - app >/dev/null 2>&1
echo 2 >> "$OM/app/lib/new.txt"
out=$("$S/review.sh" traces "$OM" "$OMC" - app 2>&1); check_line "traces: a second change of a new file in a submodule" "changed: app/lib"

cp "$OC/review/triage.md" "$T/triage.before"
printf '\n## 2026-12-22 11:00 (round 2, outside)\nreviewers: review-pr errors not run, code-review xhigh 2\nnot run: review-pr errors: exit 1\n\n| # | file:line (symbol) | reviewer | claim | verdict | route | decision | evidence | fix |\n|---|---|---|---|---|---|---|---|---|\n| 1 | api/refund.go:3 (Refund) | code-review xhigh | the value is lost | high | patch |  | api/refund.go:3 | keep it |\n' >> "$OC/review/triage.md"
: > "$OC/review/api.reviewed.next"
out=$("$S/review.sh" done "$OC" outside 2>&1); check "outside done: a finding with no row" "done: the reviewers: line counts 2 finding(s) and the round's table has 1 row(s)"
[ -e "$OC/review/api.reviewed.next" ] && [ ! -e "$OC/review/outside.next" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: outside done: it closes the stage and no review round"; }
rm -f "$OC/review/api.reviewed.next" "$OC/review/api.reviewed"
cp "$T/triage.before" "$OC/review/triage.md"
printf '\n## 2026-12-22 11:00 (round 2, outside)\nreviewers: review-pr errors not run, code-review xhigh not run\n' >> "$OC/review/triage.md"
out=$("$S/review.sh" done "$OC" outside 2>&1)
[ -z "$out" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: outside done: not run counts as no finding: $out"; }

echo 'No findings.' > "$OC/review/outside-errors.md"; echo 'No findings.' > "$OC/review/outside-code-review.md"
out=$("$S/review.sh" outside "$OW" "$OC" - api web 2>&1); check_line "outside: a second run takes no old report" "reports to write: outside-errors.md outside-code-review.md"
[ ! -e "$OC/review/outside-errors.md" ] && [ ! -e "$OC/review/outside-code-review.md" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: outside: the reports of the first run are still there"; }
# a stop between the heading and done: the heading closes the start, so its reports are not judged again
echo 'No findings.' > "$OC/review/outside-errors.md"
out=$("$S/review.sh" outside "$OW" "$OC" - api web 2>&1)
check_line "outside: the heading of an earlier run does not close this start" "outside: round 3 goes on, the code did not change"
check_line "outside: one report and no heading, only the other command runs" "reports to write: outside-code-review.md"
printf '\n## 2026-12-22 12:00 (round 3, delta)\n' >> "$OC/review/triage.md"
out=$("$S/review.sh" outside "$OW" "$OC" - api web 2>&1)
check_line "outside: the heading of a review round does not close the start" "outside: round 4 goes on, the code did not change"
check_line "outside: after a review round, only the other command runs" "reports to write: outside-code-review.md"
echo 'No findings.' > "$OC/review/outside-code-review.md"
printf '\n## 2026-12-22 13:00 (round 4, outside)\n' >> "$OC/review/triage.md"
out=$("$S/review.sh" outside "$OW" "$OC" - api web 2>&1)
[ "$out" = "outside: this start is closed, triage.md has its heading: ## 2026-12-22 13:00 (round 4, outside)" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: outside: a heading with a higher number and no done: $out"; }
"$S/review.sh" done "$OC" outside
out=$("$S/review.sh" outside "$OW" "$OC" - api web 2>&1)
check_line "outside: again after such a stop, a new start" "outside: round 5"
check_line "outside: again after such a stop, both commands run" "reports to write: outside-errors.md outside-code-review.md"
printf '\n## 2026-12-22 14:00 (round 5, outside)\n' >> "$OC/review/triage.md"
echo '// more' >> "$OW/api/refund.go"
out=$("$S/review.sh" outside "$OW" "$OC" - api web 2>&1)
[ "$out" = "outside: this start is closed, triage.md has its heading: ## 2026-12-22 14:00 (round 5, outside)" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: outside: a heading with the number of the start, no done and changed code: $out"; }
"$S/review.sh" done "$OC" outside
rm -f "$OW/web/probe.js" "$OW/web/node_modules" "$OW/web/broken"; rm -rf "$OW/web/sub"
git -C "$OW/web" switch -q --no-track -c T-23-same origin/main
echo 'No findings.' > "$OC/review/outside-errors.md"
out=$("$S/review.sh" outside "$OW" "$OC" - web 2>&1); check "outside: no change" ", nothing changed against the base"
[ ! -e "$OC/review/outside.next" ] && [ ! -e "$OC/review/outside-errors.md" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: outside: no change, but the stage is started or an old report is still there"; }
mv "$T/oapi.git" "$T/oapi.away"
out=$("$S/review.sh" outside "$OW" "$OC" - api 2>&1)
check_line "outside: no remote" "api: FETCH FAILED: origin/main may be stale"
check_line "outside: no remote, it goes on" "api: $OW/api"
mv "$T/oapi.away" "$T/oapi.git"
"$S/review.sh" done "$OC" outside
(cd "$OW/web" && git switch -q --orphan T-23-orphan && echo x > x.txt && g add x.txt && g commit -q -m "T-23: orphan")
out=$("$S/review.sh" outside "$OW" "$OC" - api web 2>&1)
check_line "outside: no merge base" "web: NO MERGE BASE with origin/main"
check_line "outside: no merge base, not started" "outside: not started, a repo has no merge base"
[ ! -e "$OC/review/outside.next" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: outside: no merge base, but the stage is started"; }

# the workspace itself is the repo, and nothing is committed yet: the task files are not the task's code
OR="$T/oroot"
git clone -q "$T/oweb.git" "$OR" 2>/dev/null
git -C "$OR" switch -q -c T-25
mkdir -p "$OR/context/T-25" && echo '# T-25: root' > "$OR/context/T-25/task.md"
printf 'package calc\n\nconst Only = 1\n' > "$OR/only.go"
out=$("$S/review.sh" outside "$OR" "$OR/context/T-25" - . 2>&1)
check_line "outside: the workspace itself" ".: $OR"
check_line "outside: a change with no commit" "  not committed, new: only.go"
check_not "outside: no task file in the change" "new: context/"
echo '// more' >> "$OR/only.go"
out=$("$S/review.sh" traces "$OR" "$OR/context/T-25" - . 2>&1); check_line "traces: a path of the workspace itself" "changed: only.go"

# a stub of the claude CLI, which keeps its plugins and its catalogs in files; no test calls the real one
mkdir -p "$T/cshim"
cat > "$T/cshim/claude" <<SH
#!/bin/bash
echo "\$*" >> "$T/claude.calls"
on() { printf '[{"id":"%s","scope":"user","enabled":true}]\n' "\$1" > "$T/claude.list"; }
case "\$*" in
"plugin list --json") cat "$T/claude.list" ;;
"plugin marketplace list --json") cat "$T/claude.market" ;;
"plugin marketplace add "*)
  [ ! -e "$T/claude.nomarket" ] || { echo "Error: no catalog" >&2; exit 1; }
  echo '[{"name":"claude-plugins-official"}]' > "$T/claude.market" ;;
"plugin install "*)
  [ ! -e "$T/claude.fail" ] || { echo "Error: no network" >&2; exit 1; }
  on "\$3" ;;
"plugin enable "*)
  [ ! -e "$T/claude.fail" ] || { echo "Error: no network" >&2; exit 1; }
  on "\$3" ;;
*) echo "Error: unexpected call: \$*" >&2; exit 1 ;;
esac
SH
chmod +x "$T/cshim/claude"
plugin() { PATH="$T/cshim:$PATH" "$S/plugin.sh" "$@" 2>&1; }
# plugins <the list> <the catalogs>: what the stub has, with no call yet
plugins() { printf '%s\n' "$1" > "$T/claude.list"; printf '%s\n' "$2" > "$T/claude.market"; : > "$T/claude.calls"; }
toolkit_on='{"id":"pr-review-toolkit@claude-plugins-official","enabled":true,"mcpServers":{"x":{"command":"npx"}}}'
toolkit_off='{"id":"pr-review-toolkit@claude-plugins-official","enabled":false}'
official='[{"name":"ai"},{"name":"claude-plugins-official"}]'
plugins "[$toolkit_on]" "$official"
out=$(plugin state pr-review-toolkit); check_line "plugin: on" "pr-review-toolkit: on"
plugins "[$toolkit_off]" "$official"
out=$(plugin state pr-review-toolkit); check_line "plugin: off" "pr-review-toolkit: off"
plugins "[$toolkit_on,$toolkit_off]" "$official"
out=$(plugin state pr-review-toolkit); check_line "plugin: on in one scope and off in another" "pr-review-toolkit: on"
plugins '[]' "$official"
out=$(plugin state pr-review-toolkit); check_line "plugin: not installed" "pr-review-toolkit: not installed"
check_not "plugin: the catalog is there" "catalog:"
plugins '[]' '[]'
out=$(plugin state pr-review-toolkit); check_line "plugin: not installed, no catalog" "pr-review-toolkit: not installed"
check_line "plugin: no catalog" "catalog: claude-plugins-official is not there"
plugins '[]' 'broken'
out=$(plugin state pr-review-toolkit); check_line "plugin: a broken list of catalogs" "pr-review-toolkit: not installed"
check_not "plugin: a broken list does not say that the catalog is absent" "catalog:"
plugins '[{"id":"pr-review-toolkit@other","enabled":true}]' "$official"
out=$(plugin state pr-review-toolkit); check_line "plugin: the same name in another catalog" "pr-review-toolkit: not installed"
plugins '[{"id":"playwright@claude-plugins-official","enabled":true}]' "$official"
out=$(plugin state playwright chrome-devtools-mcp); check_line "plugin: the first of two" "playwright: on"
check_line "plugin: the second of two" "chrome-devtools-mcp: not installed"
plugins 'broken' "$official"
out=$(plugin state pr-review-toolkit); check_line "plugin: a broken list" "pr-review-toolkit: not checked: claude plugin list gave no list that make can read"
mkdir -p "$T/noclaude"
for t in bash python3 awk grep cut head sed dirname cat; do ln -s "$(command -v "$t")" "$T/noclaude/$t"; done
plugins "[$toolkit_on]" "$official"
out=$(env -u CLAUDE_CODE_EXECPATH PATH="$T/noclaude" "$S/plugin.sh" state pr-review-toolkit 2>&1); check_line "plugin: no claude" "pr-review-toolkit: not checked: no claude command"
out=$(CLAUDE_CODE_EXECPATH="$T/cshim/claude" PATH="$T/noclaude" "$S/plugin.sh" state pr-review-toolkit 2>&1); check_line "plugin: the CLI of the extension" "pr-review-toolkit: on"
rm "$T/noclaude/python3"
out=$(CLAUDE_CODE_EXECPATH="$T/cshim/claude" PATH="$T/noclaude" "$S/plugin.sh" state pr-review-toolkit 2>&1); check_line "plugin: no python3" "pr-review-toolkit: not checked: no python3 to read the plugin list"

plugins '[]' '[]'
out=$(plugin add pr-review-toolkit); check_line "plugin add: installed" "pr-review-toolkit: on; a new session sees it, and this one after /reload-plugins"
out=$(grep -E ' (add|install|enable) ' "$T/claude.calls" | tr '\n' ';'); check_line "plugin add: the catalog, then the plugin" "plugin marketplace add anthropics/claude-plugins-official;plugin install pr-review-toolkit@claude-plugins-official;"
plugins '[]' "$official"
out=$(plugin add pr-review-toolkit); check "plugin add: installed from the catalog that is there" "pr-review-toolkit: on;"
out=$(cat "$T/claude.calls"); check_line "plugin add: an install" "plugin install pr-review-toolkit@claude-plugins-official"
check_not "plugin add: no second catalog" "marketplace add"
plugins "[$toolkit_off]" "$official"
out=$(plugin add pr-review-toolkit); check "plugin add: switched on" "pr-review-toolkit: on;"
out=$(cat "$T/claude.calls"); check_line "plugin add: a plugin that is off" "plugin enable pr-review-toolkit@claude-plugins-official"
check_not "plugin add: off is no install" "plugin install"
plugins "[$toolkit_on]" "$official"
out=$(plugin add pr-review-toolkit); check "plugin add: on already" "pr-review-toolkit: on;"
out=$(cat "$T/claude.calls"); check_line "plugin add: it reads the list" "plugin list --json"
check_not "plugin add: on is no install" "plugin install"; check_not "plugin add: on is no enable" "plugin enable"
plugins '[]' "$official"; : > "$T/claude.fail"
out=$(plugin add pr-review-toolkit); check_line "plugin add: a failed install" "pr-review-toolkit: FAILED, not installed"
check_line "plugin add: the error of the install" "  Error: no network"
plugins "[$toolkit_off]" "$official"
out=$(plugin add pr-review-toolkit); check_line "plugin add: a failed enable" "pr-review-toolkit: FAILED, off"
check_line "plugin add: the error of the enable" "  Error: no network"
plugins '[]' '[]'; : > "$T/claude.nomarket"
out=$(plugin add pr-review-toolkit); check_line "plugin add: the error of the catalog" "  Error: no catalog"
out=$(cat "$T/claude.calls"); check_not "plugin add: no install without the catalog" "plugin install"

KSW="$T/asks-spec" KS="$T/asks-spec/context/T-11"
mkdir -p "$KS"
printf '# T-11: asks spec\n\n- **Kind**: feature\n- **Branch**: T-11\n' > "$KS/task.md"
printf '# Spec: x\n**Status**: checked 2026-11-25\n' > "$KS/spec.md"
"$S/step.sh" started "$KS" spec >/dev/null
"$S/step.sh" asks "$KS" spec >/dev/null
out=$("$S/resolve.sh" "$KSW")
check "asks: a checked spec waits" "asks: spec waits for the user's answers"
check_line "asks: a waiting spec is next, not plan" "next: spec"
check_not "asks: a waiting spec is not interrupted" "interrupted:"

# a check question with plan.md and no redirect: the decided status keeps next: spec, also after an answer call that stopped
KDW="$T/asks-decided" KD="$T/asks-decided/context/T-12"
mkdir -p "$KD"
printf '# T-12: asks decided\n\n- **Kind**: feature\n- **Branch**: T-12\n' > "$KD/task.md"
printf '# Spec: x\n**Status**: decided, not checked\n' > "$KD/spec.md"
echo '# Plan' > "$KD/plan.md"
printf '# Tasks\n\n## Phase 1: R1 x\n\n- [ ] T001 [R1] test\n' > "$KD/tasks.md"
"$S/step.sh" started "$KD" spec >/dev/null
"$S/step.sh" asks "$KD" spec >/dev/null
out=$("$S/resolve.sh" "$KDW")
check "asks: a decided spec with a plan has a spec line" "spec: stage 4 is done"
check_line "asks: a decided spec with a plan is next" "next: spec"
"$S/step.sh" started "$KD" spec >/dev/null
out=$("$S/resolve.sh" "$KDW")
check_not "asks: the answer call cleared the wait" "waits for the user's answers"
check_line "asks: a stopped answer call keeps spec next" "next: spec"

# the redirect of stage 4 after a changed decision: next is plan, and the spec line holds plan back (rule 2)
KRW="$T/asks-redirect" KR="$T/asks-redirect/context/T-13"
mkdir -p "$KR"
printf '# T-13: asks redirect\n\n- **Kind**: feature\n- **Branch**: T-13\n' > "$KR/task.md"
printf '# Spec: x\n**Status**: decided, not checked\n' > "$KR/spec.md"
echo '# Plan' > "$KR/plan.md"
printf '# Tasks\n\n## Phase 1: R1 x\n\n- [ ] T001 [R1] test\n' > "$KR/tasks.md"
"$S/step.sh" started "$KR" spec >/dev/null
"$S/step.sh" next "$KR" plan "redo: spec.md changed" >/dev/null
"$S/step.sh" asks "$KR" spec >/dev/null
out=$("$S/resolve.sh" "$KRW")
check "asks: a redirected spec waits" "asks: spec waits for the user's answers"
check "asks: the redirect of stage 4 shows" "redirect: next is plan"
"$S/step.sh" started "$KR" spec >/dev/null
out=$("$S/resolve.sh" "$KRW")
check "asks: a stopped answer call after a redirect has a spec line" "spec: stage 4 is done"
check "asks: a stopped answer call after a redirect is interrupted" "interrupted: spec"
check_line "asks: a stopped answer call after a redirect gives plan" "next: plan"

# a new block whose words ask for the PR's comments: start records comments as next; after comments, spec
N="$T/block/context/T-6"
mkdir -p "$N"
printf '# T-6: block\n\n- **Kind**: feature\n- **Branch**: T-6\n' > "$N/task.md"
"$S/step.sh" next "$N" comments "the user: the PR's comments" >/dev/null
out=$("$S/resolve.sh" "$T/block")
check "block: comments first" "redirect: next is comments, not spec"
check_line "block: next comments" "next: comments"
"$S/step.sh" started "$N" comments >/dev/null
"$S/step.sh" done "$N" comments "2 comments analyzed" >/dev/null
out=$("$S/resolve.sh" "$T/block")
check_line "block: spec after comments" "next: spec"
check_not "block: no redirect after comments" "redirect:"

# preview.sh: what the step will do, from the task's files, read only
P="$T/preview" PC="$T/preview/context/T-20"
git clone -q "$T/origin.git" "$P" 2>/dev/null
git -C "$P" switch -q -c T-20
mkdir -p "$PC"
printf '# T-20: preview\n\n- **Kind**: feature\n- **Branch**: T-20\n' > "$PC/task.md"
printf '# Spec\n\n**Status**: checked 2026-12-12\n' > "$PC/spec.md"
printf '# Plan\n' > "$PC/plan.md"
preview_tasks() {
  printf '# Tasks\n\n## Phase 1: R1 one\n\n- [X] T001 [R1] Test in calc_test.go\n\n## Phase 2: R1 two\n\n- [X] T004 [R1] Test in calc_test.go\n'
  printf '%s\n' '- [ ] T005 [R1] Test in calc_test.go: the sum' '- [ ] T006 [R1] Change calc.go' '- [ ] T007 [R1] Change notes.go'
}
{ preview_tasks; printf '\n## Phase 3: R1 three\n\n- [ ] T008 [R1] Change later.go\n'; } > "$PC/tasks.md"
out=$("$S/resolve.sh" "$P" T-20)
check_line "preview: the fixture is at build 2" "next: build 2"
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: build, the first open task" "- [ ] T005 [R1] Test in calc_test.go: the sum"
check_line "preview: build, the second open task" "- [ ] T006 [R1] Change calc.go"
check_line "preview: build, the third open task" "- [ ] T007 [R1] Change notes.go"
check_not "preview: build, no done task" "T004"
check_not "preview: build, no task of the next phase" "T008"
out=$("$S/preview.sh" "$P" nosuch)
check "preview: no such task" "NO SUCH TASK: nosuch"

{ preview_tasks | sed '/^- \[ \]/d'; for i in 05 06 07 08 09 10 11 12 13 14 15 16 17 18; do printf -- '- [ ] T0%s [R1] Change file%s.go\n' "$i" "$i"; done; } > "$PC/tasks.md"
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: cap, the first open task" "- [ ] T005 [R1] Change file05.go"
check_line "preview: cap, the 11th open task" "- [ ] T015 [R1] Change file15.go"
check_not "preview: cap, no 12th open task" "T016"
check_line "preview: cap, the count of the others" "and 3 more"
check_not "preview: cap, no done task" "T004"
out=$(printf '%s\n' "$out" | wc -l | tr -d ' ')
check_line "preview: cap, 12 lines" '12'
{ preview_tasks | sed '/^- \[ \]/d'; for i in 05 06 07 08 09 10 11 12 13 14 15 16 17; do printf -- '- [ ] T0%s [R1] Change file%s.go\n' "$i" "$i"; done; } > "$PC/tasks.md"
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: cap at 13 open tasks" "and 2 more"
check_not "preview: cap at 13 open tasks, no 12th" "T016"
{ preview_tasks | sed '/^- \[ \]/d'; for i in 05 06 07 08 09 10 11 12 13 14 15 16; do printf -- '- [ ] T0%s [R1] Change file%s.go\n' "$i" "$i"; done; } > "$PC/tasks.md"
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: 12 open tasks, all shown" "- [ ] T016 [R1] Change file16.go"
check_not "preview: 12 open tasks, no cap" "more"

preview_tasks > "$PC/tasks.md"
"$S/step.sh" started "$PC" "build 2" >/dev/null
"$S/step.sh" next "$PC" plan "the test" >/dev/null
out=$("$S/resolve.sh" "$P" T-20)
check "preview: interrupted build 2" "interrupted: build 2 was started"
check_line "preview: the redirect to plan" "next: plan"
out=$("$S/preview.sh" "$P" T-20)
check "preview: next after a redirect, the step that Continue runs" 'plan: `plan.md`: what changes where'
check_not "preview: next after a redirect, not the interrupted build 2" "T005"
"$S/step.sh" done "$PC" plan "the test" >/dev/null
out=$("$S/resolve.sh" "$P" T-20)
check_line "preview: open tasks keep build 2 after the redirect" "next: build 2"
preview_options() { printf 'auto: true\nplan: opus high\nbuild: sonnet high\nreview: opus xhigh\nfix: opus high\nrecord: opus medium\nreview_rounds: 4\n' > "$PC/options"; }
preview_options
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: run, the build step" "build: sonnet high"
check_line "preview: run, the review step" "review: opus xhigh"
check_line "preview: run, the fix step" "fix: opus high"
check_line "preview: run, the outside step" "outside: opus xhigh (the values of review)"
check_line "preview: run, finish takes the values of record" "finish: opus medium (the values of record)"
check_line "preview: run, the record step" "record: opus medium"
check_line "preview: run, the round limit" "review rounds without a question: 4"
check_line "preview: run, you answer" "the questions of the steps: you answer them"
check_not "preview: run, no step before next" "plan: "
check_not "preview: run, no task line" "T005"
echo 'decide: recommendation' >> "$PC/options"
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: run, answers by recommendation" "the questions of the steps: the main session answers them by recommendation"
sed 's/^plan: opus high$/plan: gpt high/' "$PC/options" > "$PC/options.new" && mv "$PC/options.new" "$PC/options"
out=$("$S/resolve.sh" "$P" T-20)
check "preview: the fixture has a bad options value" "auto: stop: options has a bad value: plan model gpt"
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: run, a bad options value" "no preview: options has a bad value"
check_not "preview: run, a bad options value, no task line" "T005"
check_not "preview: run, a bad options value, no run" "review rounds without a question"
rm -f "$PC/options"

"$S/step.sh" done "$PC" "build 2" "the test" >/dev/null
preview_tasks | sed 's/^- \[ \]/- [X]/' > "$PC/tasks.md"
"$S/step.sh" started "$PC" "build 2" >/dev/null
out=$("$S/resolve.sh" "$P" T-20)
check_line "preview: an interrupted build 2 with no open task stays next" "next: build 2"
out=$("$S/preview.sh" "$P" T-20)
check "preview: build with no open task, the table row" "build 2: one phase of"
check_line "preview: build with no open task, where it stops" "stops for you: a deviation from the plan"
"$S/step.sh" done "$PC" "build 2" "the test" >/dev/null
mkdir -p "$PC/review"
: > "$PC/review/ROOT.diff"
preview_triage() {
  printf '# Review triage\n\n## 2026-12-12 10:00 (round 2, delta)\nreviewers: edge cases 3\n\n| # | file:line (symbol) | reviewer | claim | verdict | route | decision | evidence | fix |\n|---|---|---|---|---|---|---|---|---|\n'
  printf '| 1 | calc.go:4 (Add) | edge cases | one | low | patch | %s | calc.go:4 | fix one |\n' "$1"
  printf '| 2 | calc.go:5 (Add) | edge cases | two | high | patch | %s | calc.go:5 | fix two |\n' "$2"
  printf '| 3 | calc.go:6 (Add) | edge cases | three | low | plan | %s | calc.go:6 | fix three |\n' "$3"
}
preview_triage "fix now" "fix now" "fix now" > "$PC/review/triage.md"
out=$("$S/resolve.sh" "$P" T-20)
check_line "preview: the fixture is at fix" "next: fix"
snap() { (cd "$PC" && find . -type f -exec cksum {} + | sort); git -C "$P" status --porcelain; }
before=$(snap)
out=$("$S/preview.sh" "$P" T-20)
[ "$(snap)" = "$before" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: preview: the task folder or git status changed at next: fix"; }
check_line "preview: fix, the batch, the first low row" "r2 #1 [fix now] low, patch: calc.go:4 (Add): one — fix: fix one"
check_line "preview: fix, the batch, the second low row" "r2 #3 [fix now] low, plan: calc.go:6 (Add): three — fix: fix three"
check_not "preview: fix, the batch, no high row" "r2 #2"
long=$(printf 'x%.0s' $(seq 1 120))
preview_triage "fix now" "fix now" "fix now" | sed -e "s/| fix one |/| ${long}y |/" -e "s/| fix three |/| ${long} |/" > "$PC/review/triage.md"
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: fix, a fix cell of 121 characters is cut at 120" "r2 #1 [fix now] low, patch: calc.go:4 (Add): one — fix: ${long}..."
check_line "preview: fix, a fix cell of 120 characters is whole" "r2 #3 [fix now] low, plan: calc.go:6 (Add): three — fix: ${long}"
preview_triage leave "fix now" leave > "$PC/review/triage.md"
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: fix, the first fix now row" "r2 #2 [fix now] high, patch: calc.go:5 (Add): two — fix: fix two"
check_line "preview: fix, the same defect note" "fix can add the rows that the same defect caused"
preview_triage "" "" "" > "$PC/review/triage.md"
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: fix, the first row with no decision" "r2 #1 [no decision] low, patch: calc.go:4 (Add): one"
check_line "preview: fix, the second row with no decision" "r2 #2 [no decision] high, patch: calc.go:5 (Add): two"
check_line "preview: fix, the third row with no decision" "r2 #3 [no decision] low, plan: calc.go:6 (Add): three"
check_line "preview: fix, the asks first note" "fix asks first which rows to fix now, later or leave"
check_not "preview: fix, no fix cell for a row with no decision" "— fix:"
{ preview_triage "" "" ""; for i in 4 5 6 7 8 9 10 11 12; do printf '| %s | calc.go:%s (Add) | edge cases | row %s | low | patch |  | calc.go:%s | fix %s |\n' "$i" "$i" "$i" "$i" "$i"; done; } > "$PC/review/triage.md"
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: fix, cap with a note, the 10th row" "r2 #10 [no decision] low, patch: calc.go:10 (Add): row 10"
check_not "preview: fix, cap with a note, no 11th row" "r2 #11 ["
check_line "preview: fix, cap with a note, the count of the others" "and 2 more"
lines=$(printf '%s\n' "$out" | wc -l | tr -d ' ')
out=$(printf '%s\n' "$out" | tail -n 1)
check_line "preview: fix, cap with a note, the note is the last line" "fix asks first which rows to fix now, later or leave"
out=$lines
check_line "preview: fix, cap with a note, 12 lines" '12'
{ preview_triage leave leave leave; printf '\n## 2026-12-12 11:00 (round 3, pr 12)\nreviewers: reviewer 1\n\n| # | file:line (symbol) | reviewer | claim | verdict | route | decision | evidence | fix |\n|---|---|---|---|---|---|---|---|---|\n| 1 | calc.go:4 (Add) | reviewer | thread one | low | patch | fix now | calc.go:4 | A: answer the thread |\n'; } > "$PC/review/triage.md"
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: fix, a low row of a comments round is the first row, not a batch" "r3 #1 [fix now] low, patch: calc.go:4 (Add): thread one — fix: A: answer the thread"
check_line "preview: fix, the same defect note at a comments round" "fix can add the rows that the same defect caused"
sed 's/(round 3, pr 12)/(round 3, mr 12)/' "$PC/review/triage.md" > "$PC/review/triage.md.new" && mv "$PC/review/triage.md.new" "$PC/review/triage.md"
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: fix, a low row of an MR comments round is the first row, not a batch" "r3 #1 [fix now] low, patch: calc.go:4 (Add): thread one — fix: A: answer the thread"
check_line "preview: fix, the same defect note at an MR comments round" "fix can add the rows that the same defect caused"
preview_triage leave leave leave > "$PC/review/triage.md"
printf '\n## 2026-12-12 12:00 (round 3, outside)\n' >> "$PC/review/triage.md"
"$S/step.sh" started "$PC" fix >/dev/null
out=$("$S/resolve.sh" "$P" T-20)
check "preview: interrupted fix" "interrupted: fix was started"
check_line "preview: interrupted fix with no open row, next is finish" "next: finish"
out=$("$S/preview.sh" "$P" T-20)
check_not "preview: fix, no asks first note without an open row" "fix asks first"
check "preview: interrupted fix with no open row, the step that Continue runs" "finish: after the last review round"
check_not "preview: interrupted fix with no open row, not the fix step" "fix: the user's decision"
preview_options
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: run from finish, finish takes the values of record" "finish: opus medium (the values of record)"
check_not "preview: run from finish, no table row" "stops for you:"
rm -f "$PC/options"
"$S/step.sh" done "$PC" fix "the test" >/dev/null

rm -rf "$PC/review"
out=$("$S/resolve.sh" "$P" T-20)
check_line "preview: the fixture is at review" "next: review"
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: review, round 1" "round 1: the whole change, 6 reviewers, and the rollout reviewer when code changed"
check_line "preview: review, no commit" "no commit with code waits for review"
check_not "preview: review, no fetch note without a commit" "last fetch"
mkdir -p "$PC/review"
printf '# Review triage\n\n## 2026-12-21 15:30 (round 1, proof)\n\n| # | file:line (symbol) | reviewer | claim | verdict | route | decision | evidence | fix |\n|---|---|---|---|---|---|---|---|---|\n| 1 | calc.go:1 (Add) | proof run | R2 failed: the sum is wrong | high | patch | | proofs/2026-12-21_15-30-05/summary.md: seen 3 | fix Add |\n' > "$PC/review/triage.md"
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: review after a proof row, the first round has 6 reviewers" "round 2: the whole change, 6 reviewers, and the rollout reviewer when code changed"
rm -rf "$PC/review"
for i in 1 2 3 4; do echo "// $i" >> "$P/calc.go"; g -C "$P" commit -q -am "T-20: code $i"; done
printf 'package calc\n' > "$P/extra_test.go"
g -C "$P" add extra_test.go
g -C "$P" commit -q -m "T-20: tests"
before=$(snap)
out=$("$S/preview.sh" "$P" T-20)
[ "$(snap)" = "$before" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: preview: the task folder or git status changed at next: review"; }
[ ! -e "$PC/review" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: preview: review.sh pending made the review folder"; }
check "preview: review, the commits with code" "ROOT: 4 commits ("
check "preview: review, at most 3 subjects" "T-20: code 3, and 1 more)"
check_not "preview: review, no 4th subject" "T-20: code 4"
check_not "preview: review, no commit of tests only" "T-20: tests"
check_line "preview: review, the fetch note" "the commits are as the base was at the last fetch"
printf -- '- **Base**: %s\n' "$(git -C "$P" log -n 1 --format=%H --grep='T-20: code 2')" >> "$PC/task.md"
out=$("$S/preview.sh" "$P" T-20)
check "preview: review, the commits after the task's base" "ROOT: 2 commits ("
check_not "preview: review, no commit before the task's base" "T-20: code 1"
printf '# T-20: preview\n\n- **Kind**: feature\n- **Branch**: T-20\n' > "$PC/task.md"
mkdir -p "$PC/review"
: > "$PC/review/ROOT.diff"
: > "$PC/review/ROOT.reviewed"
printf '# Review triage\n\n## 2026-12-12 10:00 (round 1, full)\nreviewers: edge cases 0\n' > "$PC/review/triage.md"
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: review, a later round, no finished round had the rollout reviewer" "round 2: 3 reviewers, and the rollout reviewer when code changed; review decides full or delta after its fetch"
echo "due, reads the whole change: no finished round had this reviewer" > "$PC/review/rollout.done"
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: review, a later round after the rollout reviewer" "round 2: 3 reviewers, and the rollout reviewer when the new commits show a sign; review decides full or delta after its fetch"
echo "the new commits" > "$PC/review/rollout.ask"
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: review, the user asked for the rollout reviewer" "round 2: 3 reviewers, and the rollout reviewer; review decides full or delta after its fetch"
rm -f "$PC/review/rollout.ask"
git -C "$P" log --format='c %H - r2 %s' origin/main..HEAD > "$PC/review/ROOT.reviewed.next"
out=$("$S/resolve.sh" "$P" T-20)
check "preview: the fixture has a started round" "review: round 2 is started and its triage is not written"
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: review, a started round" "round 2 is started and its triage is not written; this round's reports: none"
check_not "preview: review, a started round, no round line" "review decides full or delta"
check_not "preview: review, a started round, no pending note" "no commit with code waits for review"
: > "$PC/review/ROOT.reviewed.next"
out=$("$S/resolve.sh" "$P" T-20)
check "preview: the fixture has a started round and code after it" "review: a round was started and the code changed after it"
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: review, a started round and code after it" "a round was started and the code changed after it: the round starts again"
check_not "preview: review, a started round and code after it, no commit list" "ROOT: "
rm -f "$PC/review/ROOT.reviewed.next"
"$S/step.sh" next "$PC" "review full" "the user: the whole change" >/dev/null
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: review full" "round 2: the whole change, 3 reviewers, and the rollout reviewer when the new commits show a sign"
check_not "preview: review full, no table row" "stops for you:"
preview_options
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: run from review full, the review step" "review: opus xhigh"
check_not "preview: run from review full, no step before review" "build: "
rm -f "$PC/options"

"$S/step.sh" next "$PC" record "the test" >/dev/null
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: record, the outcome" "record.md: the outcome of the task"
check_line "preview: record, one repo, one description" "description.md: the PR description"
check_line "preview: record, the fetch" "record fetches the base first"
R="$T/prevrec" RC="$T/prevrec/context/T-21"
for repo in app lib; do
  git clone -q "$T/origin.git" "$R/$repo" 2>/dev/null
  git -C "$R/$repo" switch -q -c T-21
done
mkdir -p "$RC"
printf '# T-21: preview of record\n\n- **Kind**: feature\n- **Branch**: T-21\n' > "$RC/task.md"
printf '# Spec\n\n**Status**: checked 2026-12-12\n' > "$RC/spec.md"
printf '# Plan\n' > "$RC/plan.md"
printf '# Tasks\n\n## Phase 1: R1 one\n\n- [X] T001 [R1] Test in calc_test.go\n' > "$RC/tasks.md"
"$S/step.sh" next "$RC" record "the test" >/dev/null
out=$("$S/preview.sh" "$R" T-21)
check_line "preview: record, the description of app" "description.app.md: the PR description of app"
check_line "preview: record, the description of lib" "description.lib.md: the PR description of lib"
check_not "preview: record, no single description with two repos" "description.md:"

"$S/step.sh" next "$PC" spec "the test" >/dev/null
out=$("$S/preview.sh" "$P" T-20)
check "preview: spec, the table row" "spec: a facts agent with two explorers writes"
check_line "preview: spec, where it stops" "stops for you: the answers"
mv "$PC/spec.md" "$PC/spec.md.off"
out=$("$S/resolve.sh" "$P" T-20)
check "preview: with no spec.md, the fixture prints task.md after the State block" "--- end of task.md ---"
echo 'auto: stop: options has a bad value: plan model gpt' >> "$PC/task.md"
out=$("$S/preview.sh" "$P" T-20)
check "preview: spec, a stop line of task.md is no State line" "spec: a facts agent with two explorers writes"
check_not "preview: spec, no stop from a task.md line" "no preview"
sed '/^auto: stop: /d' "$PC/task.md" > "$PC/task.md.new" && mv "$PC/task.md.new" "$PC/task.md"
mv "$PC/spec.md.off" "$PC/spec.md"
"$S/step.sh" next "$PC" plan "the test" >/dev/null
out=$("$S/preview.sh" "$P" T-20)
check "preview: plan, the table row" "plan: \`plan.md\`: what changes where"
check "preview: plan, where it stops" "stops for you: with no plan.md: auto mode or by hand"
"$S/step.sh" done "$PC" pr "created #12 https://example.test/pr/12" >/dev/null
"$S/step.sh" next "$PC" comments "the test" >/dev/null
out=$("$S/preview.sh" "$P" T-20)
check "preview: comments, the table row" "comments: the reviewers' threads"
check_line "preview: comments, no stop" "stops for you: none"
check_line "preview: comments, the PR" "the PR: #12"
out=$(printf '%s\n' "$out" | wc -l | tr -d ' ')
check_line "preview: comments, 3 lines" '3'
"$S/step.sh" done "$PC" pr "created !12 https://example.test/mr/12" >/dev/null
"$S/step.sh" next "$PC" comments "the test" >/dev/null
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: comments, the MR" "the PR: !12"
"$S/step.sh" done "$PC" pr "created #12 https://example.test/pr/12, created !13 https://example.test/mr/13" >/dev/null
"$S/step.sh" next "$PC" comments "the test" >/dev/null
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: comments, the PR of each repo" "the PR: #12 !13"
mkdir -p "$RC/review" && : > "$RC/review/pr-12.threads.md"
"$S/step.sh" next "$RC" comments "the test" >/dev/null
out=$("$S/resolve.sh" "$R" T-21)
check_line "preview: the fixture has no pr log, only the fetched threads" "pr: pr-12 (from the fetched threads)"
out=$("$S/preview.sh" "$R" T-21)
check_line "preview: comments, the PR from the fetched threads" "the PR: pr-12"
mv "$RC/review/pr-12.threads.md" "$RC/review/mr-12.threads.md"
out=$("$S/preview.sh" "$R" T-21)
check_line "preview: comments, the MR from the fetched threads" "the PR: mr-12"
: > "$RC/review/pr-13.threads.md"
out=$("$S/preview.sh" "$R" T-21)
check_line "preview: comments, the PR of each repo from the fetched threads" "the PR: mr-12 pr-13"
rm "$RC/review/pr-13.threads.md"

"$S/step.sh" started "$PC" "build 2" >/dev/null
preview_options
out=$("$S/resolve.sh" "$P" T-20)
check "preview: auto mode, interrupted build 2 at comments" "auto: stop: comments runs by hand"
out=$("$S/preview.sh" "$P" T-20)
check "preview: auto mode, a stop line, the next step by hand" "comments: the reviewers' threads"
check_not "preview: auto mode, a stop line, not the interrupted build 2" "build 2: "
check_not "preview: auto mode, a stop line, no run" "review rounds without a question"
rm -f "$PC/options"
"$S/step.sh" done "$PC" "build 2" "the test" >/dev/null
rm -rf "$PC/review"
"$S/step.sh" next "$PC" fix "the test" >/dev/null
out=$("$S/preview.sh" "$P" T-20)
check "preview: fix with no open row after a redirect, the table row" "fix: the user's decision on the open rows"
"$S/step.sh" next "$PC" comments "the test" >/dev/null
preview_options
out=$("$S/resolve.sh" "$P" T-20)
check "preview: auto mode at comments" "auto: stop: comments runs by hand"
out=$("$S/preview.sh" "$P" T-20)
check "preview: auto mode at comments, the comments row" "comments: the reviewers' threads"
check_not "preview: auto mode at comments, no run" "review rounds without a question"
rm -f "$PC/options"
"$S/step.sh" done "$PC" comments "the test" >/dev/null
"$S/step.sh" done "$PC" pr "merged #12" >/dev/null
for s in review finish record; do "$S/step.sh" skip "$PC" "$s" "the test" >/dev/null; done
out=$("$S/resolve.sh" "$P" T-20)
check_line "preview: the fixture is at none" "next: none: the PR is merged"
out=$("$S/preview.sh" "$P" T-20)
check_line "preview: no preview for none" "no preview for none: the PR is merged"
check_not "preview: the PR line only at comments" "the PR:"

# title.sh: the session title of a /make:task prompt, as the plugin's UserPromptSubmit hook
HW="$T/titlehook"
git clone -q "$T/origin.git" "$HW" 2>/dev/null
git -C "$HW" switch -q -c T-20
mkdir -p "$HW/context/T-20"
printf '# T-20: hook\n\n- **Kind**: feature\n- **Branch**: T-20\n' > "$HW/context/T-20/task.md"
out=$("$S/resolve.sh" "$HW"); check_line "title: the fixture is at spec" "next: spec"
H2="$T/titlehook2"
for t in T-21 T-22; do
  mkdir -p "$H2/context/$t" && printf '# %s: hook\n\n- **Kind**: feature\n- **Branch**: %s\n' "$t" "$t" > "$H2/context/$t/task.md"
done
H3="$T/titlehook3"
mkdir -p "$H3"
title() { out=$(printf '%s' "$2" | CLAUDE_PROJECT_DIR="$1" "$S/title.sh" 2>&1); rc=$?; }
quiet() {
  if [ -z "$out" ] && [ "$rc" = 0 ]; then pass=$((pass + 1))
  else fail=$((fail + 1)); echo "FAIL: $1: expected no output and exit 0, got exit $rc"; printf '%s\n' "$out" | sed 's/^/    | /' | head -n 40
  fi
}
J='{"hookSpecificOutput":{"hookEventName":"UserPromptSubmit","sessionTitle":"T-20: spec"}}'
title "$HW" '{"session_id":"s","hook_event_name":"UserPromptSubmit","prompt":"/make:task"}'
check_line "title: /make:task at spec" "$J"
title "$HW" '{"session_id":"s","prompt":"src/a.go\n/make:task 1 2"}'
check_line "title: a VS Code prefix and a newline" "$J"
title "$HW" '{"prompt": "/make:task\tauto mode on", "cwd": "/x"}'
check_line "title: a tab after the command, spaces in the JSON" "$J"
printf 'next: the task text\n' >> "$HW/context/T-20/task.md"
title "$HW" '{"prompt":"/make:task"}'
check_line "title: a next: line of task.md after the State block is not the step" "$J"
out=$("$S/resolve.sh" "$P"); check_line "title: the preview fixture is at none" "next: none: the PR is merged"
title "$P" '{"prompt":"/make:task"}'
check_line "title: next none gives the task alone" '{"hookSpecificOutput":{"hookEventName":"UserPromptSubmit","sessionTitle":"T-20"}}'
title "$HW" '{"prompt":"hello"}'; quiet "title: no /make:task"
title "$HW" '{"prompt":"say \"/make:task\" now"}'; quiet "title: the command inside a line"
title "$HW" '{"prompt":"/make:taskx"}'; quiet "title: another command"
title "$HW" '{"session_title":"a \"prompt\":\"/make:task\"","prompt":"hello"}'; quiet "title: an escaped prompt key in another value"
title "$H2" '{"prompt":"/make:task"}'; quiet "title: two tasks"
title "$H3" '{"prompt":"/make:task"}'; quiet "title: no task"
title "$HW" '{"prompt":"/make:task'; quiet "title: bad JSON, no closing quote"
title "$HW" 'not json /make:task'; quiet "title: not JSON"
out=$(printf '%s' '{"prompt":"/make:task"}' | env -u CLAUDE_PROJECT_DIR "$S/title.sh" 2>&1); rc=$?
quiet "title: no CLAUDE_PROJECT_DIR"
out=$(jq -r '.hooks.UserPromptSubmit[0].hooks[0] | .type + " " + .command' "$S/../hooks/hooks.json" 2>&1)
check_line "hooks.json: a UserPromptSubmit command of the plugin" 'command "${CLAUDE_PLUGIN_ROOT}"/scripts/title.sh'
out=$(jq -r 'keys | join(",")' "$S/../hooks/hooks.json" 2>&1)
check_line "hooks.json: the top-level hooks key" 'hooks'
mkdir -p "$T/slowgit" "$T/slowtmp"
printf '#!/bin/sh\nsleep 10\n' > "$T/slowgit/git"
chmod +x "$T/slowgit/git"
s=$SECONDS
out=$(printf '%s' '{"prompt":"/make:task"}' | CLAUDE_PROJECT_DIR="$HW" TMPDIR="$T/slowtmp" PATH="$T/slowgit:$PATH" "$S/title.sh" 2>&1); rc=$?
el=$((SECONDS - s))
quiet "title: a slow git gives no title"
[ "$el" -lt 9 ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: title: a slow git ends in less than 9 s (took $el s)"; }
out=$(ls -A "$T/slowtmp" 2>&1); rc=$?; quiet "title: a slow git leaves no temp file"
big=$(yes 'a \"q\" \\ b\n' | head -n 51200 | tr -d '\n')
s=$SECONDS
title "$HW" "{\"prompt\":\"/make:task\\n$big\"}"
el=$((SECONDS - s))
check_line "title: a prompt of 700 KB gives the title" "$J"
[ "$el" -lt 5 ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: title: a prompt of 700 KB ends in less than 5 s (took $el s)"; }
big=$(head -c 41943040 /dev/zero | tr '\0' a)
s=$SECONDS
# the case of title.sh is slow only in a UTF-8 locale, so the test does not take the locale of its runner
out=$(printf '%s' "{\"prompt\":\"$big\"}" | LC_ALL=C.UTF-8 CLAUDE_PROJECT_DIR="$HW" "$S/title.sh" 2>&1); rc=$?
el=$((SECONDS - s))
quiet "title: a prompt of 40 MB with no /make:task gives no title"
[ "$el" -lt 5 ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: title: a prompt of 40 MB with no /make:task ends in less than 5 s (took $el s)"; }
title "$HW" '{"prompt":"a\\n/make:task"}'; quiet "title: an escaped backslash before n is not a new line"
title "$HW" '{"prompt":"a\\\n/make:task"}'; check_line "title: an escaped backslash, then a new line" "$J"
title "$HW" '{"prompt":"say \"hi\"\n/make:task"}'; check_line "title: an escaped quote before the command line" "$J"
mkdir -p "$T/noisy"
for c in sed sleep; do printf '#!/bin/sh\necho "noise of %s" >&2\nexec "%s" "$@"\n' "$c" "$(command -v "$c")" > "$T/noisy/$c"; done
chmod +x "$T/noisy/sed" "$T/noisy/sleep"
out=$(printf '%s' '{"prompt":"/make:task"}' | CLAUDE_PROJECT_DIR="$HW" PATH="$T/noisy:$PATH" "$S/title.sh" 2>&1); rc=$?
if [ "$out" = "$J" ] && [ "$rc" = 0 ]; then pass=$((pass + 1))
else fail=$((fail + 1)); echo "FAIL: title: the stderr of resolve.sh and of the watchdog is not in the output, got exit $rc"; printf '%s\n' "$out" | sed 's/^/    | /' | head -n 40
fi
mkdir -p "$T/lsgit" "$T/titletmp"
printf '#!/bin/sh\nls "$TMPDIR" >> "%s"\nexec "%s" "$@"\n' "$T/titletmp.seen" "$(command -v git)" > "$T/lsgit/git"
chmod +x "$T/lsgit/git"
printf '%s' '{"prompt":"/make:task"}' | CLAUDE_PROJECT_DIR="$HW" TMPDIR="$T/titletmp" PATH="$T/lsgit:$PATH" "$S/title.sh" >/dev/null
out=$(cat "$T/titletmp.seen")
check "title: the temp file has the mw- prefix of the plugin's scripts" 'mw-title.'
out=$(ls -A "$T/titletmp" 2>&1); rc=$?; quiet "title: a run leaves no temp file"

# proofs.sh: the proof runs of a task, newest first, read only
PW="$T/proofs" PRC="$T/proofs/context/T-30"
mkdir -p "$PRC/proofs/2026-12-21_15-30-05/data" "$PRC/proofs/2026-12-21_16-00-00/data" "$PRC/proofs/notes" "$PRC/proofs/2026-12-20_09-00-00"
printf '# T-30: proofs\n\n- **Kind**: feature\n- **Branch**: T-30\n' > "$PRC/task.md"
printf '# Proof: T-30 2026-12-21 15:30:05\n\n- **Result**: passed\n- **Commit**: . d2a033b, 0 uncommitted files\n- **Where**: local\n' > "$PRC/proofs/2026-12-21_15-30-05/summary.md"
printf '# Proof: T-30 2026-12-20 09:00:00\n\n- **Where**: local\n' > "$PRC/proofs/2026-12-20_09-00-00/summary.md"
before=$(cd "$PW" && find . -type f -exec cksum {} + | sort)
out=$("$S/proofs.sh" "$PRC" 2>&1)
check_line "proofs: the newest run, interrupted" '2026-12-21 16:00:00: interrupted, no summary.md — context/T-30/proofs/2026-12-21_16-00-00/'
check_line "proofs: the run with its result and commit" '2026-12-21 15:30:05: passed, . d2a033b, 0 uncommitted files — context/T-30/proofs/2026-12-21_15-30-05/summary.md'
check_line "proofs: a summary with no Result or Commit field" '2026-12-20 09:00:00: unknown, unknown — context/T-30/proofs/2026-12-20_09-00-00/summary.md'
if [ "$(printf '%s\n' "$out" | head -n 1)" = '2026-12-21 16:00:00: interrupted, no summary.md — context/T-30/proofs/2026-12-21_16-00-00/' ] &&
  [ "$(printf '%s\n' "$out" | tail -n 1)" = '2026-12-20 09:00:00: unknown, unknown — context/T-30/proofs/2026-12-20_09-00-00/summary.md' ]; then pass=$((pass + 1))
else fail=$((fail + 1)); echo "FAIL: proofs: newest first"; printf '%s\n' "$out" | sed 's/^/    | /' | head -n 40
fi
check_not "proofs: a folder of another name is no run" 'notes'
if [ "$(cd "$PW" && find . -type f -exec cksum {} + | sort)" = "$before" ]; then pass=$((pass + 1))
else fail=$((fail + 1)); echo "FAIL: proofs: the task folder changed"
fi
PRC2="$T/proofs/context/T-31"
mkdir -p "$PRC2"
printf '# T-31: no proofs\n\n- **Kind**: feature\n- **Branch**: T-31\n' > "$PRC2/task.md"
out=$("$S/proofs.sh" "$PRC2" 2>&1); check_line "proofs: no runs" 'proofs: none'

# not a script: the show skill's frontmatter, which lets only a typed /make:show start it
out=$(awk 'NR == 1 && $0 == "---" {f = 1; next} f && $0 == "---" {exit} f' "$S/../skills/show/SKILL.md" 2>&1)
check_line "show skill: named show" "name: show"
check_line "show skill: only a typed command starts it" "disable-model-invocation: true"

# not a script: the reviewer agents' frontmatter and text
out=$(cat "$S/../agents/spec-coverage.md" 2>&1)
check "spec coverage agent: reads the task files" 'the task files (the task file, spec.md, plan.md, tasks.md, reports/build.md)'
check_line "spec coverage agent: the brief as a list" 'Your brief gives:'
check_line "spec coverage agent: the task files as one item" '- the task files (the task file, spec.md, plan.md, tasks.md, reports/build.md);'
check "spec coverage agent: one line per requirement" '`R<n> — <delivered | in part | absent> — <file:line of the change, or none> — test: <file:line, or none> — <the absent part, or nothing>`'
check "spec coverage agent: delivered needs a test of the acceptance" '`delivered`: code and a test that asserts the acceptance.'
check "spec coverage agent: in part names the absent part" '`in part`: name the absent part'
check "spec coverage agent: the finding line" '`file:line — <in part | absent | outside spec> —'
check "spec coverage agent: proof with whole paths" 'proof: <path:line or path:from-to, at most 4, the spec.md line of the R, or the spec line that it goes past, among them>`'
check_not "spec coverage agent: no bare spec.md in proof" 'proof: <spec.md:line'
check "spec coverage agent: the final message" '`<n> findings: <path>`'
check "spec coverage agent: not the work of the other reviewers" 'You do not hunt for bugs, trace edge cases or judge style'
check "spec coverage agent: outside the spec" 'no requirement, no Decision line and no task of tasks.md asks for'
check "spec coverage agent: Out of scope" 'A hunk that does what Out of scope excludes is also a finding.'
check "spec coverage agent: a file the build evidence explains" 'A file outside plan.md that `reports/build.md` explains is a finding only when its reason serves no requirement.'
check "spec coverage agent: no numbered requirements" 'No numbered requirements in spec.md: nothing to check.'
check "spec coverage agent: the credit line" 'Adapted from mattpocock/skills abeeaf9 (MIT, Copyright (c) 2026 Matt Pocock): skills/engineering/code-review/SKILL.md, the Spec sub-agent.'
for f in facts comment-facts; do
  out=$(cat "$S/../agents/$f.md" 2>&1)
  check "$f agent: the brief gives the memory indexes" 'the memory index paths'
  check "$f agent: try a recorded way before unverified" 'Before an item stays `unverified`, try each way to get the data that a memory note or a CLAUDE.md file names.'
  check "$f agent: unverified says what was tried" '`unverified: tried <what>; <why it cannot be checked: no source, no access, or a decision of the user>`'
  check "$f agent: a how-to only reads" 'A how-to serves only reads, such as a query or a GET, with no question.'
done
out=$(cat "$S/../agents/facts.md" 2>&1)
check "facts agent: no secret in facts.md" 'Write no password, token or key into facts.md.'
out=$(cat "$S/../agents/comment-facts.md" 2>&1)
check "comment facts agent: no secret in the facts file" 'Write no password, token or key into the facts file.'
out=$(cat "$S/../agents/spec-check.md" 2>&1)
check "spec check agent: the brief gives the memory indexes" 'the memory index paths'
check "spec check agent: an unverified fact that a named source could settle" '9. an `unverified` fact that a source named in a memory index or a CLAUDE.md file could settle;'
out=$(cat "$S/../agents/diff-reviewer.md" 2>&1)
check "diff reviewer agent: confirm before a report" 'Before you report code as unneeded or repeated, confirm that no caller, no requirement and no test needs it. Cite the lines that show it. If you cannot cite them, report no finding.'
check "diff reviewer agent: a test of the task's change is not a need" "If you cannot cite them, report no finding. Do not count a test that the task's change adds as a need. Only a test that was there before the task's change counts."
check "diff reviewer agent: never-cut code" 'Report no finding that removes or weakens validation at a trust boundary, error handling that prevents data loss, security code or accessibility code.'
check "diff reviewer agent: the concrete cost" 'Name the concrete cost of each finding. A style preference with no cost is no finding.'
check "diff reviewer agent: the limit is the lens" 'report every issue of your lens that you can cite evidence for.'
check "diff reviewer agent: the credit line" 'The rules under "For the simplicity lens" are adapted from DietrichGebert/ponytail ebd8654 (MIT, Copyright (c) 2026 DietrichGebert)'
check "diff reviewer agent: no evidence, no finding" 'No evidence, no finding.'
check "diff reviewer agent: a duplicate names the other place" 'code that repeats what the repo or the change already has: name the other place;'
out=$(cat "$S/../agents/sweep.md" 2>&1)
check "sweep agent: focus, moved code" 'moved or extracted code that lost a guard'
check "sweep agent: focus, dataclass default" 'a dataclass default that is evaluated once'
check "sweep agent: focus, lock scope" 'a lock scope that became smaller'
check "sweep agent: focus, predicate side effect" 'a predicate with a side effect'
check "sweep agent: focus, setup and teardown" 'setup and teardown asymmetry in tests'
check "sweep agent: focus, config default" 'a flipped config default'
check "sweep agent: only what no report lists" 'no report of the round lists'
check "sweep agent: mechanism and trigger" 'A listed finding covers a defect only when both its mechanism and its trigger are the same.'
check "sweep agent: another trigger is a new defect" 'The same line with another trigger is a new defect: report it.'
check "sweep agent: the known findings" 'grep the known findings once'
check "sweep agent: the known findings only when the brief names them" 'Then, when your brief names a known findings file, grep the known findings once'
check "sweep agent: a delta round" "look only at what is reachable from the delta's changed lines"
check "sweep agent: no evidence, no finding" 'No evidence, no finding.'
check "sweep agent: no cap" 'no cap on the number of findings'
check "sweep agent: an empty report" 'the report is the single line `No findings.`'
check "sweep agent: the final message" '`<n> findings: <path>`'
check_not "sweep agent: no hash() item" 'hash()'
check "sweep agent: the credit line" 'The sweep and its focus list come from the built-in /code-review of Claude Code 2.1.326, written in our own words: no text copied.'
out=$(awk 'NR == 1 && $0 == "---" {f = 1; next} f && $0 == "---" {exit} f' "$S/../agents/sweep.md" 2>&1)
check_line "sweep agent: named sweep" 'name: sweep'
out=$(cat "$S/../agents/edge-case-hunter.md" 2>&1)
check "edge case agent: pitfall, JS" 'JS falsy zero and `==` coercion'
check "edge case agent: pitfall, Python" 'Python mutable default arguments'
check "edge case agent: pitfall, Go" 'Go writes to a nil map and range variable capture'
check "edge case agent: pitfall, time" 'timezone and DST'
check "edge case agent: pitfall, float" 'float equality'
check "edge case agent: the version gate" "A pitfall counts only when the repo's declared language version still has it"
check "edge case agent: no declared version, every pitfall counts" 'With no declared version, every pitfall counts.'
check "edge case agent: no code, no pitfall" 'A diff with no code gives no pitfall finding.'
check "edge case agent: the wrapper condition" 'when the diff adds or changes a type that wraps another (a cache, a proxy, a decorator, an adapter)'
check "edge case agent: the wrapper calls the wrapped object" 'each method goes to the wrapped object and not back through a registry, a session or a global'
check "edge case agent: the wrapper forwards" 'the wrapper forwards each method that its callers use'
check "edge case agent: the wrapper item names two checks" 'an adapter), make two checks.'
check "edge case agent: the wrapper forward check is a sentence of its own" 'Check that the wrapper forwards each method that its callers use.'
check "edge case agent: wasted work" 'repeated I/O, independent operations in sequence, blocking work at startup or on a hot path'
check_not "edge case agent: no SQL injection item" 'SQL injection'
check "edge case agent: the credit line" 'The language pitfalls, the wrapper check and the wasted work of step 1 come from the built-in /code-review of Claude Code 2.1.326, written in our own words: no text copied.'
check "edge case agent: the accepted outcomes, in each round" '**The accepted outcomes**, in each round, a delta round too:'
check "edge case agent: the whole plan" 'read the whole plan.md'
check "edge case agent: a plan line that nothing shows" 'when the code contradicts it or nothing shows it'
check "edge case agent: what the finding on a plan line names" 'the bad outcome and what would settle it'
check "edge case agent: a decision that does not name the outcome" 'a decision of the user whose text does not name the bad outcome'
check "edge case agent: a decision is asked about one time" 'The known findings hold the lines that an earlier round asked about: do not report them again.'
check "edge case agent: an outcome that an earlier round named" 'Do not ask again about an outcome that an earlier round named for this decision.'
check "edge case agent: a decision of the user is the exception" 'There is one exception, a decision of the user.'
check "edge case agent: a new outcome of a known decision" 'A new outcome of the same decision is a finding.'
check "edge case agent: a delta round reads these lines too" 'In a delta round, check only the claims the delta touches, and all the accepted outcomes.'
check "edge case agent: no plan in make:review" 'In make:review there is no plan.md: skip this item.'
check "edge case agent: the finding line for a decision" 'For a decision of the user, the kind is `intent`, `file:line` is the line of the decision, and the trigger quotes it.'
out=$(awk 'NR == 1 && $0 == "---" {f = 1; next} f && $0 == "---" {exit} f' "$S/../agents/spec-coverage.md" 2>&1)
check_line "spec coverage agent: named spec-coverage" 'name: spec-coverage'
out=$(cat "$S/../agents/rollout.md" 2>&1)
check "rollout agent: six questions, no others" 'Ask these six questions and no others:'
for k in 'Two versions at once' 'The rollback' 'What starts by itself' 'Default values' 'Load' 'Documents'; do
  check "rollout agent: the question $k" "**$k.**"
done
check "rollout agent: the switch and the first run" 'what switches it off, and how much data does the first run touch?'
check "rollout agent: no sign, stop" 'write the report as the single line `No findings: the change has no sign of a rollout.` and stop'
check "rollout agent: what a finding names" 'who is hit, what happens, and the lines that show it'
check "rollout agent: a number that only production has" 'A number that only production has is no reason to drop the finding: name the number and a way to get it.'
check "rollout agent: the decision files come later" 'stay unread until step 3'
check "rollout agent: a decision that names the outcome" 'A decision of the user that names the bad outcome settles the finding: drop it.'
check "rollout agent: a decision that does not name the outcome" 'A decision that does not name it settles nothing: keep the finding, quote the decision and name the outcome.'
check "rollout agent: the known findings" 'Do not report one that is there.'
check "rollout agent: a decision that an earlier round asked about" 'When a finding quotes a decision, grep for the file of the decision too: an earlier round can have asked about this decision at another place.'
check "rollout agent: an outcome that an earlier round named" 'Do not ask again about an outcome that an earlier round named for this decision.'
check "rollout agent: a new outcome of a known decision" 'A new outcome of the same decision is a finding.'
check_not "rollout agent: the limit is not the whole decision" 'Do not ask about it again.'
check "rollout agent: the PR description in make:review" 'question 6 also covers the PR description'
check "rollout agent: the finding line" '`file:line — <versions | rollback | self-start | default | load | documents> —'
check "rollout agent: a line of the old code" 'Name a line of the old code in the field before `proof`, in the form of `show.sh`: `<repo>@<commit>:<path> <from>-<to>`.'
check "rollout agent: the final message" '`<n> findings: <path>`'
check_not "rollout agent: no question about silent failures" 'silent failure'
out=$(awk 'NR == 1 && $0 == "---" {f = 1; next} f && $0 == "---" {exit} f' "$S/../agents/rollout.md" 2>&1)
check_line "rollout agent: named rollout" 'name: rollout'
for a in diff-reviewer edge-case-hunter verification-gap spec-coverage rollout sweep; do
  out=$(awk 'NR == 1 && $0 == "---" {f = 1; next} f && $0 == "---" {exit} f' "$S/../agents/$a.md" 2>&1)
  check_line "$a agent: on opus" 'model: opus'
  [ "$a" = diff-reviewer ] || check_line "$a agent: effort high" 'effort: high'
done

# not a script: the coding rules text
out=$(cat "$S/../skills/apply_coding_rules/SKILL.md" 2>&1)
check_line "coding rules: never cut" '**Never cut**:'
check_line "coding rules: never cut, the condition first" '- When you write the minimum code, do not cut these items:'
check_line "coding rules: never cut validation" '  - validation at a trust boundary;'
check_line "coding rules: never cut error handling" '  - error handling that prevents data loss;'
check_line "coding rules: never cut security" '  - security;'
check_line "coding rules: never cut accessibility" '  - accessibility;'
check_line "coding rules: never cut what the user asked for" '  - anything that the user asked for.'
check_line "coding rules: moved code keeps its checks" '- Code that you move or merge keeps its error handling and its validation.'
check_line "coding rules: a check, not its copy" '- The rule keeps a check, not its copy. A check that runs twice can become one run, when a test shows that the behavior stays the same.'
check_line "coding rules: the standard library first" '- Use the standard library or the platform first, unless the project has its own.'
check_line "coding rules: no dependency for a few lines" '- Do not add a dependency for a few lines.'
check_line "coding rules: a comment only for a why" '- Write a comment only for a why that the code cannot show.'
check_line "coding rules: the option correct on the edge cases" '- Between two options of the same size, take the one that is correct on the edge cases.'
check "coding rules: the credit line" 'adapted from [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail) ebd8654 (MIT, Copyright (c) 2026 DietrichGebert): skills/ponytail/SKILL.md.'
check_line "coding rules: the test-first rule stays" '- Write a failing test that states the expected behavior, run it, and confirm it fails for the right reason.'

# not a script: the task skill's text, which no script runs
out=$(cat "$S/../skills/task/SKILL.md")
check "task skill: a spec line holds back the later steps" 'A `spec:` line: spec is not finished, and no later step runs before it is.'
check "task skill: the Light set" '| Light | opus high | sonnet high | opus high | opus high | opus medium |'
check "task skill: the Normal set" '| Normal | opus high | opus high | opus xhigh | opus high | opus medium |'
check "task skill: the Heavy set" '| Heavy | opus high | opus high | opus xhigh | opus xhigh | opus medium |'
check "task skill: what the review line sets" 'The review line sets the model and the effort of the agent that runs the review step and its triage.'
check "task skill: the reviewers' values" 'All the reviewers run on opus. `make:edge-case-hunter`, `make:verification-gap`, `make:spec-coverage`, `make:rollout` and `make:sweep` run at their own effort, high.'
check_not "task skill: diff-reviewer not on sonnet" '`make:diff-reviewer` runs on sonnet.'
check "task skill: six reviewers in the first round, three later" 'the first round: six reviewers on the whole change; later rounds: three on the commits no round has reviewed; in both, the rollout reviewer when the round needs it'
check "task skill: the fix row takes the low rows in one session" '| `fix` | the user'"'"'s decision on the open rows; then all open `low` rows of review rounds in one session, or one other row; each fix a failing test first and a wip commit of its own | the decision |'
check_not "task skill: not one finding per session" 'one finding per session'
check "task skill: the offer asks four questions in one call" 'one AskUserQuestion call with four questions'
check_line "task skill: the form has review_rounds" '     review_rounds: 4'
check_line "task skill: the form has decide" '     decide: ask'
check "task skill: finish runs on the values of record" 'finish takes those of record'
check "task skill: the flag answers the questions of the step agent" 'With `decide recommendation` on the `auto: on` line, answer the questions of the step agent yourself'
check "task skill: the flag keeps three stops" 'Show the questions to the user as today when the answer changes the Decision or a requirement of spec.md, when it pushes, or when no answer keeps the requirements.'
check "task skill: a question of a step agent has its options and a recommendation" 'Give each question its options and a recommendation.'
check "task skill: a bad review_rounds asks for a whole number" 'for `review_rounds` a whole number from 0 to 99'
check "task skill: on no the limit is not used" 'The limit answer is also not used.'
check "task skill: no file before a valid limit" 'No file is written before the limit is valid.'
check "task skill: Other refers to the range, not a second copy" 'A value is valid when it is a whole number in that range, digits only.'
check "task skill: 0 asks before every round" '0 asks before every round, also the first one.'
check "task skill: the default limit" 'The default is 4.'
check "task skill: the question says that the count starts again" 'The text of the question says: "After the outside review, the count starts again from zero."'
check "task skill: the offer has Edit each value" 'Edit each value'
check "task skill: each set has a preview" 'a `preview` with its five step lines'
check "task skill: Other on the set question goes on as Edit each value" 'On yes and an "Other" answer to the set: go on as "Edit each value".'
check "task skill: a set named in Other gives the current values" 'When its text names a set, the values of that set are the current values.'
check "task skill: values named in Other replace only their steps" 'When its text names valid values, they replace the current values of their steps. A valid value that names no step changes no current value.'
check "task skill: the form is two calls" 'two AskUserQuestion calls'
check "task skill: the form starts at the current values" 'The current values are Normal, or the values of an existing'
check "task skill: the form keeps the values that Other gave" 'the values of an existing `<ctx>/options`, unless an "Other" answer to the set gave them.'
check "task skill: a bad current value gives Normal" 'A bad value in `<ctx>/options` as a current value gives the Normal value of that step.'
check "task skill: no file before five valid values" 'No file is written before all five values are valid'
check "task skill: on no the set is not used" 'The set answer is not used'
check "task skill: on no auto: true becomes false" 'On no: when `<ctx>/options` says `auto: true`, change that line to `auto: false`'
check "task skill: before spec on a task with a plan, redo" 'redo the spec: a new spec and the process from the start'
check "task skill: no question for words that redo the spec" 'words that already say to redo the spec'
check "task skill: no question for a changed answer" "words that change an answer of spec.md's Open questions"
check "task skill: no question after a redirect to spec" 'a `redirect:` line that names spec'
check "task skill: a new task from a task with a plan is related" 'from a task with a `has:` line for plan.md gets the `**Related**` line'
check "task skill: the final report lists each decision with no question" 'The report lists each decision with no question'
check "task skill: the final report greps the notes" 'grep -F '"'"' note: no question: '"'"' "<ctx>/log.md"'
check_not "task skill: not one grep of the log each" 'record and the report at the end of an auto run each grep the log for one thing'
check "task skill: record greps the log for two things" 'record greps the log for two things: the `not checked` notes and the `no question:` notes'
check "task skill: fix greps the log for one note" 'fix greps it for the `no question:` note of a `low` finding that the history cannot match'
check "task skill: the file table has questions.md" '| `questions.md` | a step that waits for the user (rule 16) |'
check "task skill: answers to questions.md are input" 'With an `asks:` line, words that answer the questions of `<ctx>/questions.md` are such input.'
check "task skill: answers go to the waiting step, also after a redirect" 'Such words go to the step that waits, also when a `redirect:` line names another step.'
check "task skill: auto, the note of the call goes to the first step of the run" 'and the note of this call goes to that step.'
check "task skill: auto, the user can answer in a later call" 'So the user can also end the session and answer in a later call'
check "task skill: auto, SendMessage fails" 'When SendMessage fails, launch the step again with the reply as its note.'
check "task skill: STEP ASKS after rule 16" '`STEP ASKS` when the step waits for the user, after rule 16, with the questions above it'
check "task skill: rule 12 goes on after asks" 'On `interrupted:` or `asks:`, on a `spec:`'
check "task skill: rule 16" '**A step that waits.**'
check "task skill: rule 16 logs the wait" '<scripts>/step.sh asks "<ctx>" "<step>"'
check "task skill: rule 16 questions with a recommendation" 'each with its recommendation or default'
check "task skill: rule 16 the step reads questions.md first" 'The step then reads questions.md first'
check "task skill: rule 16 what clears the wait" 'The next `started` or `done` line of any step clears the `asks:` line.'
check "task skill: rule 16 spec stage 3 keeps Open questions" "spec's stage 3 keeps its questions in spec.md's Open questions."
check "task skill: rule 16 a skip of the waiting step clears the wait" 'A `skip` line of the waiting step also clears it. A `skip` line of `review full` also clears a waiting `review`.'
check_line "task skill: rule 16, a heading line" '16. **A step that waits.**'
check_line "task skill: rule 16 the wait, a list line" '    - Before a step waits for the user'"'"'s answer, it writes the questions to `<ctx>/questions.md` and runs `<scripts>/step.sh asks "<ctx>" "<step>"`.'
check_line "task skill: rule 16 the file, a list line" '    - The file has a `# Questions: <step>` heading, the date and the time, and the questions, numbered, each with its recommendation or default. A new wait writes the file again.'
check_line "task skill: rule 16 the State block, a list line" '    - The State block then has an `asks:` line, and `next:` is that step, also after the session ends.'
check_line "task skill: rule 16 a later call, a list line" '    - A later call with words gives them to that step as its note (item 4). The step then reads questions.md first, goes on from its files (rule 12) and writes each answer into the file that owns it.'
check_line "task skill: rule 16 what clears the wait, a list line" '    - The next `started` or `done` line of any step clears the `asks:` line. A `skip` line of the waiting step also clears it. A `skip` line of `review full` also clears a waiting `review`.'
check_line "task skill: rule 16 spec stage 3, a list line" "    - spec's stage 3 keeps its questions in spec.md's Open questions."
check "task skill: empty call shows the state and the next step" 'No arguments: show the state in a few lines and the step that `next:` names.'
check "task skill: empty call says whether the step needs input" "Say whether that step needs the user's input"
check "task skill: empty call, the answers of spec" 'the answers of spec (a `spec:` line at stage 3)'
check "task skill: empty call, rows with no decision" 'rows with no decision (the `review:` line'
check "task skill: empty call, low rows need no input in auto mode" 'in auto mode the `low` rows of a review round need none'
check "task skill: empty call, a step that waits" 'a step that waits (an `asks:` line)'
check "task skill: empty call, an interrupted step" ' an `interrupted:` step '
check "task skill: empty call shows questions.md" 'With an `asks:` line, also show the questions as `<ctx>/questions.md` has them.'
check "task skill: empty call at next comments" 'At `next: comments` the first answer is "analyze the PR'"'"'s comments".'
check "task skill: empty call, answer the questions" '"answer the questions"'
check "task skill: in auto mode, the step of items 3 to 5 starts the run" 'else, that step is the first step of a run (Auto mode, item 3)'
check "task skill: auto 3.3 is the question of the empty call" 'The question of an empty call (item 3) is this question.'
check "task skill: empty call at next none" 'show the state in a few lines and what the user can ask for'
check "task skill: empty call, other words go on from item 4" "Words in the Other field, or a plain reply, become the call's arguments, and the decision goes on from item 4"
check_line "task skill: empty call, the question and its lead line" '   With an `asks:` line, also show the questions as `<ctx>/questions.md` has them. Else, with no `interrupted:` line, at `next: finish` with no `auto: on` line, and at `next: pr`, run the step with no question. Its own question comes before it acts. Else run `<scripts>/preview.sh "<workspace>" <task>`: it prints what the `next:` step will do, and it writes nothing. Then ask one question: "Continue" or "Not now" (AskUserQuestion when the session has it). These rules apply to the question and its answers:'
check_line "task skill: empty call at next comments, a list line" '   - At `next: comments` the first answer is "analyze the PR'"'"'s comments".'
check_line "task skill: empty call, answer the questions, a list line" '   - With an `asks:` line, the first answer is "answer the questions". Ask for the answers in plain text. The reply is the call'"'"'s arguments (item 4).'
check_line "task skill: empty call, Continue, a list line" '   - On Continue: the step that `next:` names.'
check_line "task skill: empty call, other words, a list line" "   - Words in the Other field, or a plain reply, become the call's arguments, and the decision goes on from item 4."
check_line "task skill: empty call at next none, a line of its own" '   `next: none`: show the state in a few lines and what the user can ask for (the PR'"'"'s comments, a full review, an updated record); stop.'
check_line "task skill: empty call, the preview of the first answer, a list line" '   - The lines of preview.sh are the `preview` of the first answer. Without AskUserQuestion, show them as text above the question.'
check_not "task skill: empty call, finish and pr come before the preview, not as a list line" '   - Apply this rule only with no `interrupted:` or `asks:` line.'
check_line "task skill: empty call in auto mode, a list line" '   - With an `auto: on` line and no `auto: stop:` line, preview.sh prints the run. On Continue, the run starts (Auto mode, item 3) and asks no question between the steps. With an `auto: stop: options has a bad value` line, ask for a value with no preview.'
check_line "task skill: empty call, Not now, a list line" '   - On Not now: run nothing and write nothing. Say what the next call runs.'
check_not "task skill: no old answers of the empty call" '"continue" or "something else"'
for f in "$S"/../skills/task/steps/*.md "$S/../skills/review/SKILL.md"; do
  out=$(cat "$f")
  check_not "$(basename "$(dirname "$f")")/$(basename "$f"): no preview question" 'preview.sh'
done
out=$(cat "$S/../skills/task/SKILL.md")
check "task skill: rule 9, the one exception is auto mode" 'The one exception is for a step agent of auto mode (its brief says so) whose State block has an `auto: on` line.'
check "task skill: rule 9, a project rule does not stop a wip commit" 'There, a project rule that asks for an approval per commit does not stop a wip commit of rule 4.'
check "task skill: in a step agent, the wip commits bullet" "**The wip commits.** The \`auto: on\` line of the State block carries the user's approval of every wip commit of the run (rule 9)."
check "task skill: in a step agent, the approval is not the brief" 'The approval does not come from the brief, which is an agent message.'
check "task skill: in a step agent, resolve.sh prints the auto: on line" 'and `resolve.sh` prints it as the `auto: on` line.'
check "task skill: in a step agent, no auto: on line, the project rule holds" 'with no `auto: on` line in the State block, a project rule that asks for an approval per commit holds: ask as it says;'
check "task skill: in a step agent, the auto: lines except the approval" "The \`auto:\` lines and items 2 and 3 of this section are the main session's, except the approval of the wip commits (below)."
check "task skill: a step agent reads the auto: on line for the approval" 'Its State block still gives the approval of the wip commits by the `auto: on` line (Auto mode, item 5).'
check "task skill: in a step agent, a wip commit with no question" 'make each wip commit of rule 4 with `commit.sh wip` and no question, the `fix r<n> checks` commit included;'
check "task skill: in a step agent, a project rule does not change it" 'a project rule that asks for an approval per commit does not change this;'
check "task skill: in a step agent, a question of the step does not ask for the commit" 'does not also ask to approve the wip commit. After the answer, commit with no second question.'
check_not "task skill: the brief does not carry the approval of the wip commits" "The user's yes to auto mode approved every wip commit of this run"
check "task skill: the wip commit note has the no question form" '"no question: wip commit <label> in <repo> — <path:line of the project rule>"'
check "task skill: rule 4, every other commit needs the question" 'Every other commit still needs the question: a revert, anything by plain `git commit`.'
check "task skill: rule 4, finish needs no question" 'finish needs no question for its fetch, its squash (`<scripts>/commit.sh squash`), its rebase and its merge'
check "task skill: rule 4, commit.sh plan fetches" '`<scripts>/commit.sh plan`'
check "task skill: the finish row" '| `finish` |'
check "task skill: finish and outside can be dropped" 'for `review`, `review full`, `outside`, `finish`, `record`, `pr` or `comments`'
check "task skill: rule 4, NOT COMMITTED is reported" '`NOT COMMITTED` from the script: report its reason and go on; never work around it.'
check "task skill: the offer says that a yes approves the wip commits" 'The text of the first question says: "A yes approves every wip commit of the run."'
check_not "task skill: no offer at the end of spec" 'Offer auto mode at the end of spec'
check_not "task skill: the spec row does not stop for auto mode" 'then auto mode: yes or no, and the set'
check "task skill: the plan row stops for the offer" '| with no plan.md: auto mode or by hand, the set and the limit; a changed decision |'
check "task skill: the offer comes at the first call after spec" 'Offer auto mode at the first call after spec'
check "task skill: the first call at plan asks the offer" 'A call first asks the offer of auto mode (Auto mode, item 2) when all three are true:'
check_line "task skill: the offer condition on next: plan and plan.md" '- the State block has `next: plan` and no `has:` line for plan.md;'
check_line "task skill: the offer condition on auto: on" '- the State block has no `auto: on` line;'
check "task skill: the offer in place of the preview and of continue" 'The offer comes in place of item 3'"'"'s preview and of its question "Continue" or "Not now".'
check "task skill: the first question" '"Auto mode or by hand?"'
check "task skill: the first question, its end rule and its text are three sentences" 'the no "By hand: plan in this session". Except at the first call after spec, "By hand" ends the call. The text of the first question says:'
check "task skill: the by hand answer" '"By hand: plan in this session"'
check "task skill: by hand ends the call except at the first call after spec" 'Except at the first call after spec, "By hand" ends the call.'
check_not "task skill: by hand does not run plan at every next: plan" 'at another `next:`, "By hand" ends the call'
check "task skill: by hand runs plan" 'Then, at the first call after spec, plan runs by hand in this call (What this call runs); else end as rule 3 says.'
check "task skill: on no nothing is written" 'else write nothing'
check "task skill: an Other answer becomes the arguments" 'its words become the call'"'"'s arguments, and the decision goes on from item 4. The offer does not come again in this call.'
check "task skill: the note goes to plan in both modes" 'The note of this call goes to plan in both modes.'
check "task skill: the offer in place of the interrupted question" 'With an `interrupted:` plan, it comes in place of the question whether to go on with it.'
check_line "task skill: a call with words also gets the offer first" '- items 3 or 4 select plan.'
check "task skill: both answers go on with plan" 'Both "Auto mode" and "By hand" go on with plan.'
check "task skill: a yes starts the run in this call" 'Then start the run (item 3) in this call.'
check "task skill: words that ask for auto mode get the offer" 'Offer it also when plain words ask for auto mode'
check "task skill: the offer without AskUserQuestion" 'Without AskUserQuestion, ask the same four questions in plain text, with the table of the sets.'
out=$(awk '$0 == "     ```text" {f = 1; next} f && $0 == "     ```" {exit} f' "$S/../skills/task/SKILL.md" | wc -l | tr -d ' ')
check_line "task skill: the options form has eight lines" '8'
out=$(cat "$S/../../../README.md")
check "README: the Light set" '| Light | opus high | sonnet high | opus high | opus high | opus medium |'
check "README: the Normal set" '| Normal | opus high | opus high | opus xhigh | opus high | opus medium |'
check "README: the Heavy set" '| Heavy | opus high | opus high | opus xhigh | opus xhigh | opus medium |'
check "README: what the review line sets" 'The review line sets the model and the effort of the agent that runs the review step and its triage.'
check "README: the reviewers' values" 'All the reviewers run on opus. `make:edge-case-hunter`, `make:verification-gap`, `make:spec-coverage`, `make:rollout` and `make:sweep` run at their own effort, high.'
check_not "README: diff-reviewer not on sonnet" '`make:diff-reviewer` runs on sonnet.'
check "README: auto mode fixes low findings without a question" 'In auto mode, fix takes the `low` (cosmetic) findings of a review round without a question'
check "README: auto mode asks about medium and high findings" 'It asks you about `medium` and `high` findings and about the PR'"'"'s comments, as before.'
check "README: auto mode decides on a rewrite" 'When a function already has two fixes of such findings, fix itself decides whether to rewrite it.'
check "README: the rewrite that auto mode asks about" 'It asks you before a rewrite that changes spec.md or plan.md, or the option that you chose for a comment.'
check_line "README: low patch and plan findings, a list line" '- it fixes the `patch` and `plan` findings;'
check_line "README: low defer findings, a list line" '- it sets the `defer` findings to later;'
check_line "README: low intent findings, a list line" '- it decides the `intent` findings itself.'
check "README: answer later" 'You can end the session and answer later'
check "README: an answer in a later call" '/make:task 2 later'
check "README: the files table has questions.md" '| `questions.md` | The questions of a step that waits for you |'
check "README: the empty call shows the preview" '`/make:task` with no words shows the state, the next step and whether that step needs your input. It also shows what the step will do, for example the tasks of a build phase or the rows that fix takes. Then it asks: Continue, or Not now. At `finish` and `pr`, when no step is interrupted, it runs the step at once, because the step asks its own question. In auto mode, finish is a step of the run.'
check_not "README: no old answers" 'Then it asks: continue, or something else.'
check_line "README: the form has review_rounds" 'review_rounds: 4'
check "README: the review_rounds range" 'a whole number from 0 to 99'
check "README: the default limit" '4 by default'
check "README: 0 asks before every round" '0 asks before every round'
check_not "README: no fifth round" 'before the fifth and each later review round'
check_not "README: no four rounds" 'four rounds'
check_line "README: the cost of auto mode, one idea in one sentence" 'It costs more than the steps by hand may suggest. It runs the steps with no pause. Review can run as many rounds as `review_rounds` allows, each with three to seven reviewers. After the outside review, the count starts again, so a run can have up to two times that number with no question.'
check_not "README: the offer is not at the end of spec" 'When spec ends, `/make:task` asks whether to go on in auto mode'
check_not "README: the spec row does not wait for auto mode" 'then auto mode and its set'
check "README: spec sends you to a new session" 'When spec ends, it sends you to a new session'
check "README: the first call after spec asks" 'There, the first `/make:task` asks: auto mode or by hand, the set of values, the review round limit, and who answers the questions of the steps.'
check "README: the steps of an auto run" 'On auto mode, that session runs plan, build, review, fix, outside, finish and record.'
check "README: the spec row waits for your answers" '| `spec` | Gathers the facts at the code, lays out the options and the questions; after your answers writes the decision and the requirements, and has an agent check it | Your answers |'
check "README: the plan row waits for the offer" '| The first call after spec: auto mode or by hand, the set, the review round limit and who answers the questions of the steps |'
check "README: a yes approves the wip commits" "A yes to auto mode approves every wip commit of the run, also when the project's CLAUDE.md or AGENTS.md asks for an approval per commit."
check "README: the mattpocock/skills source" '| [mattpocock/skills](https://github.com/mattpocock/skills) | commit abeeaf9 | MIT, Copyright (c) 2026 Matt Pocock |'
check "README: the DietrichGebert/ponytail source" '| [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail) | commit ebd8654 | MIT, Copyright (c) 2026 DietrichGebert |'
check "README: the /code-review source" '| The built-in `/code-review` of Claude Code | 2.1.326 | unverified |'
check "README: the /code-review source, no text copied" 'written in our own words: no text copied. |'
check "README: twelve agents" 'the twelve agents the steps launch'
check_not "README: not eleven agents" 'the eleven agents'
check "README: three reviewers ask LSP" 'Three reviewers of the `review` step ask Claude Code'"'"'s `LSP` tool'
check_not "README: not two reviewers ask LSP" 'Two reviewers of the `review` step'
check_not "README: not ten agents" 'the ten agents'
check "README: the finish row" '| `finish` | Squashes the wip commits, rebases onto the base or merges it in by one rule, resolves conflicts, runs the task'"'"'s tests and the build | By hand: one question at its start |'
check "README: the review row waits for nothing" '| `review` | Fetches the base branch; reviewers find and judge; no code changes | — |'
check "README: the record row" '| `record` | The outcome and the PR description, on the final history | — |'
check "README: the pr row" '| `pr` | Opens the PR or MR with the description, or pushes the new commits and updates the open one | Always asks |'
check "README: the pr-check row" '| `pr-check` | Only when you ask: watches the CI of the PR, fixes what the PR breaks, notifies you | One question at its start |'
check "README: the fix row takes the low findings in one session" '| `fix` | Your decision; then all `low` findings of the review in one session, or one other finding; for each: a failing test, the fix, a commit | Your decision |'
check_not "README: not one finding per session" 'One finding per session'
check "README: the questions page row" '| `questions.html` | The open questions of spec as a page, with a reply to copy |'
out=$(cat "$S/../../../README.md")
check "README: the proof row" '| `proof` | Only when you ask, after a build phase: runs the change for real and keeps each run in `proofs/<date_time>/` | One question before a run |'
check "README: proof runs by hand" 'spec, pr, pr-check, proof and comments run by hand'
check "README: the proofs row" '| `proofs/` | Each proof run: `summary.md` and `data/`, one folder per run |'
check "README: the outside row" '| `outside` | One time, after the last clean review round: two commands of other plugins look for silent failures and bugs in the finished change; each finding is checked at the code and goes to `fix` | — |'
check_line "README: the section on the outside review" '## The outside review'
check "README: when the outside review runs" 'After the last clean review round and before `finish`, the `outside` step runs one time for a task. It runs two commands of other plugins at the same time:'
check "README: the plugin of the outside review" 'The first command needs the plugin `pr-review-toolkit`. When it is not installed, `start` offers to install it. A no holds for this task.'
check "README: the outside review without the plugin" 'Without the plugin, the step runs `/code-review` alone, and its report says `not checked: silent failures`.'
check "README: the words that drop and repeat the outside review" '`/make:task without outside review` drops the step. `/make:task without review` drops the review rounds and this step. `/make:task run the outside review again` runs it again.'
check "README: the permission mode of the outside review" 'Use the permission mode `auto` for this step. In `default` and `acceptEdits`, the commands ask for approval, and an auto run waits there.'
check "README: proof offers a screenshot tool" 'When a change has a UI and the session has no screenshot tool, `proof` offers to install `playwright` or `chrome-devtools-mcp`.'
check "README: the offer of a plugin needs python3" 'The offer of a plugin needs `python3`.'
check "README: the limit after the outside review" 'After the outside review, the count starts again from zero.'
check "README: the values of the outside step" 'outside runs on the values of review.'
check_not "README: the values of the outside step, one time" 'The outside step takes the model and the effort of the review line.'
check_not "README: no old status" 'has not been run on a real task yet'
check "README: the status" 'The flow is in use on real tasks.'
out=$(cat "$S/../NOTICE.md")
check "NOTICE: the mattpocock/skills row" '[mattpocock/skills](https://github.com/mattpocock/skills), commit abeeaf9: `skills/engineering/code-review/SKILL.md`, the Spec sub-agent | MIT, Copyright (c) 2026 Matt Pocock: `licenses/mattpocock-skills-LICENSE.txt` |'
check "NOTICE: the DietrichGebert/ponytail row" '[DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail), commit ebd8654: `skills/ponytail/SKILL.md` and `skills/ponytail-review/SKILL.md` | MIT, Copyright (c) 2026 DietrichGebert: `licenses/ponytail-LICENSE.txt` |'
check "NOTICE: the /code-review source" 'the built-in `/code-review` of Claude Code 2.1.326'
check "NOTICE: the /code-review license" 'unverified; no text copied, so no license file'
check "NOTICE: the /code-review row, in our own words" 'written in our own words |'
out=$(head -n 3 "$S/../licenses/mattpocock-skills-LICENSE.txt" 2>&1)
check_line "license copy: MIT" 'MIT License'
check_line "license copy: the copyright" 'Copyright (c) 2026 Matt Pocock'
out=$(head -n 3 "$S/../licenses/ponytail-LICENSE.txt" 2>&1)
check_line "ponytail license copy: MIT" 'MIT License'
check_line "ponytail license copy: the copyright" 'Copyright (c) 2026 DietrichGebert'
out=$(ls "$S/../licenses" | wc -l | tr -d ' ')
check_line "licenses: five files, no file for /code-review" '5'
out=$(ls "$S/../agents"/*.md | wc -l | tr -d ' ')
check_line "agents: twelve files, as the README says" '12'
out=$(cat "$S/../skills/task/steps/start.md")
check "start: reads the earlier plan lines" 'earlier plan:'
check "start: offers a new block" 'a new block of work'
check "start: offers redo" 'redo: a new spec and the process from the start'
check "start: the Related line" '- **Related**:'
check "start: the id of a new block" '<id>-<slug>'
check "start: Related names each record" 'the record.md beside each that exists'
check "start: Related paths are absolute, so a new worktree finds them" 'record.md that exist, absolute paths'
check "start: a new block for the PR's comments records comments as next" 'next "<the task'"'"'s folder>" comments'
check "start: comments as next only for a new block here" 'the PR'"'"'s comments and works here'
out=$(cat "$S/../skills/task/steps/spec.md")
check "spec: reads the Related files" '**Related**'
out=$(cat "$S/../skills/task/steps/fix.md")
check "fix step: the low bullet" '**Low findings in auto mode.**'
check "fix step: the low call" 'In auto mode (a step agent: its brief says so), run `<scripts>/review.sh low "<ctx>"` before the decisions.'
check "fix step: the agent decides an intent row" 'For each row that it prints as `to decide:`'
check "fix step: the way of an intent row" 'write its way with `review.sh fixcell`'
check "fix step: a defer row is in deferred.md" 'do not append it again'
check "fix step: the log note in the same Bash call as its decision" 'Log each decision with no question in the same Bash call as the decision.'
check "fix step: the log note" '"no question: r<n> #<k> low <route>: <decision>[ — <why>]"'
check "fix step: a comments round row is asked" 'A row of a comments round is never such a row'
check "fix step: auto mode off asks" 'With auto mode off, ask about every row as below.'
check_line "fix step: the low bullet, a heading line" '   - **Low findings in auto mode.**'
check_line "fix step: the low call, a list line" '     - In auto mode (a step agent: its brief says so), run `<scripts>/review.sh low "<ctx>"` before the decisions. It sets `fix now` on each `low` row of a review round with route `patch` or `plan` and no decision. It sets `later` on each such row with route `defer`. Its lines name each row that it decided.'
check_line "fix step: the intent rows, a list line" '     - For each row that it prints as `to decide:`, read the row whole. Each one is a `low` `intent` row. Decide it yourself with `review.sh decide`: `fix now`, `later` or `leave`. For `fix now`, write its way with `review.sh fixcell`, so that the session that fixes it reads the way.'
check_line "fix step: an intent row decided later goes to deferred.md, a list line" '     - Append each `to decide:` row that you decide `later` to `<ctx>/deferred.md`, as Decisions says.'
check_line "fix step: a defer row, a list line" '     - A `defer` row that the call set to `later` is already in deferred.md: do not append it again.'
check_line "fix step: the log note, a list line" '     - Log each decision with no question in the same Bash call as the decision. `review.sh low` logs the note of each row that it decided. For each `to decide:` row, run `review.sh decide` and `<scripts>/step.sh note "<ctx>" "no question: r<n> #<k> low <route>: <decision>[ — <why>]"` in one Bash call. For `later` and `leave`, give the reason.'
check_line "fix step: a comments round row, a list line" '     - A row of a comments round is never such a row: ask about it as below, at any grade.'
check_line "fix step: auto mode off, a list line" '     - With auto mode off, ask about every row as below.'
check "fix step: low rows first" 'So in auto mode, fix takes the `low` rows first, and the question about the other rows comes in a later fix step.'
check "fix step: no how question for a low row" 'In auto mode, a `low` row of a review round needs no "how" question: its `fix` cell is the way.'
check "fix step: no OK for a low plan row" 'In auto mode, a `low` `plan` row of a review round needs no OK: update them and name the change in the report.'
check "fix step: a bigger fix still stops" 'This is also true for a row that `review.sh low` decided.'
check "fix step: the report lists the decisions" 'List each decision with no question: the row, its grade and its decision, and for `later` and `leave` also why.'
check "fix step: the removal fix bullet" '**A removal fix.** A removal fix removes, merges or narrows a check, a guard, a validation, a fallback, error handling or a branch. Such a fix needs a proof, also for a row that auto mode decided:'
check "fix step: the proof is only for a fix that claims to keep the behavior" 'the proof is only for a fix that claims to keep the behavior: a simplification, a duplicate or unneeded code.'
check "fix step: a fix that must change the behavior gets no proof" 'A fix that must change the behavior gets no proof.'
check "fix step: a row of the outside review" 'In this file, a row of the outside review counts as a row of a review round.'
check "fix step: a fix that must change the behavior gets a failing test first" 'For such a fix, write a failing test first, as the bullet "a failing test first" of step 2 says;'
check "fix step: a fix that must change the behavior also drives an input that stays" 'the failing test of such a fix also drives one input whose result must stay the same.'
check "fix step: the example of an input that stays" 'An example is an input that the guard rejects for a good reason, such as an empty value.'
check "fix step: the assertion for the input that stays holds before and after" 'Before and after the change, the assertion for that input holds;'
check "fix step: the input that stays is a separate test case" 'Put that input in a separate test case, so that its assertion also runs before the change.'
check "fix step: the test of each input before the change" 'before the change, write a test that drives each input that the removed code acts on. Run it: it passes.'
check "fix step: a test that fails before the change is corrected" 'When it fails, correct the test, not the code;'
check "fix step: the shasum of each file before the change" 'note the `shasum` of each file that the change will edit. Then make the change.'
check "fix step: the same test after the change" 'make the change. Then run the same test again: it passes, so the fix keeps the behavior;'
check "fix step: a failed proof, the finding did not hold" 'when it fails after the change, the finding did not hold.'
check "fix step: a failed proof restores the code, checks its shasum, deletes a new test file and makes no commit" 'Restore the code with Edit. Then check that the `shasum` of each file is the same as before the change. Remove the test with Edit. If the proof created the test file, delete that file. Make no commit.'
check "fix step: a failed proof decides every row of the session and asks the user with auto mode off" 'with auto mode off, run `<scripts>/review.sh decide "<ctx>" "did not hold <date>: <the test> fails after the change" r<n> <k>...`, the carried copies of the rows included. Then ask the user, after rule 16: leave the row so, or fix it another way.'
check "fix step: a failed proof is recorded in build.md with cat >>" 'Append the test, its two runs and the failing line to `reports/build.md` under a `## Review fix, <date>` heading. Append with `cat >>` and without reading the file.'
check "fix step: another way after a failed proof" 'For another way, set `fix now` again with `review.sh decide`. Then write the way with `review.sh fixcell`.'
check "fix step: a failed proof in auto mode asks nothing" 'in auto mode, ask nothing: the finding counts as wrong, and nobody does it.'
check "fix step: one note per row of a failed proof in the same Bash call as its decision" 'Run the same `review.sh decide` and a `<scripts>/step.sh note "<ctx>" "no question: r<n> #<k> <verdict> <route>: did not hold — <the test>"` for each of this session'"'"'s rows in one Bash call.'
check "fix step: after a failed proof in auto mode, the report" 'Then go on with step 4.'
check "fix step: a failed proof is the exception to the stop" 'A failed proof of a removal fix is the exception: the bullet **A removal fix** gives its outcome.'
check "fix step: a session fixes the batch or one row" 'A session fixes the batch of low rows, or one other row.'
check "fix step: the batch, from all rounds" 'The batch is every open `low` row of the review rounds, from all rounds, that has the decision `fix now`.'
check "fix step: one session fixes the batch row by row" 'One session fixes these rows one after the other.'
check "fix step: any other row, a session of its own" 'Any other row takes a session of its own: one open row of `review/triage.md`, or the rows that one defect caused.'
check "fix step: the batch selection" 'Else, in both modes, the batch: the lines of `review.sh rows` with `[fix now] low,`, without the rows of a comments round'
check "fix step: take this session's rows" 'take this session'"'"'s rows (below), and ask about no other.'
check "fix step: a batch drops the comments rows" 'In a batch, drop each row whose heading has `pr <N>` or `mr <N>`.'
check "fix step: a drop that leaves no row takes the first fix now row" 'When the drop leaves no row, take the first `fix now` row with the rows the same defect caused, as **This session'"'"'s rows** says.'
check "fix step: a drop that leaves no row reads the rows it takes" 'Read those rows as above, and say that this session takes them.'
check "fix step: the first fix now row keeps a comments row" 'The first `fix now` row of **This session'"'"'s rows** is not a batch: keep it, also when it is a row of a comments round.'
check "fix step: a batch reads the code of each fix just before it" 'an earlier fix of the batch can move its lines.'
check "fix step: the batch bullet" '**A batch.** Fix the rows one by one, in the order of the list.'
check "fix step: one defect stays one fix" 'Rows that one defect caused stay one fix.'
check "fix step: each fix of a batch on its own" 'its failing test first, or a guard test for a fix that changes no behavior, its evidence, its wip commit and its `fixed` decision.'
check "fix step: this session's rows in a batch" 'In the bullets of step 2, "this session'"'"'s rows" means the rows of the fix in work.'
check "fix step: each fix of a batch goes through step 2" 'Each fix goes through the bullets of step 2 on its own'
check_not "fix step: not the bullets of this step" 'the bullets of this step'
check_line "fix step: the batch bullet, a lead line" '   - **A batch.** Fix the rows one by one, in the order of the list.'
check_line "fix step: a row that stops stays fix now, a list line" '     - A row stays `fix now` when its fix is bigger than the row says, or when it has more than one way.'
check_line "fix step: a row that stops is set aside, a list line" '     - Set such a row aside, and fix the other rows. Ask about it at the end, after step 3.'
check "fix step: manual questions wait for the end" 'With auto mode off, the question after a failed removal proof and the OK of a `low` `plan` row also wait for the end, and such a row is set aside until then.'
check "fix step: a failed proof in a batch goes on" 'A row whose removal proof fails gets `did not hold`, its code is restored, and the batch goes on with the next row.'
check "fix step: a failed proof in auto mode, the next row first" 'In a batch, go on with the next row of the batch first.'
check "fix step: a bigger fix in a batch is set aside" 'In a batch, set the row aside, as **A batch** says.'
check "fix step: the checks run once per batch" 'In a batch, run them once, after the last row of the batch.'
check "fix step: a batch that stopped keeps its fixed rows" 'A batch that stopped before its end keeps its fixed rows `fixed`, with their commits, and the next fix call takes its open rows.'
check_not "fix step: not one fix per session" 'One fix per session'
check_not "fix step: not take it" 'take it, and ask about no other.'
check "fix step: the first fix now row without a batch" 'the first `fix now` row of the list, with the rows the same defect caused'
check "fix step: an interrupted serious fix does the parts with no evidence" 'For a serious finding, first do the parts of these bullets of step 2 that its evidence does not show: **A serious finding**, **The test of a serious fix** and **The earlier patches hold**.'
check "fix step: what a serious finding is" 'A serious finding has a verdict that starts with `high` or `medium`, in a round of any kind.'
check_line "fix step: the history call before the first edit" '     - When this session takes a serious finding, run `<scripts>/review.sh history "<ctx>" - r<n> <k>...` with its rows before the first edit.'
check "fix step: the history prints the reason of a rejected finding" 'A `reason:` line stands under each rejected one.'
check_line "fix step: a carried copy is the finding that it repeats" '     - A line that ends with `(carried)` is the finding of an earlier row, written again. When that row is also in the list, take the two lines as one finding, with one question. The mark `decided by auto mode` of that row is also for the copy.'
check "fix step: the history gives the commits of the patches" 'Its `patches:` lines give, for each function, the commits that already fixed a serious finding on it.'
check "fix step: the same name in a different file has its own patches line" 'The same function name in a different file is a different function, with its own line.'
check "fix step: the findings that the history cannot match" 'A `history: no readable function name, same file:` line names the findings that it cannot match. Read them with `review.sh rows`. When one is on the function, use it as a line of the list. Add its commit to the patches when it is a fixed serious finding.'
check "fix step: a put-off finding that the history cannot match" 'When such a finding is `later` or `leave`, ask before the edit. Do not ask for a `low` one when the last line that `grep -F "note: no question: r<n> #<k> low" "<ctx>/log.md"` finds has the decision that the row has now.'
check "fix step: the history of a place with no function name" 'When it says that a place has no function name, read the code there. Then run it again for that row with `"<file>:<line> (<name>, <name>)"` in place of `-`. Write a method as `Store.Get`.'
check_line "fix step: a place whose code is in no function" '     - When the code there is in no function, write one line in the evidence that says so. Then go on with no history.'
check "fix step: the batch takes no history" 'in a round of any kind. The batch takes no history.'
check "fix step: the serious finding bullet" '**A serious finding.** These rules are for each fix with a `high` or `medium` row.'
check "fix step: the rules of a serious finding come before the edit, in build.md with cat >>" 'Do them before the edit, in this order. Append their result to `reports/build.md` with `cat >>` and without reading the file.'
check "fix step: one heading for the appends of a serious fix" 'The first append of a fix writes its `## Review fix, <date>` heading and its rows; the later appends of the same fix write no new heading.'
check "fix step: one line for each combination of the conditions" 'Write the conditions that the place branches on. Then write one line for each combination of them: the input, the right result and the result today.'
check_line "fix step: three conditions, 8 lines" '       - Three conditions give 8 lines.'
check_line "fix step: at most four conditions" '       - With more than four conditions, take the four that are nearest to the finding. Name the others.'
check "fix step: a combination that no input can reach" 'A combination that no input can reach stays in the list, with the reason.'
check "fix step: a place with no condition" 'A place with no condition gets one line that says so.'
check "fix step: each broken combination is in the failing test" 'Each broken combination is an input of the failing test.'
check "fix step: a neighbor that needs a different fix stops the fix" 'When a broken neighbor needs a different fix, or no file states its right result, stop. Say why. Then ask, as for a fix that is bigger than its row. The row stays `fix now`.'
check_line "fix step: a neighbor that stays as it is leaves the failing test and is put off" '       - When the answer is that the neighbor stays as it is, take its case out of the failing test, and keep the result that the case has today. When the correct fix cannot keep that result, stop. Say so. Then ask. Append the neighbor to `<ctx>/deferred.md`, as **Decisions** (step 1) says for a `later`. Do not append it when the answer says that the result of today is right: its case is then a guard test. Then go on with the fix.'
check "fix step: a neighbor does not make the fix bigger" 'A broken neighbor case that the same fix closes does not make the fix bigger than its row. **The third patch** (step 2) says who decides on a rewrite.'
check "fix step: a guard test for a case that is right today" 'a test that already passes is a guard test only for a fix that changes no behavior: say so. The one other guard test is for a case of **A serious finding** that is right today;'
check "fix step: the third patch, no edit yet" 'When a `patches:` line has 2 or more, make no edit yet. Read the whole function. Write a table of all its cases, with the columns of the neighbor cases.'
check "fix step: the third patch, the choice" 'Then choose: rewrite the function in a simpler form, or keep its form and complete the table.'
check "fix step: the third patch, a test for each case" 'In both ways, each case of the table has a test.'
check "fix step: the third patch, no removal proof for a rewrite" 'These tests are the proof of a rewrite, and **A removal fix** is not for it.'
check "fix step: the third patch, the user decides with auto mode off" 'With auto mode off, show the table, the two ways and your recommendation. Then wait for the user (rule 16).'
check "fix step: the third patch, auto mode decides and logs it" 'In auto mode, decide it yourself. Log it: `<scripts>/step.sh note "<ctx>" "no question: r<n> #<k> <verdict> <route>: <rewrite, or complete the table> — <why>"`.'
check "fix step: the third patch, the limit of a rewrite" 'In both modes, ask before a rewrite that changes what spec.md or plan.md says. Also ask before a rewrite that leaves the option chosen for a row of a comments round.'
check "fix step: the smallest change or the chosen rewrite" 'then the smallest change that makes it pass, or the rewrite that **The third patch** chose;'
check "fix step: a chosen rewrite is not a bigger fix" 'A rewrite that **The third patch** chose is not a bigger fix.'
check "fix step: the rejected findings to compare" 'Compare each finding that has a `reason:` line with the finding in work. Compare it also with the broken neighbors that this fix closes. The same function is not enough: the case must be the same.'
check "fix step: the same fix closes a rejected finding with the same case" 'The same fix closes such a finding. This is the one exception to "ask about no other" of step 1.'
check "fix step: a finding put off or left by an answer is asked" 'When its line says `put off or left by an answer`, ask before the edit. On no, the finding keeps its decision.'
check "fix step: on no the fix does not change the case" 'On no, also take its case out of the failing test, and keep the result that the case has today. This case and the case of a neighbor that stays as it is are the two exceptions to "Each broken combination is an input of the failing test".'
check "fix step: on no and a fix that cannot keep the case" 'is an input of the failing test". When the correct fix cannot keep that result, stop. Say so. Then ask.'
check "fix step: the evidence keeps the old decision" 'Write its old decision and its reason into the evidence.'
check "fix step: no fix now on a rejected finding" 'Do not set `fix now` on it: it gets its `fixed` decision together with this session'"'"'s rows.'
check "fix step: a fixed finding leaves the put-off list" 'When `<ctx>/deferred.md` or Deviations and open of record.md has its item, delete the item there.'
out=$(grep -A 1 -F 'and the rejected findings that this fix closes, with their carried copies' "$S/../skills/task/steps/fix.md" | tail -n 1)
check "fix step: the item leaves the put-off list only after the fixed decision" 'When `<ctx>/deferred.md` or Deviations and open of record.md has its item, delete the item there'
check "fix step: the item of the finding in work also leaves the put-off list" 'do this for each of this session'"'"'s rows, for each rejected finding that this fix closed and for each broken neighbor that it closed. When `<ctx>/deferred.md`'
out=$(grep -cF 'delete the item there' "$S/../skills/task/steps/fix.md")
check_line "fix step: the item is deleted in one place" '1'
out=$(cat "$S/../skills/task/steps/fix.md")
check "fix step: a finding with a different defect stays" 'A finding with a different defect does not change.'
check "fix step: the fixed decision of a rejected finding" 'the carried copies of the rows included, and the rejected findings that this fix closes, with their carried copies (`fixed <date>`'
check "fix step: the note of a rejected finding that a fix closes with no question" 'For each rejected finding that this fix closes with no question, log it in the same Bash call: `<scripts>/step.sh note "<ctx>" "no question: r<n> #<k> <verdict> <route>: fixed with <r<n> #<k> of the finding in work>"`'
check "fix step: the Done line of a rejected comments row" 'a row of a comments round, also a rejected one that this fix closes: add `**Done** <date>:`'
check "fix step: the test of a serious fix, the mutations of build.md" 'Do the mutation part of item 4 of `<skill>/steps/build.md` on the new conditions of the fix. The fix takes the place of the phase there.'
check "fix step: the test of a serious fix, its evidence" 'The evidence has a line for each mutation: `file:line`, the change, and caught or the test strengthened.'
check "fix step: the test of a serious fix with no new condition" 'A fix with no new condition gets one line that says so.'
check "fix step: a test for each earlier patch" 'For each commit of the `patches:` lines, name in the evidence a test that holds what it fixed.'
check "fix step: the evidence of an earlier patch" '`grep -nE '"'"'#<k>([^0-9]|$)'"'"' "<ctx>/reports/build.md"` finds the evidence of that fix. Take the lines of that round.'
check "fix step: the round before each row number in the evidence" 'the rows, with the round before each number (`r1 #28, r1 #29`), the test and its red line, the commands and their results;'
check "fix step: an earlier patch with no test gets one" 'A patch with no such test gets one.'
check "fix step: the tests of the earlier patches pass" 'Run these tests: they pass. When one fails, correct the fix, not the test.'
check "fix step: a patch that the user reverses is the one exception" '**A patch that the user reverses.** This is the one exception to "correct the fix, not the test":'
check_line "fix step: a reversed patch needs an approved new result" '     - It is only for a new result that the user approved for the case that the patch fixed. The mark `after fix r<n> #<k>` alone is no approval.'
check_line "fix step: a reversed patch, the evidence comes before the change of its test" '     - Write into the evidence: `r<n> #<k>` of the patch, its test, the old and new results and the approval, quoted. After that, change only this result in the test.'
check "fix step: a reversed patch in a later fix" 'For a later fix, this is the test of that patch.'
check "fix step: a patch that the fix cannot keep, with no approval" 'When the fix cannot keep a patch and there is no such approval, stop. Say so. Then ask;'
check "fix step: the report of a serious fix" 'For a serious finding, also report the neighbor cases that the fix closed. Report the choice of **The third patch** with its reason. Report each rejected finding that the fix closed, with the old decision.'
check "fix step: the report of a reversed patch" 'Report each patch that the user reversed, with its test and the old and new results.'
check "fix step: the rules of a serious finding are not for the batch" 'They are not for the batch.'
out=$(grep -cF 'This is not for the batch;' "$S/../skills/task/steps/fix.md")
check_line "fix step: the two checks after a serious fix are not for the batch" '2'
out=$(grep '^4\. ' "$S/../skills/task/steps/build.md")
check "fix step: the mutations of build.md, at most three, one at a time" 'for at most three new comparisons, bounds, guards or branches, note the file'"'"'s `shasum`, change one with Edit'
check "fix step: the mutations of build.md, the code goes back" 'then Edit the code back and check the `shasum`.'
for f in review comments finish proof; do
  out=$(cat "$S/../skills/task/steps/$f.md")
  check "$f step: the brackets of the place hold only function names" 'On code, the brackets of the place hold only function names, with commas between them, for example `api/rates.py:8 (load, Rates.get)`'
done
for f in comments proof; do
  out=$(cat "$S/../skills/task/steps/$f.md")
  check "$f step: the item on the brackets ends as the other items of its list" 'for example `api/rates.py:8 (load, Rates.get)`;'
done
for f in spec plan build review fix finish record pr-check proof; do
  out=$(cat "$S/../skills/task/steps/$f.md")
  check "$f step: a question goes to questions.md" 'goes to `<ctx>/questions.md`, with an `asks` line in the log (rule 16).'
done
out=$(cat "$S/../skills/task/steps/spec.md")
check "spec step: the memory indexes, each repo folder quoted" '`<scripts>/memory.sh "<workspace>" "<the project folder: line, if there is one>" "<each repo folder>"`'
check "spec step: an unverified fact goes back to the facts agent" 'Before you write the options, send each `unverified` fact that an option, a requirement or a question rests on back to the facts agent, with the sources to try.'
out=$(grep -cF 'Memory: <the memory.sh lines, or none>.' "$S/../skills/task/steps/spec.md")
check_line "spec step: the memory indexes in the facts brief and the check brief" '2'
out=$(cat "$S/../skills/task/steps/comments.md")
check "comments step: the memory indexes in the facts brief" 'Memory: <the memory.sh lines, or none>.'
check "comments step: the memory indexes, each repo folder quoted" '`<scripts>/memory.sh "<workspace>" "<the project folder: line, if there is one>" "<each repo folder>"`'
out=$(awk 'NR == 1 && $0 == "---" {f = 1; next} f && $0 == "---" {exit} f' "$S/../skills/task/SKILL.md")
check "task skill: may run memory.sh" 'Bash(${CLAUDE_PLUGIN_ROOT}/scripts/memory.sh *)'
check "task skill: may run preview.sh" 'Bash(${CLAUDE_PLUGIN_ROOT}/scripts/preview.sh *)'
out=$(cat "$S/../skills/task/steps/spec.md")
check "spec step: the questions of stages 4 and 5 wait" 'A question of stage 4 or 5 that this step waits on'
check_not "spec step: no offer of auto mode" 'offer auto mode after the report'
check "spec step: the last line names a new session" 'Next: in a new session (or after /clear), /make:task'
check "spec step: the new session asks about the mode" 'Above it, say that the next call asks: auto mode or by hand, the set and the round limit.'
check "spec step: a check question waits" 'When stage 5 asked a question, wait for the answer as a step that waits (rule 16)'
check "spec step: no done while the check question waits" 'Do not run `step.sh done`: the answer can change the decision.'
check "spec step: an answer that keeps the decision ends stage 6" 'An answer that keeps the decision goes into Open questions, and stage 6 ends as the paragraph "When stage 5 asked no question" says.'
check_not "spec step: not the first paragraph as the end" 'stage 6 ends as the first paragraph says'
check_not "spec step: not the old end after a check question" 'make no offer and end as rule 3 says'
check_not "spec step: the check question wait does not repeat rule 16" 'Write the question to `<ctx>/questions.md`, run `<scripts>/step.sh asks "<ctx>" spec`'
check "spec step: a check question keeps the decided status" 'When this stage asks a question, keep `**Status**: decided, not checked` until the answer'
check "spec step: the spec line holds back the later steps" 'so that the `spec:` line holds back the later steps (rule 2)'
check_not "spec step: not the claim that next stays spec" 'so that `next:` stays spec'
check "spec step: an answer that keeps the decision sets checked" 'Before that end, set `**Status**: checked <date>`, and do not run the check again.'
check "spec step: only an answer that keeps the decision skips the check" 'On `asks: spec` after a question of this stage, the note is its answer: an answer that keeps the decision goes on as the last two sentences of stage 6 say, with no check again; an answer that changes it does stage 4 again, then this stage with the check.'
check_not "spec step: not the check skipped for every answer at asks" 'go on as the last paragraph of stage 6 says, and do not run the check again.'
check "spec step: the page when a question is open" 'Write `<ctx>/questions.html` when at least one question is open.'
check "spec step: the page is a link, not opened" 'Print its absolute path as a link, and open nothing.'
check "spec step: the page has a card per question" 'one card per question, with its answers as radio choices and the default checked'
check "spec step: the page has a reply to copy" 'a reply text with a copy button'
check "spec step: no page with no open question" 'With no open question, write no page.'
check "spec step: stage 4 matches the reply" 'Match each numbered answer of the reply to an option of its question.'
check "spec step: stage 4 asks again for no match" 'Ask again for an answer that matches no option'
check "spec step: the reply marks the defaults" 'With only the defaults chosen, the reply names each default and marks it `(default)`.'
check "spec step: an earlier task gets the page language question" 'A task.md with no `**Page language**` line'
check "spec step: the page shows the problem and the options" 'Show the problem and the options of spec.md.'
check "spec step: each answer says what it changes" 'Each answer says what it changes in the solution.'
check "spec step: the line of the reply" 'its number and the full text of the chosen answer, or `Other: <the text>`'
check "spec step: the page in the page language" 'Write the page in the page language of task.md'
check "spec step: the page language line goes into task.md" 'into the header of task.md, before `**Created**`'
out=$(cat "$S/../skills/task/steps/start.md")
check "start: the page language line" '- **Page language**: <the answer>'
check "start: the page language of the previous task" 'the page language of the newest task.md'
check "start: English when no task has one" 'else English'
check "start: renames the session when task.md is written" 'When task.md is written, rename the session to `<id>: start` as rule 3 of SKILL.md says.'
check "start: the plugin question only for a plugin that is not on" '- **The plugin of the outside review**, only when `<scripts>/plugin.sh state pr-review-toolkit` prints `not installed` or `off`. Run it before you ask.'
check "start: what the plugin is and gives" '`pr-review-toolkit` is a plugin of Anthropic from the official catalog. In this task, its command looks for silent failures in the finished change.'
check "start: the plugin is for all projects" 'The install is for all projects of the user.'
check "start: the install command" 'Show the command: `claude plugin install pr-review-toolkit@claude-plugins-official`.'
check "start: one yes covers the catalog too" 'With a `catalog:` line, also show `claude plugin marketplace add anthropics/claude-plugins-official`: one yes covers both.'
check "start: a plugin that is off" 'For `off`, offer to switch it on: `claude plugin enable pr-review-toolkit@claude-plugins-official`.'
check "start: no question with the plugin on or not checked" 'With `on`, ask nothing. With `not checked:`, ask nothing, and say in the report that the plugin was not checked, with the reason.'
check "start: a yes to the plugin" 'On yes, run `<scripts>/plugin.sh add pr-review-toolkit`. Say that the next session sees the plugin. With `FAILED`, put the error text into the report, and go on as after a no.'
check "start: a no to the plugin" 'On no, write the `**Plugins**` line of task.md. The answer is for this task only: the next task asks again.'
check "start: the Plugins line" '- **Plugins**: <after a no `pr-review-toolkit: no (<date>)`, after a failed install `pr-review-toolkit: install failed (<date>)`; else leave the line out>'
out=$(cat "$S/../skills/task/SKILL.md")
check "task skill: the file table has questions.html" '`questions.html`'
out=$(cat "$S/../skills/task/steps/plan.md")
check "plan step: goes on after asks" 'On `interrupted: plan` or `asks: plan`, go on from the first one that is missing.'
check "plan step: no redo question after asks" 'and no `interrupted: plan` or `asks: plan`: ask first (rule 4)'
check "plan step: a line that accepts a bad outcome" '- a line can accept a bad outcome, say that it does not occur or does not matter, or hide an error behind a fallback.'
check "plan step: such a line has its evidence" 'In any section, such a line has its evidence in the line. Evidence is a line of code, a fact, a number with its source, or a decision of the user that names the outcome;'
check "plan step: a line with no evidence" 'Item 9 of the check is about a line that accepts a bad outcome. For each of its problems, do one of three things:'
for k in 'write the evidence into the line;' 'handle the outcome in the plan;' 'ask the user about it in the report, and name the outcome.'; do
  check_line "plan step: what follows from a line with no evidence, $k" "   - $k"
done
check "plan step: unverified is not enough for such a line" 'The mark "unverified" is not enough for such a line.'
check "plan step: the report asks about such a line first" 'and each line of item 9 that has no evidence, with its bad outcome'
out=$(cat "$S/../agents/plan-check.md")
check "plan check: a line about a bad outcome" '9. a line of plan.md, in any section, about a bad outcome, with no evidence that shows exactly what the line says. Such a line does one of three things:'
for k in 'it accepts the outcome;' 'it says that the outcome does not occur or does not matter;' 'it hides an error behind a fallback.'; do
  check_line "plan check: such a line, $k" "   - $k"
done
check "plan check: what counts as evidence" 'a line of code, a fact, a number with its source, or a decision of the user that names the outcome'
check "plan check: a true fact about something else" 'A true fact about something else is no evidence.'
check "plan check: the meaning, not the words" 'Judge the meaning of the line, not its words.'
out=$(cat "$S/../skills/task/templates/plan.md")
check "plan template: the evidence of an accepted risk" 'If the plan accepts a risk, or says that it does not occur or does not matter, its line has the evidence.'
check "plan template: the evidence of a decision that accepts a bad outcome" 'for a decision that accepts a bad outcome, the outcome and the evidence for it'
out=$(cat "$S/../skills/task/steps/build.md")
check "build step: goes on after asks" 'On `interrupted: build <N>` or `asks: build <N>`, or when the phase has ticked tasks'
out=$(cat "$S/../skills/task/steps/review.md")
check_not "review step: no note answers step 1" 'On `asks: review`, the note answers the question of step 1: act on it first.'
check "review step: no question about the base" 'Ask nothing, and do not merge or rebase: finish takes in the base after the last round.'
check "review step: asks no question" 'This step asks no question.'
out=$(cat "$S/../skills/task/steps/build.md")
check "build step: a deviation stops for the user" 'If the code has to differ from spec.md or plan.md, stop and say what and why.'
check "build step: a guard or a branch starts the mutation step" 'When the phase adds a comparison, a limit, money, a security check, a guard or a branch, test the tests first'
check "build step: the deletion is a mutation" '(flip it, move the bound by one, or delete a guard or a branch)'
check "build step: a new guard is deleted" 'When the phase adds a guard (an early return or an error on a condition) or a branch, one of the mutations deletes it.'
check "build step: a mutation that does not compile is not caught" 'A mutation that does not compile is not caught: make it compile, for example with `_ = err` in Go, and run the test again.'
check "build step: at most three mutations" 'for at most three new'
out=$(cat "$S/../skills/task/steps/fix.md")
check "fix step: the decision on the open rows is asked" 'ask once which to fix now, which later and which to leave as is'
out=$(cat "$S/../skills/task/steps/review.md")
check_not "review step: a base that moved on is not asked" 'ask once for all such repos: merge the base into the branch, rebase the branch onto it, or review the branch as it is.'
check "review step: spec coverage in the first round only" '**spec coverage**, in the first round only (a later round when the user asks for it): one `make:spec-coverage` agent.'
check "review step: simplicity and conventions in the first round only" '**simplicity** and **conventions**, in the first round only (a later round when the user asks for them)'
check "review step: the first round is the one with no finished round, at any number" 'The first round is the round with no finished round before it: no `review/<repo>.reviewed` file, and `review.sh` prints `(first round)`. A proof row can take round 1, so the first round can have a higher number.'
check "review step: spec coverage writes its report" 'Write your report to <ctx>/review/spec-coverage.md.'
check "review step: the first round has six reports, the sweep included" '(the first round: all six, and `review/rollout.md` when the `rollout:` line says `due`)'
check "review step: the sweep brief gives the round's reports" 'The round'"'"'s reports: <the report files of the reviewers above>.'
check "review step: every reviewer on opus" 'Every reviewer runs on opus, as its definition says (rule 13), whatever model this session runs on.'
check_not "review step: not on the session's model" "they run on the session's model, the user's choice for this step"
check "review step: the files of a repo whose folder name starts with a dot" 'and a dot at its start as `_` (`.github` gives `_github.diff`)'
check "review step: spec coverage in the first refs.sh call" 'with `simplicity.md`, `conventions.md`, `spec-coverage.md` and `rollout.md` in a round that ran them'
check "review step: spec coverage and the sweep in the reviewers: line" '`reviewers: simplicity <n>, conventions <n>, edge cases <n>, verification gaps <n>, spec coverage <n>, rollout <n>, sweep <n>`: the findings each returned, `not run`, or `not in this round`'
check "review step: the rollout reviewer runs when it is due" '**rollout**, in each round whose `rollout:` line says `due`, together with the reviewers above: one `make:rollout` agent.'
check "review step: the rollout reviewer writes its report" 'Write your report to <ctx>/review/rollout.md.'
check "review step: the rollout reviewer reads the decisions late" 'Decision files: do not read them before step 3'
check "review step: the rollout reviewer reads the new commits" '"reads the new commits": the `.delta.diff` paths, also in a full round'
check "review step: the user's words start the rollout reviewer" '`<scripts>/review.sh rollout "<ctx>" ask`, also when the line says `due`'
check "review step: the user's request stays when the round starts again" 'A new start of the round keeps the request in `review/rollout.ask`'
check "review step: a request when each commit is reviewed gets a full round" 'One exception: with `round: nothing to review`, a request for the rollout check gets a full round. Run the same call with `full`, and then `<scripts>/review.sh rollout "<ctx>" ask`.'
check "review step: where that request stands" 'The request is in the user'"'"'s words, or in `review/rollout.ask` from an earlier start of the round.'
check "review step: the rollout reviewer on a resume" 'launch the rollout reviewer only when its line ends with `review/rollout.md is missing`'
check "review step: the kind of a started round" 'The State block then also has the `round:` line, which gives the kind of the round, `full` or `delta`, for the briefs and the heading.'
check "review step: not needed is a value of its own" 'for rollout also `not needed`'
check "review step: the reason under the reviewers: line" 'then the `rollout:` line that `<scripts>/review.sh rollout "<ctx>"` prints, as it is;'
check "review step: the old code in a rollout finding" 'A finding of `rollout.md` names old code as `<repo>@<commit>:<path> <from>-<to>`: print it with `<scripts>/show.sh`, because `refs.sh` reads only the checkout.'
check "review step: the reviewer label of rollout" 'The reviewer of a finding from `rollout.md` is `rollout`.'
check "review step: no heading before the report of rollout" 'Before the round'"'"'s heading, run `<scripts>/review.sh rollout "<ctx>"`. If its line ends with `review/rollout.md is missing`, launch the rollout reviewer first.'
check "review step: a round that stays open" '`done: the round stays open`: the rollout reviewer has no report in this round. Launch it'
check "review step: the sweep in every round, after the others" 'in every round, after the other reviewers of the round have reported, and before the triage: one `make:sweep` agent.'
check "review step: the sweep waits for every other report" 'Launch it only when every other report of the round is there.'
check "review step: the sweep writes its report" 'Write your report to <ctx>/review/sweep.md.'
check "review step: the sweep in the first refs.sh call" '"<ctx>/review/verification-gaps.md" "<ctx>/review/sweep.md"'
check "review step: the reviewer label of the sweep" 'The reviewer of a finding from `sweep.md` is `sweep`.'
check "review step: a sweep that fails twice" 'A sweep that fails twice is `not run`, as any reviewer (rule 11): the round writes no triage.'
check "review step: a started round launches the sweep last" 'launch only the reviewers whose report is missing, the sweep last'
check "review step: a started round whose code changed" 'the sweep last (step 1'"'"'s files are still this round'"'"'s); when the code changed after it, start at step 1.'
check "review step: the fix step decides and fixes" 'This step finds and judges; it changes no code and asks for no decisions on findings. The decisions and the fixes are the work of the fix step, a step of its own. It'
check "review step: the low findings in one fix session" 'It fixes the `low` findings in one session, each other finding in a session of its own. So'
check_not "review step: no question before the reviewers" 'This step'"'"'s one question comes before the reviewers: whether to take in a base that moved on (step 1).'
check_not "review step: no Its that can name the fix step" 'Its one question comes before the reviewers'
check "review step: the next call after a kept row" 'When a row is kept, the next call is fix. It'
check "review step: the next fix takes the low batch" 'It asks which rows to fix, takes the `low` rows decided `fix now` as one batch, or else one row, and stops. `'
check "review step: the note names or decides rows" '`/make:task r<n> #<k>` names a row, and `/make:task 2 leave, 4 later` decides in the call.'
check_not "review step: not one finding per session" 'one finding per session'
check "review step: the size rule covers wasted work" 'Judge a finding about growth, per-item calls, per-instance state, repeated I/O, operations in sequence or blocking work at the instance count and sizes that spec.md, facts.md or the code shows; with none of them, it is `maybe-false`, settled by those numbers.'
check "review step: spec coverage, only its Findings count" 'In `spec-coverage.md`, only the lines under `## Findings` are findings. The `## Requirements` lines are evidence for the verdicts. The line `No numbered requirements in spec.md: nothing to check.` is no finding.'
check "review step: judge the fix of a removal" 'Judge the problem, not the proposed fix, except for a removal fix (below).'
check "review step: the removal fix bullet" '**A removal fix.** A removal fix removes, merges or narrows one of these items:'
for k in 'a check;' 'a guard;' 'a validation;' 'a fallback;' 'error handling;' 'a branch.'; do
  check_line "review step: the removal fix kind $k" "     - $k"
done
check "review step: judge a removal fix" 'If a finding has the verdict `high`, `medium` or `low` and a removal fix, judge the fix too.'
check "review step: fix keeps the behavior" '`fix keeps the behavior`, and for each input that the removed code acts on, the lines that handle it after the change;'
check "review step: fix not shown safe" '`fix not shown safe`, and the input that the fix can change.'
check "review step: not shown safe is never patch" 'A removal fix with `fix not shown safe` is never `patch`.'
check "review step: outside input is never dropped as low" 'Never drop as `low` a finding about input from outside the system'
check "review step: the verdicts stay" '`high` (intolerable), `medium` (tolerable), `low` (cosmetic): the bad outcome is real'
check "review step: the false verdict stays" '`false`: it does not happen at that place; say what disproves it;'
check "review step: the maybe-false verdict stays" '`maybe-false`: the code leaves it open; say what would settle it.'
check "review step: the patch route stays" '`patch`: caused by this change; its smallest fix is trivial, adds no public surface and guards no state you did not show reachable.'
check "review step: the plan route stays" '`plan`: caused by this change, and spec.md, plan.md or tasks.md should have prevented it'
check "review step: the intent route stays" '`intent`: the task does not settle it'
check "review step: the defer route stays" '`defer`: not caused by this change'
check "review step: a plan line and a decision of the user" '**A plan line and a decision of the user**'
check "review step: a plan line with no evidence drops nothing" 'A line of plan.md or spec.md that no evidence backs is no reason to drop or to lower a finding.'
check "review step: a line that accepts a bad outcome" 'A line can accept a bad outcome, say that it does not occur or does not matter, or hide an error behind a fallback. A finding can be about such a line.'
check "review step: a plan line that the code contradicts" 'When the code contradicts the line, the route is `plan`.'
check "review step: a plan line that nothing shows" 'When nothing shows it, the finding is `maybe-false`, graded by the bad outcome, and its evidence says what would settle it.'
check "review step: a decision that does not name the outcome" 'A finding about a decision of the user that does not name the bad outcome has the route `intent`. Its evidence quotes the decision and names the outcome.'
check "review step: the claim starts with the place of the decision" 'Its claim starts with the place of the decision, for example `spec.md:11:`'
check "review step: the claim then names the outcome" '`spec.md:11:`, and then names the outcome.'
check "review step: later rounds find the decision and the outcome" 'So later rounds find both in `known.md`, which holds only the start of a claim. They do not ask again about this outcome, and they report a new one.'
check "review step: a number that only production has" 'A finding that rests on a number that only production has is `maybe-false`. Its evidence names the number and the way to get it. The route `defer` keeps the row open for the user.'
out=$(cat "$S/../skills/task/steps/finish.md")
check "finish step: one question by hand" 'This step asks no question, except one by hand before its first action (step 1).'
check "finish step: no question in a step agent" 'In a step agent, ask nothing, and write the preview into the report.'
check "finish step: the preview call" '`<scripts>/commit.sh plan "<workspace>" <the repo: line'"'"'s path> <the State block'"'"'s base: line, else ->`'
check "finish step: the squash message title" '`<task>: <the title of task.md after the id>`'
check "finish step: the squash message body" 'a blank line, and the What we change line of spec.md'"'"'s Overview'
check "finish step: no stash, push or force push" 'Never stash, never push, and never force-push.'
check "finish step: a conflict keeps both sides" 'Resolve each file in conflict so that the Requirements of spec.md and the change of the base both hold.'
check "finish step: a conflict it cannot resolve" 'put the branch back where it was before the step'
check "finish step: a failed check is a finish round" '(round <n>, finish)'
check "finish step: no full suite" 'no full suite'
check "finish step: a new triage file has its title" 'Append to `review/triage.md` (a new file starts with `# Review triage`)'
check "finish step: a pipe inside a cell" 'one row per failure (a `|` inside a cell is written `\|`)'
check "finish step: the route of a failed check" 'the route `patch` when the smallest fix is trivial and adds no public surface, else `plan`'
check_not "finish step: no rules from another step file" '<skill>/steps/review.md'
check "finish step: the abort puts the index and the tree back too" '`git -C <repo> reset -q --keep <the hash before the squash>`'
check_not "finish step: no soft reset at the abort" 'reset -q --soft <the hash before the squash>'
check "finish step: no squash logs a skip of finish after its done line" 'After the answer "no squash" of step 1, run `<scripts>/step.sh skip "<ctx>" finish "<the user'"'"'s words>"` after the done line.'
check "finish step: a stop line does not close its stage" 'A section does not close its stage when it holds a `STOP`, `NOT SQUASHED` or `NOT COMMITTED` line.'
check "finish step: a stop at Base opens Squash again" 'A `STOP` line under `## Base` also opens `## Squash` again: the abort of step 3 puts the branch back before the squash.'
check "finish step: the resume redoes the stage that stopped" 'go on from the first stage that has no section, or that its section does not close. Write that section and the sections after it again.'
check_not "finish step: no resume past a stop" 'go on from the first stage whose section is not there.'
check "finish step: a changed tree writes its stop line" 'write `STOP: <n> tracked file(s) changed and not committed` under `## Base`'
check "finish step: an abort writes its stop line" 'Write `STOP: <why>` under `## Base`'
check "finish step: the later commits with no review" 'each `rollout: not checked` line of the State block, as it is: after the squash the script cannot tell this work apart'
check "finish step: a resume after the squash keeps these lines" 'A finish that goes on after its squash keeps these lines of `## Preview`.'
check "finish step: a conflict after a dropped review" 'When the State block has a `skip: review` line, no round reads the resolution. After the rebase or the merge ends, run `<scripts>/resolve.sh "<workspace>" <task>`. Under `## Base`, write the `rollout: not checked` line of each commit that holds a resolution.'
check "finish step: the report and the outcome name these lines" 'It also names each `rollout: not checked` line of `## Preview` and `## Base`. Put these lines also into the outcome of item 5, because record finds them there.'
out=$(cat "$S/../skills/task/steps/comments.md")
check "comments step: one row per fix session" 'takes one and stops'
out=$(cat "$S/../skills/task/steps/record.md")
check_not "record step: no squash" 'ask the user whether to squash now'
check "record step: the claims of a description that exists" 'Given a description that exists, check each of its claims against the final change, and write again the parts that no longer hold.'
check "record step: the decisions with no question" 'grep -F '"'"' note: no question: '"'"' "<ctx>/log.md"'
check "record step: the later commits with no review" 'each `rollout: not checked` line of the State block'
out=$(cat "$S/../skills/task/steps/pr.md")
check "pr step: update the PR on GitHub" '`gh pr edit <N> --title "<title>" --body-file "<the description file>"`'
check "pr step: update the MR on GitLab" '`glab mr update <N> --title "<title>" --description-file "<the description file>"`'
check "pr step: no force push" 'Never push with `--force` or `--force-with-lease` unless the user asks for it in words.'
check "pr step: the outcome of an update" '`updated <#N or !N> <url>`'
check "pr step: not now names the open PR" '`not now`: the outcome names each open PR: `not updated: the user said not now — <#N or !N> <url>`.'
check "pr step: the update comes again after a record" 'The offer comes again after the next record, or on the user'"'"'s words.'
check "pr step: the create offer after not now next to a PR" 'When another repo of this call has or got a PR, this repo does not get its create offer on the next call. The create offer comes again on the user'"'"'s words, or after the next record while the other PR is open. Tell the user so in the report.'
check_not "pr step: no offer of the update on each call" '`not updated: the user said not now`, and the next call offers again.'
check "pr step: the wip commits that finish keeps" 'A count in brackets, `(<n> that finish can squash)`, means that finish keeps the other wip commits: they are on the remote or under a merge of the base.'
check "pr step: finish offered only when it can squash" 'With no count in brackets, or a count above 0, offer to run finish first. With a count of 0, offer no finish;'
check_not "pr step: no finish offer for each wip commit" 'say how many, and that finish did not squash them; offer to run finish first;'
check "pr step: a branch that diverged brings in the remote commits first" 'A count of 0 with `: the branch and <ref> have diverged` means that `<ref>` holds commits that the branch does not have. Say so, and say that the user must bring in those commits before finish can squash.'
check "pr step: the create offer on the next call only with no other PR" '`not created: the user said not now`, and the next call offers again when no other repo of this call has or got a PR (step 3, step 5).'
out=$(grep -cF 'The create offer comes again on the user'"'"'s words' "$S/../skills/task/steps/pr.md")
check_line "pr step: the create offer after not now is written once" '1'
out=$(cat "$S/../skills/task/steps/pr-check.md" 2>&1)
check "pr-check step: only on the user's word" 'pr-check runs only when the user asks for it. It is never the `next:` step, and it never runs in auto mode.'
check "pr-check step: one question at its start" 'Ask once: may it commit and push its fixes with no further question, and how many fix attempts (3, the default; 1; 5).'
check "pr-check step: a wait of at most 30 minutes" 'Each wait lasts at most 30 minutes.'
check "pr-check step: a fix only for a failure the PR causes" 'Fix a failed check only when the failure reproduces on the PR'"'"'s code and the same check passes on the base.'
check "pr-check step: the notification" 'send a notification with PushNotification'
check "pr-check step: its state file" '`<ctx>/reports/pr-check.md`'
check "pr-check step: only a completed run of the base counts" '`gh run list --branch <the base branch> --workflow "<the workflow name>" --status completed --json conclusion,headSha --limit 1`, or `glab ci list --ref <the base branch> --scope finished -F json`; its newest completed run must be `success`.'
out=$(cat "$S/../skills/task/steps/proof.md" 2>&1)
check "proof step: only on the user's word" 'proof runs only when the user asks for it. It is never the `next:` step, and an auto run never launches it.'
check "proof step: by hand with auto mode on" 'With auto mode on, it runs by hand in this call.'
check "proof step: after a build phase" 'In the State block, look for a phase line whose two numbers are the same, for example `3 of 3 done`. Without one, say that proof runs after at least one build phase is done.'
check "proof step: the lookup" '`<scripts>/proofs.sh "<ctx>"`'
check "proof step: the lookup shows the lines of proofs.sh as they are" 'run `<scripts>/proofs.sh "<ctx>"`, show its lines as they are, and stop.'
check "proof step: the memory indexes" '`<scripts>/memory.sh "<workspace>" "<the project folder: line, if there is one>" "<each repo folder>"`'
check "proof step: a recorded recipe is read, not started" 'Read it, and do not start it (rule 1).'
check "proof step: a recipe from the user" 'With no recipe, the question also asks how to run the project. summary.md keeps the answer, and the memory does not change.'
check "proof step: a control run" 'A recipe with a control run gets one.'
check "proof step: one question before a run" 'Ask once.'
check "proof step: on no nothing is written" 'On no, make no run folder and no row.'
check "proof step: a command that the question did not show" 'A command that the question did not show needs a new question (rule 4).'
check "proof step: the run folder" '`<ctx>/proofs/<YYYY-MM-DD_HH-MM-SS>/summary.md`'
check "proof step: the stamp" "date '+%Y-%m-%d_%H-%M-%S'"
check "proof step: the data folder" '`data/<n>-<a short name>.log`'
check "proof step: a run that cannot start" 'A run that cannot start (VPN off, docker down) ends as `not run` with the reason, and gives no row.'
check "proof step: a failed requirement is a proof round" '(round <n>, proof)'
check "proof step: the review folder before the first review round" 'Run `mkdir -p "<ctx>/review"` first: proof can run before the first review round makes that folder.'
check "proof step: round 1 with no triage.md" 'or 1 when triage.md does not exist;'
check "proof step: the next step after a row" 'After a row, `next:` is fix when no build phase is open and a review round is done (R13).'
check "proof step: the recipe sources in order" 'the `## Recipe` of the newest summary.md that proofs.sh lists'
check "proof step: CLAUDE.md and AGENTS.md" 'the CLAUDE.md and AGENTS.md of the workspace and of each repo'
check "proof step: what the question shows" 'Show the recipe and its source, the commands and the environment. Also show what the run touches and the requirements of spec.md that the run checks.'
check "proof step: the lookup and the stops write nothing" 'The lookup and the stops of stage 1 make no rename, no log line and no file.'
check "proof step: a different step in work stops proof" 'Then look for the lines below in the State block. With one of them, name its step, and stop: that step goes first.'
check "proof step: stop on an interrupted or waiting step" '- an `interrupted:` or `asks:` line of a step other than proof: the `started` line of proof clears that line, and stage 3 writes questions.md again;'
check "proof step: stop on a started review round" '- a `review:` line that says that a round was started or is started: proof and that round can take the same round number;'
check "proof step: stop on a started comments round" '- a `comments:` line: proof and that round can take the same round number.'
stops=$(printf '%s\n' "$out" | grep -nF -- '- a `comments:` line: proof and that round' | cut -d: -f1)
started=$(printf '%s\n' "$out" | grep -nF -- '<scripts>/step.sh started "<ctx>" proof' | cut -d: -f1)
if [ -n "$stops" ] && [ -n "$started" ] && [ "$stops" -lt "$started" ]; then pass=$((pass + 1))
else fail=$((fail + 1)); echo "FAIL: proof step: the stops come before the started line"
fi
check "proof step: an interrupted run" 'On `interrupted: proof`, the newest run folder with no summary.md stays as it is. Start again at stage 2, with a new question.'
check "proof step: an answer goes on with the run" 'On `asks: proof`, the note is the answer to stage 3: go on at stage 4 with the recipe of questions.md.'
check "proof step: summary result" '- **Result**: passed | failed | not run'
check "proof step: summary commit" '- **Commit**: <repo> <short HEAD>, <n> uncommitted files; <repo> ...'
check "proof step: summary where" '- **Where**: <local, docker, a test environment, and the host>'
check "proof step: summary requirements" '| Requirement | Result | Seen |'
check "proof step: summary uncommitted" '## Uncommitted'
check "proof step: summary heading" '# Proof: <task> <YYYY-MM-DD HH:MM:SS>'
check "proof step: summary data" '## Data'
check "proof step: the result of a requirement" 'The Result of a requirement is `passed`, `failed` or `not proven`.'
check "proof step: screenshots of a UI" 'When the change has a UI and the session has a screenshot tool, use that tool. For each requirement that the UI shows, save a screenshot to `data/`.'
check "proof step: the memory notes to open" 'Read each index. Open only the notes whose index lines name a run, a local environment, a test setup or a check;'
check "proof step: the number cell of a proof row" '- the number of the row in this round, from 1;'
check "proof step: the reviewer cell of a proof row" '- the reviewer `proof run`;'
check "proof step: the claim cell of a proof row" '- the claim `<R#> failed: <what the run showed>`;'
check "proof step: the route cell of a proof row" '- the route `patch` when the smallest fix is trivial and adds no public surface, else `plan`;'
check "proof step: looks for a screenshot tool" '**A screenshot tool.** When the change has a UI, look for a tool that takes screenshots, in the tool list and with ToolSearch (`take_screenshot`).'
check "proof step: the screenshot tool of playwright" '`mcp__plugin_playwright_playwright__browser_take_screenshot`'
check "proof step: the screenshot tool of chrome-devtools-mcp" '`mcp__plugin_chrome-devtools-mcp_chrome-devtools__take_screenshot`'
check "proof step: no offer with a screenshot tool" 'With such a tool, offer nothing. With none, run `<scripts>/plugin.sh state playwright chrome-devtools-mcp`.'
check "proof step: a plugin that is on and gives no tool" 'When one of them is `on`, the question says that the plugin is on and gives this session no tool, and it offers no install.'
check "proof step: no offer after a no or with no check" 'With `not checked:`, or with a no for these plugins in the `plugins:` line, offer no install.'
check "proof step: what the plugins need" '`playwright` needs node 20 or newer and a browser. `chrome-devtools-mcp` needs Chrome and node `^20.19.0 || ^22.12.0 || >=23`.'
check "proof step: the plugin is for all projects" 'The install is for all projects of the user.'
check "proof step: a yes to a plugin" 'On yes to a plugin, run `<scripts>/plugin.sh add <plugin>`. Write to questions.md that the run waits for a session with the tool. Then run `<scripts>/step.sh asks "<ctx>" proof` again. Then stop.'
check "proof step: an install that fails" 'With `FAILED`, put the error text into the report, and go on as after a no.'
check "proof step: a no to the plugin" 'On no to the plugin, write `playwright, chrome-devtools-mcp: no (<date>)` to the `**Plugins**` line of task.md, and do the run.'
check "proof step: the summary with no screenshot" 'Without a screenshot tool, summary.md names each requirement that the UI shows and that has no screenshot.'
check "proof step: the return after an install" 'When questions.md says that the run waits for a tool, look for the tool first. With the tool, go on at stage 4. Without it, ask again: offer the run without screenshots, and no install.'
out=$(cat "$S/../skills/task/steps/outside.md" 2>&1)
check "outside step: the change of a repo" '`<the change>` is, for each repo, `<first commit>...<last commit> in the repository <absolute path>`.'
check "outside step: the files that are not committed" 'add: `, together with its files that are not committed: the changes that git diff HEAD shows there and the new files <names>`.'
check "outside step: review-pr gets the change" 'The change under review is <the change>.'
check "outside step: code-review gets the change" 'args `xhigh <the change>.'
check "outside step: review-pr only with errors" 'skill `pr-review-toolkit:review-pr` and args `errors`'
check "outside step: code-review at xhigh" 'skill `code-review` and args `xhigh '
check "outside step: both at the same time on opus" 'one `general-purpose` agent with `model: opus`. Launch them in one message, so that they run at the same time'
check "outside step: a higher level needs the user's words" 'Use a higher level than `xhigh` only when the user'"'"'s words name it.'
for o in --fix --comment --max-findings; do check_not "outside step: no option $o" "$o"; done
check "outside step: no language line in the briefs" 'The language line of rule 15 stays out: the findings keep the wording of the command.'
check "outside step: an independent look" 'Add nothing to the briefs: no spec, no plan and no earlier finding.'
check "outside step: review-pr gives the rules to its agents" 'also when you run the code. Put a probe file in a new temporary folder. Give these rules to each agent that you start. <the end>'
check "outside step: code-review gives the rules to its agents" 'also when you run the code. Give these rules to each agent that you start`.'
check_not "outside step: the rule for the started agents, one time in a brief" 'give this rule to each agent'
check "outside step: the place of a finding and its reviewer" 'Its place starts at the workspace, for example `api/rates.py:8`. Its reviewer is `review-pr errors` or `code-review xhigh`'
check "outside step: a carried finding gets the decision of Carry" 'a finding that an earlier row settled is carried, with the decision that **Carry** gives it;'
check "outside step: a finding that the change did not cause" 'a finding that the change did not cause gets the route `defer`'
check "outside step: silent failures not checked" '`not checked: silent failures (<the reason>)`'
check "outside step: no plugin, no second launch and no question" 'do not launch it again, and ask nothing'
check "outside step: the reason names a no of the user" 'the reason names that no'
check "outside step: a plugin that is off" '`off` is `switched off`'
check "outside step: how to add a plugin that is off" '`switched off`: `claude plugin enable pr-review-toolkit@claude-plugins-official`'
check "outside step: a plugin that the session did not load" '`on` is `not loaded in this session`'
check "outside step: how to install the plugin" 'claude plugin install pr-review-toolkit@claude-plugins-official'
check "outside step: how an open session sees the plugin" '/reload-plugins'
check "outside step: a second failure" 'is launched once more with the same brief. After a second failure, its command is `not run`, with the error.'
check "outside step: both commands fail" 'When both fail, go on in the same way: the step ends, and it does not come again by itself.'
check "outside step: an early run by the next: line" 'a `next:` line that names spec, plan, build, review or fix;'
check "outside step: an early run by the redirect: line" 'a `redirect:` line that names one of these steps after `not`.'
check "outside step: the report of an early run" 'The report of an early run says that it counts as the one run, and that the step does not come again by itself.'
check "outside step: a closed run always gets the report of an early run" 'The report of a stopped run that this call only closes always says the same, because the State block does not show if that run was early.'
check "outside step: the words that repeat an early run" 'It also says that the words "run the outside review again" run the step after the last review round.'
check "outside step: the heading closes the step" 'Write the heading also with no finding and with no command that ran: it closes the step.'
check_not "outside step: a stage is a part of the step" 'the stage'
check_not "outside step: the step is no stage" 'The stage'
check_not "outside step: an interrupted step" 'interrupted stage'
check "outside step: the report names each trace" 'Report each line with its path.'
check "outside step: the traces stay" 'Do not delete, revert or commit anything that it names.'
check "outside step: the traces call" '<scripts>/review.sh traces'
check "outside step: traces with no start" 'says that stage 1 did not run: go back to stage 1.'
check "outside step: the user's words run it again" '<scripts>/step.sh next "<ctx>" outside "<the user'"'"'s words>"'
check "outside step: a different step in work goes first" 'that step goes first'
check "outside step: stage 1 always runs" 'Except after **A stopped run that has its triage**, always start with the command of stage 1: it says which reports are left to write.'
check "outside step: a stopped run that has its triage" 'the State block at the start of this call has `interrupted: outside was started at <time>`;'
check "outside step: the heading of the stopped run" '`review/triage.md` has an outside heading of that time or later.'
check "outside step: a stopped run with its triage, a step agent" 'In a step agent, close the stopped run, also when the brief has the words "run the outside review again": a second launch repeats the brief, so the words are not a new request.'
check "outside step: a stopped run with its triage, by hand with no words" 'In a call by hand whose words do not ask for the outside review again, close the stopped run.'
check "outside step: a stopped run with its triage, by hand on the user's words" 'In a call by hand whose words ask for the outside review again, run `<scripts>/review.sh done "<ctx>" outside`. Then go on below with a new run: both commands run.'
check "outside step: how to close a stopped run" 'log no new `started` line and launch nothing. Run `<scripts>/review.sh done "<ctx>" outside`, go to stage 5 with the rows and the lines under that heading, and then run `step.sh done`.'
check "outside step: the report of a closed run" 'The report says that the stopped run is closed, and that the words "run the outside review again" run both commands.'
out=$(awk '/^\*\*A stopped run that has its triage/ {print "stopped run"} /^\*\*On the user.s words/ {print "words"}' "$S/../skills/task/steps/outside.md" | paste -sd, -)
check_line "outside step: the stopped run comes before the user's words" "stopped run,words"
out=$(cat "$S/../skills/task/steps/outside.md" 2>&1)
check "outside step: the heading" '(round <n>, outside)'
check "outside step: a start whose heading is written" '`this start is closed, triage.md has its heading: ...`: an earlier call stopped before `done`. Run `<scripts>/review.sh done "<ctx>" outside`.'
check "outside step: such a start on the user's words" 'When the words of this call ask for the outside review again, run the command of stage 1 again: both commands run.'
check "outside step: such a start with no words" 'Else launch nothing, and go to stage 5 with the rows and the lines under that heading.'
check "outside step: done" '<scripts>/review.sh done "<ctx>" outside'
check "outside step: the triage is step 3 of review.md" 'Read step 3 of `<skill>/steps/review.md`, and do it with these changes:'
out=$(awk '/^3\. Triage/ {p = 1} /^4\. / {p = 0} p' "$S/../skills/task/steps/review.md")
check "outside step: the triage of review.md, the grade of a reviewer" "The reviewer's confidence or severity does not count."
check "outside step: the triage of review.md, a dropped finding gets a row" '**Log** every finding, dropped ones included'
check "outside step: the triage of review.md, the brackets of the place" 'On code, the brackets of the place hold only function names, with commas between them, for example `api/rates.py:8 (load, Rates.get)`.'
check "outside step: the triage of review.md, a finding with no row" 'A `done:` line: the table has another number of rows than the `reviewers:` line counts findings; add the rows that are missing or correct the line.'
out=$(grep -cF 'open nothing in <workspace>/context' "$S/../skills/task/steps/outside.md" 2>&1)
check_line "outside step: both briefs close the context folder" 2
out=$(grep -cF 'Change, add and delete no file in the repositories, also when you run the code' "$S/../skills/task/steps/outside.md" 2>&1)
check_line "outside step: both briefs forbid changes in the repos" 2
out=$(grep -cF 'When it returns, write its findings, complete and with their wording unchanged, to <report>.' "$S/../skills/task/steps/outside.md" 2>&1)
check_line "outside step: one end for both briefs" 1
out=$(grep -c '^   > .* <the end>$' "$S/../skills/task/steps/outside.md" 2>&1)
check_line "outside step: each brief has the end" 2
out=$(cat "$S/../skills/task/steps/outside.md" 2>&1)
for f in outside-errors outside-code-review; do check "outside step: the report of the brief for $f.md" "with \`<report>\` = \`<ctx>/review/$f.md\` and each other \`<...>\` filled in, paths absolute:"; done
out=$(cat "$S/../skills/task/steps/record.md")
check "record step: reads the proof runs" '`<scripts>/proofs.sh "<ctx>"`'
check "record step: the proof runs section" '## Proof runs'
check "record step: a proof run after the record makes it stale" 'A `record: stale` line in the State block: commits or proof runs came after the record was written; update both files for them'
out=$(cat "$S/../skills/task/steps/description.md")
check "description: a fact of the latest passed proof run" 'The Evidence can be one fact of the latest passed proof run that record.md lists.'
out=$(cat "$S/../skills/task/SKILL.md")
check "task skill: pr-check only by hand" 'pr-check runs only on the user'"'"'s words, and never in auto mode.'
check "task skill: the pr-check row" '| `pr-check` |'
check "task skill: the rule 4 answer of a step agent" 'also for rule 4 (a revert) and rule 12.'
check_not "task skill: no squash or merge question of rule 4" 'rule 4 (a squash, a merge)'
out=$(awk 'NR == 1 && $0 == "---" {f = 1; next} f && $0 == "---" {exit} f' "$S/../skills/task/SKILL.md")
check "task skill: allowed-tools has the rename tool" 'mcp__claude-vscode__renameSession'
check "task skill: allowed-tools has proofs.sh" 'Bash(${CLAUDE_PLUGIN_ROOT}/scripts/proofs.sh *)'
out=$(cat "$S/../skills/task/SKILL.md")
check "task skill: rule 3 renames in the main session" 'In the main session, rename the session before the step'"'"'s first action.'
check "task skill: rule 3 loads the rename tool" 'Load `mcp__claude-vscode__renameSession` with ToolSearch.'
check "task skill: rule 3 the title and isAskedFor" 'Call it with the name `<task>: <step>`, for example `T-20: build 2` or `T-20: review full`, and `isAskedFor: true`.'
check "task skill: no rename tool, no message" 'With no such tool, rename nothing and say nothing about it.'
check "task skill: a step agent never renames" 'A step agent never renames the session.'
check "task skill: start renames when task.md is written" 'start renames the session when it writes task.md (start.md, stage 3).'
check "task skill: auto 3.5 renames before the launch" 'Rename the session to `<task>: <step>` as rule 3 says, before the launch.'
check "task skill: a step agent does not rename" '- Do not rename the session: the main session renames it before your launch (item 3.5).'
check "task skill: the description names proof" 'and pr-check and proof only on the user'"'"'s word'
check "task skill: the proofs row of the file table" '| `proofs/` | proof | each run of proof: `<YYYY-MM-DD_HH-MM-SS>/summary.md` and `data/` |'
check "task skill: proof only by hand" 'proof runs only on the user'"'"'s words, also with auto mode on, and never in an auto run.'
check "task skill: proof runs as today with auto on" 'the step that they select is spec, pr, pr-check, proof or comments'
check "task skill: proof runs by hand" 'pr, pr-check, proof and comments run by hand, as today.'
check "task skill: the proof row" '| `proof` |'
check "task skill: rule 1, the one step that starts other skills" 'The one exception is the outside step: it starts `/pr-review-toolkit:review-pr errors` and the built-in `/code-review xhigh`. No other step starts a skill of another plugin.'
check "task skill: rule 4, review.sh outside fetches" 'One fetch needs no question: `<scripts>/review.sh round`, `<scripts>/review.sh outside`, `<scripts>/review.sh refresh`,'
check "task skill: rule 11, a command that fails in outside" 'In outside, a command that fails two times does not hold the step: outside.md says how the step ends.'
check "task skill: rule 13, the agents of outside" 'outside launches `general-purpose` agents, one per command.'
check_line "task skill: the outside row" '| `outside` | one time, after the last clean review round: two commands of other plugins look for silent failures and bugs in the finished change; each finding is checked at the code and becomes a row for fix; no code changes | — |'
check "task skill: auto mode runs outside" 'After spec, this session runs plan, build, review, fix, outside, finish and record.'
check "task skill: the offer names the two commands" 'The text also says: "After the last clean review round, the run starts two commands of other plugins one time: `/pr-review-toolkit:review-pr errors` and `/code-review xhigh`."'
check "task skill: the values of outside" 'The outside step takes the model and the effort of the review line.'
check "task skill: the offer at next: outside" 'review, `review full`, fix, outside, finish or record'
check "task skill: no more review drops outside" 'Say in the question that no more review also drops the outside review, when it did not run yet.'
check "task skill: auto 3.5, outside on the values of review" '`review full` and outside take the values of review'
check "task skill: a skip of review drops outside" ' A skip of `review` also drops outside.'
check "task skill: outside again on the user's words" ' outside can run again at any time on the user'"'"'s words; outside.md says which step goes first.'
check "task skill: the low rows of outside need no input" 'in auto mode the `low` rows of a review round need none, and the `low` rows of outside need none'
check "task skill: the file table, outside writes review/" '| `review/` | review, outside, finish, comments |'
check "task skill: the description names outside" 'review, fix, outside, finish, record'
check "task skill: may run plugin.sh state" 'scripts/plugin.sh state *)'
check_not "task skill: not each mode of plugin.sh" 'scripts/plugin.sh *)'
check_not "task skill: plugin.sh add asks for approval" 'plugin.sh add'

# make:review: another developer's PR in a worktree with a detached HEAD under context/ext_reviews/, against its
# target branch; the user's clone keeps its branch, HEAD and changes
git init -q --bare -b main "$T/xorigin.git"
X="$T/xr"
git clone -q "$T/xorigin.git" "$X" 2>/dev/null
cd "$X" || exit 99
user_settings
printf 'context\n' > .gitignore && echo base > a.txt
g add .gitignore a.txt && g commit -q -m base && g push -q origin main 2>/dev/null && git remote set-head origin main >/dev/null
git switch -q -c release && echo 'release only' > rel.txt && g add rel.txt && g commit -q -m release && g push -q origin release 2>/dev/null
git switch -q -c feature/x && echo 'feature line' > x.txt && g add x.txt && g commit -q -m x && g push -q origin feature/x 2>/dev/null
git switch -q release && echo 'release after fork' >> rel.txt && g commit -q -am 'release: after' && g push -q origin release 2>/dev/null
git switch -q main
echo wip > wip.txt && echo 'local edit' >> a.txt
br0=$(git -C "$X" branch --show-current) h0=$(git -C "$X" rev-parse HEAD) st0=$(git -C "$X" status --porcelain)
XC="$X/context/ext_reviews/feature_x"
# the PR head, as pr.sh meta gives it as head_oid; forkhead is a commit that origin does not have
xoid() { git -C "$T/xorigin.git" rev-parse "refs/heads/$1"; }
forkhead=1111111111111111111111111111111111111111
out=$("$S/ext.sh" open "$X" . feature/x release 7 "$(xoid feature/x)" 2>&1)
check_line "ext open: ctx" "ctx=$XC"
check_line "ext open: worktree" "worktree=$XC/xr"
check_line "ext open: base is the PR target" "base=origin/release"
check_line "ext open: merge base" "merge_base=$(git -C "$X" merge-base origin/feature/x origin/release)"
[ -d "$XC/xr" ] && [ "$(git -C "$XC/xr" rev-parse HEAD)" = "$(git -C "$X" rev-parse origin/feature/x)" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: ext open: the worktree is not at the PR head"; }
[ -d "$XC/xr" ] && [ -z "$(git -C "$XC/xr" branch --show-current)" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: ext open: the worktree HEAD is not detached"; }
[ "$(git -C "$X" branch --show-current)" = "$br0" ] && [ "$(git -C "$X" rev-parse HEAD)" = "$h0" ] && [ "$(git -C "$X" status --porcelain)" = "$st0" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: ext open: the user's clone changed its branch, HEAD or changes"; }

git clone -q "$T/xorigin.git" "$T/xr-author" 2>/dev/null
author() { (cd "$T/xr-author" && "$@") >/dev/null 2>&1; }
author git switch -q feature/x; echo second > "$T/xr-author/x2.txt"
author g add x2.txt; author g commit -q -m x2; author g push -q origin feature/x
touch "$XC/review_result_v1.md"
out=$("$S/ext.sh" open "$X" . feature/x release 7 "$(xoid feature/x)" 2>&1)
[ "$(git -C "$XC/xr" rev-parse HEAD 2>/dev/null)" = "$(git -C "$T/xr-author" rev-parse HEAD)" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: ext open again: the worktree did not move to the new PR head"; }

out=$("$S/ext.sh" open "$X" . nobranch release 7 "$forkhead" 2>&1)
check "ext open: a head branch that origin does not have" "STOP: FETCH FAILED: origin nobranch"
[ ! -e "$X/context/ext_reviews/nobranch" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: ext open: a failed fetch of the head made a folder"; }
# the head branch of a PR from a fork can have a name that origin also has
out=$("$S/ext.sh" open "$X" . release main 9 "$forkhead" 2>&1)
check_line "ext open: a head branch of origin that is not at the PR head stops" "STOP: OTHER HEAD: origin release is at $(git -C "$X" rev-parse origin/release | cut -c1-7), not at 1111111, the PR head; a PR from a fork is out of scope, and so is a closed PR whose head branch moved on; after a new push to an open PR, call again"
[ ! -e "$X/context/ext_reviews/release" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: ext open: a head branch of origin that is not at the PR head made a folder"; }
out=$("$S/ext.sh" open "$X" . release nobase 7 "$(xoid release)" 2>&1)
check "ext open: a base that origin does not have" "STOP: FETCH FAILED: origin nobase"
[ ! -e "$X/context/ext_reviews/release" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: ext open: a failed fetch of the base made a folder"; }
# a repo argument that is a plain folder inside the clone: git would take the clone for it
mkdir -p "$X/plain"
out=$("$S/ext.sh" open "$X" plain feature/x release 7 "$(xoid feature/x)" 2>&1)
check "ext open: a folder that is no repo" "STOP: not a git repo: $X/plain"
[ ! -e "$XC/plain" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: ext open: a folder that is no repo got a worktree"; }
rmdir "$X/plain"
# a clone with a narrow fetch refspec: there, "git fetch origin <branch>" does not update origin/<branch>
git clone -q --single-branch -b main "$T/xorigin.git" "$T/xsb" 2>/dev/null
out=$("$S/ext.sh" open "$T/xsb" . feature/x release 7 "$(xoid feature/x)" 2>&1)
check_line "ext open: a single-branch clone: base is the PR target" "base=origin/release"
[ "$(git -C "$T/xsb/context/ext_reviews/feature_x/xsb" rev-parse HEAD 2>/dev/null)" = "$(xoid feature/x)" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: ext open: a single-branch clone: the worktree is not at the PR head"; }
# a clone that picks its ssh key by core.sshCommand, or a user's GIT_SSH_COMMAND: the fetch keeps that command;
# .invalid never resolves, so no real ssh connects
git clone -q "$T/xorigin.git" "$T/xssh" 2>/dev/null
git -C "$T/xssh" remote set-url origin ssh://h.invalid/x.git
printf '#!/bin/sh\necho "$@" >> "%s/ssh-args"\nexit 1\n' "$T" > "$T/myssh" && chmod +x "$T/myssh"
git -C "$T/xssh" config core.sshCommand "$T/myssh -i configkey"
out=$(unset GIT_SSH_COMMAND; "$S/ext.sh" open "$T/xssh" . feature/x release 7 "$(xoid feature/x)" 2>&1)
check "ext open: core.sshCommand: the fetch fails" "STOP: FETCH FAILED: origin feature/x"
out=$(GIT_SSH_COMMAND="$T/myssh -i envkey" "$S/ext.sh" open "$T/xssh" . feature/x release 7 "$(xoid feature/x)" 2>&1)
out=$(cat "$T/ssh-args" 2>/dev/null)
check "ext open: the fetch runs core.sshCommand with the batch options" "-i configkey -o BatchMode=yes -o ConnectTimeout=5"
check "ext open: the fetch runs the user's GIT_SSH_COMMAND with the batch options" "-i envkey -o BatchMode=yes -o ConnectTimeout=5"
# most users set neither: then the fetch runs the ssh of PATH; no global or system config, because either can hold a core.sshCommand
git -C "$T/xssh" config --unset core.sshCommand
mkdir -p "$T/sshshim" && cp "$T/myssh" "$T/sshshim/ssh"
: > "$T/ssh-args"
out=$(unset GIT_SSH_COMMAND; GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 PATH="$T/sshshim:$PATH" "$S/ext.sh" open "$T/xssh" . feature/x release 7 "$(xoid feature/x)" 2>&1)
check "ext open: no ssh command set: the fetch fails" "STOP: FETCH FAILED: origin feature/x"
out=$(cat "$T/ssh-args")
check "ext open: no ssh command set: the fetch runs the ssh of PATH with the batch options" "-o BatchMode=yes -o ConnectTimeout=5"

out=$("$S/review.sh" round "$XC" "$XC" auto origin/release xr 2>&1)
check "ext review round: first round" "round 1: full (first round)"
out=$(cat "$XC/review/xr.diff" 2>/dev/null)
check "ext review diff: the PR's line" "+feature line"
check_not "ext review diff: no line of the base before the fork" "release only"
check_not "ext review diff: no line of the base after the fork" "release after fork"

# the PR's data from a glab first on PATH: the fixture's origin is a local path, which pr.sh sends to glab
mkdir -p "$T/gshim"
printf '#!/bin/bash\nif [ "$1 $2" = "mr view" ] && [ -f "%s/mr$3.json" ]; then cat "%s/mr$3.json"; exit 0; fi\n[ "$1" = api ] && { echo "[]"; exit 0; }\necho "ERROR: 404 Not Found" >&2\nexit 1\n' "$T" "$T" > "$T/gshim/glab"
chmod +x "$T/gshim/glab"
xhead=$(git -C "$XC/xr" rev-parse HEAD)
printf '{"iid":7,"web_url":"https://gitlab.example.com/g/xr/-/merge_requests/7","title":"Add x","state":"opened","draft":false,"author":{"username":"bob"},"target_branch":"release","source_branch":"feature/x","diff_refs":{"head_sha":"%s"},"description":"Fixes the timeout when the queue is empty."}\n' "$xhead" > "$T/mr7.json"
sed 's/"iid":7/"iid":8/; s/"state":"opened"/"state":"closed"/' "$T/mr7.json" > "$T/mr8.json"
sed 's/"iid":7/"iid":10/; s/"draft":false/"draft":true/' "$T/mr7.json" > "$T/mr10.json"
out=$(PATH="$T/gshim:$PATH" "$S/pr.sh" meta "$X" 7 . 2>&1)
check_line "pr meta: repo" "repo=."
check_line "pr meta: number" "number=7"
check_line "pr meta: name" "name=mr-7"
check_line "pr meta: state" "state=open"
check_line "pr meta: draft" "draft=false"
check_line "pr meta: base" "base=release"
check_line "pr meta: head" "head=feature/x"
check_line "pr meta: head oid" "head_oid=$xhead"
# a URL picks its repo by the slug, so a repo on another host needs no CLI; a number still needs the CLI of each repo
git -C "$X" remote set-url origin https://gitlab.example.com/g/xr.git
git init -q "$T/xgh" && git -C "$T/xgh" remote add origin https://github.com/o/xgh.git
mkdir -p "$T/nogh"
for t in git jq sed tr grep awk mktemp head cat cp mv rm; do ln -s "$(command -v "$t")" "$T/nogh/$t"; done
out=$(PATH="$T/gshim:$T/nogh" "$S/pr.sh" meta "$T" https://gitlab.example.com/g/xr/-/merge_requests/7 xr xgh 2>&1)
check_line "pr meta: a URL skips a repo whose CLI is not installed" "head=feature/x"
check_not "pr meta: a URL needs no CLI for a repo of another host" "FETCH FAILED"
out=$(PATH="$T/gshim:$T/nogh" "$S/pr.sh" meta "$T" 7 xr xgh 2>&1)
check "pr meta: a number needs the CLI of each repo" "FETCH FAILED: no gh for xgh"
# a folder of its own: the check above needs no gh in $T/gshim; as gh, the shim prints only the fields of --json
mkdir -p "$T/ghshim"
cat > "$T/ghshim/gh" <<'SH'
#!/bin/bash
j="$(dirname "$0")/../pr$3.json"
[ "$1 $2" = "pr view" ] && [ -f "$j" ] || { echo "GraphQL: Could not resolve to a PullRequest" >&2; exit 1; }
f=; while [ "$#" -gt 0 ]; do [ "$1" = --json ] && f=$2; shift; done
jq -c --arg f "$f" '. as $o | reduce ($f | split(","))[] as $k ({}; . + {($k): $o[$k]})' "$j"
SH
chmod +x "$T/ghshim/gh"
printf '{"number":7,"title":"Add x","state":"OPEN","isDraft":false,"author":{"login":"bob"},"baseRefName":"release","headRefName":"feature/x","headRefOid":"%s","url":"https://github.com/o/xgh/pull/7","reviewDecision":"","statusCheckRollup":[],"body":"Fixes the timeout when the queue is empty."}\n' "$xhead" > "$T/pr7.json"
out=$(PATH="$T/ghshim:$PATH" "$S/pr.sh" meta "$T" 7 xgh 2>&1)
check_line "pr meta: head oid of a GitHub PR" "head_oid=$xhead"
out=$(PATH="$T/gshim:$PATH" "$S/pr.sh" meta "$X" https://gitlab.example.com/g/xr/-/merge_requests/7 . 2>&1)
check_line "pr meta: a merge request URL" "head=feature/x"
git -C "$X" remote set-url origin "$T/xorigin.git"

out=$(PATH="$T/gshim:$PATH" "$S/ext.sh" plan "$X" 7 2>&1)
check_line "ext plan: head" "head=feature/x"
check_line "ext plan: ctx" "ctx=$XC"
check_line "ext plan: worktree" "worktree=$XC/xr"
check_not "ext plan: an open PR asks nothing" "ASK:"
check_not "ext plan: an open PR does not stop" "STOP:"
out=$(PATH="$T/gshim:$PATH" "$S/ext.sh" plan "$X" 8 2>&1)
check "ext plan: a closed PR" "ASK: CLOSED: the PR is closed"
out=$(PATH="$T/gshim:$PATH" "$S/ext.sh" plan "$X" 9 2>&1)
check "ext plan: no such PR" "STOP: NO PR"
[ "$(ls "$X/context/ext_reviews")" = feature_x ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: ext plan: a PR that does not exist made a folder"; }
out=$(PATH="$T/gshim:$PATH" "$S/ext.sh" plan "$X" 10 2>&1)
check_line "ext plan: a draft PR" "draft=true"
check_not "ext plan: a draft PR asks nothing" "ASK:"
git clone -q "$T/xorigin.git" "$T/xr2" 2>/dev/null
: > "$T/xr2/.gitignore"
out=$(PATH="$T/gshim:$PATH" "$S/ext.sh" plan "$T/xr2" 7 2>&1)
check "ext plan: context is not ignored" "ASK: NOT IGNORED"
[ ! -e "$T/xr2/context" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: ext plan: a clone that does not ignore context got a folder"; }
echo '/context/' > "$T/xr2/.gitignore"
out=$(PATH="$T/gshim:$PATH" "$S/ext.sh" plan "$T/xr2" 7 2>&1)
check_not "ext plan: /context/ is ignored" "ASK: NOT IGNORED"
# the worktree takes the base name of the repo folder, and <ctx> already holds review/ and runs
for n in review runs; do
  git clone -q "$T/xorigin.git" "$T/$n" 2>/dev/null
  out=$(PATH="$T/gshim:$PATH" "$S/ext.sh" plan "$T/$n" 7 2>&1)
  check "ext plan: a repo folder named $n" "STOP: REPO NAME: the repo folder $n has a name that the review folder uses"
done
out=$("$S/ext.sh" open "$T/review" . feature/x release 7 "$(xoid feature/x)" 2>&1)
check "ext open: a repo folder named review" "STOP: REPO NAME: the repo folder review has a name that the review folder uses"
[ ! -e "$T/review/context" ] && [ ! -e "$T/runs/context" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: ext plan or open: a repo folder named review or runs got a folder"; }
# a case-insensitive file system takes Review for review; a folder of its own, because there $T/Review is $T/review
mkdir -p "$T/caps"
for n in Review Runs; do
  git clone -q "$T/xorigin.git" "$T/caps/$n" 2>/dev/null
  out=$(PATH="$T/gshim:$PATH" "$S/ext.sh" plan "$T/caps/$n" 7 2>&1)
  check "ext plan: a repo folder named $n" "STOP: REPO NAME: the repo folder $n has a name that the review folder uses"
done

# a guard: the threads of the PR come from the detached worktree under the review folder
out=$(PATH="$T/gshim:$PATH" "$S/pr.sh" fetch "$XC" "$XC" 7 xr 2>&1)
check "pr fetch in the worktree: written" "written: review/mr-7.threads.md, review/mr-7.body.md"
out=$(cat "$XC/review/mr-7.body.md" 2>/dev/null)
check "pr fetch in the worktree: the PR body" "Fixes the timeout when the queue is empty."
out=$(cat "$XC/review/mr-7.threads.md" 2>/dev/null)
check "pr fetch in the worktree: the checkout is at the PR head" "the checkout of xr is at the PR head"

# describe.sh names the description file of a repo, and pr.sh looks for it by that name
for r in .github my.app; do
  XD="$T/dot-descr/$r" XDC="$T/dot-descr/$r/context/T-49"
  mkdir -p "$XDC" && git clone -q -b feature/x "$T/xorigin.git" "$XD/$r" 2>/dev/null
  name=$("$S/describe.sh" "$XD" "$XDC" origin/release "$r" 2>&1 | sed -n 's/^=== repo: \([^ ]*\) .*/\1/p')
  echo 'Fixes the timeout when the queue is empty.' > "$XDC/description.$name.md"
  out=$(PATH="$T/gshim:$PATH" "$S/pr.sh" fetch "$XD" "$XDC" 7 "$r" 2>&1; cat "$XDC/review/mr-7.threads.md" 2>&1)
  check "pr fetch: the description of the repo $r" "the PR body is description.$name.md"
done

# the runs of a review and the stop rule, on folders built by hand
heading() { printf '\n## 2026-11-27 10:%s (round %s, full)\nreviewers: edge cases 0\ncommits: the whole change\n\n| # | file:line (symbol) | reviewer | claim | verdict | route | decision | evidence | fix |\n|---|---|---|---|---|---|---|---|---|\n' "$2" "$2" >> "$1/review/triage.md"; }
row() { printf '| %s | xr/a.txt:1 (f) | edge cases | %s | %s | patch |  | %s |  |\n' "$2" "${5:-c}" "$3" "$4" >> "$1/review/triage.md"; }
xstate() { out=$("$S/ext.sh" state "$1" 2>&1); }
A="$T/xs/a"
mkdir -p "$A/review" && echo 'run 1 round 1 head aaaaaaaaaaaa base origin/release' > "$A/runs"
xstate "$A"
check "ext state: the run" "run: 1, from round 1"
check_line "ext state: the facts come first" "next: facts"
"$S/ext.sh" mark "$A" facts >/dev/null 2>&1
out=$(cat "$A/runs")
check_line "ext mark: facts" "facts 1"
xstate "$A"
check_line "ext state: the first round of the run" "next: round 1, first of the run: auto"
touch "$A/review/xr.diff" "$A/review/xr.reviewed.next" && echo 'No findings.' > "$A/review/edge-cases.md"
echo 'No findings.' > "$A/review/simplicity.md" && touch -t 202601010000 "$A/review/simplicity.md"
xstate "$A"
check "ext state: a started round" "next: round 1 is started; this round's reports: edge-cases.md"
check_not "ext state: a report of an earlier round is not ready" "simplicity.md"
printf 'diff --git a/note.go b/note.go\n--- a/note.go\n+++ b/note.go\n@@ -1 +1,2 @@\n package note\n+const Kind = 1\n' > "$A/review/xr.diff"
echo 'No findings.' > "$A/review/edge-cases.md"
xstate "$A"
check_line "ext state: the rollout reviewer has no report" "rollout: due, reads the whole change: no finished round had this reviewer; review/rollout.md is missing"
check_line "ext state: the kind of the round" "round: full"
out=$(printf '%s\n' "$out" | tail -n 1); check_line "ext state: the next: line is the last one" "next: round 1 is started; this round's reports: edge-cases.md"
echo 'No findings.' > "$A/review/rollout.md"
xstate "$A"
check_line "ext state: the report of the rollout reviewer" "next: round 1 is started; this round's reports: edge-cases.md rollout.md"
printf 'diff --git a/README.md b/README.md\n--- a/README.md\n+++ b/README.md\n@@ -1 +1,2 @@\n # note\n+more\n' > "$A/review/xr.diff"
xstate "$A"
check_line "ext state: the rollout reviewer is not needed" "rollout: not needed: only documents, tests, images or generated files changed"
rm -f "$A/review/xr.reviewed.next"
heading "$A" 1
xstate "$A"
check_line "ext state: a round with no row ends the run" "next: result review_result_v1.md"
D="$T/xs/d"
mkdir -p "$D/review" && printf 'run 1 round 1 head aaaaaaaaaaaa base origin/release\nfacts 1\n' > "$D/runs"
heading "$D" 1 && row "$D" 1 medium "a.txt:1"
xstate "$D"
check_line "ext state: a new medium finding asks for one more round" "next: round 2, later: full"
E="$T/xs/e"
mkdir -p "$E/review" && cp "$D/runs" "$E/runs"
heading "$E" 1 && row "$E" 1 medium "a.txt:1" 'zero \| odd'
xstate "$E"
check_line "ext state: an escaped pipe in a claim keeps the verdict in its column" "next: round 2, later: full"
heading "$D" 2 && row "$D" 1 low "a.txt:1" && row "$D" 2 false "a.txt:1" && row "$D" 3 maybe-false "a.txt:1"
row "$D" 4 medium "carried r1 #1" && row "$D" 5 high "raised T1"
xstate "$D"
check_line "ext state: low, false, maybe-false, carried and raised rows end the run" "next: result review_result_v1.md"
touch "$D/review_result_v1.md"
xstate "$D"
check_line "ext state: a run with a result is done" "next: none, run 1 is done: review_result_v1.md"
B="$T/xs/b"
mkdir -p "$B/review" && printf 'run 1 round 1 head aaaaaaaaaaaa base origin/release\nfacts 1\nrun 2 round 5 head bbbbbbbbbbbb base origin/release\nfacts 2\n' > "$B/runs"
touch "$B/review_result_v1.md"
for r in 1 2 3 4; do heading "$B" "$r"; done
for r in 5 6 7 8; do heading "$B" "$r"; row "$B" 1 high "a.txt:1"; done
xstate "$B"
check "ext state: four rounds of one run ask" "next: ask: 4 rounds ran in run 2, and round 8 found new high or medium findings"
C="$T/xs/c"
mkdir -p "$C/review" && cp "$B/runs" "$C/runs" && touch "$C/review_result_v1.md"
for r in 1 2 3 4; do heading "$C" "$r"; done
heading "$C" 5 && row "$C" 1 medium "a.txt:1"
xstate "$C"
check_line "ext state: the rounds of an earlier run do not count" "next: round 6, later: full"
check_not "ext state: one round of the run does not ask" "ask"

# open keeps the runs: a run that has no result continues, a result and a new head start the next run
cd "$X" || exit 99
git switch -q -c feature/y release && echo 'y line' > y.txt && g add y.txt && g commit -q -m y && g push -q origin feature/y 2>/dev/null
git switch -q main
YC="$X/context/ext_reviews/feature_y"
out=$("$S/ext.sh" open "$X" . feature/y release 11 "$(xoid feature/y)" 2>&1)
check_line "ext open: the first run" "run=1"
out=$(cat "$YC/runs" 2>/dev/null)
check_line "ext open: the run line" "run 1 round 1 head $(git -C "$X" rev-parse origin/feature/y) base origin/release pr 11 repo ."
y1=$(git -C "$YC/xr" rev-parse HEAD 2>/dev/null)
author git fetch -q; author git switch -q feature/y; echo second > "$T/xr-author/y2.txt"
author g add y2.txt; author g commit -q -m y2; author g push -q origin feature/y
out=$("$S/ext.sh" open "$X" . feature/y release 11 "$(xoid feature/y)" 2>&1)
check "ext open: a run with no result continues" "run 1 continues at"
check_line "ext open: the merge base of a run that continues" "merge_base=$(git -C "$X" merge-base "$y1" origin/release)"
[ -n "$y1" ] && [ "$(git -C "$YC/xr" rev-parse HEAD)" = "$y1" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: ext open: a run that continues moved the worktree"; }
# the folder comes from the head branch only, so the runs of another PR with that head branch stop open
runs0=$(cat "$YC/runs")
out=$("$S/ext.sh" open "$X" . feature/y release 12 "$(xoid feature/y)" 2>&1)
check_line "ext open: another PR with the same head branch stops a run with no result" "STOP: OTHER PR: $YC holds the review of PR 11 in repo ., not of PR 12 in repo .; remove its worktrees (git worktree remove) and the folder, then call again"
[ "$(cat "$YC/runs")" = "$runs0" ] && [ "$(git -C "$YC/xr" rev-parse HEAD)" = "$y1" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: ext open: another PR changed the runs or moved the worktree"; }
mkdir -p "$YC/review" && heading "$YC" 1 && heading "$YC" 2
touch "$YC/review_result_v1.md"
out=$("$S/ext.sh" open "$X" . feature/y release 11 "$(xoid feature/y)" 2>&1)
check_line "ext open: the second run" "run=2"
check_line "ext open: the head of the run before" "previous_head=$y1"
[ "$(git -C "$YC/xr" rev-parse HEAD)" = "$(git -C "$T/xr-author" rev-parse HEAD)" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: ext open: the second run did not move the worktree to the new PR head"; }
out=$(cat "$YC/runs" 2>/dev/null)
check "ext open: the second run line" "run 2 round 3 head"
touch "$YC/review_result_v2.md"
out=$("$S/ext.sh" open "$X" . feature/y release 11 "$(xoid feature/y)" 2>&1)
check "ext open: a finished run on the same head" "NOTHING NEW: run 2 reviewed"
out=$(cat "$YC/runs" 2>/dev/null)
check_not "ext open: no run for the same head" "run 3"
runs0=$(cat "$YC/runs")
out=$("$S/ext.sh" open "$X" . feature/y release 12 "$(xoid feature/y)" 2>&1)
check "ext open: a later PR with the same head branch stops after a result" "STOP: OTHER PR: $YC holds the review of PR 11 in repo ., not of PR 12 in repo ."
git clone -q "$T/xorigin.git" "$X/sub" 2>/dev/null
out=$("$S/ext.sh" open "$X" sub feature/y release 11 "$(xoid feature/y)" 2>&1)
check "ext open: a PR of another repo with the same head branch and number stops" "STOP: OTHER PR: $YC holds the review of PR 11 in repo ., not of PR 11 in repo sub;"
[ ! -e "$YC/sub" ] && [ "$(cat "$YC/runs")" = "$runs0" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: ext open: a PR of another repo made a worktree or a run"; }
rm -rf "$X/sub"
# a PR merged with a merge commit: its base holds the PR head, so the diff against the merge base is empty. The host
# makes the merge, so the author clone makes it here: only the fetch of open can bring it to $X
author git switch -q -c feature/m origin/release; echo 'm line' > "$T/xr-author/m.txt"
author g add m.txt; author g commit -q -m m; author g push -q origin feature/m
author git switch -q -c stable origin/release; author g merge -q --no-ff -m 'Merge feature/m' feature/m; author g push -q origin stable
! git -C "$X" rev-parse -q --verify refs/heads/stable >/dev/null && ! git -C "$X" rev-parse -q --verify refs/remotes/origin/stable >/dev/null && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: ext open: the clone has stable or origin/stable before open"; }
out=$("$S/ext.sh" open "$X" . feature/m stable 13 "$(xoid feature/m)" 2>&1)
check_line "ext open: a base that holds the PR head stops" "STOP: HEAD IN BASE: origin/stable already holds $(xoid feature/m | cut -c1-7), the PR head, so the PR has no change to review; for example, the PR is merged with a merge commit"
[ ! -e "$X/context/ext_reviews/feature_m" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: ext open: a base that holds the PR head made a folder"; }

# link: the host URL of a line at the reviewed head
sha=$(git -C "$XC/xr" rev-parse HEAD)
git -C "$X" remote set-url origin git@github.com:o/r.git
out=$("$S/ext.sh" link "$XC" xr/a/b.go:12 xr/a/b.go:12-15 2>&1)
check_line "ext link: github" "https://github.com/o/r/blob/$sha/a/b.go#L12"
[ "$(printf '%s\n' "$out" | grep -cxF "https://github.com/o/r/blob/$sha/a/b.go#L12")" -eq 2 ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: ext link: a range does not link its first line"; }
git -C "$X" remote set-url origin https://gitlab.example.com/g/s/r.git
out=$("$S/ext.sh" link "$XC" xr/a/b.go:12 2>&1)
check_line "ext link: gitlab over https" "https://gitlab.example.com/g/s/r/-/blob/$sha/a/b.go#L12"
git -C "$X" remote set-url origin https://gitlab.example.com:8443/g/s/r.git
out=$("$S/ext.sh" link "$XC" xr/a/b.go:12 2>&1)
check_line "ext link: gitlab over https with a port" "https://gitlab.example.com:8443/g/s/r/-/blob/$sha/a/b.go#L12"
git -C "$X" remote set-url origin ssh://git@gitlab.example.com:2222/g/s/r.git
out=$("$S/ext.sh" link "$XC" xr/a/b.go:12 2>&1)
check_line "ext link: gitlab over ssh with a port" "https://gitlab.example.com/g/s/r/-/blob/$sha/a/b.go#L12"
git -C "$X" remote set-url origin "$T/xorigin.git"

# make:task stays: the review folder under context/ is no task of resolve.sh
git clone -q "$T/xorigin.git" "$T/xt" 2>/dev/null
git -C "$T/xt" switch -q -c T-9
mkdir -p "$T/xt/context/T-9" "$T/xt/context/ext_reviews/feature_x/xr"
printf '# T-9: t\n\n- **Kind**: feature\n- **Branch**: T-9\n' > "$T/xt/context/T-9/task.md"
out=$("$S/resolve.sh" "$T/xt" 2>&1)
check "make:task stays: the task" "task=T-9"
check_not "make:task stays: the review folder is no task" "ext_reviews"
check_not "make:task stays: one task" "SEVERAL TASKS"

# not a script: the reviewer agents take the PR files in make:review
out=$(cat "$S/../agents/spec-coverage.md" 2>&1)
check "spec coverage agent: the task files in make:review" 'In make:review, the task files are the claims file, the PR description and facts.md.'
check "spec coverage agent: claims in place of requirements" 'the report names `C<n>` where it names `R<n>`'
out=$(cat "$S/../agents/diff-reviewer.md" 2>&1)
check "diff reviewer agent: the task files in make:review" 'In make:review, the task files are the PR description, the claims file and facts.md: they take the place of spec.md and plan.md.'
out=$(cat "$S/../agents/edge-case-hunter.md" 2>&1)
check "edge cases agent: the claims files in make:review" 'In make:review, the claims files are the PR description, the claims file and facts.md.'
check "edge cases agent: the root cause in make:review" 'For a bug, the root cause is the base lines that facts.md names.'

# not a script: the review skill's frontmatter and text
out=$(awk 'NR == 1 && $0 == "---" {f = 1; next} f && $0 == "---" {exit} f' "$S/../skills/review/SKILL.md" 2>&1)
check_line "review skill: named review" "name: review"
check_line "review skill: only a typed command starts it" "disable-model-invocation: true"
check "review skill: may run ext.sh" 'scripts/ext.sh'
check "review skill: may run memory.sh" 'Bash(${CLAUDE_PLUGIN_ROOT}/scripts/memory.sh *)'
out=$(cat "$S/../skills/review/SKILL.md" 2>&1)
check "review skill: the memory indexes in the facts brief" 'Memory: <the memory.sh lines, or none>.'
check "review skill: the memory indexes of each repo, each quoted" '`<scripts>/memory.sh "<project>" "<worktree>" "<each other repo of the project folder>"`'
check "review skill: no argument asks for the PR" 'No argument: ask for the PR.'
check "review skill: several PRs ask for a URL" '`STOP: SEVERAL PRS` is the exception: show its list, and ask for the URL of one PR.'
check "review skill: the state of the run" '`ext.sh state'
check "review skill: open gets the PR number and the PR head" '`<scripts>/ext.sh open "<project>" "<repo>" "<head>" "<base>" <number> <head oid>`'
check "review skill: the facts pass is marked" '`ext.sh mark'
check "review skill: numbered claims" 'C1.'
check "review skill: round 1 reviewers" 'Round 1 of each run runs simplicity, conventions, spec coverage, edge cases and verification gaps, then the sweep.'
check "review skill: the rollout reviewer runs when it is due" 'In each round whose `rollout:` line says `due`, the rollout reviewer runs too, before the sweep.'
check "review skill: the kind of a started round" 'Its `round:` line gives the kind of the round for the briefs and the heading.'
check "review skill: the rollout reviewer on a resume" 'Launch the rollout reviewer only when the `rollout:` line of `ext.sh state` ends with `review/rollout.md is missing`.'
check "review skill: the decision files of the rollout reviewer" '"Decision files" of the rollout reviewer: claims.md, `review/<name>.body.md` and facts.md.'
check "review skill: silent failures are not checked" 'The header always has the line `silent failures: not checked`'
check "review skill: the first round of the review step is round 1 of the run" 'The first round of `<review step>` is round 1 of the run: round `<m>` when `<m>` is `<n>`.'
check "review skill: the repo skills are rules files" '"Rules files": the CLAUDE.md and AGENTS.md of `<project>` and of `<worktree>`, the `.claude/skills/*/SKILL.md` files and the `.md` files under `.claude/commands/` of `<worktree>`, and `<rules>`.'
check "review skill: the workspace of the review step is the review folder" '- `<workspace>` in `<review step>` is `<ctx>`.'
check "review skill: each reviewer brief names the review folder as its workspace" '- Add "Workspace: <ctx>." to each brief.'
check "review skill: a finding a thread holds" 'raised T<k>'
check "review skill: the already raised group" '## Already raised'
check "review skill: the result file" 'review_result_v<X>.md'
check "review skill: the high group" '## High: critical bugs and blockers'
check "review skill: no low row" 'No `low` row goes into the result.'
check "review skill: host links" '`ext.sh link'
check "review skill: the not confirmed group" '## Not confirmed: do not post'
check "review skill: earlier comments" 'fixed, not fixed or thread resolved'
check "review skill: a later run with no new commit to review writes its result" '`round: nothing to review` from run 2 on: no new commit of the PR needs a review, for example after a merge of the base or a rebase. Report the line, and go to stage 5.'
check "review skill: a run with no changed text line against the merge base writes its result" '`round: nothing changed`, in each run: the diff against the merge base has no changed text line (a rename, a mode change and a binary file count as none). For example, the target already holds the PR head after a merge with a merge commit, or the commits of the PR cancel out. Report the line, write it in the header of the result, and go to stage 5.'
check "review skill: only NO MERGE BASE and nothing to review stop run 1" '`NO MERGE BASE`, or `round: nothing to review` in run 1: report the line and stop.'
check "review skill: before and after" '## Before and after'
check "review skill: a claim with no spec coverage line" 'A claim of claims.md that has no line in `review/spec-coverage.md` gets a line under the table: `C<n>: not checked, no round of this run reviewed it`.'
check "review skill: a run with no round writes no claims table" 'If the first round of the run gave `round: nothing changed`, write no table: `review/spec-coverage.md` is then from an earlier run. Each claim of claims.md then gets the line `C<n>: not checked, no round of this run reviewed it`.'
check "review skill: no host write" 'Post, resolve or edit nothing on the host.'

echo "passed $pass, failed $fail"
exit "$fail"
