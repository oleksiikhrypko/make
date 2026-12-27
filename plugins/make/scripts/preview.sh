#!/bin/bash
# What the next step of a task will do, for the empty call of /make:task:
#   preview.sh <workspace> <task>
# It reads the task's files and git, and writes nothing. At most 12 lines; it always exits 0.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/lib.sh"

# the State block ends at next:; at next: spec, task.md follows it
st=$("$here/resolve.sh" "$1" "$2" | sed -n '1,/^next: /p')
if ! printf '%s\n' "$st" | grep -q '^task='; then
  printf '%s\n' "$st" | sed -n 2p
  exit 0
fi
value() { printf '%s\n' "$st" | sed -n "s/^$1//p" | head -n 1; }
ws=$(value 'workspace=')
ctx="$ws/$(value 'ctx=')"
# Continue runs next:, also after a redirect away from an interrupted step; resolve.sh says which interrupted step stays next:
step=$(value 'next: ')
rels=()
while IFS= read -r rel; do rels+=("$rel"); done < <(printf '%s\n' "$st" | sed -n 's/^repo: \(.*\) (branch .*/\1/p')

# the run, from the step to the PR; with a setting to ask, only the next step
if [ -z "$(value 'settings: ask ')" ]; then
  run="spec plan build review fix outside finish record pr"
  [ "$step" != comments ] || run="comments fix review finish record pr"
  case "$step" in
    spec|plan|"build "*|review|fix|outside|finish|record|pr|comments)
      on=
      for s in $run; do
        [ "$s" = "${step%% *}" ] && on=1
        [ -n "$on" ] || continue
        from=$s note=
        case "$s" in
          pr) echo "pr: this session, it asks you before the push and the PR"; continue ;;
          outside)
            [ "$step" != outside ] && grep -qE '^## [0-9].*\(round [0-9]+, outside\)' "$ctx/review/triage.md" 2>/dev/null && continue
            from=review ;;
          comments) from=review ;;
          finish) from=record ;;
        esac
        [ "$from" = "$s" ] || note=" (the values of $from)"
        read -r m e _ <<< "$(option "$from" "$ctx")"
        echo "$s: $m $e$note"
      done
      [ "$step" != pr ] || exit 0
      echo "review rounds without a question: $(option review_rounds "$ctx")"
      who=$(value 'settings: ')
      case "$who" in
        *", decide recommendation"*) who="the answers come by the recommendation" ;;
        *", deadline "*) who=${who##*, deadline }; who="you answer them until $who, then the answers come by the recommendation" ;;
        *) who="you answer them" ;;
      esac
      case "$step" in
        spec|comments) echo "the questions of $step: you answer them; of the steps after it: $who" ;;
        *) echo "the questions of the steps: $who" ;;
      esac
      exit 0
      ;;
  esac
fi

cap() {
  local items=$1 notes=$2 ni nn
  ni=$(printf '%s' "$items" | grep -c '')
  nn=$(printf '%s' "$notes" | grep -c '')
  if [ $((ni + nn)) -gt 12 ]; then
    printf '%s\n' "$items" | head -n $((11 - nn))
    echo "and $((ni - 11 + nn)) more"
  elif [ -n "$items" ]; then
    printf '%s\n' "$items"
  fi
  [ -z "$notes" ] || printf '%s\n' "$notes"
}

# the row of the step in the step table of SKILL.md, the one source of its text
table() {
  local key=$step row
  case "$step" in "build "*) key='build <N>' ;; esac
  row=$(awk -v h="| \`$key\` | " 'index($0, h) == 1 {print; exit}' "$here/../skills/task/SKILL.md")
  if [ -z "$row" ]; then echo "no preview for $step"; return; fi
  printf '%s\n' "$row" | awk -v s="$step" -F' [|] ' '{ sub(/ [|]$/, "", $3); if ($3 == "—") $3 = "none"; print s ": " $2; print "stops for you: " $3 }'
}

# the given lines of the review.sh rows list, each with its fix cell; with drop, without the rows that no batch takes:
# those of a comments round and those that ask first
with_fix() {
  [ -n "$1" ] || return 0
  "$here/review.sh" rows "$ctx" $(printf '%s\n' "$1" | sed -E 's/^r([0-9]+) #([0-9]+) .*/r\1 \2/') |
    LIST="$1" awk -v drop="$2" '
      /^r[0-9]+ #[0-9]+, / { id = $1 " " $2; sub(/,$/, "", id); comments[id] = ($0 ~ /, (pr|mr) [0-9]+\); review\/triage\.md:[0-9]+$/) }
      /^  fix: / { fix[id] = substr($0, 8) }
      END {
        n = split(ENVIRON["LIST"], line, "\n")
        for (i = 1; i <= n; i++) {
          split(line[i], w, " "); id = w[1] " " w[2]
          if (drop && (comments[id] || fix[id] ~ /^Defect:/)) continue
          f = fix[id]; if (length(f) > 120) f = substr(f, 1, 120) "..."
          print line[i] " — fix: " f
        }
      }'
}

case "$step" in
  "build "*)
    open=$(awk -v h="## Phase ${step#build }:" 'index($0, h) == 1 {f = 1; next} f && /^## / {exit} f && /^- \[ \] T/' "$ctx/tasks.md" 2>/dev/null)
    if [ -n "$open" ]; then cap "$open" ""; else table; fi
    ;;
  fix)
    # the rows that fix takes: steps/fix.md, This session's rows
    list=$("$here/review.sh" rows "$ctx" | grep -E '^r[0-9]+ #')
    batch=$(with_fix "$(printf '%s\n' "$list" | grep -E '^r[0-9]+ #[0-9]+ \[fix now\] (low, [^:,]+|(high|medium), patch): ')" drop)
    tests=$(with_fix "$(printf '%s\n' "$list" | grep -E '^r[0-9]+ #[0-9]+ \[fix now\] (high|medium|low), patch, test only: ')" drop)
    first=$(with_fix "$(printf '%s\n' "$list" | grep -E '^r[0-9]+ #[0-9]+ \[fix now\] ')" "" | LC_ALL=C grep -vxF -f <(printf '%s\n' "$tests") | head -n 1)
    undecided=$(printf '%s\n' "$list" | grep -F '[no decision]')
    if [ -n "$batch" ]; then
      cap "$batch" ""
    elif [ -n "$first" ]; then
      cap "$first" "fix can add the rows that the same defect caused"
    elif [ -n "$tests" ]; then
      cap "$tests" ""
    elif [ -n "$undecided" ]; then
      advice=$(value 'advice: ')
      cap "$undecided" "${advice:+advice: }${advice:-fix asks first which rows to fix now, later or leave}"
    else
      table
    fi
    ;;
  review)
    # review goes on with a started round, and review.sh pending counts the commits of that round as reviewed
    started=$(value 'review: ' | grep -E '^(round [0-9]+ is started|a round was started) ')
    if [ -n "$started" ]; then cap "$started" ""; exit 0; fi
    # the round as review.sh round counts it; the reviewers per round: steps/review.md. The first round is the one
    # with no list of a finished round, as for review.sh: a proof row before it can take round 1
    round=$(( $(grep -cE '^## [0-9]{4}-' "$ctx/review/triage.md" 2>/dev/null) + 1 ))
    known=
    for rel in "${rels[@]}"; do [ -f "$ctx/review/$(rname "$rel").reviewed" ] && known=1; done
    rollout="the rollout reviewer when code changed"
    [ ! -f "$ctx/review/rollout.done" ] || rollout="the rollout reviewer when the new commits show a sign"
    [ ! -f "$ctx/review/rollout.ask" ] || rollout="the rollout reviewer"
    if [ -z "$known" ]; then first="round $round: the whole change, 6 reviewers, and $rollout"
    else first="round $round: the whole change, 3 reviewers, and $rollout"
    fi
    base=$(value 'base: ') pend=
    [ "${#rels[@]}" = 0 ] || pend=$("$here/review.sh" pending "$ws" "$ctx" "${base:--}" "${rels[@]}" | grep -v '^pending: ')
    if [ -z "$pend" ]; then cap "$first" "no commit with code waits for review"
    else cap "$first"$'\n'"$pend" "the commits are as the base was at the last fetch"
    fi
    ;;
  record)
    # the file names of steps/record.md, as pr.sh reads them
    files="record.md: the outcome of the task"
    if [ "${#rels[@]}" -gt 1 ]; then
      for rel in "${rels[@]}"; do files="$files"$'\n'"description.$(rname "$rel").md: the PR description of $rel"; done
    else
      files="$files"$'\n'"description.md: the PR description"
    fi
    cap "$files" "record fetches the base first"
    ;;
  *)
    table
    pr=$(value 'pr: ' | grep -oE '[#!][0-9]+' | paste -sd ' ' -)
    [ -n "$pr" ] || pr=$(value 'pr: ' | grep -oE '(pr|mr)-[0-9]+' | paste -sd ' ' -)
    [ "$step" != comments ] || [ -z "$pr" ] || echo "the PR: $pr"
    ;;
esac
exit 0
