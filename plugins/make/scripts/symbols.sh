#!/bin/bash
# Where the names a diff declares or changes are used, so a reviewer starts from one map and not from a grep per name:
#   symbols.sh <unified diff> <workspace> <the diff's repo> [<other repo>...]
# Names come from changed declaration lines (func, type, class, def, const ...) and from the declaration that encloses
# a changed line, when the hunk shows it. A changed field, tag or string is not among them, nor is a name shorter
# than 4 letters. Hits are whole-word matches in tracked and new files, paths relative to the workspace;
# * marks a file the diff changes.
diff=$1 feature=${2%/} own=${3%/}
[ -f "$diff" ] && [ -d "$feature" ] && [ -d "$own" ] || { echo "usage: symbols.sh <diff> <workspace> <the diff's repo> [<other repo>...]"; exit 0; }
shift 2
tmp=$(mktemp -d "${TMPDIR:-/tmp}/mw-sym.XXXXXX") || exit 0
trap 'rm -rf "$tmp"' EXIT
max=40

awk '
  BEGIN {
    n = split("main init test tests self this super true false null none undefined string error bool int64 float64 " \
      "interface struct func function return range select switch case default const type class else catch while " \
      "describe expect beforeEach afterEach setup teardown String Error Close Read Write", w, " ")
    for (i = 1; i <= n; i++) stop[w[i]] = 1
  }
  function ident(s) { return match(s, /^[A-Za-z_$][A-Za-z0-9_$]*/) ? substr(s, RSTART, RLENGTH) : "" }
  function add(name) {
    if (length(name) < 4 || (name in stop)) return
    if (!(name in seen)) { seen[name] = 1; order[++N] = name; where[name] = file }
    else if (index(", " where[name] ",", ", " file ",") == 0) where[name] = where[name] ", " file
  }
  # how: "changed" line, hunk "header", or unchanged "context" line (there a const counts only as a function value)
  function declname(s, how,   t, name) {
    t = s; sub(/^[ \t]+/, "", t)
    while (sub(/^(export|default|public|private|protected|static|async|abstract|override|readonly)[ \t]+/, "", t)) ;
    if (t ~ /^func[ \t(]/) {
      sub(/^func[ \t]*/, "", t)
      if (t ~ /^\(/) sub(/^\([^)]*\)[ \t]*/, "", t)
      return ident(t)
    }
    if (t ~ /^(type|class|interface|enum|struct|def|function|message|service|rpc)[ \t*]/) {
      sub(/^[a-z]+[ \t*]+/, "", t); return ident(t)
    }
    if (t ~ /^(const|let|var)[ \t]+[A-Za-z_$]/) {
      if (how == "context" && t !~ /=>|function/) return ""
      sub(/^[a-z]+[ \t]+/, "", t); name = ident(t)
      return (substr(t, length(name) + 1) ~ /^[ \t]*[=:]/) ? name : ""
    }
    # a method line only where git itself took it for the enclosing function
    if (how == "header") { name = ident(t); if (name != "" && substr(t, length(name) + 1, 1) == "(") return name }
    return ""
  }
  /^diff --git / { file = ""; enclosing = ""; next }
  /^--- / { if ($0 !~ /^--- \/dev\/null/) { file = $0; sub(/^--- (a\/)?/, "", file) } next }
  /^\+\+\+ / { if ($0 !~ /^\+\+\+ \/dev\/null/) { file = $0; sub(/^\+\+\+ (b\/)?/, "", file) } if (file != "") changed[file] = 1; next }
  /^@@ / { ctx = $0; sub(/^@@ [^@]*@@ ?/, "", ctx); enclosing = (ctx != "") ? declname(ctx, "header") : ""; next }
  /^ / { name = declname(substr($0, 2), "context"); if (name != "") enclosing = name; next }
  /^[+-]/ {
    if (enclosing != "") add(enclosing)
    name = declname(substr($0, 2), "changed"); if (name != "") add(name)
  }
  END {
    for (i = 1; i <= N; i++) printf "N\t%s\t%s\n", order[i], where[order[i]]
    for (f in changed) printf "C\t%s\n", f
  }' "$diff" > "$tmp/names"

total=$(grep -c '^N' "$tmp/names")
if [ "$total" = 0 ]; then echo "no declared or changed names found in the diff"; exit 0; fi
args=()
while IFS="$(printf '\t')" read -r kind name _; do
  [ "$kind" = N ] && [ "${#args[@]}" -lt $((max * 2)) ] && args+=(-e "$name")
done < "$tmp/names"

for repo in "$@"; do
  repo=${repo%/}
  rel=${repo#"$feature"}; rel=${rel#/}
  # the workspace itself: the task files (the review files among them) are not the task's code
  if [ -z "$rel" ]; then spec=(-- . ':!context'); else spec=(-- .); fi
  git -C "$repo" grep --untracked -InwF "${args[@]}" "${spec[@]}" 2>/dev/null | sed "s|^|${rel:+$rel/}|"
done > "$tmp/hits"
ownrel=${own#"$feature"}; ownrel=${ownrel#/}

awk -F'\t' -v max="$max" -v ownrel="${ownrel:+$ownrel/}" '
  function group(name, kind,   out, i, f, shownf, k, nl, list) {
    if (cnt[name, kind] == 0) return
    out = ""; shownf = 0
    for (i = 1; i <= nfile[name, kind]; i++) {
      f = files[name, kind, i]
      if (shownf == 6) { out = out " ..."; break }
      shownf++
      list = lines[name, kind, f]; nl = split(list, k, ",")
      if (nl > 6) list = k[1] "," k[2] "," k[3] "," k[4] "," k[5] "," k[6] ",+" (nl - 6)
      out = out " " f ((f in changedfull) ? "*" : "") ":" list
    }
    printf "  %s (%d in %d files):%s\n", kind, cnt[name, kind], nfile[name, kind], out
  }
  FILENAME == ARGV[1] {
    if ($1 == "N" && ++ns <= max) { sym[ns] = $2; decl[$2] = $3 }
    else if ($1 == "N") dropped = dropped (dropped == "" ? "" : ", ") $2
    else if ($1 == "C") changedfull[ownrel $2] = 1
    next
  }
  {
    line = $0
    i = index(line, ":"); path = substr(line, 1, i - 1); rest = substr(line, i + 1)
    j = index(rest, ":"); num = substr(rest, 1, j - 1); text = substr(rest, j + 1)
    kind = (path ~ /(_test\.go|_test\.py|\.test\.[jt]sx?|\.spec\.[jt]sx?)$/ || path ~ /(^|\/)(tests?|__tests__|testdata)\// || path ~ /(^|\/)test_[^\/]*\.py$/) ? "tests" : "other"
    for (s = 1; s <= ns && s <= max; s++) {
      name = sym[s]
      if (index(text, name) == 0) continue
      if (text !~ ("(^|[^A-Za-z0-9_$])" name "([^A-Za-z0-9_$]|$)")) continue
      cnt[name, kind]++
      if (!((name, kind, path) in lines)) { files[name, kind, ++nfile[name, kind]] = path; lines[name, kind, path] = num }
      else lines[name, kind, path] = lines[name, kind, path] "," num
    }
  }
  END {
    print "# Where the names this diff declares or changes appear (whole words, tracked and new files; * = a file the diff changes)."
    print "# A script made this map: a field, a tag, a string, a name under 4 letters or one it does not list is yours to search."
    if (ns > max) ns = max
    for (s = 1; s <= ns; s++) {
      name = sym[s]
      printf "## %s  (changed in %s%s)\n", name, ownrel, decl[name]
      if (cnt[name, "tests"] + cnt[name, "other"] == 0) print "  no use found"
      group(name, "tests"); group(name, "other")
    }
    if (dropped != "") printf "# not listed, over the limit of %d names: %s\n", max, dropped
  }' "$tmp/names" "$tmp/hits"
exit 0
