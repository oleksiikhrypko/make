#!/bin/bash
# Prints line ranges compactly, several per call:
#   show.sh <file> <from> <to> [...]             a file as checked out
#   show.sh <repo>@<ref>:<path> <from> <to> ...  a file at a git ref, e.g. ~/code/billing@origin/HEAD:pkg/x.go
range() { awk -v a="$1" -v b="$2" 'NR > b {exit} NR >= a {printf "%d: %s\n", NR, $0}'; }
while [ "$#" -ge 3 ]; do
  f=$1 from=$2 to=$3
  shift 3
  case "$f" in
    *@*:*)
      repo=${f%%@*} rest=${f#*@}
      ref=${rest%%:*} path=${rest#*:}
      echo "== $repo @ $ref : $path $from-$to"
      if out=$(git -C "$repo" show "$ref:$path" 2>&1); then printf '%s\n' "$out" | range "$from" "$to"
      else printf '%s\n' "$out" | head -n 1; fi ;;
    *)
      echo "== $f $from-$to"
      if [ -f "$f" ]; then range "$from" "$to" < "$f"; else echo "not found"; fi ;;
  esac
done
[ "$#" -eq 0 ] || echo "show.sh: give each range as <file> <from> <to>"
exit 0
