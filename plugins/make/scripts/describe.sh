#!/bin/bash
# Material for a task's PR description in one pass: the task, its records and the diff of the branch's work that is
# not on the base yet:
#   describe.sh <workspace> <ctx> <base|-> <repo>...
# <ctx> is the task's folder; <repo> is a repo: line's path (. is the workspace itself); <base> only when the task
# branched from another ref than origin/HEAD. It fetches each repo's base branch and changes nothing else.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/lib.sh"
[ "$#" -ge 3 ] || { echo "usage: describe.sh <workspace> <ctx> <base|-> <repo>..."; exit 0; }
ws=${1%/} ctx=${2%/} base=$3
shift 3
[ "$base" = - ] && base=
task=${ctx##*/}
diff_max=800
tests_max=80

# Print a file, cut at $2 bytes, saying how much was left out.
show() {
  local size
  size=$(wc -c <"$1" | tr -d ' ')
  echo "--- ${1#"$ws"/} ---"
  head -c "$2" "$1"
  [ "$size" -le "$2" ] || printf '\n[cut: %d more bytes]' "$((size - $2))"
  echo
}

echo "workspace=$ws"
echo "task=$task"
echo "ctx=${ctx#"$ws"/}"
kind=$(field Kind "$ctx/task.md" | awk '{print tolower($1)}')
echo "kind: ${kind:-feature}"
find "$ctx/links" -type f ! -name '.*' 2>/dev/null | sort | sed "s|^$ws/|attachment: |"

echo
echo "=== task ==="
[ -f "$ctx/task.md" ] && show "$ctx/task.md" 3000

echo
echo "=== records (leads, not sources) ==="
# record.md holds the outcome and the open points near its end, so it gets more room than spec.md
[ -f "$ctx/spec.md" ] && show "$ctx/spec.md" 5000
[ -f "$ctx/record.md" ] && show "$ctx/record.md" 8000
for t in "$ctx"/description*.md; do
  [ -f "$t" ] || continue
  echo "previous: ${t#"$ws"/} ($(mdate "$t"))"
  show "$t" 4000
done
if [ -f "$ctx/log.md" ]; then
  echo "--- log.md (last lines) ---"
  grep -E '^- [0-9]' "$ctx/log.md" | grep -v ': started$' | tail -n 12 | cut -c1-300
fi

test_re='(_test\.|\.test\.|\.spec\.|(^|/)(tests?|__tests__|testdata|spec)/|(^|/)test_[^/]*$|Tests?\.[A-Za-z]+$)'
noise_re='(\.lock$|-lock\.json$|(^|/)go\.sum$|\.pb\.go$|_gen\.go$|\.min\.(js|css)$|\.snap$|(^|/)vendor/|\.(png|jpe?g|gif|svg|ico|pdf|wav|mp3|zip)$)'
decl_re='func (\([^)]*\) )?Test[A-Za-z0-9_]*\(|t\.Run\("|def test_|func test[A-Z]|(^|[^A-Za-z0-9_.])(it|test|describe)(\.[a-z]+)?\(["`'"'"']'

# Diff of the listed paths from $from to the working tree; new files show as added.
paths_diff() {
  local r=$1 from=$2 list=$3 untracked=$4 tracked added p
  [ -n "$list" ] || return 0
  added=$(printf '%s\n' "$list" | grep -xF -f <(printf '%s\n' "$untracked"))
  tracked=$(printf '%s\n' "$list" | grep -vxF -f <(printf '%s\n' "$untracked"))
  [ -z "$tracked" ] || printf '%s\n' "$tracked" | tr '\n' '\0' | xargs -0 git -C "$r" diff --no-color -U2 "$from" -- 2>/dev/null
  printf '%s\n' "$added" | grep . | while IFS= read -r p; do
    (cd "$r" && git diff --no-color --no-index -U2 -- /dev/null "$p" 2>/dev/null)
  done
}

echo
[ "$#" -gt 0 ] || echo "NO REPOS: no repo is on $task's branch"
for rel in "$@"; do
  r="$ws/$rel"; r=${r%/.}
  n=$(rname "$rel")
  # in the workspace itself the task files are not this PR's code, nor are the repos inside it
  own_spec "$rel"; ex=("${own[@]}"); ign=()
  [ "$rel" != . ] || ign=(--ignore-submodules=dirty)
  b=${base:-$(default_base "$r")}
  echo "=== repo: $n ($r), branch $(git -C "$r" branch --show-current), head $(git -C "$r" rev-parse --short HEAD), base $b ==="
  GIT_TERMINAL_PROMPT=0 GIT_SSH_COMMAND="ssh -o BatchMode=yes -o ConnectTimeout=5" \
    git -C "$r" fetch -q origin "${b#origin/}" 2>/dev/null || echo "FETCH FAILED: $b may be stale"
  fork=$(git -C "$r" merge-base HEAD "$b" 2>/dev/null) || { echo "NO MERGE BASE with $b"; continue; }

  # A squash merge of an earlier round shows up as a base commit with the same patch as the branch up to some commit.
  # Only base commits touching the branch's files can match, which keeps this cheap.
  from=$fork merged=
  files=$(git -C "$r" diff --name-only "$fork" HEAD "${ex[@]}")
  if [ -n "$files" ]; then
    ids=$(printf '%s\n' "$files" | tr '\n' '\0' |
      xargs -0 git -C "$r" log -p --no-merges "$fork..$b" -- 2>/dev/null | git patch-id --stable | cut -d' ' -f1)
    if [ -n "$ids" ]; then
      merged=$(git -C "$r" rev-list --reverse --no-merges "$fork..HEAD" | while IFS= read -r c; do
        pid=$(git -C "$r" diff "$fork" "$c" "${ex[@]}" | git patch-id --stable | cut -d' ' -f1)
        [ -n "$pid" ] && printf '%s\n' "$ids" | grep -qx "$pid" && echo "$c"
      done | tail -n 1)
    fi
  fi
  if [ -n "$merged" ]; then
    from=$merged
    echo "merged: the branch up to $(git -C "$r" rev-parse --short "$merged") is already on $b; earlier rounds are context only"
  elif [ "$fork" = "$(git -C "$r" rev-parse HEAD)" ]; then
    # merged without a new hash (fast-forward or merge commit): HEAD is in the base, and the task's own commit
    # ("<task>: " subject) lies between the branch's creation, its oldest reflog entry, and HEAD
    br=$(git -C "$r" branch --show-current)
    s=$([ -z "$br" ] || git -C "$r" reflog show --format=%H "refs/heads/$br" 2>/dev/null | tail -n 1)
    m=$([ -z "$s" ] || git -C "$r" log --format='%h%x09%s' "$s..HEAD" 2>/dev/null |
      awk -F'\t' -v k="$task: " 'index($2, k) == 1 {print $1; exit}')
    [ -z "$m" ] || echo "merged: the branch up to $m is already on $b; earlier rounds are context only"
  fi

  commits=$(git -C "$r" log --cherry-pick --right-only --no-merges --format='%h %s' "$b...HEAD" ${merged:+"^$merged"} "${ex[@]}")
  uncommitted=$(git -C "$r" --no-optional-locks status --porcelain "${ign[@]}" "${ex[@]}" | grep -v '^??')
  untracked=$(git -C "$r" ls-files --others --exclude-standard "${ex[@]}")
  [ "$rel" != . ] || untracked=$(printf '%s\n' "$untracked" | grep -v '/$')
  printf '%s\n' "$commits" | grep . | sed 's/^/commit: /'
  printf '%s\n' "$uncommitted" | grep . | sed 's/^/uncommitted: /'
  printf '%s\n' "$untracked" | grep . | sed 's/^/new file: /'
  if [ -z "$commits$uncommitted$untracked" ]; then echo "no work: nothing after $b"; continue; fi

  changed=$( { git -C "$r" diff --name-only "${ign[@]}" "$from" "${ex[@]}"; printf '%s\n' "$untracked"; } | grep . | sort -u)
  tests=$(printf '%s\n' "$changed" | grep -E "$test_re")
  noise=$(printf '%s\n' "$changed" | grep -E "$noise_re")
  code=$(printf '%s\n' "$changed" | grep -vE "$test_re" | grep -vE "$noise_re")
  echo "--- stat ---"
  git -C "$r" diff --no-color --stat=120 "${ign[@]}" "$from" "${ex[@]}" | tail -n 40
  printf '%s\n' "$untracked" | grep . | sed 's/^/ (new) /'
  [ -z "$noise" ] || echo "not shown (generated, lock or binary): $(printf '%s\n' "$noise" | paste -sd' ' -)"
  echo "--- code diff (tests left out) ---"
  paths_diff "$r" "$from" "$code" "$untracked" |
    awk -v max="$diff_max" 'NR <= max {print} END {if (NR > max) printf "[cut: %d of %d lines shown; read the rest with git -C <repo> diff <from> -- <path>]\n", max, NR}'
  echo "--- tests added or changed ---"
  paths_diff "$r" "$from" "$tests" "$untracked" |
    DECL_RE=$decl_re awk '/^\+\+\+ / {f = $2; sub(/^[a-z]\//, "", f); next}
      /^\+/ && $0 ~ ENVIRON["DECL_RE"] {l = substr($0, 2); gsub(/^[ \t]+/, "", l); print f ": " substr(l, 1, 140)}' |
    awk -v max="$tests_max" 'NR <= max {print} END {if (NR > max) printf "[cut: %d of %d test lines shown]\n", max, NR}'
  echo "from=$from"
done
exit 0
