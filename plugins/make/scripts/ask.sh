#!/bin/bash
# A set of questions for the user, the file questions.md in <folder>: the folder of a task, or context/show/<name>:
#   ask.sh check <folder>                     names what is wrong in the set; prints nothing when it is good
#   ask.sh keep <folder> [<step>]             keeps a copy of the set in questions/, starts the wait of this session,
#                                             and drops the answers to the questions that changed, and each permission
#   ask.sh chat <folder> [--only <n,...>]     the scheme and the open questions for the chat; line 1 says what to do
#   ask.sh cards <folder> [--only <n,...>]    the open questions as calls of AskUserQuestion, in JSON
#   ask.sh answer <folder> [--by agent]       saves the answers of the standard input in answers.md: "1: A",
#                                             "3: own words", "rest: recommended", and last "comment:" with its text
#   ask.sh used <folder>                      the answers are in the files that own them; prints what the user must read
#   ask.sh build <folder>                     makes the page of the set, or a page that only explains, from explain.html:
#                                             skills/show/guide.md has its form; prints the path of the page
#   ask.sh choose <folder>                    the user chose the page: no card comes for this set
#   ask.sh ready <folder>                     the page is finished: it opens at the end of the turn, or the reason why not
#   ask.sh open <folder>                      opens a page that only explains, after a yes of the user, or
#                                             for the page of a research
#   ask.sh hook card|wait                     the plugin's Stop hooks: wait.py says what each one does
# --only names the questions that only the user can answer. A failure, and a problem that check names, end with
# a code that is not 0.

# It runs at each end of a turn in each project. So it uses only builtins until a set of this session waits: the
# folders of those sets, the newest first. The hook of Claude Code must be the parent of python3, so exec starts it
hook() {
  local here=${0%/*} id=$CLAUDE_CODE_SESSION_ID dir=${CLAUDE_PROJECT_DIR%/} file line n sets=()
  [ -n "$id" ] || return 0
  while [ -n "$dir" ]; do
    for file in "$dir"/context/*/asking/session "$dir"/context/show/*/asking/session; do
      [ -f "$file" ] && IFS= read -r line < "$file" && [ "$line" = "$id" ] || continue
      n=${#sets[@]}
      while [ "$n" -gt 0 ] && [ "$file" -nt "${sets[n - 1]}" ]; do sets[n]=${sets[n - 1]}; n=$((n - 1)); done
      sets[n]=$file
    done
    # HOME is the last one: resolve.sh gives it as the workspace when no folder below it has a task
    [ "$dir" != "$HOME" ] || break
    case "$dir" in */*) dir=${dir%/*} ;; *) dir= ;; esac
  done
  [ "${#sets[@]}" -gt 0 ] || return 0
  . "$here/lib.sh"
  [ -z "$(no_python)" ] || return 0
  exec python3 "${python_flags[@]}" "$here/wait.py" "$1" "${sets[@]%/asking/session}"
}
if [ "$1" = hook ]; then hook "$2"; exit 0; fi

here=$(cd "$(dirname "$0")" && pwd)
. "$here/lib.sh"

# the kept sets, the oldest first: their names have the time in UTC, because the local time can go back. A name with no
# .md, because "-2.md" sorts before ".md"
kept_sets() { (cd "$1/questions" 2>/dev/null && ls) | sed -n 's/\.md$//p' | LC_ALL=C sort; }

# drop_answers <folder> <the set before> <ended>: an answer holds while its question is the same, and a permission until
# the next set. When a step used the answers, the dropped ones go with no word, and so does their comment. When that wait
# also ended, no used answer holds: a later stop asks again. A permission that no step used stays as a line that counts
# no more, so that chat and cards can tell the user
drop_answers() {
  local saved="$1/answers.md"
  [ -f "$saved" ] || return 0
  # the page and the chat save under this lock, only_writer of questions.py. The shell holds it until the function ends
  [ -n "$(no_python)" ] || python3 -I -c 'import fcntl; fcntl.flock(9, fcntl.LOCK_EX)'
  LC_ALL=C awk -v out="$saved.tmp" -v ended="$3" "$set_awk"'
    BEGIN { printf "" > out }
    FNR == 1 { fence = number = "" }
    { sub(/\r$/, "") }
    part == "old" || part == "new" {
      read_line()
      if (number != "" && NF) { $1 = $1; text[part, number] = text[part, number] " " $0 }
      next
    }
    part == "used" { if (/^- used:/) used = 1; next }
    /^- used:/ { next }
    /^- / {
      number = $2 + 0; asked = ("new", number) in text
      if (/^- comment/) dropped = used
      else dropped = !asked || text["new", number] != text["old", number] || number in permission || (used && ended)
      if (dropped && !used) {
        why = asked ? "is not the same now" : "is not in the set now"
        if (asked && number in permission) {
          why = "is a permission, which counts only in the call that gave it"
          line = $0; sub(/\([^)]*\)/, "(does not count)", line)
          print line > out
          dropped = 0
        }
        sub(/^[^:]*: /, "")
        print "dropped: question " number " " why ", so its answer does not count: " $0
        next
      }
    }
    !dropped { print > out; next }
    !used { print }
  ' part=old "$2" part=new "$1/questions.md" part=used "$saved" part=answers "$saved" && mv -f "$saved.tmp" "$saved"
} 9< "$1"

keep() {
  local folder set newest first name n=1 why asking session new= ended=
  folder=$(cd "$1" 2>/dev/null && pwd) && [ -f "$folder/questions.md" ] || { echo "no questions.md in $1"; return 1; }
  set="$folder/questions.md" asking="$folder/asking" session=${CLAUDE_CODE_SESSION_ID:-}
  # the end of a wait removes this mark; the folder alone can come back, because chat makes it
  [ -f "$asking/step" ] || ended=1
  mkdir -p "$folder/questions" "$asking" || return 1
  newest=$(kept_sets "$folder" | tail -n 1)
  # a part of the set, from a write that failed, must not count as the set before
  if [ -z "$newest" ] || ! cmp -s "$set" "$folder/questions/$newest.md"; then
    new="$asking/set.new"
    cp "$set" "$new" || return 1
  fi
  # before the new set gets its name, so that a second run after a failure compares with the same set
  [ -z "$newest" ] || drop_answers "$folder" "$folder/questions/$newest.md" "$ended" || {
    echo "FAILED: $folder/answers.md did not change, so it can still have answers that do not hold now"
    return 1
  }
  if [ -n "$new" ]; then
    first=$(date -u '+%F_%H-%M-%S')${2:+-${2// /-}}; name=$first
    while [ -e "$folder/questions/$name.md" ]; do n=$((n + 1)); name=$first-$n; done
    # the marks go first: a second run finds the same set and leaves them
    rm -f "$asking/card" "$asking/page" "$asking/explain" "$asking/opened" "$asking/silent" "$asking/parts.json" &&
      mv -f "$new" "$folder/questions/$name.md" || return 1
  elif [ "$(cat "$asking/page" 2>/dev/null)" = chosen ] && [ "$(cat "$asking/session" 2>/dev/null)" != "$session" ]; then
    # the session that chose this page is another one, so nobody draws it now
    rm -f "$asking/page"
  fi
  if [ -n "$2" ]; then printf '%s\n' "$2" > "$asking/step"; else rm -f "$asking/step"; fi &&
    rm -f "$asking/started" &&
    # a program that waits reads this file each second
    printf '%s\n' "$session" > "$asking/session.new" && mv -f "$asking/session.new" "$asking/session" || return 1
  why=$(no_python)
  [ -z "$why" ] || echo "no page: $why"
}

case "$1" in
keep) keep "$2" "$3" ;;
check|chat|cards|answer|used) python questions.py "$@" ;;
build|choose|ready|open) python page.py "$@" ;;
*)
  echo "usage: ask.sh check <folder> | keep <folder> [<step>] | chat <folder> [--only <n,...>] |" \
    "cards <folder> [--only <n,...>] | answer <folder> [--by agent] | used <folder> |" \
    "build <folder> | choose <folder> | ready <folder> | open <folder>"
  exit 1 ;;
esac
