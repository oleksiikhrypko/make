#!/bin/bash
# Shared by the task scripts; sourced, not run.
ctxname=context
# a diff that a script writes or parses keeps git's own format, whatever the user's config sets for color, an
# external diff tool, textconv or the a/ and b/ prefixes
plain_diff=(--no-color --no-ext-diff --no-textconv --src-prefix=a/ --dst-prefix=b/)

# the name a repo's files get in review/: ROOT for the workspace itself, else its path with / as _, and with a dot at its
# start as _, because a pattern such as *.diff skips a file whose name starts with a dot. pr.sh has a copy
rname() { if [ "$1" = . ]; then echo ROOT; else printf '%s' "${1/#./_}" | tr / _; fi; }

# sets own: the pathspec that keeps the task files out when the workspace itself is the repo (.)
own_spec() { if [ "$1" = . ]; then own=(-- . ":!$ctxname"); else own=(); fi; }

# changed_in <workspace> <repo>: the files that are changed or new and not committed, one line each as git status prints it
changed_in() {
  local r="$1/$2"; r=${r%/.}
  own_spec "$2"
  # in the workspace itself the repos inside it show as untracked folders (`svc/`) and submodules as dirty
  if [ "$2" = . ]; then git -C "$r" -c core.quotePath=false status --porcelain -uall --ignore-submodules=dirty "${own[@]}" 2>/dev/null | grep -vE '/"?$'
  else git -C "$r" -c core.quotePath=false status --porcelain -unormal 2>/dev/null
  fi
}

# not_ignored <workspace> <path in context/>: prints the top folder of the repo that does not ignore the path. Fails when
# git ignores it, and with no repo
not_ignored() {
  local top
  top=$(git -C "$1" rev-parse --show-toplevel 2>/dev/null) && ! git -C "$1" check-ignore -q "$ctxname/$2" && printf '%s\n' "$top"
}

default_base() { git -C "$1" symbolic-ref -q --short refs/remotes/origin/HEAD 2>/dev/null || echo origin/main; }

# brings a base that is a remote's branch (<remote>/<branch>) up to that remote, this one branch alone: what the task
# merged or was rebased onto is then known as the base's, and not taken for the task's own commits. Never prompts,
# and gives up within seconds without a network. Fails only when the fetch itself fails.
fetch_base() {
  local remote=${2%%/*}
  [ "$remote" != "$2" ] && git -C "$1" remote get-url "$remote" >/dev/null 2>&1 || return 0
  GIT_TERMINAL_PROMPT=0 GIT_SSH_COMMAND="ssh -o BatchMode=yes -o ConnectTimeout=5" \
    git -C "$1" fetch -q --no-recurse-submodules "$remote" "${2#*/}" 2>/dev/null
}

# origin_git <repo> <word>...: a git command that talks to origin. Never prompts in the terminal. For an HTTPS origin with
# no saved password, git still runs the program of GIT_ASKPASS, core.askPass or SSH_ASKPASS, which can open a window: the
# one of VS Code also gives the GitHub login with no window. Without a network, ssh gives up within seconds, but an HTTPS
# origin can wait for the timeout of the system, more than a minute. An HTTP origin that takes the connection and stays
# silent has no limit, unless the caller sets GIT_HTTP_LOW_SPEED_LIMIT and GIT_HTTP_LOW_SPEED_TIME. The user's ssh command
# first, because GIT_SSH_COMMAND overrides core.sshCommand
origin_git() {
  local repo=$1 ssh; shift
  ssh=${GIT_SSH_COMMAND:-$(git -C "$repo" config core.sshCommand || echo ssh)}
  GIT_TERMINAL_PROMPT=0 GIT_SSH_COMMAND="$ssh -o BatchMode=yes -o ConnectTimeout=5" git -C "$repo" "$@"
}

first_line() { printf '%s\n' "$1" | grep -v '^[[:space:]]*$' | head -n 1; }

# git_reason <text>: why a git command that talks to origin failed. Before the reason, ssh, git and a login helper can write
# their warnings, and GitLab a frame of "remote:" lines with no text
git_reason() { first_line "$(printf '%s\n' "$1" | grep -vE '^([Ww]arning: |[*][*] |@+[[:space:]]*$|remote:[[:space:]]*=*[[:space:]]*$)')"; }

# fetch_branch <repo> <branch> [<option of git fetch>...]: brings origin/<branch> up to origin, or prints the reason of git
# and fails. An explicit refspec, because a clone with a narrow fetch refspec does not update origin/<branch> from
# "git fetch origin <branch>"
fetch_branch() {
  local err repo=$1 branch=$2; shift 2
  err=$(origin_git "$repo" fetch -q --no-recurse-submodules "$@" origin "+refs/heads/$branch:refs/remotes/origin/$branch" 2>&1) && return 0
  git_reason "$err"
  return 1
}

# mid-rebase or mid-bisect HEAD is detached, and the rebase or bisect state names the branch
branch_of() {
  local b gd
  b=$(git -C "$1" branch --show-current 2>/dev/null)
  if [ -z "$b" ]; then
    gd=$(git -C "$1" rev-parse --absolute-git-dir 2>/dev/null) &&
      b=$({ sed -n 's|^refs/heads/||p' "$gd/rebase-merge/head-name" "$gd/rebase-apply/head-name"; cat "$gd/BISECT_START"; } 2>/dev/null | head -n 1)
  fi
  printf '%s\n' "$b"
}

# the remote branch that holds the branch's pushed commits: its upstream, else origin/<branch>, which a push without
# -u also writes. A new worktree tracks its base until the first push, and the base holds none of them.
pushed_ref() {
  local up b
  # an upstream that is gone prints the literal @{u} and fails
  up=$(git -C "$1" rev-parse -q --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null) || up=
  if [ -n "$up" ] && [ "$up" != "$2" ]; then echo "$up"; return 0; fi
  b=$(branch_of "$1")
  [ -n "$b" ] && git -C "$1" rev-parse -q --verify "refs/remotes/origin/$b" >/dev/null 2>&1 && echo "origin/$b"
  return 0
}

# pushed_counts <repo> <base> <merge base> sets ref and pushed, the remote branch of pushed_ref and the branch's commits
# on it
pushed_counts() {
  local repo=$1 base=$2 mb=$3
  pushed=0 ref=$(pushed_ref "$repo" "$base")
  [ -z "$ref" ] || pushed=$(( $(git -C "$repo" rev-list --count "$mb..HEAD") - $(git -C "$repo" rev-list --count HEAD --not "$ref" "$mb") ))
}

# squash_point <repo> <base> <merge base> sets ref and pushed, as pushed_counts; point, where the squash starts: the
# merge base, else the pushed ref or the newest first-parent merge after it, so that a merge of the base stays a merge;
# why, that point in words; diverged, when the pushed ref is not under HEAD (point is then that ref)
squash_point() {
  local repo=$1 m
  pushed_counts "$@"
  point=$3 why="the base" diverged=
  [ "$pushed" -gt 0 ] || return 0
  if git -C "$repo" merge-base --is-ancestor "$ref" HEAD; then
    point=$(git -C "$repo" rev-parse "$ref") why="on the remote $ref"
    m=$(git -C "$repo" rev-list --first-parent --merges -n 1 "$ref..HEAD")
    [ -z "$m" ] || point=$m why="a merge"
  else point=$ref diverged=1
  fi
}

# branch_counts <repo> <base> <merge base> [<pathspec>...] sets behind, the base's commits that the branch does not
# have; ref and pushed, as pushed_counts; open, the tracked files changed and not committed. A dirty submodule is not
# counted, because a rebase ignores it.
branch_counts() {
  local repo=$1 base=$2 mb=$3; shift 3
  behind=$(git -C "$repo" rev-list --count "HEAD..$base" 2>/dev/null)
  pushed_counts "$repo" "$base" "$mb"
  open=$(git -C "$repo" status --porcelain -uno --ignore-submodules=dirty "$@" 2>/dev/null | grep -c .)
}

# the repos at or below a folder, as paths relative to it (. is the folder itself); never inside a repo, nor in the
# task files, node_modules or worktree(s) folders, which hold other tasks' checkouts
scan_repos() {
  [ -e "$1/.git" ] && echo .
  _scan "$1" "$1" 1
}
_scan() {
  local d
  for d in "$2"/*/; do
    d=${d%/}
    [ -d "$d" ] && [ ! -L "$d" ] || continue
    case "${d##*/}" in "$ctxname"|node_modules|worktree|worktrees) continue ;; esac
    if [ -e "$d/.git" ]; then printf '%s\n' "${d#"$1"/}"
    elif [ "$3" -lt 4 ]; then _scan "$1" "$d" $(($3 + 1))
    fi
  done
}

# a field of task.md's header: "- **Name**: value"
field() { sed -n "s/^[-* ]*\*\*$1\*\*:[[:space:]]*//p" "$2" 2>/dev/null | head -n 1 | sed 's/[[:space:]]*$//; s/^`//; s/`$//'; }

# a line of the task's options file, which holds its settings: "name: value"
option() { sed -n "s/^$1:[[:space:]]*//p" "$2/options" 2>/dev/null | head -n 1 | sed 's/[[:space:]]*$//'; }

# open_rows <ctx>: how many rows of triage.md are decided "fix now" and not marked fixed yet, and how many kept ones have no
# decision; nothing with no triage.md
open_rows() {
  awk '/^## [0-9]/ { cur = ($0 ~ /\(round [0-9]+, (full|delta|outside|finish|proof|(pr|mr) [0-9]+)\)/); next }
       cur && /^\|[ ]*[0-9]+[ ]*\|/ {
         line = $0; gsub(/\\\|/, "\001", line); n = split(line, c, "|")
         if (n < 9) next
         gsub(/^[ \t]+|[ \t]+$/, "", c[7]); gsub(/^[ \t]+|[ \t]+$/, "", c[8])
         if (c[8] == "fix now") f++
         else if (c[8] == "" && c[7] ~ /^(patch|plan|intent|defer)/) u++ }
       END { printf "%d %d", f, u }' "$1/review/triage.md" 2>/dev/null
}

# the newest modification time of a review folder's diffs, 0 with none: a report of the started round is not older
newest_diff() {
  local f t newest=0
  for f in "$1"/*.diff; do t=$(mtime "$f"); [ "$t" -gt "$newest" ] && newest=$t; done
  echo "$newest"
}

# the id of a repo's whole change against its base; it has no context lines, so a squash and a rebase keep it
change_id() {
  local mb
  own_spec "$2"
  mb=$(git -C "$1" merge-base HEAD "${3:-$(default_base "$1")}" 2>/dev/null) || return 1
  git -C "$1" diff-tree -p -U0 --binary --no-renames --no-ext-diff --no-textconv "$mb" HEAD "${own[@]}" 2>/dev/null |
    git patch-id --stable | cut -d' ' -f1
}

# a file's modification time in seconds, and as a date; GNU and BSD stat and date differ
if stat -c %Y / >/dev/null 2>&1; then
  mtime() { stat -c %Y "$1" 2>/dev/null || echo 0; }
  mdate() { date -r "$1" '+%F' 2>/dev/null; }
else
  mtime() { stat -f %m "$1" 2>/dev/null || echo 0; }
  mdate() { date -r "$(stat -f %m "$1" 2>/dev/null)" '+%F' 2>/dev/null; }
fi

# for awk: read_line() finds in questions.md what read() of questions.py finds: number is the question of this line, code
# says if the line is of a code block, and permission[number] if the tab label has this mark. Call it for each line, one
# time, and set fence = number = "" at the start of a file. It makes a blank of each white space in $0, as one_line() of
# questions.py does for the mark of a question. The bytes are UTF-8, so awk needs LC_ALL=C
set_awk='
  function in_code(  mark) {
    gsub(/[\v\f\r\034-\037]|\302[\205\240]|\341\232\200|\342\200[\200-\212\250\251\257]|\342\201\237|\343\200\200/, " ")
    if (match($0, /^[ \t]*(````*|~~~~*)/)) { mark = substr($0, 1, RLENGTH); gsub(/[ \t]/, "", mark) }
    if (fence == "") { fence = mark; return mark != "" }
    if (mark != "" && index(mark, fence) == 1 && $0 !~ /[^ \t`~]/) fence = ""
    return 1
  }
  function option_starts() { return !code && number != "" && /^###[ \t]+[A-Z]\.[ \t]+[^ \t]/ }
  function read_line() {
    code = in_code()
    if (code) return
    if (/^##[ \t]+[0-9]+\.[ \t]+[^ \t]/) { number = $2 + 0; label = ""; in_label = 1; delete permission[number] }
    else if (in_label && !/^>/) label = label " " $0
    if (in_label && label ~ /^[ \t]*`[^`]+`[ \t]+`permission`/) permission[number] = 1
  }
'

# why python3 cannot start here; nothing when it can. The python3 of macOS opens an install window when there are no
# developer tools, and xcode-select -p opens none
no_python() {
  local path
  path=$(type -P python3) || { echo "no python3"; return; }
  case "$OSTYPE $path" in
  darwin*" /usr/bin/python3") xcode-select -p >/dev/null 2>&1 || echo "no developer tools" ;;
  esac
}

# no module of the user's folder, no __pycache__ in the folder of the plugin, and UTF-8 in each locale
python_flags=(-I -B -X utf8)

# python <module> [<word>...]: runs a module that stands beside this file, or says why not and fails
python() {
  local why module=$1; shift
  why=$(no_python)
  if [ -n "$why" ]; then echo "$why"; return 1; fi
  python3 "${python_flags[@]}" "${BASH_SOURCE[0]%/*}/$module" "$@"
}
