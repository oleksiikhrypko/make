#!/bin/bash
# The state of a task, for /make:task:
#   resolve.sh <session folder> [task]
# A task is <workspace>/context/<task>/ with its task.md; the workspace is the folder its repos' paths start from.
# The state comes from the task's files and git, never from state.md. The skill injects this output when it loads,
# so it always exits 0.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/lib.sh"
start=${1:-$PWD}
start=${start%/}
case "$start" in /*) ;; *) start="$PWD/$start" ;; esac
want=$2
tab=$(printf '\t')
lower() { printf '%s' "$1" | tr '[:upper:]' '[:lower:]'; }

# the workspace: the nearest folder at or above the session's that holds a task; with none, the top of the repo the
# session is in, or the session's folder itself
ws=
d=$start
while [ -n "$d" ] && [ "$d" != / ] && [ "$d" != "$HOME" ]; do
  if ls "$d/$ctxname"/*/task.md >/dev/null 2>&1; then ws=$d; break; fi
  d=${d%/*}
done
if [ -z "$ws" ]; then
  ws=$(git -C "$start" rev-parse --show-toplevel 2>/dev/null)
  [ -n "$ws" ] || ws=$start
fi
echo "workspace=$ws"

pairs=
while IFS= read -r rel; do
  [ -n "$rel" ] || continue
  r="$ws/$rel"; r=${r%/.}
  pairs="$pairs$rel$tab$(branch_of "$r")
"
done <<EOF
$(scan_repos "$ws")
EOF
changed_files() {
  local r="$ws/$1"; r=${r%/.}
  own_spec "$1"
  # in the workspace itself the repos inside it show as untracked folders (`svc/`) and submodules as dirty
  if [ "$1" = . ]; then git -C "$r" status --porcelain -uall --ignore-submodules=dirty "${own[@]}" 2>/dev/null | grep -cvE '/"?$'
  else git -C "$r" status --porcelain -unormal 2>/dev/null | wc -l | tr -d ' '
  fi
}

tasks=
for t in "$ws/$ctxname"/*/task.md; do
  [ -f "$t" ] || continue
  n=${t%/task.md}
  tasks="$tasks${n##*/}$tab$(field Branch "$t" | awk '{print $1}')
"
done
if [ -z "$tasks" ]; then
  echo "NO TASK: $ws has no $ctxname/<task>/task.md"
  if [ -z "$pairs" ]; then echo "repos: none at or below $ws"; fi
  printf '%s' "$pairs" | while IFS="$tab" read -r rel br; do
    r="$ws/$rel"; r=${r%/.}
    b=$(default_base "$r")
    echo "repo: $rel (branch ${br:-detached}, default ${b#origin/}, $(changed_files "$rel") changed files)"
  done
  for f in .claude CLAUDE.md AGENTS.md; do [ -e "$ws/$f" ] && echo "setup: $f"; done
  for p in "$ws"/specs/*/plan.md; do [ -f "$p" ] && echo "earlier plan: ${p#"$ws"/}"; done
  exit 0
fi

on_branch() { [ -n "$1" ] && printf '%s' "$pairs" | awk -F'\t' -v b="$1" '$2 == b {f = 1} END {exit !f}'; }
task_list() {
  printf '%s' "$tasks" | while IFS="$tab" read -r n b; do
    if on_branch "$b"; then s="branch $b, checked out"; elif [ -n "$b" ]; then s="branch $b, not checked out"; else s="no branch"; fi
    printf '%s (%s)\n' "$n" "$s"
  done | paste -sd';' - | sed 's/;/; /g'
}
task=
if [ -n "$want" ]; then
  w=$(lower "$want")
  task=$(printf '%s' "$tasks" | awk -F'\t' -v w="$w" 'tolower($1) == w {print $1; exit}')
  [ -n "$task" ] || task=$(printf '%s' "$tasks" | awk -F'\t' -v w="$w" '{n = tolower($1); if (length(n) > length(w) && substr(n, length(n) - length(w)) == "-" w) {c++; t = $1}} END {if (c == 1) print t}')
  if [ -z "$task" ]; then echo "NO SUCH TASK: $want; tasks in $ws/$ctxname: $(task_list)"; exit 0; fi
elif [ "$(printf '%s' "$tasks" | grep -c .)" = 1 ]; then task=$(printf '%s' "$tasks" | head -n 1 | cut -f1)
else
  live=$(printf '%s' "$tasks" | while IFS="$tab" read -r n b; do on_branch "$b" && echo "$n"; done)
  if [ "$(printf '%s' "$live" | grep -c .)" = 1 ]; then task=$live
  else echo "SEVERAL TASKS in $ws/$ctxname: $(task_list)"; exit 0
  fi
fi

ctx="$ws/$ctxname/$task"
rel_ctx="$ctxname/$task"
tf="$ctx/task.md"
branch=$(field Branch "$tf" | awk '{print $1}')
kind=$(lower "$(field Kind "$tf" | awk '{print $1}')")
case "$kind" in bug|feature) ;; *) kind=feature ;; esac
base=$(field Base "$tf" | awk '{print $1}')
project=$(field Project "$tf")
plugins=$(field Plugins "$tf")
echo "task=$task"
echo "ctx=$rel_ctx"
echo "kind: $kind"
echo "task file: $rel_ctx/task.md"
[ -z "$branch" ] || echo "branch: $branch"
[ -z "$base" ] || echo "base: $base"
[ -z "$project" ] || echo "project folder: $project"
[ -z "$plugins" ] || echo "plugins: $plugins"
others=$(printf '%s' "$tasks" | awk -F'\t' -v t="$task" '$1 != t {print $1}' | paste -sd, - | sed 's/,/, /g')
[ -z "$others" ] || echo "other tasks: $others"

if [ -n "$branch" ]; then repos=$(printf '%s' "$pairs" | awk -F'\t' -v b="$branch" '$2 == b {print $1}')
else repos=$(printf '%s' "$pairs" | awk -F'\t' '$1 !~ /\// {print $1}')
fi
if [ -z "$repos" ]; then
  if [ -n "$branch" ]; then
    echo "NO REPO ON BRANCH $branch: $(printf '%s' "$pairs" | awk -F'\t' 'NR > 1 {printf ", "} {printf "%s: %s", $1, ($2 == "" ? "detached" : $2)} END {if (!NR) printf "no repo at or below the workspace"}')"
  else echo "NO REPOS at or below $ws"
  fi
fi

has() { [ -f "$ctx/$1" ]; }
for f in facts.md spec.md plan.md tasks.md record.md; do
  if has "$f"; then echo "has: $rel_ctx/$f"; fi
done
for f in "$ctx"/description*.md; do
  [ -f "$f" ] && echo "has: $rel_ctx/${f##*/}"
done
# spec's stage: facts.md, then spec.md, whose Status line says how far the decision is; a spec.md without that line
# was written by hand and counts as finished
stage=
if has spec.md; then
  case "$(sed -n 's/^\*\*Status\*\*:[[:space:]]*//p' "$ctx/spec.md" | head -n 1)" in
    options*) stage=options ;;
    decided*) stage=decided ;;
    *) stage=checked ;;
  esac
elif has facts.md; then stage=facts
fi
case "$stage" in
  facts) echo "spec: stage 2 is done (facts.md); stage 3 is next, the options" ;;
  options) echo "spec: stage 3 is done (options and questions); stage 4 needs the user's answers" ;;
  decided) echo "spec: stage 4 is done (the decision); stage 5 is next, the check" ;;
esac
if has tasks.md; then
  awk '/^## Phase [0-9]+/ {c++; t[c] = substr($0, 4)}
       /^- \[[ xX]\] T[0-9]/ {if (c) {n[c]++; if ($0 !~ /^- \[ \]/) d[c]++}}
       END {for (i = 1; i <= c; i++) if (n[i]) printf "  %s: %d of %d done\n", t[i], d[i], n[i]}' "$ctx/tasks.md"
fi

gomod= wips=0 fresh=0 rels=()
while IFS= read -r rel; do
  [ -n "$rel" ] || continue
  rels+=("$rel")
  r="$ws/$rel"; r=${r%/.}
  echo "repo: $rel (branch $(branch_of "$r"), $(changed_files "$rel") changed files)"
  # the save points build and fix commit; a squash removes them before the PR
  b=${base:-$(default_base "$r")}
  w=$(git -C "$r" log --format=%s "$b..HEAD" 2>/dev/null | grep -c "^$task: wip ")
  # the save points that the squash of finish can take: a fix after finish brings finish back for them
  f=${w:-0} diverged=
  if mb=$(git -C "$r" merge-base HEAD "$b" 2>/dev/null); then
    squash_point "$r" "$b" "$mb"
    f=$(git -C "$r" log --format=%s "$b..HEAD" "^$point" 2>/dev/null | grep -c "^$task: wip ")
  fi
  if [ "${w:-0}" -gt 0 ]; then
    # pr offers finish only for the ones that it can squash; the others are on the remote or under a merge, and the
    # squash refuses a diverged upstream
    if [ -n "$diverged" ]; then echo "  wip commits: $w (0 that finish can squash: the branch and $ref have diverged)"
    elif [ "$f" = "$w" ]; then echo "  wip commits: $w"; else echo "  wip commits: $w ($f that finish can squash)"; fi
    wips=$((wips + w))
  fi
  fresh=$((fresh + f))
  { find "$r/.claude/skills" -mindepth 2 -maxdepth 2 -name SKILL.md; find "$r/.claude/commands" -name '*.md'; } 2>/dev/null |
    sed 's/^/  repo skill: /'
  [ -f "$r/go.mod" ] && gomod=1
done <<EOF
$repos
EOF
if [ -n "$gomod" ] && command -v go >/dev/null 2>&1; then
  echo "Go module cache: $(go env GOMODCACHE 2>/dev/null)"
fi

# log.md: "- <date> <time> <key>: <text>"; a step writes "started" first and "done — <outcome>" last, so a step whose
# newest line is "started" died (or still runs in another session); "next" and "skip" lines are the user's redirections,
# and a "skip" of the step that a "next" line names clears that line; a "skip" of review also drops outside;
# "review full" is a step that only an earlier version wrote;
# outside runs between two steps, so its "next" line keeps the step of an earlier "next" line for after it;
# an "asks: <step>" line is a step that waits for the user's answers, until a newer "started" or "done" line of any step
# or a "skip" of that step
log="$ctx/log.md"
logfacts=$(awk '
  function settles(by, s) { return by == s || (by == "review" && s == "review full") }
  function back() { nstep = kept; nwhy = kwhy; nts = kts; kept = "" }
  { k = $0; sub(/^- /, "", k)
    if (k !~ /^[0-9-]+ [0-9:]+ /) next
    ts = substr(k, 1, 16); k = substr(k, 18)
    i = index(k, ": "); if (!i) next
    key = substr(k, 1, i - 1); text = substr(k, i + 2)
    if (key == "next" || key == "skip") {
      # the separator is cut with sub(), which works the same in a byte-wise and a UTF-8 awk
      step = text; sub(/ — .*$/, "", step)
      why = ""; j = index(text, " — ")
      if (j) { why = substr(text, j); sub(/^ — /, "", why) }
      if (key == "next") {
        if (step != "outside") kept = ""
        else if (nstep != "outside") { kept = nstep; kwhy = nwhy; kts = nts }
        nstep = step; nwhy = why; nts = ts
        next
      }
      skip[step] = why " (" ts ")"
      split(last, w, "|")
      if (w[4] == 1 && (step == w[1] || (w[1] == "review" && step == "review full"))) last = ""
      if (settles(step, kept)) kept = ""
      if (settles(step, nstep) || (step == "review" && nstep == "outside")) back()
      next
    }
    if (key == "asks") { last = text "|" ts "|0|1"; next }
    if (key !~ /^(start|spec|plan|build [0-9]+|review|fix|outside|finish|proof|record|pr|pr-check|comments)$/) next
    started = (text ~ /^started/)
    last = key "|" ts "|" started "|0"
    # a finish that runs again after its skip and stops can leave a squash with no base taken in, so it must stay next
    if (started) { if (key == "finish") delete skip["finish"]; next }
    if (settles(key, kept)) kept = ""
    if (settles(key, nstep)) back()
    if (key in skip) delete skip[key]
    if (key == "review" && text ~ /full/) delete skip["review full"]
    if (key == "finish") finished = 1
    # an outcome that names no PR ("not created: ...") leaves the PR unknown, so the offer comes again
    if (key == "pr" && text ~ /[#!][0-9]+|https?:\/\//) { pr = text; repub = 0 }
    if (key == "comments" && pr == "") fetched = 1
    # a record after the PR (a pr outcome names it, or only the threads of a comments round) has a description that
    # the PR does not show yet
    if (key == "record" && (pr != "" || fetched)) repub = 1
  }
  END {
    split(last, a, "|"); if (a[3] == 1) print "halted\t" a[1] "\t" a[2]
    if (a[4] == 1) print "asks\t" a[1] "\t" a[2]
    if (nstep != "") print "next\t" nstep "\t" nwhy " (" nts ")"
    for (s in skip) print "skip\t" s "\t" skip[s]
    if (pr != "") print "pr\t" pr
    if (finished) print "finished\t1"
    if (repub) print "repub\t1"
  }' "$log" 2>/dev/null)
logfact() { printf '%s\n' "$logfacts" | awk -F'\t' -v k="$1" -v n="$2" '$1 == k {print $n; exit}'; }
halted=$(logfact halted 2) halted_at=$(logfact halted 3)
asking=$(logfact asks 2) asked_at=$(logfact asks 3)
rnext=$(logfact next 2) rwhy=$(logfact next 3)
skips="|$(printf '%s\n' "$logfacts" | awk -F'\t' '$1 == "skip" {printf "%s|", $2}')"
skipped() { case "$skips" in *"|$1|"*) return 0 ;; esac; return 1; }
prline=$(logfact pr 2)
finished=$(logfact finished 2) repub=$(logfact repub 2)
if [ -f "$log" ]; then echo "last: $(tail -n 1 "$log" | sed 's/^- //')"; fi
[ -z "$halted" ] || echo "interrupted: $halted was started at $halted_at and logged no outcome (or still runs in another session)"
[ -z "$asking" ] || echo "asks: $asking waits for the user's answers: $rel_ctx/questions.md (asked at $asked_at)"
# the answers of a step that does not wait now stay in answers.md until it asks again. An interrupted step can have
# stopped before its asks: line. The line counts no permission: that holds only in the call that gave it, and the State
# block is from the start of a call
if [ -n "$asking$halted" ] && has answers.md && has questions.md; then
  LC_ALL=C awk -v path="$rel_ctx/answers.md" -v asking="$asking" -v halted="$halted" "$set_awk"'
    FNR == 1 { fence = number = "" }
    part == "answers" { if (/^- used:/) used = 1; else if (/^- /) answered[$2 + 0] = 1; next }
    { read_line() }
    name == "" && sub(/^# Questions:[ \t]*/, "") { sub(/( full)?[ \t]*$/, ""); name = $0 }
    option_starts() && !(number in seen) { seen[number] = 1; all++ }
    END {
      if (used || (asking == "" && name != halted)) exit
      for (number in answered) if (!(number in permission)) { saved = 1; if (number in seen) count++ }
      if (!saved) exit
      if (all > 0 && count == all) print "answers: each question has an answer, and no step used them yet: " path
      else print "answers: " count + 0 " of " all + 0 " questions have an answer: " path
    }' part=answers "$ctx/answers.md" part=questions "$ctx/questions.md"
fi
printf '%s\n' "$logfacts" | awk -F'\t' '$1 == "skip" {print "skip: " $2 " — " $3}'

# sets stale to what no finished round has reviewed: the task's commits and uncommitted files that review.sh's lists
# do not hold (a started round's own list first); a merge of the base is not among them
review_stale() {
  local pend
  [ "${#rels[@]}" -gt 0 ] || return 1
  pend=$("$here/review.sh" pending "$ws" "$ctx" "${base:--}" "${rels[@]}" 2>/dev/null)
  case "$(printf '%s\n' "$pend" | sed -n 's/^pending: \([0-9]*\) .*/\1/p')" in ''|0) return 1 ;; esac
  stale="not reviewed yet: $(printf '%s\n' "$pend" | grep -v '^pending: ' | paste -sd';' - | sed 's/;/; /g')"
}

# a comments round: pr.sh fetch writes review/<pr|mr>-<N>.seen.next, and pr.sh done moves it away once the round's
# rows are in triage.md; the round's files are those written after its threads file
cround=
for s in "$ctx"/review/*.seen.next; do
  [ -e "$s" ] || continue
  n=${s##*/}; n=${n%.seen.next}
  t=$(mtime "$ctx/review/$n.threads.md") ready=
  [ "$(mtime "$ctx/review/$n.facts.md")" -ge "$t" ] && ready="$ready $n.facts.md"
  if [ "$(mtime "$ctx/review/$n-comments.md")" -ge "$t" ]; then
    ready="$ready $n-comments.md (Status: $(sed -n 's/^\*\*Status\*\*:[[:space:]]*//p' "$ctx/review/$n-comments.md" | head -n 1))"
  fi
  if [ "$(mtime "$ctx/reports/$n-check.md")" -ge "$t" ]; then
    ready="$ready reports/$n-check.md$(grep -q '^## Outcome' "$ctx/reports/$n-check.md" || echo ' (no Outcome)')"
  fi
  echo "comments: a round on $n is started and its triage is not written; this round's files:${ready:- none}"
  cround=1
done

# the PR: what the pr step logged, or the threads a comments round fetched
prstate=
case "$prline" in
  "") if ls "$ctx"/review/*.threads.md >/dev/null 2>&1; then
      prstate=open
      prline="$(ls "$ctx"/review/*.threads.md | sed 's|.*/||; s|\.threads\.md$||' | paste -sd, -) (from the fetched threads)"
    fi ;;
  *merged*) prstate=merged ;;
  *closed*) prstate=closed ;;
  *) prstate=open ;;
esac
[ -z "$prline" ] || echo "pr: $prline"

# after a dropped review no round reads the later commits: name each one with a sign of a rollout
if skipped review && [ "${#rels[@]}" -gt 0 ] && [ "$prstate" != merged ] && [ "$prstate" != closed ]; then
  "$here/review.sh" signs "$ws" "$ctx" "${base:--}" "${rels[@]}" 2>/dev/null
fi

# record.md and description.md describe the change as step.sh mark saw it
recstale= recproof=
if has record.md && [ -f "$ctx/reports/record.at" ]; then
  for rel in "${rels[@]}"; do
    r="$ws/$rel"; r=${r%/.}
    now=$(change_id "$r" "$rel" "$base")
    was=$(awk -v r="$rel" '$1 == r {print $2; exit}' "$ctx/reports/record.at")
    [ "${now:--}" = "${was:--}" ] || recstale="$recstale $rel"
  done
  # a proof run makes no commit, so the change id does not show it; the run folders are those of proofs.sh
  at=$(mtime "$ctx/reports/record.at")
  for s in "$ctx"/proofs/[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]_[0-9][0-9]-[0-9][0-9]-[0-9][0-9]/summary.md; do
    [ -f "$s" ] && [ "$(mtime "$s")" -gt "$at" ] && { run=${s%/summary.md}; recproof="$recproof proofs/${run##*/}"; }
  done
fi

advice=
if [ "$stage" != checked ]; then next=spec
elif ! has plan.md || ! has tasks.md || [ "$halted" = plan ]; then next=plan
else
  open=$(awk '/^## Phase [0-9]+/ {split($0, w, /[ :]+/); p = w[3]} /^- \[ \] T[0-9]/ {if (p != "") {print p; exit}}' "$ctx/tasks.md")
  # review rounds from triage.md's headings ("(round 3, delta)"); a comments round ("(round 4, pr 12)") is the
  # reviewers' pass, a finish round ("(round 5, finish)") is the failed checks of finish and a proof round
  # ("(round 6, proof)") is the failed requirements of a proof run, none of them over the code; an outside round
  # ("(round 7, outside)") is the commands of other plugins, and the count for the round limit starts again after it.
  # agreed: the decision of the newest review or outside round is to fix, which is also the yes to one more round
  rounds=$(awk '/^## [0-9]/ { cur = 0
                              if ($0 ~ /\(round [0-9]+, ((pr|mr) [0-9]+|finish|proof)\)/) next
                              cur = 1; agreed = 0
                              if ($0 ~ /\(round [0-9]+, outside\)/) { o = 1; s = 0; next }
                              s++
                              if ($0 ~ /delta\)/) last = "delta"; else { f++; last = "full" }
                              next }
                cur && /^decision: fix,/ { agreed = 1 }
                END { printf "%d %d %d %d %s", f, s, o, agreed, last }' "$ctx/review/triage.md" 2>/dev/null)
  set -- $rounds
  reviews=${2:-0} outside=${3:-0} agreed=${4:-0} last=$5
  # rows decided "fix now" and not marked fixed yet, and kept rows the user has not decided
  todo=$(awk '/^## [0-9]/ { cur = ($0 ~ /\(round [0-9]+, (full|delta|outside|finish|proof|(pr|mr) [0-9]+)\)/); next }
              cur && /^\|[ ]*[0-9]+[ ]*\|/ {
                line = $0; gsub(/\\\|/, "\001", line); n = split(line, c, "|")
                if (n < 9) next
                gsub(/^[ \t]+|[ \t]+$/, "", c[7]); gsub(/^[ \t]+|[ \t]+$/, "", c[8])
                if (c[8] == "fix now") f++
                else if (c[8] == "" && c[7] ~ /^(patch|plan|intent|defer)/) u++ }
              END { printf "%d %d", f, u }' "$ctx/review/triage.md" 2>/dev/null)
  tofix=${todo%% *} undecided=${todo##* }
  # one offer to try the change by hand, after the fixes of the first review: spec.md says where a person sees it. A file
  # that waits for the user with no asks: line is of a session that stopped before its question
  live=$(sed -n 's/^- \*\*Live check\*\*: yes: *//p' "$ctx/spec.md" | head -n 1)
  if [ -n "$live" ] && [ "$reviews" = 1 ] && [ "$outside" = 0 ] && [ "${tofix:-0}${undecided:-0}" = 00 ] && ! skipped review &&
     ! ls "$ctx"/review/*.reviewed.next >/dev/null 2>&1 && { ! has reports/live-check.md ||
       { [ -z "$asking" ] && grep -q '^- \*\*Result\*\*: waiting for the user' "$ctx/reports/live-check.md"; }; }; then
    echo "live check: $live"
  fi
  if [ -n "$open" ]; then next="build $open"
  elif case "$halted" in "build "*) true ;; *) false ;; esac; then next=$halted
  elif [ -n "$cround" ]; then next=comments
  # before the review branches: the staged files of a merge or a rebase that finish did not end are not to review
  elif ! skipped finish && [ "$halted" = finish ]; then next=finish
  elif ! skipped review && ! ls "$ctx"/review/*.diff >/dev/null 2>&1; then next=review
  elif ls "$ctx"/review/*.reviewed.next >/dev/null 2>&1; then
    newest=$(newest_diff "$ctx/review") ready=
    for r in simplicity conventions edge-cases verification-gaps spec-coverage rollout sweep; do
      [ "$(mtime "$ctx/review/$r.md")" -ge "$newest" ] && ready="$ready $r.md"
    done
    if review_stale; then echo "review: a round was started and the code changed after it: the round starts again"
    else echo "review: round $(( $(grep -cE '^## [0-9]{4}-' "$ctx/review/triage.md" 2>/dev/null) + 1 )) is started and its triage is not written; this round's reports:${ready:- none}"
      "$here/review.sh" rollout "$ctx" 2>/dev/null
    fi
    next=review
  elif [ "${tofix:-0}" -gt 0 ] || [ "${undecided:-0}" -gt 0 ]; then
    echo "review: $tofix finding(s) decided fix now and not fixed yet, $undecided kept finding(s) without a decision"
    advice=$("$here/review.sh" advice "$ctx" 2>/dev/null)
    [ -z "$advice" ] || printf '%s\n' "$advice"
    # the rows themselves, so that fix does not read triage.md to find them
    "$here/review.sh" rows "$ctx" 2>/dev/null | awk 'NR <= 12 { print "  " $0 } END { if (NR > 12) print "  and " NR - 12 " more: review.sh rows" }'
    next=fix
  elif ! skipped review && review_stale; then echo "review: stale, $stale"; next=review
  # a task of an earlier version, whose delta rounds read only the new commits
  elif ! skipped review && ! skipped "review full" && [ "$last" = delta ] &&
       { [ "$1" = 1 ] || { ! has record.md && [ -z "$finished$prstate" ]; }; }; then
    echo "review: the last round read only new commits: one review of the whole change is next"
    next=review
  elif ! skipped review && ! skipped outside && [ "${outside:-0}" = 0 ] && ! has record.md && [ -z "$finished$prstate" ]; then next=outside
  elif ! skipped finish && { { ! has record.md && [ -z "$finished" ]; } ||
       { [ -n "$finished" ] && [ "$fresh" -gt 0 ] && [ "$prstate" != merged ] && [ "$prstate" != closed ]; }; }; then next=finish
  elif ! has record.md && ! skipped record; then next=record
  elif [ -n "$recstale$recproof" ]; then
    [ -z "$recstale" ] || echo "record: stale, the change in$recstale is not the one record.md describes"
    [ -z "$recproof" ] || echo "record: stale, record.md does not list these proof runs:$recproof"
    next=record
  elif [ -z "$prstate" ] && ! skipped pr; then next=pr
  elif [ "$prstate" = open ] && [ -n "$repub" ] && ! skipped pr; then next=pr
  elif [ "$prstate" = open ] && ! skipped comments; then next=comments
  else
    case "$prstate" in
      merged) next="none: the PR is merged" ;;
      closed) next="none: the PR is closed" ;;
      open) next="none: the PR is open" ;;
      *) next="none: the PR is the user's to open (pr was skipped)" ;;
    esac
  fi
fi
[ -z "$asking" ] || next=$asking
# "review full" is a line of an earlier version
rnext=${rnext% full}
if [ -n "$rnext" ]; then
  echo "redirect: next is $rnext, not $next: $rwhy"
  next=$rnext
fi
if [ "$(option auto "$ctx")" = true ]; then
  steps= bad=() valid=
  for s in plan build review fix record; do
    read -r m e _ <<< "$(option "$s" "$ctx")"
    steps="$steps, $s ${m:-none} ${e:-none}"
    case "$m" in sonnet|opus|haiku|fable) ;; *) bad+=("$s model ${m:-none}; the models are sonnet, opus, haiku and fable") ;; esac
    case "$e" in low|medium|high|xhigh|max) ;; *) bad+=("$s effort ${e:-none}; the efforts are low, medium, high, xhigh and max") ;; esac
  done
  limit=$(option review_rounds "$ctx")
  case "$limit" in
    [0-9]|[0-9][0-9]) valid=1 ;;
    *) bad+=("review_rounds ${limit:-none}; review_rounds is a whole number from 0 to 99") ;;
  esac
  decide=$(option decide "$ctx") flag=
  case "$decide" in
    ''|ask) ;;
    recommendation) flag=", decide recommendation" ;;
    *) bad+=("decide $decide; decide is ask or recommendation") ;;
  esac
  # <YYYY-MM-DD HH:MM[:SS]>; questions.py has a copy
  deadline_form='^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01]) ([01][0-9]|2[0-3]):[0-5][0-9](:[0-5][0-9])?$'
  deadline=$(option deadline "$ctx")
  if [ -n "$deadline" ] && ! [[ "$deadline" =~ $deadline_form ]]; then
    bad+=("deadline $deadline; a deadline is <YYYY-MM-DD HH:MM>")
  elif [ -n "$deadline" ] && [ -z "$flag" ]; then
    if [[ "$deadline" > "$(date '+%F %T')" ]]; then flag=", deadline $deadline"
    else flag=", decide recommendation, the deadline $deadline is over"; fi
  fi
  echo "auto: on (${steps#, }, review rounds ${limit:-none}$flag)"
  for b in "${bad[@]}"; do echo "auto: stop: options has a bad value: $b"; done
  case "$next" in
    plan|"build "*|review|fix|outside|finish|record|"none: "*) ;;
    *) echo "auto: stop: $next runs by hand; auto mode runs plan, build, review, fix, outside, finish and record" ;;
  esac
  what=
  case "$next:$advice" in
    review:*) [ "${agreed:-0}" = 1 ] || what="one more" ;;
    "fix:advice: fix: "*) what="the fixes: fix and one more round, or stop" ;;
  esac
  # a started round is one the user already agreed to
  if [ -n "$valid" ] && [ "${reviews:-0}" -ge "$limit" ] && [ -n "$what" ] && ! ls "$ctx"/review/*.reviewed.next >/dev/null 2>&1; then
    after=
    [ "${outside:-0}" = 0 ] || after=" after the outside review"
    echo "auto: ask: $reviews review rounds ran$after, and auto mode runs $limit without a question; ask the user before $what"
    awk '/^## [0-9]/ { cur = 0
                       if (match($0, /\(round [0-9]+, (full|delta|outside)\)/)) { cur = ++k; name[k] = substr($0, RSTART + 1, RLENGTH - 2) }
                       next }
         cur && /^\|[ ]*[0-9]+[ ]*\|/ {
           line = $0; gsub(/\\\|/, "\001", line); n = split(line, c, "|")
           if (n < 9) next
           gsub(/^[ \t]+|[ \t]+$/, "", c[6]); v[cur, c[6]]++ }
         END { for (i = 1; i <= k; i++) printf "  %s: high %d, medium %d, low %d\n", name[i], v[i, "high"], v[i, "medium"], v[i, "low"] }' "$ctx/review/triage.md" 2>/dev/null
  fi
fi
echo "next: $next"

if [ "$next" = spec ] && [ -z "$stage" ]; then
  echo
  echo "--- $rel_ctx/task.md ---"
  head -c 6000 "$tf"
  echo
  echo "--- end of task.md ---"
fi
exit 0
