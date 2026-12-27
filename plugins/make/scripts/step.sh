#!/bin/bash
# A task's log and its state file, both in <ctx> (<workspace>/context/<task>):
#   step.sh started <ctx> <step>            a step begins
#   step.sh done <ctx> <step> <outcome>     it ends, with its outcome in a few words
#   step.sh next <ctx> <step>|none <reason> the user's words changed what comes next; none takes these words back
#   step.sh skip <ctx> <step> <reason>      the user dropped a step: review, outside, finish, record, pr, comments;
#                                           or took back each change in words. It names the code that no finished round
#                                           reviewed, or what a started change left in the code
#   step.sh wish <ctx> <step> <text>        the user's words for a later step, or for change: a change of the code in words
#   step.sh stop <ctx> <step>|none <words>  the user wants the run to stop after this step; none drops each stop
#   step.sh agent <ctx> <step> <id>|none    the agent that does the step
#   step.sh note <ctx> <text>               anything else worth a line
#   step.sh asks <ctx> <step>               the step waits for the user's answers in <ctx>/questions.md; ask.sh keeps the set
#   step.sh mark <ctx> <repo>...            the change record.md and description.md describe; resolve.sh compares
#   step.sh deadline <ctx> <HH:MM>          the user answers until the next time the clock shows this, then the agent
#   step.sh state <ctx>                     rewrite state.md only
# <step> is start, spec, plan, build <N>, review, fix, outside, finish, proof, record, pr, pr-check, comments or
# change; wish and stop also take build, for all its phases.
# log.md only grows, one line per event. state.md is rewritten from the log and resolve.sh on every call: it is for
# the user to read, no session reads it and nobody edits it; the state itself is what resolve.sh prints.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/lib.sh"
usage() { sed -n '2,18p' "$0" | sed 's/^# \{0,1\}//'; exit 1; }
verb=$1 ctx=${2%/}
[ -n "$verb" ] && [ -n "$ctx" ] || usage
case "$ctx" in /*) ;; *) ctx="$PWD/$ctx" ;; esac
[ -f "$ctx/task.md" ] || { echo "step.sh: no task.md in $ctx"; exit 1; }
task=${ctx##*/}
ws=${ctx%/*}; ws=${ws%/*}
log="$ctx/log.md"
stamp=$(date '+%F %H:%M') code=0 began=

step_ok() { printf '%s' "$1" | grep -qE '^(start|spec|plan|build [0-9]+|review|fix|outside|finish|proof|record|pr|pr-check|comments|change)$'; }
oneline() { printf '%s' "$1" | tr '\n\r\t' '   ' | sed 's/  */ /g; s/^ //; s/ $//'; }
line() {
  [ -f "$log" ] || printf '# Log: %s\n\n' "$task" > "$log"
  printf -- '- %s %s: %s\n' "$stamp" "$1" "$2" >> "$log"
}
bad_step() { echo "step.sh: not a step: ${1:-(none)}; one of start, spec, plan, build <N>, review, fix, outside, finish, proof, record, pr, pr-check, comments, change"; exit 1; }
# after the run the user answers. No log line: a line after done changes the last: line, which the run checks. With auto: false,
# from an earlier version, the run asks for each value again, so the file stays
user_answers() {
  [ -f "$ctx/options" ] && [ "$(option auto "$ctx")" != false ] || return 0
  sed -e '/^deadline:/d' -e '/^auto:/d' -e 's/^decide:.*/decide: ask/' "$ctx/options" > "$ctx/options.tmp" &&
    mv -f "$ctx/options.tmp" "$ctx/options"
}

set_deadline() {
  local why when
  [[ "$1" =~ ^([01][0-9]|2[0-3]):[0-5][0-9]$ ]] || { echo "step.sh: not a time: ${1:-(none)}; a time is <HH:MM>, 00:00 to 23:59"; return 1; }
  [ -f "$ctx/options" ] || { echo "step.sh: no options in $ctx"; return 1; }
  why=$(no_python)
  [ -z "$why" ] || { echo "step.sh: no deadline: $why"; return 1; }
  when=$(python3 -I -c '
import sys
from datetime import datetime, timedelta
hour, minute = map(int, sys.argv[1].split(":"))
now = datetime.now()
when = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
print((when if when > now else when + timedelta(days=1)).strftime("%Y-%m-%d %H:%M"))' "$1") || return 1
  # with "decide: recommendation" the deadline would change nothing
  # awk ends the last line with a newline, also when the file has none there
  { awk '!/^deadline:/ { sub(/^decide:.*/, "decide: ask"); print }' "$ctx/options"; echo "deadline: $when"; } > "$ctx/options.tmp" && mv -f "$ctx/options.tmp" "$ctx/options" || return 1
  echo "deadline: $when"
}

# the marks of the wait for the user's answers, which ask.sh and the hooks keep
end_wait() { rm -rf "$ctx/asking"; }
# a later session starts the step before it takes the answers. So the first start goes on with the stop, and keep holds the
# used answers while asking/step is there. The next start is a new try, which asks again
start_step() {
  local asking="$ctx/asking"
  if [ "$(cat "$asking/step" 2>/dev/null)" = "$1" ] && [ ! -e "$asking/started" ]; then
    # permits too: the words of a call can give the permission before the start
    find "$asking" -type f ! -name step ! -name permits -exec rm -f {} +
    : > "$asking/started"
  else end_wait
  fi
}
# from the log, because the marks of a step that started again are gone
asked_step() { sed -n 's/^- [0-9-]* [0-9:]* asks: //p' "$log" | tail -n 1; }
# the newest line of a step in the log is the start of this one
has_started() { grep -vE '^- [0-9-]+ [0-9:]+ (note|next|wish|stop|agent): ' "$log" 2>/dev/null | tail -n 1 | grep -qE " $1: started(, to ask)?\$"; }
# when the change that has no end in the log started, also when a different step ran since; nothing with no such change
change_began() {
  awk '$4 == "change:" { if ($5 !~ /^started/) began = ""; else if (began == "") began = $2 " " $3 }
       $4 == "skip:" && $5 == "change" { began = "" }
       END { print began }' "$log" 2>/dev/null
}
repos() { printf '%s\n' "$res" | sed -n 's/^repo: \(.*\) (branch .*$/\1/p'; }
at_most_12() { awk 'NR <= 12 { print "  " $0 } END { if (NR > 12) print "  and " NR - 12 " more" }'; }
# left_since <time>: the wip commits of the change since then, and the files that are not committed, per repo of the task
left_since() {
  local rel r
  repos | while IFS= read -r rel; do
    r="$ws/$rel"
    { git -C "${r%/.}" log --no-show-signature --since="$1" --format='%h %s' 2>/dev/null | grep -F " $task: wip change"
      changed_in "$ws" "$rel"; } | awk -v rel="$rel" '{ print rel ": " $0 }'
  done | at_most_12
}
# the code that no finished round reviewed
unread() {
  local rels=() rel
  while IFS= read -r rel; do rels+=("$rel"); done < <(repos)
  [ "${#rels[@]}" = 0 ] || "$here/review.sh" unread "$ws" "$ctx" "$(printf '%s\n' "$res" | sed -n 's/^base: //p' | grep . || echo -)" "${rels[@]}" | at_most_12
}
# no step takes the answers to a step that is done or dropped, and a later stop asks again. An answers.md that an agent
# wrote with no python3 can have no newline at its end
mark_used() {
  [ ! -f "$ctx/answers.md" ] || grep -q '^- used:' "$ctx/answers.md" || printf '\n- used: %s\n' "$stamp" >> "$ctx/answers.md"
}

case "$verb" in
  started) step_ok "$3" || bad_step "$3"; line "$3" started; start_step "$3" ;;
  done)
    step_ok "$3" || bad_step "$3"
    more=
    if [ "$3" = fix ]; then
      # resolve.sh reads this line again when the rows are fixed, so the line keeps how many are open now
      read -r decided undecided <<< "$(open_rows "$ctx")"
      [ $((decided + undecided)) = 0 ] || more="; open rows: $((decided + undecided))"
    fi
    line "$3" "done — $(oneline "${4:-no outcome given}")$more"; end_wait
    [ "$3" = "$(asked_step)" ] && mark_used ;;
  next|skip)
    [ "$verb $3" = "next none" ] || step_ok "$3" || bad_step "$3"
    [ "$verb $3" != "skip change" ] || began=$(change_began)
    line "$verb" "$3 — $(oneline "${4:-no reason given}")"
    [ "$verb $3" = "skip $(asked_step)" ] && { end_wait; mark_used; } ;;
  wish)
    [ "$3" = build ] || step_ok "$3" || bad_step "$3"
    [ -n "$4" ] || usage
    line wish "$3 — $(oneline "$4")" ;;
  stop)
    case "$3" in none|build) ;; *) step_ok "$3" || bad_step "$3" ;; esac
    line stop "$3 — $(oneline "${4:-no words given}")" ;;
  agent)
    step_ok "$3" || bad_step "$3"
    [ -n "$4" ] || usage
    if [ "$4" = none ]; then line agent "$3 — none"
    else line agent "$3 — $(oneline "$4") in ${CLAUDE_CODE_SESSION_ID:-no session}"
    fi ;;
  note) [ -n "$3" ] || usage; line note "$(oneline "$3")" ;;
  asks)
    step_ok "$3" || bad_step "$3"
    # the next call shows a set that waits and keeps nothing. So until the set is kept, the log says that the step goes on,
    # also when keep or the session stops
    if [ -f "$ctx/questions.md" ]; then
      has_started "$3" || line "$3" "started, to ask"
      "$here/ask.sh" keep "$ctx" "$3" || code=1
    fi
    [ "$code" = 1 ] || line asks "$3" ;;
  mark)
    shift 2
    [ "$#" -gt 0 ] || usage
    base=$(field Base "$ctx/task.md" | awk '{print $1}')
    mkdir -p "$ctx/reports"
    for rel in "$@"; do
      r="$ws/$rel"; r=${r%/.}
      id=$(change_id "$r" "$rel" "$base")
      printf '%s %s\n' "$rel" "${id:--}"
    done > "$ctx/reports/record.at"
    cat "$ctx/reports/record.at" ;;
  deadline) set_deadline "$3" || exit 1 ;;
  state) ;;
  *) usage ;;
esac

res=$("$here/resolve.sh" "$ws" "$task" 2>/dev/null)
nxt=$(printf '%s\n' "$res" | sed -n 's/^next: //p' | tail -n 1)
# the request for breaks is for the dropped review only. When the user lets the round at work end, the request stays for it,
# also for a new agent after a failure. Then review.sh done ends it, or the words that ask for a review again
dropped=
case "$verb $3" in
  "skip review") dropped=1 ;;
  "next review") printf '%s\n' "$res" | grep -q '^skip: review ' && dropped=1 ;;
esac
[ -z "$dropped" ] || printf '%s\n' "$res" | grep -q '^agent: review: ' || rm -f "$ctx/review/breaks.ask"
# after the end or the drop of record, steps before the PR can still come: the rest of the run, or a change in words that came
# while record worked. They run by the settings. So the mark waits until next: is past them, and then the user gets the
# questions back one time: words that the user gives later stay
ended="$ctx/reports/record.ended"
case "$verb $3" in "done record"|"skip record") mkdir -p "$ctx/reports" && : > "$ended" ;; esac
case "$verb:$nxt" in
  done:pr|done:comments|done:none*|skip:pr|skip:comments|skip:none*)
    if [ -e "$ended" ]; then user_answers && rm -f "$ended"; fi ;;
esac
phases=$(grep -cE '^## Phase [0-9]+' "$ctx/tasks.md" 2>/dev/null)
title=$(sed -n 's/^# //p' "$ctx/task.md" | head -n 1)
{
  echo "# ${title:-$task}"
  echo
  echo "- **Task**: [task.md](task.md), $(printf '%s\n' "$res" | sed -n 's/^kind: //p')"
  echo "- **Branch**: $(printf '%s\n' "$res" | sed -n 's/^branch: //p' | grep . || echo none)"
  echo "- **Repos**: $(printf '%s\n' "$res" | sed -n 's/^repo: \(.*\) (branch .*$/\1/p' | paste -sd, - | sed 's/,/, /g' | grep . || echo none)"
  echo "- **Updated**: $stamp$([ -f "$log" ] && tail -n 1 "$log" | sed 's/^- [0-9-]* [0-9:]* /, /')"
  echo
  echo "| Step | State | Runs | Started | Finished | Last result |"
  echo "|---|---|---|---|---|---|"
  awk -v phases="${phases:-0}" -v nxt="$nxt" '
    function cell(s) { gsub(/\|/, "\\|", s); return s }
    function cut(s, n) { return length(s) > n ? substr(s, 1, n) "..." : s }
    { k = $0; sub(/^- /, "", k)
      if (k !~ /^[0-9-]+ [0-9:]+ /) next
      ts = substr(k, 6, 11); k = substr(k, 18)
      i = index(k, ": "); if (!i) next
      key = substr(k, 1, i - 1); text = substr(k, i + 2)
      if (key !~ /^(start|spec|plan|build [0-9]+|review|fix|outside|finish|proof|record|pr|pr-check|comments|change)$/) next
      seen[key] = 1
      # a question or a live check after the outcome writes a new line for the same run
      if (text ~ /^started/) { if (text == "started" || !(key in runs)) runs[key]++; if (!(key in first)) first[key] = ts; open[key] = 1 }
      else {
        r = text; sub(/^done — /, "", r)
        if (!(key in runs)) runs[key]++
        if (!(key in first)) first[key] = ts
        result[key] = r; fin[key] = ts; open[key] = 0
      }
      if (key ~ /^build /) { b = substr(key, 7) + 0; if (b > maxb) maxb = b } }
    END {
      n = 0
      order[++n] = "start"; order[++n] = "spec"; order[++n] = "plan"
      if (phases + 0 > maxb) maxb = phases + 0
      if (maxb == 0) order[++n] = "build"
      for (i = 1; i <= maxb; i++) order[++n] = "build " i
      order[++n] = "change"
      order[++n] = "review"; order[++n] = "fix"; order[++n] = "outside"; order[++n] = "finish"; order[++n] = "proof"; order[++n] = "record"; order[++n] = "pr"
      order[++n] = "pr-check"; order[++n] = "comments"
      for (i = 1; i <= n; i++) {
        k = order[i]
        if ((k == "start" || k == "change" || k == "pr-check" || k == "proof") && !(k in seen)) continue
        if (k in seen) st = open[k] ? "started, not finished" : (k == nxt ? "to continue" : "done")
        else st = (k == nxt ? "next" : "")
        printf "| %s | %s | %s | %s | %s | %s |\n", k, st, runs[k], first[k], fin[k], cell(cut(result[k], 100))
      }
    }' "$log" 2>/dev/null
  echo
  echo "## Now"
  echo
  echo '```text'
  printf '%s\n' "$res" | grep -E '^(repo:|  wip commits:|  Phase |spec:|review:|advice:|live check:|rollout:|  r[0-9]+ #|  and [0-9]+ more|comments:|pr:|record:|interrupted:|asks:|answers:|redirect:|replaced:|skip:|wish:|stop after:|stop now:|NO REPO)'
  echo '```'
  echo
  echo "**Next**: ${nxt:-unknown}"
} > "$ctx/state.md.tmp.$$" && mv -f "$ctx/state.md.tmp.$$" "$ctx/state.md"
echo "state: $task, next: ${nxt:-unknown}"
# there is no queue of steps, and the next line of the log takes these lines out of the State block
if printf '%s\n' "$res" | grep '^replaced: '; then
  echo "No step gets these words any more, and only new words of the user bring them back: do not write them again yourself."
  echo "Tell the user now which words the new ones replaced. When a card comes first, say it at the start of its question, because text before a card can be lost. A step agent writes it under \"For the user:\"."
fi
if [ "$verb $3" = "skip review" ] && left=$(unread) && [ -n "$left" ]; then
  printf 'No finished round reviewed this code:\n%s\n' "$left"
  echo "Tell the user now which commits nobody reviewed. When the words let the round at work end, that round reads them: then do not tell this."
fi
if [ -n "$began" ] && left=$(left_since "$began") && [ -n "$left" ]; then
  printf 'The change had started, and a part of it can still be in the code:\n%s\n' "$left"
  echo "Tell the user now, and ask whether to take it out. An edit there can also be the user's own, so put nothing back yourself. Yes: $here/step.sh wish \"$ctx\" change \"take the dropped change (<its words>) out of <these files and commits>, and keep the edits of the user\". No: it stays in the code."
fi
exit "$code"
