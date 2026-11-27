#!/bin/bash
# A review of another developer's PR or MR (make:review), in <workspace>/context/ext_reviews/<head branch, / as _>:
#   ext.sh plan <workspace> <number|url>
#   ext.sh open <workspace> <repo> <head branch> <base branch> <number> <head oid>
#   ext.sh state <ctx>
#   ext.sh mark <ctx> facts
#   ext.sh link <ctx> <repo>/<path>:<line>...
# plan prints the PR's data, the folders, and a STOP: or ASK: line for each reason to stop or ask. It creates nothing.
# open fetches the head and the base branch from origin, each into its remote-tracking ref, and puts the head in
# <ctx>/<name of the repo folder>, a worktree with a detached HEAD. The user's checkout keeps its branch, HEAD and
# changes. A failed fetch creates nothing. Each new head starts a run, a line in <ctx>/runs; a run with no
# review_result_v<run>.md continues, and open then fetches and moves nothing. A run line names its PR and repo:
# the folder comes from the head branch only, so open stops on the runs of another PR. open also stops when the
# fetched head is not <head oid>, the head_oid of pr.sh meta: the head branch of a PR from a fork can have a name
# that origin also has. It stops when origin/<base branch> already holds the PR head.
# state prints the run and its next stage; mark records that the facts of the run are written.
# link prints the host URL of each line at the HEAD of the worktree <ctx>/<repo>; a range links its first line.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/lib.sh"
mode=$1
[ "$#" -gt 0 ] && shift

usage() { echo "usage: ext.sh plan <workspace> <number|url> | open <workspace> <repo> <head branch> <base branch> <number> <head oid> | state <ctx> | mark <ctx> facts | link <ctx> <repo>/<path>:<line>..."; exit 1; }
first_line() { printf '%s\n' "$1" | grep -v '^[[:space:]]*$' | head -n 1; }
# place <workspace> <repo> <head branch>: sets ctx and wt, the worktree; stops when <ctx> already uses the name of wt,
# in any letter case, because a case-insensitive file system takes Runs for runs
place() {
  ctx="$1/$ctxname/ext_reviews/$(printf '%s' "$3" | tr / _)"
  wt="$ctx/$(basename "$(cd "$1/$2" && pwd)")"
  case "$(printf '%s' "${wt##*/}" | tr '[:upper:]' '[:lower:]')" in
  review | runs) echo "STOP: REPO NAME: the repo folder ${wt##*/} has a name that the review folder uses"; exit 0 ;;
  esac
}

rounds_limit=4

# last_run <ctx>: sets run, rround, rhead, rbase, rpr and rrepo from the last
# "run <X> round <n> head <sha> base <ref> pr <number> repo <repo>" line
last_run() {
  local line
  line=$(grep '^run ' "$1/runs" 2>/dev/null | tail -n 1)
  [ -n "$line" ] || return 1
  read -r _ run _ rround _ rhead _ rbase _ rpr _ rrepo <<< "$line"
}
head_of_run() { awk -v x="$2" '$1 == "run" && $2 == x { h = $6 } END { print h }' "$1/runs"; }
# as review.sh counts its rounds
next_round() { echo $(( $(grep -cE '^## [0-9]{4}-' "$1/review/triage.md" 2>/dev/null) + 1 )); }
# print_run <base ref>: the values of the run, from ctx, wt and run
print_run() {
  printf 'ctx=%s\nworktree=%s\nhead=%s\nbase=%s\nmerge_base=%s\nrun=%s\n' "$ctx" "$wt" "$(git -C "$wt" rev-parse HEAD)" "$1" \
    "$(git -C "$wt" merge-base HEAD "refs/remotes/$1")" "$run"
  [ "$run" -lt 2 ] || echo "previous_head=$(head_of_run "$ctx" $((run - 1)))"
}

# an explicit refspec, because a clone with a narrow fetch refspec does not update origin/<branch> from
# "git fetch origin <branch>"; the user's ssh command first, because GIT_SSH_COMMAND overrides core.sshCommand
fetch_branch() {
  local err ssh
  ssh=${GIT_SSH_COMMAND:-$(git -C "$1" config core.sshCommand || echo ssh)}
  err=$(GIT_TERMINAL_PROMPT=0 GIT_SSH_COMMAND="$ssh -o BatchMode=yes -o ConnectTimeout=5" \
    git -C "$1" fetch -q --no-recurse-submodules origin "+refs/heads/$2:refs/remotes/origin/$2" 2>&1) && return 0
  echo "STOP: FETCH FAILED: origin $2: $(first_line "$err")"
  return 1
}

case "$mode" in
plan)
  [ "$#" -eq 2 ] || usage
  ws=${1%/}
  repos=()
  while IFS= read -r d; do repos+=("$d"); done < <(scan_repos "$ws")
  [ "${#repos[@]}" -gt 0 ] || { echo "STOP: NO REPO: no git repo at or below $ws"; exit 0; }
  meta=$("$here/pr.sh" meta "$ws" "$2" "${repos[@]}")
  # NO PR, SEVERAL PRS and FETCH FAILED give no PR data
  printf '%s\n' "$meta" | grep -q '^head=' || { printf '%s\n' "$meta" | sed '1s/^/STOP: /'; exit 0; }
  printf '%s\n' "$meta"
  value() { printf '%s\n' "$meta" | sed -n "s/^$1=//p"; }
  place "$ws" "$(value repo)" "$(value head)"
  printf 'ctx=%s\nworktree=%s\n' "$ctx" "$wt"
  state=$(value state)
  [ "$state" = open ] || echo "ASK: CLOSED: the PR is $state"
  if top=$(git -C "$ws" rev-parse --show-toplevel 2>/dev/null) && ! git -C "$ws" check-ignore -q "$ctxname/ext_reviews/x"; then
    echo "ASK: NOT IGNORED: git does not ignore $ctxname/ in $top; the worktree there shows in git status"
  fi
  ;;
open)
  [ "$#" -eq 6 ] || usage
  ws=${1%/} repo=$2 head=$3 base=$4 pr=$5 oid=$6
  r="$ws/$repo"
  [ -e "$r/.git" ] || { echo "STOP: not a git repo: $r"; exit 0; }
  place "$ws" "$repo" "$head"
  run=
  if last_run "$ctx"; then
    if [ "$rpr" != "$pr" ] || [ "$rrepo" != "$repo" ]; then
      echo "STOP: OTHER PR: $ctx holds the review of PR $rpr in repo $rrepo, not of PR $pr in repo $repo; remove its worktrees (git worktree remove) and the folder, then call again"
      exit 0
    fi
    if [ ! -e "$ctx/review_result_v$run.md" ]; then
      echo "run $run continues at ${rhead:0:7}"
      print_run "$rbase"
      exit 0
    fi
  fi
  fetch_branch "$r" "$head" && fetch_branch "$r" "$base" || exit 0
  fetched=$(git -C "$r" rev-parse "refs/remotes/origin/$head")
  if [ "$fetched" != "$oid" ]; then
    echo "STOP: OTHER HEAD: origin $head is at ${fetched:0:7}, not at ${oid:0:7}, the PR head; a PR from a fork is out of scope, and so is a closed PR whose head branch moved on; after a new push to an open PR, call again"
    exit 0
  fi
  if [ -n "$run" ] && [ "$fetched" = "$rhead" ]; then
    echo "NOTHING NEW: run $run reviewed ${rhead:0:7}, the PR head; review_result_v$run.md"
    exit 0
  fi
  # a run on such a head would spend a facts pass on an empty diff, then write a result with no review
  if git -C "$r" merge-base --is-ancestor "$fetched" "refs/remotes/origin/$base"; then
    echo "STOP: HEAD IN BASE: origin/$base already holds ${fetched:0:7}, the PR head, so the PR has no change to review; for example, the PR is merged with a merge commit"
    exit 0
  fi
  if [ -e "$wt" ]; then
    err=$(git -C "$wt" checkout -q --detach "refs/remotes/origin/$head" 2>&1) ||
      { echo "STOP: CHECKOUT FAILED: $(first_line "$err")"; exit 0; }
  else
    made=
    [ -d "$ctx" ] || made=$ctx
    mkdir -p "$ctx"
    err=$(git -C "$r" worktree add -q --detach "$wt" "refs/remotes/origin/$head" 2>&1) || {
      rm -rf "$wt"
      [ -z "$made" ] || rm -rf "$made"
      echo "STOP: WORKTREE FAILED: $(first_line "$err")"
      exit 0
    }
  fi
  run=$((${run:-0} + 1))
  echo "run $run round $(next_round "$ctx") head $(git -C "$wt" rev-parse HEAD) base origin/$base pr $pr repo $repo" >> "$ctx/runs"
  print_run "origin/$base"
  ;;
state)
  [ "$#" -eq 1 ] || usage
  ctx=${1%/}
  last_run "$ctx" || { echo "STOP: NO RUN: $ctx/runs has no run line"; exit 0; }
  echo "run: $run, from round $rround, head ${rhead:0:7}, base $rbase"
  m=$(next_round "$ctx")
  if [ -e "$ctx/review_result_v$run.md" ]; then echo "next: none, run $run is done: review_result_v$run.md"
  elif ! grep -qx "facts $run" "$ctx/runs"; then echo "next: facts"
  elif ls "$ctx"/review/*.reviewed.next >/dev/null 2>&1; then
    newest=0 ready=
    for f in "$ctx"/review/*.diff; do t=$(mtime "$f"); [ "$t" -gt "$newest" ] && newest=$t; done
    for rep in simplicity conventions edge-cases verification-gaps spec-coverage sweep; do
      [ -e "$ctx/review/$rep.md" ] && [ "$(mtime "$ctx/review/$rep.md")" -ge "$newest" ] && ready="$ready $rep.md"
    done
    echo "next: round $m is started; this round's reports:${ready:- none}"
  else
    # k: the finished rounds of this run; last: the newest of them; new: its high and medium rows that no earlier
    # round or PR thread holds
    read -r k last new <<< "$(awk -v from="$rround" '
      /^## [0-9][0-9][0-9][0-9]-/ {
        cur = 0
        if (match($0, /\(round [0-9]+,/)) { r = substr($0, RSTART + 7, RLENGTH - 8) + 0; if (r >= from) { cur = 1; k++; last = r; new = 0 } }
        next }
      cur && /^\|[ ]*[0-9]+[ ]*\|/ {
        line = $0; gsub(/\\\|/, "\001", line); n = split(line, c, "|")
        if (n < 10) next
        v = c[6]; e = c[9]; gsub(/^[ \t]+|[ \t]+$/, "", v); gsub(/^[ \t]+|[ \t]+$/, "", e)
        if ((v == "high" || v == "medium") && e !~ /^(carried|raised)/) new++ }
      END { printf "%d %d %d", k, last, new }' "$ctx/review/triage.md" 2>/dev/null)"
    if [ "${k:-0}" -eq 0 ]; then echo "next: round $m, first of the run: auto"
    elif [ "$new" -eq 0 ]; then echo "next: result review_result_v$run.md"
    elif [ "$k" -ge "$rounds_limit" ]; then echo "next: ask: $k rounds ran in run $run, and round $last found new high or medium findings"
    else echo "next: round $m, later: full"
    fi
  fi
  ;;
mark)
  [ "$#" -eq 2 ] || usage
  [ "$2" = facts ] || usage
  ctx=${1%/}
  last_run "$ctx" || { echo "STOP: NO RUN: $ctx/runs has no run line"; exit 0; }
  echo "facts $run" >> "$ctx/runs"
  ;;
link)
  [ "$#" -ge 2 ] || usage
  ctx=${1%/}
  shift
  for ref in "$@"; do
    wt="$ctx/${ref%%/*}" rest=${ref#*/}
    file=${rest%:*} line=${rest##*:}
    url=$(git -C "$wt" remote get-url origin)
    case "$url" in
    *://*) host=${url#*://} host=${host%%/*} ;;
    *) host=${url%%:*} ;;
    esac
    host=${host##*@}
    # the port of an ssh URL is the port of ssh, not the port of the web pages
    case "$url" in http://* | https://*) ;; *) host=${host%%:*} ;; esac
    # the slug as pr.sh reads it
    slug=$(printf '%s' "$url" | sed -E 's#^[a-z+]+://([^@/]*@)?[^/]+/##; s#^[^@/]*@[^:/]+:##; s#\.git$##; s#/$##')
    case "$host" in *github.com*) blob=blob ;; *) blob=-/blob ;; esac
    echo "https://$host/$slug/$blob/$(git -C "$wt" rev-parse HEAD)/$file#L${line%%-*}"
  done
  ;;
*) usage ;;
esac
