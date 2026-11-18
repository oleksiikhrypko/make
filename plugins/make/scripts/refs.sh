#!/bin/bash
# Prints the code lines that markdown files cite, so one call replaces a checker's line-by-line reads:
#   refs.sh <workspace> <file.md>...
# A citation is path:line or path:from-to; a following ":line" in the same line of text means the same file; a bare
# file name stands for the one cited path, or the one tracked file of the folder's repos, that ends with it. As the
# text of a markdown link, [x.go:12](../repo/pkg/x.go#L12), it means the file the link names, relative to the document.
# A single cited line prints with two lines around it, marked ">".
feature=${1%/}
[ "$#" -gt 0 ] && shift
[ -d "$feature" ] && [ "$#" -gt 0 ] || { echo "usage: refs.sh <workspace> <file.md>..."; exit 0; }
tmp=$(mktemp -d "${TMPDIR:-/tmp}/mw-refs.XXXXXX") || exit 0
trap 'rm -rf "$tmp"' EXIT

for f in "$@"; do
  [ -f "$f" ] || { echo "not found: $f"; continue; }
  awk -v doc="${f##*/}" -v dir="$(cd "$(dirname "$f")" 2>/dev/null && pwd)" -v feature="$feature" '
    function norm(p,    n, a, i, k, o) {
      n = split(p, a, "/"); k = 0
      for (i = 1; i <= n; i++) {
        if (a[i] == "." || (a[i] == "" && i > 1)) continue
        if (a[i] == ".." && k > 0 && o[k] != "..") { k--; continue }
        o[++k] = a[i]
      }
      p = ""
      for (i = 1; i <= k; i++) p = p (i > 1 ? "/" : "") o[i]
      return p
    }
    { s = $0; last = ""
      while (match(s, /([A-Za-z0-9_.~\/@+-]*[A-Za-z0-9_]\.[A-Za-z][A-Za-z0-9]*)?:[0-9]+(-[0-9]+)?/)) {
        tok = substr(s, RSTART, RLENGTH)
        before = (RSTART > 1) ? substr(s, RSTART - 1, 1) : ""
        s = substr(s, RSTART + RLENGTH)
        i = index(tok, ":"); path = substr(tok, 1, i - 1); rng = substr(tok, i + 1)
        target = ""
        if (match(s, /^\]\([^)# ]+/)) target = substr(s, 3, RLENGTH - 2)
        if (target != "" && target !~ /^[A-Za-z][A-Za-z0-9+.-]*:/) {
          path = (target ~ /^\//) ? target : norm(dir "/" target)
          if (index(path, feature "/") == 1) path = substr(path, length(feature) + 2)
          last = path
        } else if (path == "") {
          # a clock time or a port, not a line of the file named before
          if (last == "" || before ~ /[A-Za-z0-9_]/) continue
          path = last
        } else if (path ~ /^\/\// || (path !~ /\// && path ~ /\.(com|net|org|io|dev|local)$/)) continue
        else last = path
        j = index(rng, "-")
        from = (j ? substr(rng, 1, j - 1) : rng) + 0; to = (j ? substr(rng, j + 1) : rng) + 0
        if (from < 1 || to < from) continue
        printf "%s\t%d\t%d\t%s:%d\n", path, from, to, doc, NR
      } }' "$f"
done > "$tmp/refs"

repos=$( { [ -e "$feature/.git" ] && echo "$feature"
  find "$feature" -mindepth 2 -maxdepth 4 -name .git -not -path '*/node_modules/*' 2>/dev/null | sed 's|/\.git$||'; } | head -n 12)
cut -f1 "$tmp/refs" | sort -u > "$tmp/paths"
while IFS= read -r p; do
  case "$p" in
    /*) r=$p ;;
    "~/"*) r="$HOME/${p#??}" ;;
    *) r="$feature/$p" ;;
  esac
  if [ -f "$r" ]; then printf '%s\t%s\n' "$p" "$r"; continue; fi
  # bash 3.2 misparses an unparenthesized case pattern inside $( )
  hits=$(while IFS= read -r q; do
      case "$q" in ("$p") ;; (*/"$p") [ -f "$feature/$q" ] && echo "$feature/$q" ;; esac
    done < "$tmp/paths" | sort -u)
  [ -n "$hits" ] || hits=$(printf '%s\n' "$repos" | while IFS= read -r g; do
      [ -n "$g" ] && git -C "$g" --literal-pathspecs ls-files -- "$p" 2>/dev/null | sed "s|^|$g/|"
      [ -n "$g" ] && git -C "$g" ls-files -- "*/$p" 2>/dev/null | sed "s|^|$g/|"
    done | sort -u)
  n=$(printf '%s' "$hits" | grep -c .)
  if [ "$n" = 1 ]; then printf '%s\t%s\n' "$p" "$hits"
  elif [ "$n" = 0 ]; then printf '%s\t!MISSING\n' "$p"
  else printf '%s\t!AMBIGUOUS, one of: %s\n' "$p" "$(printf '%s\n' "$hits" | sed "s|^$feature/||" | head -n 4 | paste -sd, - | sed 's/,/, /g')"
  fi
done < "$tmp/paths" > "$tmp/map"

awk -F'\t' '
  FNR == NR { map[$1] = $2; next }
  { total++; p = $1; r = map[p]
    if (r ~ /^!/) { if (!(p in bad)) border[++nb] = p; bad[p] = substr(r, 2); badat[p] = badat[p] (badat[p] == "" ? "" : ", ") $4; next }
    from = $2 + 0; to = $3 + 0
    a = from; b = to
    if (from == to) { a = (from > 2) ? from - 2 : 1; b = to + 2; cited[r, from] = 1 }
    if (b - a > 79) { b = a + 79; cutoff[r, a] = to }
    if (!(r in nf)) { files[++F] = r; shown[r] = p }
    k = ++nf[r]; A[r, k] = a; B[r, k] = b; W[r, k] = $4 }
  END {
    for (f = 1; f <= F; f++) {
      r = files[f]; n = nf[r]
      for (i = 2; i <= n; i++) {
        a = A[r, i]; b = B[r, i]; w = W[r, i]
        for (j = i - 1; j >= 1 && A[r, j] > a; j--) { A[r, j + 1] = A[r, j]; B[r, j + 1] = B[r, j]; W[r, j + 1] = W[r, j] }
        A[r, j + 1] = a; B[r, j + 1] = b; W[r, j + 1] = w
      }
      lines = 0; split("", L)
      while ((getline line < r) > 0) L[++lines] = line
      close(r)
      i = 1
      while (i <= n) {
        a = A[r, i]; b = B[r, i]; at = W[r, i]; more = 0; i++
        while (i <= n && A[r, i] <= b + 1) {
          if (B[r, i] > b) b = B[r, i]
          if (index(at, W[r, i]) == 0) { if (split(at, tmpa, ", ") < 4) at = at ", " W[r, i]; else more++ }
          i++
        }
        printf "== %s %d-%d  cited at %s%s\n", shown[r], a, b, at, (more ? " and " more " more" : "")
        if (a > lines) { printf "   PAST END: the file has %d lines\n", lines; continue }
        for (l = a; l <= b && l <= lines; l++) printf "%s%d: %s\n", (((r, l) in cited) ? ">" : " "), l, L[l]
        if ((r, a) in cutoff) printf "   ... cut: cited to line %d\n", cutoff[r, a]
      }
    }
    for (i = 1; i <= nb; i++) printf "== %s  %s  cited at %s\n", border[i], bad[border[i]], badat[border[i]]
    printf "refs.sh: %d citations in %d files, %d paths not resolved\n", total, F, nb
  }' "$tmp/map" "$tmp/refs"
exit 0
