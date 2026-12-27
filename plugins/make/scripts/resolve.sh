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
changed_files() { changed_in "$ws" "$1" | grep -c .; }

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
# outside runs between two steps, so its "next" line keeps the step of an earlier "next" line for after it; "next: none"
# drops both; a "next" line that replaces words that no run has yet shows them while it is the newest line of the log;
# an "asks: <step>" line is a step that waits for the user's answers, until a newer "started" or "done" line of any step
# or a "skip" of that step; a "skip" of a step that works ends it only when no agent works on it
# a "wish: <step>" line holds the user's words until the step is done or dropped; a "stop: <step>" line stops the run after that
# step, until the next start, also when the step did not run; an "agent: <step>" line names who does the step. "build" in a wish
# or a stop is all the phases, and "fix" is each run until no row is open: step.sh writes their number into the "done" line.
# The live check of fix comes after a "done" line and can open a row. So the next "done" line of the same run can take the end
# of these words back
# The run of a step at work does not know a "wish" or a "next" line that comes after its start, so the line waits for the next run
log="$ctx/log.md"
open=$(awk '/^## Phase [0-9]+/ {split($0, w, /[ :]+/); p = w[3]} /^- \[ \] T[0-9]/ {if (p != "") {print p; exit}}' "$ctx/tasks.md" 2>/dev/null)
planned=
! has tasks.md || planned=1
# after: the steps that come next only when the run is past a step. This is no plain order, because fix goes back to review.
# stops: a stop after the step s holds when this step comes next
stop_awk='
  BEGIN {
    after["record"] = " pr comments "; after["finish"] = " record" after["record"]
    after["outside"] = after["review"] = " finish" after["finish"]; after["fix"] = " outside" after["outside"]
  }
  function stops(s, how, step) {
    if (how == "done" || (how == "dropped" && !(s in after))) return 1
    return how != "" && index(after[s], " " step " ") > 0
  }'
logfacts=$(awk -v open="$open" -v planned="$planned" "$stop_awk"'
  function settles(by, s) { return by == s || (by == "review" && s == "review full") }
  # more: the step needs one more run, so this end of it ends no words for it
  function ends(step, how, more,  i, s) {
    for (i = 1; i <= wishes; i++) if (wish[i] == step) {
      if (how == "dropped") wish[i] = ""
      else if (!unread[i]) ended[i] = !more
    }
    for (s in stop) {
      if (s == step || (s == "build" && step ~ /^build /)) { reached[s] = more ? "" : how; continue }
      if (!(s in after) || reached[s] != "") continue
      # missed: a step of the run ended after the words, so the run can now be past the step s with no run of it
      if (how == "done") { if (step !~ /^(record|pr|pr-check|proof|change)$/) reached[s] = "missed" }
      else if (s == "outside" && step == "review") reached[s] = "missed"
      # with an open PR, the comments can still bring the fixes that the user means
      else if (s == "fix" && step ~ /^(review|outside)$/ && pr == "") reached[s] = "missed"
    }
  }
  # a new "next" line replaces the words for s that no run has yet
  function replaced(by, s, words, at, late) {
    if (s == "" || (settles(work, s) && !late) || (settles(by, s) && words == why)) return
    lost[++losts] = s " — " words " (" at ")"
  }
  # drop: the step at work is over when the user dropped it and no agent works on it. A question ends with the drop: its agent
  # waits. A finish that stopped in the middle can have an open merge or rebase, so its drop does not end it
  function drop(step,  busy) {
    split(last, w, "|"); busy = settles(w[1], step) && w[3] + w[4] > 0
    if (busy && w[3] == 1 && (step == "finish" || step in agent)) return
    delete agent[step]
    if (busy) last = ""
  }
  function back() { nstep = kept; nwhy = kwhy; nts = kts; nlate = klate; nseen = kseen; kept = "" }
  { k = $0; sub(/^- /, "", k)
    if (k !~ /^[0-9-]+ [0-9:]+ /) next
    ts = substr(k, 1, 16); k = substr(k, 18)
    i = index(k, ": "); if (!i) next
    key = substr(k, 1, i - 1); text = substr(k, i + 2)
    losts = 0
    if (key ~ /^(next|skip|wish|stop|agent)$/) {
      # the separator is cut with sub(), which works the same in a byte-wise and a UTF-8 awk
      step = text; sub(/ — .*$/, "", step)
      why = ""; j = index(text, " — ")
      if (j) { why = substr(text, j); sub(/^ — /, "", why) }
      if (key == "next") {
        if (step != "none" && step != "outside") { replaced(step, nstep, nwhy, nts, nlate); replaced(step, kept, kwhy, kts, klate) }
        if (step != "outside") kept = ""
        else if (nstep != "outside") { kept = nstep; kwhy = nwhy; kts = nts; klate = nlate; kseen = nseen }
        # late: the run of this step had started before the words came, so its done line does not answer them
        nstep = (step == "none" ? "" : step); nwhy = why; nts = ts; nlate = settles(work, step); nseen = wishes
        next
      }
      # change reads its new wishes before its end
      if (key == "wish") { wish[++wishes] = step; words[wishes] = why " (" ts ")"; unread[wishes] = (step == work && step != "change"); next }
      if (key == "stop") {
        if (step == "none") { split("", stop); next }
        stop[step] = why; reached[step] = ""; delete ran[step]; delete met[step]
        if (step in after && step in skip) reached[step] = "dropped"
        else if (step == "outside" && "review" in skip) reached[step] = "missed"
        next
      }
      if (key == "agent") {
        if (why != "none") { agent[step] = why; next }
        delete agent[step]; split(last, w, "|"); if (step == w[1]) stopped = 1
        if (step in skip) drop(step)
        next
      }
      ends(step, "dropped")
      skip[step] = why " (" ts ")"
      drop(step)
      if (settles(step, kept)) kept = ""
      if (settles(step, nstep) || (step == "review" && nstep == "outside")) back()
      next
    }
    if (key == "asks") { split(last, w, "|"); last = text "|" ts "|0|1|" (w[1] == text ? w[2] : ts); work = text; next }
    if (key !~ /^(start|spec|plan|build [0-9]+|review|fix|outside|finish|proof|record|pr|pr-check|comments|change)$/) next
    started = (text ~ /^started/)
    split(last, w, "|"); busy = w[3] + w[4]
    last = key "|" ts "|" started "|0"; stopped = 0
    if (key == "finish") begun = (started ? ts : "")
    if (started) {
      # a step that runs again after its skip is not dropped any more: when it stops in the middle, it must stay next.
      # A step that the user dropped at work can still ask a question: this is no new run
      if (text == "started") delete skip[key]
      # a question after the done line goes on with the same run, so its stop waits for the next done line, and it does not
      # know the words that came late
      same = (text != "started" && key == work); work = key
      # a stop after build holds until the last phase, so the start of a phase does not end it
      if (same) reached[key] = ""
      else {
        for (s in stop) {
          # the block did not show a missed stop while an earlier step worked or asked, so the user did not go on past it
          if (!stops(s, reached[s], key) || (reached[s] == "missed" && busy)) continue
          reached[s] = ""; if (s != "build") delete stop[s]
        }
        if (settles(key, nstep)) nlate = 0
        for (i = 1; i <= wishes; i++) {
          # a new agent that takes the answer to a question goes on with the same run
          if (ended[i] && !(busy && key == w[1])) wish[i] = ""
          if (wish[i] == key) unread[i] = 0
        }
      }
      # a step after build shows that the phases met the wishes and the stop for build that they knew, so a new plan ends them.
      # The start of a phase shows that this step was only a review between two phases
      if (key ~ /^(review|outside|finish|record|pr)$/) for (i in ran) met[i] = 1
      else if (key ~ /^build /) split("", met)
      else if (key == "plan") for (i in met) { if (i == "build") delete stop[i]; else if (wish[i] == "build") wish[i] = "" }
      next
    }
    delete agent[key]
    # a run that did no work, because another step goes first or the user said "not now" to the PR, or that left its round
    # open, because a helper did not run: the words for this step wait for its next run. Its own "next" line would come
    # before that other step, so its words become a wish
    if (k ~ /^(plan: done — back to spec|review: done — no round: live check|outside: done — no outside review: live check|pr: done — not (created|updated)|(review|comments): done — .*make:[a-z-]+: not run)/) {
      if (settles(key, nstep)) { wish[++wishes] = key; words[wishes] = nwhy " (" nts ")"; nlate = 0 }
    } else ends(key, "done", key == "fix" && text ~ /; open rows: [1-9][0-9]*$/)
    if (key ~ /^build /) { for (i = 1; i <= wishes; i++) ran[i] = 1; ran["build"] = 1 }
    if (settles(key, kept) && !klate) kept = ""
    if (settles(key, nstep) && !nlate) back()
    # record.md is there now, so the drop of record holds nothing back any more
    if (key == "record") delete skip[key]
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
    if (a[4] == 1) print "asks\t" a[1] "\t" a[2] "\t" a[5] "\t" stopped
    if (nstep != "") print "next\t" nstep "\t" nwhy " (" nts ")"
    # newer: a change in words came after the "next" line
    for (i = nseen + 1; i <= wishes; i++) if (wish[i] == "change") newer = 1
    if (newer) print "newer\t1"
    for (i = 1; i <= losts; i++) print "replaced\t" lost[i]
    for (s in skip) print "skip\t" s "\t" skip[s]
    if (pr != "") print "pr\t" pr
    if (finished) print "finished\t1"
    if (begun != "") print "begun\t" begun
    if (repub) print "repub\t1"
    built = planned && open == "" && !(a[3] + a[4] > 0 && a[1] ~ /^build /)
    for (i = 1; i <= wishes; i++) if (wish[i] != "" && !ended[i] && !(wish[i] == "build" && built)) print "wish\t" wish[i] "\t" words[i]
    for (s in stop) {
      if (s == "build" && !built) reached[s] = ""
      else if (s == "build" && reached[s] == "") continue
      print "stop\t" s "\t" reached[s] "\t" stop[s]
    }
    if (a[3] + a[4] > 0 && a[1] in agent) {
      id = session = agent[a[1]]; sub(/ in .*$/, "", id); sub(/^.* in /, "", session)
      print "agent\t" a[1] "\t" id "\t" session
    }
  }' "$log" 2>/dev/null)
logfact() { printf '%s\n' "$logfacts" | awk -F'\t' -v k="$1" -v n="$2" '$1 == k {print $n; exit}'; }
halted=$(logfact halted 2) halted_at=$(logfact halted 3)
asking=$(logfact asks 2) asked_at=$(logfact asks 3)
rnext=$(logfact next 2) rwhy=$(logfact next 3)
# pr, pr-check and proof ask before their work, so their asks: line is also there while they work. When the user stopped such a
# step, or it used its answers, it waits for nothing. A change in words that comes before it finds it as an interrupted step
ahead=
case "$halted$asking" in pr|pr-check|proof)
  if printf '%s\n' "$logfacts" | grep -q "^wish${tab}change$tab" &&
     { [ -z "$rnext" ] || [ "$rnext:$(logfact newer 2)" = "$halted$asking:1" ]; } &&
     { [ -n "$halted" ] || [ "$(logfact asks 5)" = 1 ] || grep -q '^- used:' "$ctx/answers.md" 2>/dev/null; }; then
    ahead=1
    [ -n "$halted" ] || { halted=$asking halted_at=$(logfact asks 4) asking=; }
  fi ;;
esac
skips="|$(printf '%s\n' "$logfacts" | awk -F'\t' '$1 == "skip" {printf "%s|", $2}')"
skipped() { case "$skips" in *"|$1|"*) return 0 ;; esac; return 1; }
# resume: the interrupted step that comes again. A dropped step whose agent still works holds back a change, but it is never next
resume=$halted
! skipped "$halted" || resume=
prline=$(logfact pr 2)
finished=$(logfact finished 2) repub=$(logfact repub 2)
# a finish that stopped can hold an open merge or rebase, also when a different step started after it
begun=$(logfact begun 2) merging=
if [ -n "$begun" ]; then
  for rel in "${rels[@]}"; do
    gd=$(git -C "$ws/$rel" rev-parse --absolute-git-dir 2>/dev/null) || continue
    for f in MERGE_HEAD rebase-merge rebase-apply; do [ ! -e "$gd/$f" ] || merging=1; done
  done
fi
grep -vE '^- [0-9-]+ [0-9:]+ (wish|stop|agent): ' "$log" 2>/dev/null | grep '^- ' | tail -n 1 | sed 's/^- /last: /'
interrupted() { echo "interrupted: $1 was started at $2 and logged no outcome (or still runs in another session)"; }
[ -z "$halted" ] || interrupted "$halted" "$halted_at"
[ -z "$merging" ] || [ "$halted" = finish ] || interrupted finish "$begun"
[ -z "$asking" ] || echo "asks: $asking waits for the user's answers: $rel_ctx/questions.md (asked at $asked_at)"
# the answers of a step that does not wait now stay in answers.md until it asks again. An interrupted step can have
# stopped before its asks: line. The line counts no permission: that holds only in the call that gave it, and the State
# block is from the start of a call
if [ -n "$asking$halted" ] && [ -z "$ahead" ] && has answers.md && has questions.md; then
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
printf '%s\n' "$logfacts" | awk -F'\t' -v me="$CLAUDE_CODE_SESSION_ID" '
  $1 == "skip" {print "skip: " $2 " — " $3}
  $1 == "wish" {print "wish: " $2 " — " $3}
  $1 == "replaced" {print "replaced: " $2}
  $1 == "agent" {print "agent: " $2 ": " $3 ", of " (me != "" && $4 == me ? "this" : "another") " session"}'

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
# rows are in triage.md; the round's files are those written after its threads file. A drop of comments also drops its
# open round
cround=
for s in "$ctx"/review/*.seen.next; do
  [ -e "$s" ] && ! skipped comments || continue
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
elif ! has plan.md || ! has tasks.md || [ "$resume" = plan ]; then next=plan
else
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
  todo=$(open_rows "$ctx")
  tofix=${todo%% *} undecided=${todo##* }
  # one offer to try the change by hand, after the fixes of the first review: spec.md says where a person sees it. A file
  # that waits for the user with no asks: line is of a session that stopped before its question
  live=$(sed -n 's/^- \*\*Live check\*\*: yes: *//p' "$ctx/spec.md" | head -n 1)
  if [ -n "$live" ] && [ "$reviews" = 1 ] && [ "$outside" = 0 ] && [ "${tofix:-0}${undecided:-0}" = 00 ] && ! skipped review &&
     ! ls "$ctx"/review/*.reviewed.next >/dev/null 2>&1 && { ! has reports/live-check.md ||
       { [ -z "$asking" ] && grep -q '^- \*\*Result\*\*: waiting for the user' "$ctx/reports/live-check.md"; }; }; then
    echo "live check: $live"
  fi
  # before all other steps: they would read the code in the middle of the merge, and commit.sh refuses their commits
  if [ -n "$merging" ]; then next=finish
  # before the open tasks: a phase with each task ticked still needs its checks and its commit
  elif case "$resume" in "build "*) true ;; *) false ;; esac; then next=$resume
  elif [ -n "$open" ]; then next="build $open"
  elif [ -n "$cround" ]; then next=comments
  # before the review branches: the staged files of a merge or a rebase that finish did not end are not to review
  elif [ "$resume" = finish ]; then next=finish
  elif ! skipped review && ! ls "$ctx"/review/*.diff >/dev/null 2>&1; then next=review
  elif ! skipped review && ls "$ctx"/review/*.reviewed.next >/dev/null 2>&1; then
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
  # the user asked for one more round of the same code, and the step stopped before the first file of the round
  elif [ "$resume" = review ]; then next=review
  # a task of an earlier version, whose delta rounds read only the new commits
  elif ! skipped review && ! skipped "review full" && [ "$last" = delta ] &&
       { [ "$1" = 1 ] || { ! has record.md && [ -z "$finished$prstate" ]; }; }; then
    echo "review: the last round read only new commits: one review of the whole change is next"
    next=review
  elif ! skipped review && ! skipped outside && [ "${outside:-0}" = 0 ] && ! has record.md && [ -z "$finished$prstate" ]; then next=outside
  elif ! skipped finish && { { ! has record.md && [ -z "$finished" ]; } ||
       { [ -n "$finished" ] && [ "$fresh" -gt 0 ] && [ "$prstate" != merged ] && [ "$prstate" != closed ]; }; }; then next=finish
  # record writes record.md first, so the file alone does not show that the description is there
  elif [ "$resume" = record ] || { ! has record.md && ! skipped record; }; then next=record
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
# a change in words comes next, but not before a step that is not finished: a finish can have an open merge or rebase.
# pr, pr-check and proof leave nothing open, and the change can repair what stopped them. The same holds for a finish
# with no open merge or rebase, for example after a commit hook refused its squash, when no agent works on it
[ -n "$merging" ] || case "$next:$resume:$halted:$(logfact agent 2)" in
  spec:*|plan:*) ;;
  *:change:change:*) next=change ;;
  *:::*|*:pr:*|*:pr-check:*|*:proof:*|*:finish:) if printf '%s\n' "$logfacts" | grep -q "^wish${tab}change$tab"; then next=change; fi ;;
esac
due=$next
[ -z "$asking" ] || next=$asking
# "review full" is a line of an earlier version
rnext=${rnext% full}
# while finish has a merge or a rebase open, a named step waits, as a change in words does. spec and plan change no code
case "$merging:$rnext" in
  :*|*:|*:spec|*:plan|*:finish) ;;
  *) echo "redirect: $rnext comes after finish: $rwhy"; rnext= ;;
esac
if [ -n "$rnext" ]; then
  case "$next:$halted$asking:$(logfact newer 2)" in
    # the user stopped the named step, or the change already started, and the change is the newer word
    "change:$rnext:1"|change:change:1) echo "redirect: $rnext comes after the change: $rwhy" ;;
    *) echo "redirect: next is $rnext, not $next: $rwhy"
       next=$rnext due=$rnext ;;
  esac
fi
# while a step works or asks, nobody knows yet if the run is past a missed step
printf '%s\n' "$logfacts" | awk -F'\t' -v due="$due" -v busy="$halted$asking" "$stop_awk"'
  $1 == "stop" {
    now = stops($2, $3, due) && !($3 == "missed" && busy != "")
    print (!now ? "stop after: " $2 : "stop now: " $2 ($3 == "missed" ? " did not run" : " is " $3)) " — " $4 (now ? "" : " (not reached yet: the run goes on)")
  }'
# the settings of the task. A file of an earlier version has a line auto: with true they hold as they are, and with false
# the run asks for each of them again
[ "$(option auto "$ctx")" = false ] && again=1 || again=
one_of='^(sonnet|opus|haiku|fable) (low|medium|high|xhigh|max)$'
steps= ask= ask_spec=
for s in spec plan build review fix record; do
  read -r m e rest <<< "$(option "$s" "$ctx")"
  v="${m:-none}${e:+ $e}${rest:+ $rest}"
  steps="$steps, $s $v"
  if [ "$s" = spec ]; then [[ "$v" =~ $one_of ]] || ask_spec=$v
  elif [ -n "$again" ] || ! [[ "$v" =~ $one_of ]]; then ask="$ask, $s $v"
  fi
done
limit=$(option review_rounds "$ctx") valid=
case "$limit" in [0-9]|[0-9][0-9]) valid=1 ;; esac
[ -n "$valid" ] && [ -z "$again" ] || ask="$ask, review_rounds ${limit:-none}"
decide=$(option decide "$ctx") flag= who="the user"
case "$decide" in
  ''|ask) ;;
  recommendation) flag=", decide recommendation" who=recommendation ;;
  *) ask="$ask, decide $decide" ;;
esac
# <YYYY-MM-DD HH:MM[:SS]>; questions.py has a copy
deadline_form='^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01]) ([01][0-9]|2[0-3]):[0-5][0-9](:[0-5][0-9])?$'
deadline=$(option deadline "$ctx")
if [ -n "$deadline" ] && ! [[ "$deadline" =~ $deadline_form ]]; then ask="$ask, deadline $deadline"
elif [ -n "$deadline" ] && [ -z "$flag" ]; then
  if [[ "$deadline" > "$(date '+%F %T')" ]]; then flag=", deadline $deadline" who="the user until $deadline, then recommendation"
  else flag=", decide recommendation, the deadline $deadline is over" who=recommendation; fi
fi
if has options; then echo "settings:${steps#,}, review rounds ${limit:-none}$flag"; fi
if [ "$next" = spec ] && [ -n "$ask_spec" ]; then echo "settings: ask before spec: spec $ask_spec"; fi
[ -z "$ask" ] || echo "settings: ask before the run:${ask#,}"
# the steps in which only the user answers are those with no deadline in questions.py
case "${asking:-$next}" in
  plan|"build "*|review|fix|outside|finish|record) [ -z "$ask" ] || who="the user" ;;
  *) who="the user" ;;
esac
if has options; then echo "who answers: $who"; fi
what=
case "$next:$advice" in
  review:*) [ "${agreed:-0}" = 1 ] || what="one more" ;;
  "fix:advice: fix: "*) skipped review || what="the fixes: fix and one more round, or stop" ;;
esac
# a started round is one the user already agreed to
if [ -n "$valid" ] && [ -z "$again" ] && [ "${reviews:-0}" -ge "$limit" ] && [ -n "$what" ] && ! ls "$ctx"/review/*.reviewed.next >/dev/null 2>&1; then
  after=
  [ "${outside:-0}" = 0 ] || after=" after the outside review"
  echo "limit: $reviews review rounds ran$after, and the settings allow $limit without a question; ask the user before $what"
  awk '/^## [0-9]/ { cur = 0
                     if (match($0, /\(round [0-9]+, (full|delta|outside)\)/)) { cur = ++k; name[k] = substr($0, RSTART + 1, RLENGTH - 2) }
                     next }
       cur && /^\|[ ]*[0-9]+[ ]*\|/ {
         line = $0; gsub(/\\\|/, "\001", line); n = split(line, c, "|")
         if (n < 9) next
         gsub(/^[ \t]+|[ \t]+$/, "", c[6]); v[cur, c[6]]++ }
       END { for (i = 1; i <= k; i++) printf "  %s: high %d, medium %d, low %d\n", name[i], v[i, "high"], v[i, "medium"], v[i, "low"] }' "$ctx/review/triage.md" 2>/dev/null
fi
echo "next: $next"

if [ "$next" = spec ] && [ -z "$stage" ]; then
  echo
  echo "--- $rel_ctx/task.md ---"
  # a byte of the form 10xxxxxx goes on with the letter before it, so the cut there takes that letter out
  LC_ALL=C awk -v left=6000 '
    { line = $0 "\n" }
    length(line) > left {
      cut = substr(line, 1, left)
      if (substr(line, left + 1, 1) ~ /[\200-\277]/) { sub(/[\200-\277]*$/, "", cut); cut = substr(cut, 1, length(cut) - 1) }
      printf "%s", cut; exit
    }
    { printf "%s", line; left -= length(line) }' "$tf"
  echo
  echo "--- end of task.md ---"
fi
exit 0
