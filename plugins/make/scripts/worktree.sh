#!/bin/bash
# A task's worktree outside the project folder, with the project's setup next to it:
#   worktree.sh plan launch=<dir> repo=<dir> task=<id> [branch=<name>] [base=<ref>] [root=<dir>] [dest=<dir>]
#   worktree.sh create main=<dir> worktree=<dir> branch=<name> base=<ref>
#   worktree.sh setup root=<dir> feature=<dir> [main=<dir>]
#   worktree.sh env main=<dir> worktree=<dir> [root=<dir>]
# The layout is <dest>/<project>/<task>/<repo>: <task> is the feature folder, where a task's repos stand side by
# side with its context/; <project> is the name of the project folder (root); <dest> is a "worktree" folder next to
# the project folder unless dest= names another one. plan creates nothing: it prints where things would go and every
# reason to stop or ask. Nothing here overwrites: setup and env copy only what is missing.
mode=$1
[ "$#" -gt 0 ] && shift
launch= repo= task= branch= base= root= dest= main= worktree= feature=
for a in "$@"; do
  case "$a" in
    launch=*|repo=*|task=*|branch=*|base=*|root=*|dest=*|main=*|worktree=*|feature=*) k=${a%%=*}; v=${a#*=}; v=${v%/}; eval "$k=\$v" ;;
    *) echo "worktree.sh: not key=value: $a"; exit 1 ;;
  esac
done
tilde() { case "$1" in "~") printf '%s\n' "$HOME" ;; "~/"*) printf '%s\n' "$HOME/${1#??}" ;; *) printf '%s\n' "$1" ;; esac; }
is_home() { case "${1%/}" in ""|/|"$HOME") return 0 ;; esac; return 1; }
has_setup() { [ -d "$1/.claude" ] || [ -f "$1/CLAUDE.md" ] || [ -f "$1/AGENTS.md" ]; }

case "$mode" in
plan)
  [ -n "$launch" ] && [ -n "$repo" ] && [ -n "$task" ] || { echo "usage: worktree.sh plan launch=<dir> repo=<dir> task=<id> [branch=] [base=] [root=] [dest=]"; exit 1; }
  branch=${branch:-$task}
  gcd=$(git -C "$repo" rev-parse --path-format=absolute --git-common-dir 2>/dev/null) || { echo "STOP: not a git repo: $repo"; exit 0; }
  # a submodule's git dir is <umbrella>/.git/modules/<name>; core.worktree names its checkout
  cw=$(git --git-dir="$gcd" config core.worktree)
  if [ -n "$cw" ]; then main=$(cd "$gcd" && cd "$cw" && pwd -P); else main=$(dirname "$gcd"); fi
  case "$main/" in
    */worktree/*|*/worktrees/*) echo "STOP: $main is a checkout inside a worktree folder, not a main checkout (a submodule: use its checkout in the umbrella's main checkout)" ;;
  esac
  name=$(basename "$main")
  if [ -n "$root" ]; then root=$(tilde "$root")
  else
    # the launch folder is the project folder when it holds the repo, or is it, and is a plain folder or the top
    # of a repo; else the folder the main checkout stands in
    lp=$(cd "$launch" 2>/dev/null && pwd -P)
    lt=$(git -C "$launch" rev-parse --show-toplevel 2>/dev/null)
    if [ -n "$lp" ] && { [ -z "$lt" ] || [ "$lt" = "$lp" ]; }; then
      case "$main/" in "$lp"/*) root=$lp ;; esac
    fi
    [ -n "$root" ] || root=$(dirname "$main")
    up=$(dirname "$root")
    if ! has_setup "$root" && ! is_home "$up" && has_setup "$up"; then
      echo "ASK: ROOT CANDIDATE: $up has .claude/, CLAUDE.md or AGENTS.md and $root has none; rerun with root=<the project folder>"
    fi
  fi
  if is_home "$root"; then echo "ASK: NO PROJECT FOLDER: it would be $root; rerun with root=<the project folder>, or go on without the setup"; fi
  top=$(git -C "$root" rev-parse --show-toplevel 2>/dev/null)
  [ -z "$top" ] || [ "$top" = "$(cd "$root" && pwd -P)" ] || echo "ASK: NO PROJECT FOLDER: $root is inside the git repo $top"
  case "$dest" in ""|auto|'${'*) dest="$(dirname "$root")/worktree" ;; *) dest=$(tilde "$dest") ;; esac
  feature="$dest/$(basename "$root")/$task"
  printf 'main=%s\nrepo=%s\nroot=%s\nfeature=%s\nworktree=%s\nbranch=%s\n' "$main" "$name" "$root" "$feature" "$feature/$name" "$branch"
  echo "base=${base:-$(git -C "$main" symbolic-ref -q --short refs/remotes/origin/HEAD || echo origin/main)}"
  for f in .claude CLAUDE.md AGENTS.md; do
    if [ -e "$root/$f" ]; then echo "root/$f: yes"; else echo "root/$f: no"; fi
  done
  echo "env files: project folder $(find "$root" -maxdepth 1 \( -name .env -o -name '.env.*' \) 2>/dev/null | wc -l | tr -d ' '), main checkout $(find "$main" -maxdepth 1 \( -name .env -o -name '.env.*' \) 2>/dev/null | wc -l | tr -d ' ')"
  if git -C "$main" show-ref --verify --quiet "refs/heads/$branch"; then echo "STOP: branch $branch exists in $name"; fi
  if [ -e "$feature/$name" ]; then echo "STOP: $feature/$name exists"; fi
  if [ -d "$feature" ]; then echo "feature folder exists: $(ls "$feature" | paste -sd' ' -)"; fi
  ;;
create)
  [ -n "$main" ] && [ -n "$worktree" ] && [ -n "$branch" ] && [ -n "$base" ] || { echo "usage: worktree.sh create main=<dir> worktree=<dir> branch=<name> base=<ref>"; exit 1; }
  [ ! -e "$worktree" ] || { echo "STOP: $worktree exists"; exit 0; }
  case "$base" in origin/*) git -C "$main" fetch origin "${base#origin/}" ||
    { echo "FETCH FAILED: local $base is from $(git -C "$main" log -1 --no-show-signature --format=%cd --date=short "$base" 2>/dev/null)"; exit 0; } ;; esac
  git -C "$main" worktree add -b "$branch" "$worktree" "$base" || { echo "WORKTREE FAILED"; exit 0; }
  subs=$(git -C "$worktree" config -f .gitmodules --get-regexp '\.path$' 2>/dev/null | sed 's/^submodule\..*\.path //' | paste -sd' ' -)
  [ -z "$subs" ] || echo "SUBMODULES: $subs"
  git -C "$worktree" -c color.status=false status -sb | head -n 3
  ;;
setup)
  [ -n "$root" ] && [ -n "$feature" ] || { echo "usage: worktree.sh setup root=<dir> feature=<dir> [main=<dir>]"; exit 1; }
  if is_home "$root"; then echo "STOP: $root is not a project folder"; exit 0; fi
  [ -d "$feature" ] || { echo "STOP: no feature folder $feature"; exit 0; }
  [ "$(cd "$root" && pwd -P)" != "$(cd "$feature" && pwd -P)" ] || { echo "STOP: the feature folder is the project folder"; exit 0; }
  for p in .claude CLAUDE.md AGENTS.md; do
    if [ ! -e "$root/$p" ]; then echo "none    $p (not in the project folder)"; continue; fi
    # in a project folder that is a repo, Claude Code keeps its own worktrees in .claude/worktrees
    find "$root/$p" -path "$root/.claude/worktrees" -prune -o \( -type f -o -type l \) ! -name .DS_Store -print | while IFS= read -r src; do
      f=${src#"$root"/}
      if [ -e "$feature/$f" ] || [ -L "$feature/$f" ]; then echo "kept    $f"
      else mkdir -p "$(dirname "$feature/$f")" && cp -RP "$src" "$feature/$f" && echo "copied  $f"
      fi
    done
  done | awk '{ c[$1]++; if ($1 == "none" || n[$1]++ < 6) print } END { for (k in c) if (k != "none" && c[k] > 6) printf "%-7s %d more\n", k, c[k] - 6 }'
  # the project folder's own .env files stand next to the repos, as there; a project folder that is the repo itself
  # (main=) gets them through env
  [ -z "$main" ] || [ "$(cd "$root" && pwd -P)" != "$(cd "$main" 2>/dev/null && pwd -P)" ] || exit 0
  find "$root" -maxdepth 1 \( -name .env -o -name '.env.*' \) \( -type f -o -type l \) | while IFS= read -r src; do
    f=${src##*/}
    if [ -e "$feature/$f" ] || [ -L "$feature/$f" ]; then echo "kept    $f"
    else cp -p "$src" "$feature/$f" && echo "copied  $f"
    fi
  done
  ;;
env)
  [ -n "$main" ] && [ -n "$worktree" ] || { echo "usage: worktree.sh env main=<dir> worktree=<dir> [root=<dir>]"; exit 1; }
  if is_home "$root"; then root=; fi
  # the main checkout's go into the worktree; the project folder's .env stands in when the main checkout has none
  { find "$main" -maxdepth 1 \( -name .env -o -name '.env.*' \) \( -type f -o -type l \)
    if [ -n "$root" ] && [ -f "$root/.env" ] && [ ! -e "$main/.env" ]; then echo "$root/.env"; fi
  } | while IFS= read -r src; do
    f=${src##*/}
    if [ -e "$worktree/$f" ] || [ -L "$worktree/$f" ]; then echo "kept    $f"; continue; fi
    cp -p "$src" "$worktree/$f" && echo "copied  $f (from $src)"
    git -C "$worktree" check-ignore -q "$f" || echo "UNIGNORED: $f is not in this branch's .gitignore"
  done
  ;;
*) sed -n '2,6p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
exit 0
