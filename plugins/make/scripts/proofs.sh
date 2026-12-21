#!/bin/bash
# The proof runs of a task, newest first, one line each: proofs.sh <ctx>
# A run is a folder of <ctx>/proofs/ named YYYY-MM-DD_HH-MM-SS; a run with no summary.md was interrupted.
# It writes nothing and always exits 0.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/lib.sh"
ctx=${1%/}
case "$ctx" in /*) ;; *) ctx="$PWD/$ctx" ;; esac
ws=${ctx%/*}; ws=${ws%/*}
rel=${ctx#"$ws"/}
n=0
while IFS= read -r run; do
  n=$((n + 1))
  when="${run%_*} $(printf '%s' "${run#*_}" | tr - :)"
  sum="$ctx/proofs/$run/summary.md"
  if [ ! -f "$sum" ]; then
    echo "$when: interrupted, no summary.md — $rel/proofs/$run/"
    continue
  fi
  result=$(field Result "$sum") commit=$(field Commit "$sum")
  echo "$when: ${result:-unknown}, ${commit:-unknown} — $rel/proofs/$run/summary.md"
done < <(for d in "$ctx"/proofs/*/; do [ -d "$d" ] && basename "$d"; done |
  grep -E '^[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{2}-[0-9]{2}-[0-9]{2}$' | sort -r)
[ "$n" -gt 0 ] || echo "proofs: none"
exit 0
