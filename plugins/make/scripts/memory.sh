#!/bin/bash
# The memory index of each folder, and of a linked worktree's main checkout too: memory.sh <folder>...
# Claude Code names a project's folder in ~/.claude/projects after its path, each character other than a letter, a
# digit or - changed to -; the rule is read from the folder names, no doc states it.
for p in "$@"; do
  [ -n "$p" ] || continue
  p=$(cd "$p" 2>/dev/null && pwd) || continue
  printf '%s\n' "$p"
  { read -r gd; read -r common; } < <(git -C "$p" rev-parse --path-format=absolute --git-dir --git-common-dir 2>/dev/null)
  if [ -n "$common" ] && [ "$gd" != "$common" ] && [ "${common%/.git}" != "$common" ]; then printf '%s\n' "${common%/.git}"; fi
done | while IFS= read -r d; do
  index="$HOME/.claude/projects/$(printf '%s' "$d" | tr -c 'A-Za-z0-9-' '-')/memory/MEMORY.md"
  if [ -f "$index" ]; then echo "memory: $index"; fi
done | awk '!seen[$0]++'
exit 0
