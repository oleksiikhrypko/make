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
[ ! -e "$C/review/app.symbols" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: a map of changed names that an earlier version left is still in review/"; }
[ -s "$C/review/app.diff" ] && [ -f "$C/review/app.reviewed.next" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: round files"; }
out=$("$S/resolve.sh" "$F"); check "round started" "review: round 1 is started and its triage is not written; this round's reports: none"
for r in simplicity conventions edge-cases verification-gaps; do echo 'No findings.' > "$C/review/$r.md"; done
out=$("$S/resolve.sh" "$F"); check "round's reports" "this round's reports: simplicity.md conventions.md edge-cases.md verification-gaps.md"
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
check "review stale: the commit's subject" "T-1: wip fix r1 #1)"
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
check_not "squash: no signature line" "signature"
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
check_not "describe: no signature line" "signature"
check "describe diff" "+func Sub(a, b int) int {"
check "describe from" "from="
out=$("$S/show.sh" "$F/app/calc.go" 3 4); check "show" "3: func Add(a, b int) int {"
printf 'See `app/calc.go:3` and calc.go:7-8.\n' > "$C/x.md"
out=$("$S/refs.sh" "$F" "$C/x.md"); check "refs" ">3: func Add(a, b int) int {"; check "refs total" "2 citations in 1 files, 0 paths not resolved"
out=$("$S/staleness.sh" "$F"); check "staleness" "behind origin/HEAD"; check_not "staleness: no signature line" "signature"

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
# branch's, and only the branch's own commits that the upstream has stop a squash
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
echo '// three' >> steps.go && g commit -q -am "T-6: wip fix"
out=$(squash "T-6: steps again")
check "squash: refused for the branch's own pushed commit" "sq: NOT SQUASHED, 1 of this branch's commits are on its upstream"
# a task branched from another ref names it: the squash stops there and leaves that ref's own commits alone
git switch -q -c staging origin/main 2>/dev/null
echo '// staging' >> steps.go && g commit -q -am "staging: one" && g push -q origin staging 2>/dev/null
git switch -q -c T-5 --no-track staging
echo '// five' >> steps.go && g commit -q -am "T-5: wip build 1"
echo '// six' >> steps.go && g commit -q -am "T-5: wip build 2"
out=$(squash "T-5: steps" origin/staging)
check "squash: a named base" "sq: squashing 2 commit(s)"
git merge-base --is-ancestor origin/staging HEAD && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: squash: the named base's own commit is no longer under the branch"; }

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
presets() { printf 'auto: %s\nplan: opus high\nbuild: sonnet high\nreview: opus high\nfix: opus high\nrecord: opus medium\n' "$1" > "$AC/options"; }
out=$("$S/resolve.sh" "$A"); no_auto "auto: no options file"; check "auto: no options file, next" "next: build 1"
manual=$out
presets false
out=$("$S/resolve.sh" "$A"); no_auto "auto: false"
[ "$out" = "$manual" ] && pass=$((pass + 1)) || { fail=$((fail + 1)); echo "FAIL: auto: false changes the State block"; }
presets true
out=$("$S/resolve.sh" "$A")
check_line "auto: on, the options" "auto: on (plan opus high, build sonnet high, review opus high, fix opus high, record opus medium)"
check "auto: on, next" "next: build 1"
check_not "auto: on, the presets and build 1 do not stop" "auto: stop:"
printf 'auto: true\nplan: haiku low\nbuild: fable xhigh\nreview: opus max\nfix: sonnet medium\nrecord: opus high\n' > "$AC/options"
out=$("$S/resolve.sh" "$A")
check_line "auto: each model and effort, the options" "auto: on (plan haiku low, build fable xhigh, review opus max, fix sonnet medium, record opus high)"
check_not "auto: each model and effort is valid" "auto: stop:"
printf 'auto: true\nplan: opus high\nbuild: opus high\nreview: opus xhigh\nfix: opus xhigh\nrecord: opus medium\n' > "$AC/options"
out=$("$S/resolve.sh" "$A")
check_line "auto: the Heavy set, the options" "auto: on (plan opus high, build opus high, review opus xhigh, fix opus xhigh, record opus medium)"
check_not "auto: the Heavy set is valid" "auto: stop:"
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
printf '# Spec: x\n**Status**: options: waiting for the user%s answers\n' "'s" > "$AC/spec.md"
out=$("$S/resolve.sh" "$A"); check "auto: spec runs by hand" "auto: stop: spec runs by hand"
printf '# Spec: x\n**Status**: checked 2026-11-22\n' > "$AC/spec.md"
sed -i.bak 's/- \[ \] T001/- [X] T001/' "$AC/tasks.md" && rm -f "$AC/tasks.md.bak"
mkdir -p "$AC/review" && : > "$AC/review/ROOT.diff"
presets true
printf '# Review triage\n\n## 2026-11-22 10:00 (round 1, full)\n\n| # | file:line (symbol) | reviewer | claim | verdict | route | decision | evidence | fix |\n|---|---|---|---|---|---|---|---|---|\n| 1 | a.sh:1 (a) | edge cases | zero is special-cased \\| odd | high | patch | leave | a.sh:1 | y |\n| 2 | a.sh:2 (b) | edge cases | x | medium | patch | fixed 2026-11-22 abc1234 | a.sh:2 | y |\n\n## 2026-11-22 11:00 (round 2, delta)\n\n## 2026-11-22 12:00 (round 3, delta)\n' > "$AC/review/triage.md"
out=$("$S/resolve.sh" "$A"); check_line "auto: 3 review rounds, the closing pass" "next: review full"
check_not "auto: 3 review rounds do not ask" "auto: ask:"
check_not "auto: review full does not stop" "auto: stop:"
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
mv "$AC/review/ROOT.diff" "$T/ROOT.diff"
out=$("$S/resolve.sh" "$A"); check_line "auto: 4 review rounds, no diff, next" "next: review"
check "auto: 4 review rounds, no diff, ask" "auto: ask: 4 review rounds ran"
check_not "auto: review does not stop" "auto: stop:"
mv "$T/ROOT.diff" "$AC/review/ROOT.diff"
: > "$AC/review/ROOT.reviewed.next"
out=$("$S/resolve.sh" "$A"); check_not "auto: a started round does not ask" "auto: ask:"
rm -f "$AC/review/ROOT.reviewed.next"
presets false
out=$("$S/resolve.sh" "$A"); no_auto "auto: false, 4 review rounds"
presets true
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
printf '\n## 2026-11-22 15:00 (round 6, full)\n' >> "$AC/review/triage.md"
out=$("$S/resolve.sh" "$A"); check "auto: a last full round, next" "next: record"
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

# not a script: the show skill's frontmatter, which lets only a typed /make:show start it
out=$(awk 'NR == 1 && $0 == "---" {f = 1; next} f && $0 == "---" {exit} f' "$S/../skills/show/SKILL.md" 2>&1)
check_line "show skill: named show" "name: show"
check_line "show skill: only a typed command starts it" "disable-model-invocation: true"

# not a script: the task skill's text, which no script runs
out=$(cat "$S/../skills/task/SKILL.md")
check "task skill: the Light set" '| Light | opus high | sonnet high | opus high | opus high | opus medium |'
check "task skill: the Normal set" '| Normal | opus high | opus high | opus xhigh | opus high | opus medium |'
check "task skill: the Heavy set" '| Heavy | opus high | opus high | opus xhigh | opus xhigh | opus medium |'
check "task skill: what the review line sets" 'The review line sets the model and the effort of the agent that runs the review step and its triage.'
check "task skill: the reviewers' values" '`make:edge-case-hunter` and `make:verification-gap` run on that model at their own effort, high. `make:diff-reviewer` runs on sonnet.'
check "task skill: the offer asks two questions in one call" 'one AskUserQuestion call with two questions'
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
check "task skill: at next comments, ask first" "analyze the PR's comments"
check "task skill: on something else, the words are the arguments" "the user's words become the call's arguments"
out=$(cat "$S/../../../README.md")
check "README: the Light set" '| Light | opus high | sonnet high | opus high | opus high | opus medium |'
check "README: the Normal set" '| Normal | opus high | opus high | opus xhigh | opus high | opus medium |'
check "README: the Heavy set" '| Heavy | opus high | opus high | opus xhigh | opus xhigh | opus medium |'
check "README: what the review line sets" 'The review line sets the model and the effort of the agent that runs the review step and its triage.'
check "README: the reviewers' values" '`make:edge-case-hunter` and `make:verification-gap` run on that model at their own effort, high. `make:diff-reviewer` runs on sonnet.'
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

echo "passed $pass, failed $fail"
exit "$fail"
