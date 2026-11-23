#!/bin/bash
# Shared by the task scripts; sourced, not run.
ctxname=context
# a diff that a script writes or parses keeps git's own format, whatever the user's config sets for color, an
# external diff tool, textconv or the a/ and b/ prefixes
plain_diff=(--no-color --no-ext-diff --no-textconv --src-prefix=a/ --dst-prefix=b/)

# the name a repo's files get in review/: ROOT for the workspace itself, else its path with / as _
rname() { if [ "$1" = . ]; then echo ROOT; else printf '%s' "$1" | tr / _; fi; }

# sets own: the pathspec that keeps the task files out when the workspace itself is the repo (.)
own_spec() { if [ "$1" = . ]; then own=(-- . ":!$ctxname"); else own=(); fi; }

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

# a line of the task's options file, which turns auto mode on: "name: value"
option() { sed -n "s/^$1:[[:space:]]*//p" "$2/options" 2>/dev/null | head -n 1 | sed 's/[[:space:]]*$//'; }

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
