#!/bin/bash
# How fresh each repo's view of its remote is: staleness.sh <repo or folder>... (folders are searched for repos).
# FETCH_HEAD's date is the last fetch attempt, failed ones included; the newest origin commit shows what the remote view holds.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/lib.sh"
fetched() { gd=$(git -C "$1" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)
  if [ -f "$gd/FETCH_HEAD" ]; then mdate "$gd/FETCH_HEAD"; else echo never; fi; }
# worktree(s) folders hold other tasks' checkouts, not the ones whose freshness matters; a folder that is itself a
# repo (an umbrella) can hold more repos
for p in "$@"; do
  p=${p%/}
  if [ -e "$p/.git" ]; then printf '%s\n' "$p"; fi
  find "$p" -mindepth 2 -maxdepth 5 \( -path "$p/.git/*" -o -path "$p/worktree/*" -o -path "$p/worktrees/*" -o -path "$p/$ctxname/*" -o -name node_modules \) -prune -o -name .git -print 2>/dev/null | sed 's|/\.git$||'
done | sort -u | while IFS= read -r r; do
  url=$(git -C "$r" remote get-url origin 2>/dev/null)
  case "$url" in
    "") origin="no origin" ;;
    /*|file:*) src=${url#file://}; origin="LOCAL $src (its last fetch $(fetched "$src"))" ;;
    *) origin=remote ;;
  esac
  behind=$(git -C "$r" rev-list --count HEAD..origin/HEAD 2>/dev/null || echo '?')
  newest=$(git -C "$r" for-each-ref --sort=-committerdate --count=1 --format='%(committerdate:short)' refs/remotes/origin 2>/dev/null)
  echo "${r#"$HOME"/}: HEAD $(git -C "$r" log -1 --no-show-signature --format='%h %cs' 2>/dev/null), $behind behind origin/HEAD, newest origin commit ${newest:-none}, last fetch attempt $(fetched "$r"), origin $origin"
done
exit 0
