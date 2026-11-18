#!/bin/bash
# Runs the task scripts against a throwaway project: tests/scripts.sh
# Each check greps a script's output for what it must say; the exit code is the number of failed checks.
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
check_not() {
  if printf '%s\n' "$out" | grep -qF -- "$2"; then fail=$((fail + 1)); echo "FAIL: $1: unexpected: $2"; printf '%s\n' "$out" | sed 's/^/    | /' | head -n 40
  else pass=$((pass + 1))
  fi
}
g() { git -c user.name=t -c user.email=t@t -c commit.gpgsign=false "$@"; }

# a project folder with one repo, its remote and its setup
git init -q --bare -b main "$T/origin.git"
mkdir -p "$T/proj/.claude"
git clone -q "$T/origin.git" "$T/proj/app" 2>/dev/null
cd "$T/proj/app" || exit 99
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

echo '# Plan' > "$C/plan.md"
printf '# Tasks\n\n## Phase 1: R1 the sum\n\n- [ ] T001 [R1] test\n- [ ] T002 [R1] fix\n\n## Phase 2: R2 guard\n\n- [ ] T003 [R2] test\n' > "$C/tasks.md"
out=$("$S/resolve.sh" "$F"); check "next build 1" "next: build 1"; check "phase line" "Phase 1: R1 the sum: 0 of 2 done"
sed -i.bak 's/- \[ \] T001/- [X] T001/; s/- \[ \] T002/- [X] T002/' "$C/tasks.md" && rm -f "$C/tasks.md.bak"
out=$("$S/resolve.sh" "$F"); check "next build 2" "next: build 2"
"$S/step.sh" started "$C" "build 2" >/dev/null
sed -i.bak 's/- \[ \] T003/- [X] T003/' "$C/tasks.md" && rm -f "$C/tasks.md.bak"
out=$("$S/resolve.sh" "$F"); check "halted build stays" "next: build 2"
"$S/step.sh" done "$C" "build 2" "1 task, green" >/dev/null

printf 'package calc\n\nfunc Add(a, b int) int {\n\tif a == 0 {\n\t\treturn b\n\t}\n\treturn a + b\n}\n' > "$F/app/calc.go"
out=$(cd "$F" && GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t "$S/commit.sh" wip "$F" T-1 "build 1" app app/calc.go)
check "wip commit" "T-1: wip build 1"
out=$("$S/resolve.sh" "$F"); check "wip count" "wip commits: 1"; check "next review" "next: review"

out=$("$S/review.sh" round "$F" "$C" auto - app)
check "round 1" "round 1: full (first round)"
check "symbols" "changed names -> review/app.symbols"
[ -s "$C/review/app.diff" ] && [ -f "$C/review/app.reviewed.next" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: round files"; }
out=$("$S/resolve.sh" "$F"); check "round started" "review: a round is started and its triage is not written"
printf '# Review triage\n\n## 2026-11-19 10:00 (round 1, full)\nreviewers: simplicity 0, conventions 0, edge cases 1, verification gaps 0\ncommits: the whole change\n\n| # | file:line (symbol) | reviewer | claim | verdict | route | decision | evidence | fix |\n|---|---|---|---|---|---|---|---|---|\n| 1 | app/calc.go:4 (Add) | edge cases | zero is special-cased \\| odd | medium | patch |  | app/calc.go:4 | drop the branch |\n' > "$C/review/triage.md"
"$S/review.sh" done "$C"
out=$("$S/resolve.sh" "$F"); check "next fix" "next: fix"; check "row listed" "r1 #1 [no decision] medium, patch: app/calc.go:4 (Add)"
out=$("$S/review.sh" rows "$C" r1 1); check "row whole" "claim: zero is special-cased | odd"
out=$("$S/review.sh" decide "$C" "fix now" r1 1); check "decide" "r1 #1 [fix now]"
out=$("$S/resolve.sh" "$F"); check "fix now counted" "1 finding(s) decided fix now"
"$S/review.sh" decide "$C" "fixed 2026-11-19 abc1234" r1 1 >/dev/null
out=$("$S/resolve.sh" "$F"); check "next record" "next: record"

printf 'package calc\n\nfunc Add(a, b int) int {\n\treturn a + b\n}\n\nfunc Sub(a, b int) int {\n\treturn a - b\n}\n' > "$F/app/calc.go"
(cd "$F" && GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t "$S/commit.sh" wip "$F" T-1 "fix r1 #1" app app/calc.go >/dev/null)
out=$("$S/resolve.sh" "$F"); check "review stale" "review: stale, not reviewed yet: app: 1 commit"; check "next review again" "next: review"
out=$("$S/review.sh" round "$F" "$C" auto - app); check "delta or full round" "round 2:"
printf '\n## 2026-11-19 11:00 (round 2, delta)\nreviewers: simplicity not in this round, conventions not in this round, edge cases 0, verification gaps 0\ncommits: app x\n' >> "$C/review/triage.md"
"$S/review.sh" done "$C"
out=$("$S/resolve.sh" "$F"); check "closing full pass" "next: review full"
"$S/step.sh" skip "$C" "review full" "the user: not needed" >/dev/null
out=$("$S/resolve.sh" "$F"); check "skip line" "skip: review full — the user: not needed"; check "next record after skip" "next: record"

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
out=$("$S/resolve.sh" "$F"); check "record current after squash" "next: pr"; check_not "no wip after squash" "wip commits"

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
out=$(cat "$C/log.md"); check "log line" "spec: done — option B, checked"

out=$("$S/describe.sh" "$F" "$C" - app)
check "describe task" "=== task ==="
check "describe commit" "commit: "
check "describe diff" "+func Sub(a, b int) int {"
check "describe from" "from="
out=$("$S/show.sh" "$F/app/calc.go" 3 4); check "show" "3: func Add(a, b int) int {"
printf 'See `app/calc.go:3` and calc.go:7-8.\n' > "$C/x.md"
out=$("$S/refs.sh" "$F" "$C/x.md"); check "refs" ">3: func Add(a, b int) int {"; check "refs total" "2 citations in 1 files, 0 paths not resolved"
out=$("$S/staleness.sh" "$F"); check "staleness" "behind origin/HEAD"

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

# two tasks in one workspace: the checked-out branch picks one
mkdir -p "$W/context/T-3"
printf '# T-3: other\n\n- **Kind**: bug\n- **Branch**: T-3\n' > "$W/context/T-3/task.md"
out=$("$S/resolve.sh" "$W"); check "branch picks the task" "task=T-2"; check "others" "other tasks: T-3"
out=$("$S/resolve.sh" "$W" t-3); check "named task" "task=T-3"; check "named task has no repo" "NO REPO ON BRANCH T-3"
out=$("$S/resolve.sh" "$W" 3); check "short name" "task=T-3"
git -C "$W" stash -q 2>/dev/null; git -C "$W" switch -q main
out=$("$S/resolve.sh" "$W"); check "several tasks" "SEVERAL TASKS in $W/context: T-2 (branch T-2, not checked out); T-3 (branch T-3, not checked out)"

echo "passed $pass, failed $fail"
exit "$fail"
