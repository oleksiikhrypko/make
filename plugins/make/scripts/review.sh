#!/bin/bash
# A review round's material in <ctx>/review/, and the rows of its triage.md:
#   review.sh round <workspace> <ctx> <auto|full> <base|-> <repo>...   diffs, the commits to review, known findings
#   review.sh pending <workspace> <ctx> <base|-> <repo>...             what no finished round has reviewed (the State block)
#   review.sh signs <workspace> <ctx> <base|-> <repo>...               the commits with a sign of a rollout that no finished
#                                                                      round reviewed and that no ended finish reported
#   review.sh unread <workspace> <ctx> <base|-> <repo>...              the code that no finished round reviewed, one line per
#                                                                      commit or file; a started round does not count
#   review.sh refresh <workspace> <ctx> <base|-> <repo>...             only <repo>.diff and .untracked, as the code is now
#   review.sh outside <workspace> <ctx> <base|-> <repo>...             the exact change for the outside review, which starts
#                                                                      or goes on; known findings
#   review.sh traces <workspace> <ctx> <base|-> <repo>...              what changed in the repos since that start
#   review.sh done <ctx> [outside]                                     the round's triage is written, or the outside review's
#   review.sh rollout <ctx> [ask]                                      the kind of the started round; is the rollout reviewer
#                                                                      due in it, and is its report there; ask: the user's
#                                                                      words start it, also when the round starts again
#   review.sh rows <ctx>                                               triage.md's open rows, one line each
#   review.sh rows <ctx> r<round> <#>... [r<round> <#>...]             those rows whole
#   review.sh decide <ctx> <decision> r<round> <#>... [...]            sets the decision cell of those rows
#   review.sh fixcell <ctx> <fix> r<round> <#>... [...]                sets their fix cell (another option was chosen)
#   review.sh advice <ctx>                                             fix or stop, for the open rows of the later rounds (each
#                                                                      review after the first one, and outside) that have no
#                                                                      decision: line; no such row: no output. A defer row
#                                                                      brings no fix: a high or medium one is only named
#   review.sh settle <ctx> <fix|stop>                                  decides those rows, and writes the decision: line under
#                                                                      the heading of their rounds and of the newest later
#                                                                      round. fix: patch and plan get fix now, a low or
#                                                                      unproven defer gets later, and it names the others.
#                                                                      stop: a missing test gets fix now, each other row
#                                                                      later, with its line in deferred.md. With no such
#                                                                      row it says so, and fix names the rows that an
#                                                                      earlier stop of the newest later round put off
#   review.sh low <ctx>                                                the low rows of the first review with no decision: patch and
#                                                                      plan get fix now, defer gets later. A later round with
#                                                                      only low findings and missing tests: settle stop; with
#                                                                      others: its advice. Logs the note of each row that it sets
#   review.sh history <ctx> <place|-> r<round> <#>... [...]            the other findings on the functions that those rows'
#                                                                      place cells name (-), or that <place> names, and
#                                                                      the number of patches of each function; names the
#                                                                      findings on the same files that it cannot match
# <ctx> is the task's folder, <workspace>/context/<task>. <repo> is a repo: line's path (. is the workspace itself);
# <base> only when the task branched from another ref than origin/HEAD.
#
# round, refresh and outside fetch each repo's base branch first, that branch alone: a branch that took the base in
# on the remote (a merge or a rebase there, pulled without the base) would else show the base's commits as its own.
# A round also says when the base is ahead of the branch; the step reports that line, and finish takes in the base.
#
# Each round reads the whole change. <repo>.delta.diff also shows a later round the new commits one by one: the task's
# own commits on the branch's first-parent line since the base that no finished round has reviewed. What a merge brings
# in is not among them, only what the merge commit itself changed by hand (git show --remerge-diff, git 2.36 or newer;
# a merge that git cannot show that way is not known to be clean and stays to review).
# <repo>.reviewed lists what the finished rounds reviewed, one line each, "<kind> <id> <other id> r<round> <text>":
#   c <commit> <patch id> r<round> <subject>   a commit; its patch id has no context lines, so it outlives a rebase
#   w <patch id> <commit> r<round> ...         the whole change at the end of a round, and the HEAD that the round read
#   w <code id> <commit> r<round> ...          the same without its test files: a squash of it has this id, also with
#                                              later commits that change only tests. A round with no code has no such line
#   u <blob> <committed blob> r<round> <path>  a file changed and not committed, as the round saw it, and the committed
#                                              version it was a change of
#   b <ref> - - -                              the base the user named
# rollout.next is the started round's decision about the rollout reviewer, one line. rollout.done is that line of the
# last finished round that had this reviewer; with no such file, no finished round had it. rollout.ask is the
# user's request for this reviewer, until a round that had it is finished: what the first answer to the request said
# that the reviewer reads, "the new commits" or "the whole change".
# breaks.ask is the user's request that the reviewer of missing tests breaks a copy of the code. The review step writes
# it, a new start of the round keeps it, and the end of the round deletes it. "step.sh skip" of the review deletes it too,
# but not while an agent works on the round.
# round.next is the kind of the started round: full, or delta for a round of an earlier version, which read only the new
# commits.
# <repo>.reviewed.next is the started round's own list, so a round that dies before its triage reviews the same
# commits again. A commit or file that changes only tests waits for the next round and does not make review stale.
# A commit that a rebase brought onto a new base with a conflict in its code is not reviewed, whatever its id: the
# conflict was resolved by hand. git merge-tree finds it (git 2.38 or newer; a commit that git cannot judge that way
# stays to review).
# Nothing here changes the index, HEAD or the working tree: a round reads uncommitted work through tree objects
# written with a temporary index. The fetch moves only the base's remote-tracking ref.
#
# outside.next is the state of the repos at the start of the outside review, one line each, tab-separated:
# "round <n>", then "head <repo> <branch> <HEAD>" and "file <repo> <blob> <blob in HEAD> <path>" for a file that is
# not committed.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/lib.sh"
mode=$1
[ "$#" -gt 0 ] && shift
tests='(_test\.go|_test\.py|\.test\.[jt]sx?|\.spec\.[jt]sx?)$|(^|/)(tests?|__tests__|testdata)/|(^|/)test_[^/]*\.py$'
# files that give the rollout reviewer nothing to read; a file that this list does not know counts as code
no_code="$tests"'|(^|/)conftest\.py$|(^|/)(fixtures|mocks?|e2e)/|\.(md|rst|adoc|png|jpe?g|gif|svg|webp|ico|pdf)$|(^|/)docs?/.*\.(txt|html)$|(^|/)(README|LICENSE|NOTICE|CHANGELOG)(\.txt)?$|(^|/)(__)?generated(__)?/|[._]generated\.|\.pb\.go$|_pb2(_grpc)?\.pyi?$|(^|/)(go\.sum|[^/]*[.-]lock(\.json|\.ya?ml)?)$'

# the signs of a rollout in the added and removed lines and the paths of these diffs, "<sign> (<first file>), ..."; a
# conflict marker of a merge holds the subject of a commit, so it is no sign; the system awk has no \b and no (?i)
rollout_signs() {
  NO_CODE="$no_code" LC_ALL=C awk '
    function sign(s) { if (!(s in seen)) { seen[s] = 1; list = list (list == "" ? "" : ", ") s " (" file ")" } }
    /^diff --git / {
      file = $0; sub(/^.* b\//, "", file); code = file !~ ENVIRON["NO_CODE"]
      if (!code) next
      moves = file ~ /(^|\/)(migrations?|db\/migrate|alembic\/versions)\//
      if (moves) sign("migration")
      else if (file ~ /\.sql$|(^|\/)schema\.(prisma|rb)$/) sign("data schema")
      if (file ~ /(^|\/)(schedules?|cron(jobs?)?)\//) sign("background job")
      if (file ~ /(^|\/)(\.env[^\/]*|values[^\/]*\.ya?ml|docker-compose[^\/]*\.ya?ml|config\.(ya?ml|toml|json)|settings\.py)$|\.tf(vars)?$|(^|\/)(helm|deploy|charts?|infrastructure)\/.*\.(ya?ml|json)$/) sign("setting")
      if (file ~ /\.proto$|\.graphqls?$|(openapi|swagger)[^\/]*\.(ya?ml|json)$|\.schema\.json$|(^|\/)contracts?\/.*\.(json|ya?ml)$/) sign("API contract")
      next
    }
    !code || !/^[-+]/ || /^(\+\+\+|---) / || /^-(<<<<<<<|>>>>>>>)/ { next }
    !moves && /(CREATE|ALTER|DROP) (UNIQUE )?(TABLE|INDEX|TYPE)([^A-Za-z0-9_]|$)/ { sign("data schema") }
    /ScheduleConfig\(|schedule_id=|crontab\(|(^|[^A-Za-z0-9_])cron([^A-Za-z0-9_]|$)|CronJob|periodic_task|shared_task|@app\.task|@workflow\.defn|@activity\.defn|time\.NewTicker|asyncio\.create_task\(/ { sign("background job") }
    /os\.environ|os\.getenv|os\.Getenv|os\.LookupEnv|process\.env\.|(^|[^A-Za-z0-9_])env:"[A-Z]|envconfig:|mapstructure:"/ { sign("setting") }
    tolower($0) ~ /feature[_ ]?(flag|switch|gate)|launchdarkly|unleash|waffle|is_?feature_?enabled/ || /[A-Z]_ENABLED([^A-Za-z0-9_]|$)/ { sign("flag") }
    /httpx\.|requests\.(get|post|put|patch|delete|Session)\(|http\.NewRequest|http\.Client\{|aiohttp|(^|[^A-Za-z0-9_])axios|boto3|grpc\.(Dial|NewClient|insecure_channel|aio)|openai\.|genai\./ { sign("external call") }
    END { print list }' "$@"
}

# the paths of the whole change, relative to their repo: a folder above the repo with the name tests is not a test
changed_paths() {
  local f path top
  for f in "$out"/*.diff; do
    case "$f" in *.delta.diff) ;; *) LC_ALL=C sed -n 's/^diff --git .* b\///p' "$f" ;; esac
  done
  cat "$out"/*.untracked 2>/dev/null | while IFS= read -r path; do
    top=${path%/*}
    while [ -n "$top" ] && [ ! -e "$top/.git" ]; do top=${top%/*}; done
    printf '%s\n' "${path#"$top"/}"
  done
}

# a full round that an earlier version started has no delta files
rollout_scope() {
  if [ -f "$out/rollout.done" ] && ls "$out"/*.delta.diff >/dev/null 2>&1; then echo "the new commits"; else echo "the whole change"; fi
}

rollout_decide() {
  local signs scope diffs=("$out"/*.delta.diff)
  scope=$(rollout_scope)
  if [ ! -f "$out/rollout.done" ]; then
    if [ -n "$(changed_paths | grep -vE "$no_code")" ]; then echo "due, reads $scope: no finished round had this reviewer"
    else echo "not needed: only documents, tests, images or generated files changed"
    fi
    return
  fi
  [ "$scope" = "the new commits" ] || diffs=("$out"/*.diff)
  signs=$(rollout_signs "${diffs[@]}")
  if [ -n "$signs" ]; then echo "due, reads $scope: $signs"; else echo "not needed: no sign in the new commits"; fi
}

# the decision of the started round. A round that an earlier version started wrote none, and can leave the one of the
# round before it behind. A request of the user outlives a new start of the round, and what the reviewer reads for it
# does not shrink
rollout_state() {
  local state scope
  if [ -f "$out/rollout.next" ] && [ "$(mtime "$out/rollout.next")" -ge "$(newest_diff "$out")" ]; then state=$(cat "$out/rollout.next")
  else state=$(rollout_decide)
  fi
  if [ -f "$out/rollout.ask" ]; then
    scope=$(rollout_scope)
    [ "$(cat "$out/rollout.ask")" = "the new commits" ] || scope="the whole change"
    case "$state" in "due, reads $scope: "*) ;; *) state="due, reads $scope: the user asks for it" ;; esac
  fi
  printf '%s\n' "$state"
}

# rollout_missing <state>: the reviewer is due, and the started round has no report of it
rollout_missing() {
  case "$1" in due*) ;; *) return 1 ;; esac
  [ ! -s "$out/rollout.md" ] || [ "$(mtime "$out/rollout.md")" -lt "$(newest_diff "$out")" ]
}

round_started() { ls "$out"/*.reviewed.next >/dev/null 2>&1; }

# the kind of the started round. An earlier version writes no round.next, and can leave the one of the round before it
# behind, older than its own lists; only its delta round has delta files
round_kind() {
  local f
  for f in "$out"/*.reviewed.next; do
    [ "$f" -nt "$out/round.next" ] || continue
    if ls "$out"/*.delta.diff >/dev/null 2>&1; then echo delta; else echo full; fi
    return
  done
  cat "$out/round.next"
}

# a table row's cells into c[1..]: #, place, reviewer, claim, verdict, route, decision, evidence, fix, run (not in a row
# of an earlier version); and a round's heading into round (its own number, else its place in the file), kind (full,
# delta, outside, pr <N>, mr <N>; empty for a heading of the older format), head and later (a round that one decision
# covers: the outside review, and each review after the first one)
rowlib='
  function cells(line,    n, i, v) {
    split("", c)
    gsub(/\\\|/, "\001", line)
    n = split(line, raw, "|")
    for (i = 2; i < n; i++) { v = raw[i]; gsub(/^[ \t]+|[ \t]+$/, "", v); gsub(/\001/, "|", v); c[i - 1] = v }
    return n - 2
  }
  function heading(line,    s) {
    ord++; round = ord; kind = ""; head = substr(line, 4)
    if (match(line, /\(round [0-9]+, [^)]*\)/)) { s = substr(line, RSTART + 7, RLENGTH - 8); round = s + 0; kind = s; sub(/^[0-9]+, /, "", kind) }
    later = kind == "outside" || (kind ~ /^(full|delta)$/ && reviews > 0)
    if (kind ~ /^(full|delta)?$/) reviews++
  }
  function kept() { return c[6] ~ /^(patch|plan|intent|defer)/ }
  function only_test() { return c[9] ~ /^Test only:/ }
  function cut(s, n) { return length(s) > n ? substr(s, 1, n) "..." : s }
  function brief() {
    return sprintf("r%d #%s [%s] %s, %s%s: %s: %s%s", round, c[1], (c[7] == "" ? "no decision" : c[7]), cut(c[5], 30), cut(c[6], 30), (only_test() ? ", test only" : ""), cut(c[2], 110), cut(c[4], 170), (c[8] ~ /^carried/ ? " (carried)" : ""))
  }
  function missing(mode,    n, i, want, w) {
    n = split(sel, want, " ")
    for (i = 1; i <= n; i++) if (!(want[i] in hit)) { split(want[i], w, ":"); printf "%s: no row r%s #%s in review/triage.md\n", mode, w[1], w[2] }
  }'
setcell='
  function setcell(line, k, val,    i, ch, n, prev, from, to) {
    n = 0; prev = ""; from = 0; to = 0
    for (i = 1; i <= length(line); i++) {
      ch = substr(line, i, 1)
      if (ch == "|" && prev != "\\") { n++; if (n == k) from = i; if (n == k + 1) { to = i; break } }
      prev = ch
    }
    return to ? substr(line, 1, from) " " val " " substr(line, to) : line
  }'

if [ "$mode" = done ]; then
  out="${1%/}/review"
  if [ "$2" = outside ]; then rm -f "$out/outside.next"
  else
    if round_started; then
      state=$(rollout_state)
      if rollout_missing "$state"; then
        echo "done: the round stays open: the rollout reviewer is due and review/rollout.md is missing"
        exit 0
      fi
      case "$state" in due*) printf '%s\n' "$state" > "$out/rollout.done"; rm -f "$out/rollout.ask" ;; esac
    fi
    for f in "$out"/*.reviewed.next; do
      [ -e "$f" ] || continue
      mv -f "$f" "${f%.next}"
    done
    rm -f "$out/rollout.next" "$out/round.next" "$out/breaks.ask"
  fi
  # a finding that got no row is lost to fix: the newest round's reviewers: line against the rows of its table. A
  # medium finding with no run counts as one that a normal run meets. A kept low finding that needs only a test would
  # reach fix, and its test is not worth it
  awk "$rowlib"'
    /^## [0-9]/ { said = -1; rows = 0; bare = low = ""; next }
    /^reviewers:/ { said = 0; n = split($0, part, ","); for (i = 1; i <= n; i++) if (match(part[i], /[0-9]+[ \t]*$/)) said += substr(part[i], RSTART) }
    /^\|[ ]*[0-9]+[ ]*\|/ {
      rows++
      if (cells($0) >= 8 && kept() && c[5] ~ /^(high|medium)/ && c[10] !~ /^(normal|rare):[ \t]*[^ \t]/) bare = bare (bare == "" ? "" : ", ") "#" c[1]
      if (kept() && c[5] ~ /^low/ && only_test() && c[7] == "") low = low (low == "" ? "" : ", ") "#" c[1]
    }
    END {
      if (bare != "") printf "done: the table names no run for %s: write \"normal: <the run of the user>\" or \"rare: <the case>\" into the run cell of each\n", bare
      if (low != "") printf "done: the table keeps a low finding that needs only a test: %s: drop each with the reason in its evidence, or correct the verdict\n", low
      if (said >= 0 && said != rows) printf "done: the reviewers: line counts %d finding(s) and the round\047s table has %d row(s): every finding gets a row, dropped ones included\n", said, rows
    }
  ' "$out/triage.md" 2>/dev/null
  exit 0
fi

if [ "$mode" = rollout ]; then
  out="${1%/}/review"
  round_started || { echo "rollout: no started round"; exit 0; }
  [ "$2" != ask ] || [ -f "$out/rollout.ask" ] || rollout_scope > "$out/rollout.ask"
  state=$(rollout_state)
  ! rollout_missing "$state" || state="$state; review/rollout.md is missing"
  echo "round: $(round_kind)"
  echo "rollout: $state"
  exit 0
fi

if [ "$mode" = rows ] || [ "$mode" = decide ] || [ "$mode" = fixcell ] || [ "$mode" = low ] || [ "$mode" = history ] ||
   [ "$mode" = advice ] || [ "$mode" = settle ]; then
  out="${1%/}/review"
  [ "$#" -gt 0 ] && shift
  [ -f "$out/triage.md" ] || { echo "$mode: no review/triage.md"; exit 0; }
  if [ "$mode" = decide ] || [ "$mode" = fixcell ] || [ "$mode" = history ]; then text=$1; [ "$#" -gt 0 ] && shift; fi
  # the rows that one decision covers: read the rows with this in front, and pass a decision: line to decided[ord]
  covered="$rowlib"'
    function covered() { return later && !(ord in decided) && cells($0) >= 8 && kept() && c[7] == "" }'
  if [ "$mode" = advice ]; then
    awk "$covered"'
      function add(list) { return list (list == "" ? "" : ", ") "r" round " #" c[1] }
      /^## [0-9]/ { heading($0); next }
      /^decision: / { decided[ord] = 1; next }
      !/^\|[ ]*[0-9]+[ ]*\|/ || !covered() { next }
      { n++ }
      only_test() || c[5] == "low" { small++; next }
      c[6] ~ /^defer/ { if (c[5] ~ /^(high|medium)/) old = add(old); next }
      c[5] ~ /^high/ { high = add(high) }
      c[5] ~ /^medium/ && c[10] !~ /^rare/ { normal = add(normal) }
      END {
        if (!n) exit
        if (old != "") old = "; not caused by this change: " old
        if (high != "" || normal != "") print "advice: fix: " (high == "" ? "" : "high: " high) (high == "" || normal == "" ? "" : "; ") (normal == "" ? "" : "a normal run meets: " normal) old
        else if (small == n) print "advice: stop: only low findings and missing tests"
        else if (old != "") print "advice: stop: this change caused no high finding, and no medium one that a normal run meets" old
        else print "advice: stop: no finding is high, and no normal run meets a medium one"
      }' "$out/triage.md"
    exit 0
  fi
  if [ "$mode" = settle ]; then
    case "$1" in fix|stop) ;; *) echo "usage: review.sh settle <ctx> <fix|stop>"; exit 0 ;; esac
    new="$out/.triage.$$" put_off="$out/.deferred.$$"
    if awk -v how="$1" -v day="$(date +%F)" -v new="$new" -v put_off="$put_off" "$covered$setcell"'
      FNR == 1 { ord = reviews = 0 }
      NR == FNR {
        if (/^## [0-9]/) { heading($0); if (later) { newest = ord; stopped = put = "" } }
        else if (/^decision: /) { decided[ord] = 1; stopped = later && /^decision: stop/ }
        else if (/^\|[ ]*[0-9]+[ ]*\|/) {
          if (covered()) mark[ord] = 1
          else if (how == "fix" && ord == newest && stopped && cells($0) >= 8 && kept() && c[7] ~ /^later/) put = put (put == "" ? "" : ", ") "r" round " #" c[1]
        }
        next
      }
      FNR == 1 { if (!newest) exit; mark[newest] = 1 }
      /^## [0-9]/ { heading($0); print > new; if (ord in mark) print "decision: " how ", " day > new; next }
      /^decision: / && ord in mark { next }
      /^\|[ ]*[0-9]+[ ]*\|/ && covered() {
        taken++
        if (how == "stop") v = only_test() ? "fix now" : "later"
        else if (c[6] ~ /^(patch|plan)/) v = "fix now"
        else v = c[6] ~ /^defer/ && c[5] ~ /^(low$|maybe-false)/ ? "later" : ""
        if (v == "") print "to decide: " brief()
        else {
          # the review step wrote a defer row to deferred.md
          if (how == "stop" && v == "later" && c[6] !~ /^defer/) printf "- %s review: %s — %s — %s\n", day, c[4], c[2], c[8] > put_off
          $0 = setcell($0, 7, v); cells($0); print brief()
        }
      }
      { print > new }
      END {
        if (!newest) print "settle: no review after the first one"
        else if (!taken) print "settle: no finding without a decision, no row changed" (put == "" ? "" : "; an earlier stop put off " put ": mark each one to fix with review.sh decide")
        exit !newest
      }' "$out/triage.md" "$out/triage.md"; then
      mv -f "$new" "$out/triage.md"
      [ ! -f "$put_off" ] || cat "$put_off" >> "${out%/review}/deferred.md"
    fi
    rm -f "$new" "$put_off"
    exit 0
  fi
  sel= cur=
  for a in "$@"; do
    case "$a" in
      r[0-9]*) cur=${a#r} ;;
      \#[0-9]*|[0-9]*) [ -n "$cur" ] || { echo "$mode: name the round before its rows: r<round> <#>..."; exit 0; }
        sel="$sel $cur:${a#\#}" ;;
      *) echo "$mode: neither a round (r<round>) nor a row number: $a"; exit 0 ;;
    esac
  done
  if [ "$mode" = history ]; then
    [ -n "$sel" ] || { echo "usage: review.sh history <ctx> <place|-> r<round> <#>... [r<round> <#>...]"; exit 0; }
    PLACE="$text" awk -v sel="$sel " -v log_file="${out%/review}/log.md" "$rowlib"'
      function read_place(p,    s, f, n, i, part) {
        files = names = ""
        gsub(/`/, "", p)
        for (s = p; match(s, /([^ \t,;()]|\([^ \t,;()]*\))*[^ \t,;():]:[0-9]+/); s = substr(s, RSTART + RLENGTH)) {
          f = substr(s, RSTART, RLENGTH); sub(/:[0-9]+$/, "", f); files = files " " f
        }
        for (; match(p, /[ \t]\([^()]*\)/); p = substr(p, RSTART + RLENGTH)) {
          n = split(substr(p, RSTART + 2, RLENGTH - 3), part, /[,;+]| and /)
          for (i = 1; i <= n; i++) {
            gsub(/^[ \t]+|[ \t]+$/, "", part[i])
            if (part[i] ~ /^[A-Za-z_$][A-Za-z0-9_$]*(\.[A-Za-z_$][A-Za-z0-9_$]*)*$/) names = names " " part[i]
          }
        }
      }
      function ends(s, tail) { return length(s) > length(tail) && substr(s, length(s) - length(tail) + 1) == tail }
      function same(a, b, sep) { return a == b || ends(a, sep b) || ends(b, sep a) }
      function shares(list, one, sep,    n, i, a) {
        n = split(list, a, " ")
        for (i = 1; i <= n; i++) if (same(a[i], one, sep)) return 1
        return 0
      }
      BEGIN {
        while ((getline l < log_file) > 0)
          if (match(l, / note: no question: r[0-9]+ #[0-9]+ low [a-z]+: [a-z]+/)) {
            s = substr(l, RSTART + 20); split(s, w, " "); sub(/^#/, "", w[2])
            id = substr(w[1], 2) ":" w[2]; auto[id] = w[5]; why[id] = s; sub(/^[^:]*: [a-z]+( — )?/, "", why[id])
          }
      }
      FNR == 1 { ord = 0 }
      /^## [0-9]/ { heading($0); next }
      !/^\|[ ]*[0-9]+[ ]*\|/ || cells($0) < 8 { next }
      { id = round ":" c[1]; mine = index(sel, " " id " ") }
      NR == FNR {
        if (!mine) next
        hit[id] = 1
        p = ENVIRON["PLACE"] == "-" ? c[2] : ENVIRON["PLACE"]
        read_place(p)
        if (files == "" || names == "") { printf "history: r%d #%s: no %s in the place: %s\n", round, c[1], (names == "" ? "function name" : "file:line"), p; bad = 1; next }
        n = split(names, a, " "); m = split(files, b, " "); all_files = all_files files
        for (i = 1; i <= n; i++) for (j = 1; j <= m; j++)
          if (!((a[i], b[j]) in known)) { known[a[i], b[j]] = 1; fn[++fns] = a[i]; fn_file[fns] = b[j] }
        next
      }
      mine { next }
      {
        read_place(c[2]); on = 0
        if (names == "") {
          m = split(files, b, " ")
          for (j = 1; j <= m; j++) if (shares(all_files, b[j], "/")) { unread = unread (unread == "" ? "" : ", ") "r" round " #" c[1]; break }
          next
        }
        for (i = 1; i <= fns; i++) {
          if (!shares(names, fn[i], ".") || !shares(files, fn_file[i], "/")) continue
          on = 1
          if (c[5] ~ /^(high|medium)/ && c[7] ~ /^fixed/) {
            split(c[7], w, " "); h = w[3] ~ /^[0-9a-f]+$/ && length(w[3]) >= 7 ? w[3] : ""
            if (h == "" && c[8] ~ /^carried/) continue
            if (h == "") h = "r" round " #" c[1] " with no commit"
            if (!((i, h) in seen)) { seen[i, h] = 1; count[i]++; list[i] = list[i] (list[i] == "" ? "" : ", ") h }
          }
        }
        if (!on) next
        shown++
        printf "r%d #%s [%s] %s, %s: %s: %s%s\n", round, c[1], (c[7] == "" ? "no decision" : c[7]), c[5], c[6], c[2], c[4], (c[8] ~ /^carried/ ? " (carried)" : "")
        if (c[7] ~ /^(fixed|fix now)/ || (c[7] == "" && c[5] !~ /^(false|maybe-false)/ && c[6] ~ /^(patch|plan|intent|defer)/)) next
        printf "  reason: %s\n", c[8]
        if (c[7] !~ /^(later|leave)/) next
        if (c[5] == "low" && (id in auto) && index(c[7], auto[id]) == 1) print "  decided with no question" (why[id] == "" ? "" : ": " why[id])
        else print "  put off or left by an answer: ask before a fix closes it"
      }
      END {
        missing("history")
        if (bad) print "history: give the place with its function, a method as Store.Get: review.sh history <ctx> \"<file>:<line> (<name>, <name>)\" r<round> <#>"
        if (fns && !shown) print "history: no other finding on this function"
        for (i = 1; i <= fns; i++) printf "patches: %s (%s): %d%s\n", fn_file[i], fn[i], count[i], (count[i] ? " (" list[i] ")" : "")
        if (unread != "") print "history: no readable function name, same file: " unread
      }' "$out/triage.md" "$out/triage.md"
    exit 0
  fi
  if [ "$mode" != rows ]; then
    [ -n "$sel" ] || [ "$mode" = low ] || { echo "usage: review.sh $mode <ctx> <text> r<round> <#>... [r<round> <#>...]"; exit 0; }
    col=7; [ "$mode" = fixcell ] && col=9
    new="$out/.triage.$$" notes="$out/.notes.$$" advice=
    [ "$mode" != low ] || advice=$("$here/review.sh" advice "${out%/review}")
    if VAL="$text" awk -v sel="$sel " -v new="$new" -v notes="$notes" -v col="$col" -v mode="$mode" -v advice="$advice" "$rowlib$setcell"'
      BEGIN { val = ENVIRON["VAL"]; gsub(/[\n\r\t]+/, " ", val); gsub(/\|/, "\\|", val) }
      /^## [0-9]/ { heading($0) }
      /^\|[ ]*[0-9]+[ ]*\|/ && mode == "low" {
        if (!later && (kind == "full" || kind == "delta") && cells($0) >= 8 && c[5] == "low" && c[7] == "") {
          v = c[6] ~ /^(patch|plan)/ ? "fix now" : (c[6] ~ /^defer/ ? "later" : "")
          if (v != "") {
            $0 = setcell($0, 7, v); cells($0); print brief(); changed++
            r = c[6]; sub(/[^a-z].*$/, "", r)
            printf "no question: r%d #%s low %s: %s%s\n", round, c[1], r, v, (v == "later" ? " — route defer, the review step wrote it to deferred.md" : "") > notes
          }
          else if (c[6] ~ /^intent/) { print "to decide: " brief(); asked++ }
        }
      }
      /^\|[ ]*[0-9]+[ ]*\|/ && mode != "low" {
        if (cells($0) >= (col == 9 ? 9 : 8) && index(sel, " " round ":" c[1] " ")) {
          $0 = setcell($0, col, val); cells($0); print brief(); if (col == 9) print "  fix: " c[9]
          hit[round ":" c[1]] = 1; changed++
        }
      }
      { print > new }
      END {
        missing(mode)
        if (mode == "low" && !changed && !asked && advice == "") print "low: no low row of a review round without a decision"
        exit !changed
      }' "$out/triage.md"; then mv -f "$new" "$out/triage.md"
    else rm -f "$new"
    fi
    small="only low findings and missing tests"
    if [ "$advice" = "advice: stop: $small" ]; then
      settled=$("$here/review.sh" settle "${out%/review}" stop)
      printf '%s\n' "$settled"
      printf '%s\n' "$settled" | LC_ALL=C sed -nE "s/^(r[0-9]+ #[0-9]+) \[([^]]*)\] ([^,]*), ([a-z]+).*/no question: \1 \3 \4: \2 — $small/p" >> "$notes"
    elif [ -n "$advice" ]; then echo "$advice"
    fi
    # each note in the same call as its decision: a step agent that fails between two calls would lose the notes
    [ ! -f "$notes" ] || while IFS= read -r note; do
      "$here/step.sh" note "${out%/review}" "$note" >/dev/null || echo "low: the note was not logged: $note"
    done < "$notes"
    rm -f "$notes"
    exit 0
  fi
  awk -v sel="$sel " -v dir="$out" "$rowlib"'
    # the lines of section k in a comments file: its heading starts with the numbers it covers
    function section(file, k,    l, n, from, to, m, i, cnt, nums) {
      n = 0; from = 0; to = 0
      while ((getline l < file) > 0) {
        n++
        if (l !~ /^## /) continue
        if (from) { to = n - 1; break }
        m = l; sub(/^## /, "", m); sub(/\..*$/, "", m)
        cnt = split(m, nums, /[^0-9]+/)
        for (i = 1; i <= cnt; i++) if (nums[i] != "" && nums[i] + 0 == k + 0) from = n
      }
      close(file)
      if (from && !to) to = n
      return from ? from " " to : ""
    }
    /^## [0-9]/ { heading($0); next }
    /^\|[ ]*[0-9]+[ ]*\|/ {
      if (cells($0) < 8) next
      if (sel == " ") {
        if (kind != "" && (c[7] == "fix now" || (c[7] == "" && c[6] ~ /^(patch|plan|intent|defer)/))) print brief()
        next
      }
      if (!index(sel, " " round ":" c[1] " ")) next
      hit[round ":" c[1]] = 1
      printf "r%d #%s, %s; review/triage.md:%d\n", round, c[1], head, NR
      printf "  place: %s\n  reviewer: %s\n  verdict: %s | route: %s | decision: %s\n  claim: %s\n  evidence: %s\n  fix: %s\n", c[2], c[3], c[5], c[6], (c[7] == "" ? "none yet" : c[7]), c[4], c[8], c[9]
      if (c[10] != "") printf "  run: %s\n", c[10]
      if (kind ~ /^(pr|mr) [0-9]+$/) {
        f = kind; sub(/ /, "-", f); f = f "-comments.md"
        s = section(dir "/" f, c[1])
        if (s != "") printf "  section: review/%s %s (show.sh <file> <from> <to>)\n", f, s
      }
    }
    END {
      missing("rows")
    }' "$out/triage.md"
  exit 0
fi

feature=${1%/} work=${2%/}
# signs and unread read the repos as pending does: no fetch, no folder
signs= unread=
case "$mode" in
  signs) mode=pending signs=1 ;;
  unread) mode=pending unread=1 ;;
esac
case "$mode" in
  round) want=$3 base=$4; [ "$#" -ge 4 ] && shift 4 ;;
  refresh|pending|outside|traces) want= base=$3; [ "$#" -ge 3 ] && shift 3 ;;
  *) echo "usage: review.sh round <workspace> <ctx> <auto|full> <base|-> <repo>... | pending|signs|unread|refresh|outside|traces <workspace> <ctx> <base|-> <repo>... | done <ctx> [outside] | rollout <ctx> [ask] | rows <ctx> [r<round> <#>...] | decide <ctx> <decision> r<round> <#>... | fixcell <ctx> <fix> r<round> <#>... | advice <ctx> | settle <ctx> <fix|stop> | low <ctx> | history <ctx> <place|-> r<round> <#>..."; exit 0 ;;
esac
[ "$base" = - ] && base=
[ -d "$feature" ] && [ -n "$work" ] && [ "$#" -gt 0 ] || { echo "review.sh: give the workspace, the task folder and the repos"; exit 0; }
out="$work/review"
[ "$mode" = pending ] || mkdir -p "$out"
tmp=$(mktemp -d "${TMPDIR:-/tmp}/mw-review.XXXXXX") || exit 0
trap 'rm -rf "$tmp"' EXIT
tab=$(printf '\t')
zero=0000000000000000000000000000000000000000

# sets repo, name and only for $rel; in the workspace itself (.) the task files are not the task's code
at_repo() {
  repo="$feature/$rel"; repo=${repo%/.}
  name=$(rname "$rel")
  own_spec "$rel"; only=("${own[@]}")
}

# at_repo, and baseref and mb. A round, a refresh and the outside review fetch the base first; pending runs on every
# call of the skill and does not
open_repo() {
  at_repo
  baseref=${base:-$(sed -n 's/^b \([^ ]*\) .*/\1/p' "$out/$name.reviewed" 2>/dev/null | tail -n 1)}
  baseref=${baseref:-$(default_base "$repo")}
  [ "$mode" = pending ] || fetch_base "$repo" "$baseref" || echo "$name: FETCH FAILED: $baseref may be stale"
  mb=$(git -C "$repo" merge-base HEAD "$baseref" 2>/dev/null) || { [ "$mode" = pending ] || echo "$name: NO MERGE BASE with $baseref"; return 1; }
}

# the line the step reports: how far the base is ahead, and what a rebase would meet; finish takes in the base
ahead_note() {
  local behind ref pushed open
  behind=$(git -C "$repo" rev-list --count "HEAD..$baseref" 2>/dev/null)
  [ "${behind:-0}" -gt 0 ] || return 0
  branch_counts "$repo" "$baseref" "$mb" "${only[@]}"
  printf '%s: %s is %s commit(s) ahead of the branch, newest %s' "$name" "$baseref" "$behind" \
    "$(git -C "$repo" log -1 --no-show-signature --format='%h %cs %s' "$baseref" 2>/dev/null | cut -c1-90)"
  [ "$pushed" = 0 ] || printf '; %s of the branch'\''s commits are on its upstream' "$pushed"
  [ "$open" = 0 ] || printf '; %s tracked file(s) changed and not committed' "$open"
  echo
}

# a repo inside this one is listed as its folder (svc/), not as a file
others() { git -C "$repo" -c core.quotePath=false ls-files --others --exclude-standard "${only[@]}"; }
untracked() { others | grep -v '/$'; }

# writes to $to: review/ itself in a refresh, a folder in $tmp at the start of a round
write_diff() {
  git -C "$repo" -c core.quotePath=false -c diff.ignoreSubmodules=dirty diff "${plain_diff[@]}" "$mb" "${only[@]}" > "$to/$name.diff"
  untracked | while IFS= read -r f; do printf '%s/%s\n' "$repo" "$f"; done > "$to/$name.untracked"
  echo "$name: $(grep -c '^diff --git' "$to/$name.diff") changed, $(wc -l < "$to/$name.untracked" | tr -d ' ') untracked"
}

if [ "$mode" = refresh ]; then
  to=$out
  for rel in "$@"; do open_repo && write_diff; done
  exit 0
fi

snapshot() {
  local idx tree
  idx=$(mktemp "${TMPDIR:-/tmp}/mw-index.XXXXXX") || return 1
  cp "$(git -C "$repo" rev-parse --absolute-git-dir)/index" "$idx" 2>/dev/null ||
    GIT_INDEX_FILE="$idx" git -C "$repo" read-tree HEAD 2>/dev/null
  GIT_INDEX_FILE="$idx" git -C "$repo" add -u "${only[@]}" 2>/dev/null
  if [ -n "$(untracked | head -n 1)" ]; then
    untracked | GIT_INDEX_FILE="$idx" git -C "$repo" --literal-pathspecs add --pathspec-from-file=- 2>/dev/null
  fi
  tree=$(GIT_INDEX_FILE="$idx" git -C "$repo" write-tree 2>/dev/null)
  rm -f "$idx" "$idx.lock"
  [ -n "$tree" ] && printf '%s\n' "$tree"
}

lines() { awk '{n += $1 + $2} END {print n + 0}'; }
size() { git -C "$repo" diff --numstat "$1" "$2" "${only[@]}" 2>/dev/null | lines; }

# the task's own commits, oldest first, as "<commit> <parent>...": what a merge brought in is not on this line
chain() { git -C "$repo" rev-list --reverse --first-parent --parents "$mb..HEAD" 2>/dev/null; }

# the same patch at another hash (a rebase, a cherry-pick, a squash of a reviewed state) has the same id
patch_id() { git -C "$repo" diff-tree -p -U0 --binary --no-renames --no-ext-diff --no-textconv "$@" "${only[@]}" 2>/dev/null | git patch-id --stable | cut -d' ' -f1; }

# the same without the test files. It has no line numbers, so it outlives a rebase too, but whitespace counts, which
# git patch-id ignores. Nothing for a change of tests only. An accepted limit of the two ids: an unread commit that only
# moves the added lines counts as read after a squash
code_id() {
  git -C "$repo" -c core.quotePath=false diff-tree -r -p -U0 --binary --no-renames "${plain_diff[@]}" "$@" "${only[@]}" 2>/dev/null |
    TESTS="$tests" LC_ALL=C awk '
      /^diff --git / { path = substr($0, 14, (length($0) - 12) / 2 - 2); code = path !~ ENVIRON["TESTS"] }
      !code || /^index / { next }
      /^@@ / { $0 = "@@" }
      { print }' > "$tmp/code.diff"
  [ ! -s "$tmp/code.diff" ] || git hash-object --stdin < "$tmp/code.diff"
}

# one id for the commit of a repo inside this one and for what is not committed there. --git-dir keeps git from the
# repo around a plain folder
inner_state() {
  local inner=(git --no-optional-locks --git-dir="$1/.git" --work-tree="$1")
  { "${inner[@]}" rev-parse -q --verify HEAD
    "${inner[@]}" status --porcelain -uall
    "${inner[@]}" ls-files -z --others --exclude-standard | (cd "$1" && xargs -0 cksum)
    "${inner[@]}" diff "${plain_diff[@]}" HEAD; } 2>/dev/null | git hash-object --stdin
}

# the files that differ from HEAD and are not committed, new ones included, as "<blob><tab><blob in HEAD><tab><path>";
# the zero blob is a file that is not there. Nothing is written into the repo; one run reads each repo once.
# A symlink to no regular file goes to <repo>.links alone, in the same form: it is no code for a review round. For the
# outside review, a repo inside this one and a submodule go there too, each with its inner_state. The other modes do not
# look into them: that is slow for a large submodule, and pending runs on every call of the skill.
dirty() {
  local head p submodules=dirty
  case "$mode" in outside|traces) submodules=none ;; esac
  if [ ! -f "$tmp/$name.dirty" ]; then
    { git -C "$repo" -c core.quotePath=false -c status.showUntrackedFiles=all diff --raw --no-abbrev --no-renames --ignore-submodules="$submodules" HEAD "${only[@]}" 2>/dev/null |
        awk -F'\t' '{ split($1, m, " "); print m[3] "\t" $2 }'
      others | sed "s/^/$zero$tab/"; } | sort -u > "$tmp/dirty.all"
    : > "$tmp/dirty.have"; : > "$tmp/dirty.gone"; : > "$tmp/$name.links"
    while IFS="$tab" read -r head p; do
      if [ -f "$repo/$p" ]; then printf '%s\t%s\n' "$head" "$p" >> "$tmp/dirty.have"
      elif [ -L "$repo/$p" ]; then printf '%s\t%s\t%s\n' "$(readlink "$repo/$p" | git hash-object --stdin)" "$head" "$p" >> "$tmp/$name.links"
      elif [ ! -e "$repo/$p" ]; then printf '%s\t%s\t%s\n' "$zero" "$head" "$p" >> "$tmp/dirty.gone"
      elif [ "$submodules" = none ]; then printf '%s\t%s\t%s\n' "$(inner_state "$repo/$p")" "$head" "$p" >> "$tmp/$name.links"
      fi
    done < "$tmp/dirty.all"
    { cat "$tmp/dirty.gone"
      [ ! -s "$tmp/dirty.have" ] || cut -f2 "$tmp/dirty.have" | (cd "$repo" && git hash-object --stdin-paths) | paste - "$tmp/dirty.have"
    } > "$tmp/$name.dirty"
  fi
  cat "$tmp/$name.dirty"
}

# $led: what the finished rounds reviewed in this repo; with "next", a started round's own list first.
# Fails when no round has reviewed this repo.
load_ledger() {
  led="$tmp/$name.led"
  if [ "$1" = next ] && [ -f "$out/$name.reviewed.next" ]; then cp "$out/$name.reviewed.next" "$led"
  elif [ -f "$out/$name.reviewed" ]; then cp "$out/$name.reviewed" "$led"
  else : > "$led"; return 1
  fi
}

# a squash of the commits after the pushed ones has no patch id of a round: its content is that of a reviewed HEAD,
# on a parent under it. Prints the round of that HEAD. In a commit that changes code (<what> of find_units), other
# test files make no difference
same_as_reviewed() {
  local wc r differs
  awk '$1 == "w" && $4 ~ /^r/ { print $3, $4 }' "$led" | sort -u | while read -r wc r; do
    differs=$(paths_of "$wc" "$1") || continue
    [ -z "$differs" ] || { [ "$2" = code ] && just_tests "$differs"; } || continue
    if git -C "$repo" merge-base --is-ancestor "$1^" "$wc" 2>/dev/null; then echo "$r"; break; fi
  done
}

# the rounds that read the patch of this commit at another hash: <patch id> <code id>. The patch id ignores whitespace,
# so a commit that a round read must have the same code id too, unless it is gone. The patch id of a whole change counts
# only for a round with no code id
rounds_of() {
  local c r
  { awk -v p="${1:-none}" '$1 == "c" && $4 ~ /^r/ && $3 == p { print $2, $4 }' "$led" | while read -r c r; do
      if ! git -C "$repo" cat-file -e "$c^{commit}" 2>/dev/null || [ "$(code_id "$c")" = "$2" ]; then echo "$r"; fi
    done
    awk -v p="${1:-none}" -v k="${2:-none}" '
      $1 == "w" && $4 ~ /^r/ { whole[++n] = $4 " " $2; if (/ the whole change without its tests$/) coded[$4] = 1 }
      END { for (i = 1; i <= n; i++) { split(whole[i], a, " "); if (a[2] == k || (a[2] == p && !(a[1] in coded))) print a[1] } }' "$led"
  } | awk '!seen[$0]++'
}

# the commit changes a code file that is in conflict between what the round read, its HEAD and its files that were not
# committed, and the base of now. With that HEAD gone, git cannot find a conflict, and the id decides alone
resolved_by_hand() {
  local head seen
  head=$(awk -v r="$2" '$1 == "w" && $4 == r { print $3; exit }' "$led")
  git -C "$repo" cat-file -e "$head^{commit}" 2>/dev/null || return 1
  ! git -C "$repo" merge-base --is-ancestor "$mb" "$head" 2>/dev/null || return 1
  # the round also read files that were not committed, and git merge-tree of git 2.38 takes only commits
  seen=$(reviewed_base "$head" "$1")
  [ "$seen" = "$head" ] || seen=$(git -C "$repo" -c user.name=make -c user.email=make commit-tree "$seen" -p "$head" -m "read by a round" 2>/dev/null)
  git -C "$repo" -c core.quotePath=false merge-tree --write-tree --name-only --no-messages "$seen" "$mb" > "$tmp/conflicts" 2>/dev/null
  head -n 1 "$tmp/conflicts" | grep -qxE '[0-9a-f]{40,64}' || return 0
  paths_of "$1" | grep -vE "$tests" | grep -qxF -f <(sed 1d "$tmp/conflicts")
}

# the paths that a commit changes, or that differ between two commits
paths_of() { git -C "$repo" -c core.quotePath=false diff-tree -r --no-renames --name-only --no-commit-id "$@" "${only[@]}" 2>/dev/null; }

just_tests() { [ -n "$1" ] && ! printf '%s\n' "$1" | grep -qvE "$tests"; }

# every file the commit changes is as a finished round saw it uncommitted
committed_as_reviewed() {
  git -C "$repo" -c core.quotePath=false diff-tree -r --no-renames --no-abbrev --no-commit-id "$1" "${only[@]}" 2>/dev/null |
    awk -F'\t' -v led="$led" '
      BEGIN { while ((getline l < led) > 0) if (l ~ /^u [^ ]+ [^ ]+ r/) { split(l, a, " "); p = l; sub(/^u [^ ]+ [^ ]+ [^ ]+ /, "", p); seen[a[2] "\t" p] = 1 } }
      { split($1, m, " "); n++; if (!((m[4] "\t" $2) in seen)) bad = 1 }
      END { exit !(n > 0 && !bad) }'
}

merge_diff() { git -C "$repo" -c core.quotePath=false show "${plain_diff[@]}" --no-show-signature --remerge-diff --format= "$1" "${only[@]}"; }

# $tmp/$name.units: what no finished round has reviewed, as "<kind><tab><id><tab><other id><tab><what><tab><text>":
# c a commit, m a merge commit that changed something by hand, u an uncommitted file; <what> is code, or tests when
# only test files change. $tmp/$name.clean: the commits that need no review, as
# "<commit><tab><patch id><tab><round><tab><subject>": reviewed at another hash in that round, or (round -) nothing
# to review in them.
find_units() {
  local c n subj p was what r
  : > "$tmp/$name.clean"
  chain | awk -v led="$led" '
    BEGIN { while ((getline l < led) > 0) { split(l, a, " "); if (a[1] == "c" && a[4] ~ /^r/) seen[a[2]] = 1 } }
    !($1 in seen) { print $1, NF - 1 }' |
  while read -r c n; do
    subj=$(git -C "$repo" log -1 --no-show-signature --format=%s "$c")
    if [ "$n" -gt 1 ]; then
      if merge_diff "$c" > "$tmp/remerge" 2>/dev/null && [ ! -s "$tmp/remerge" ]; then
        printf '%s\t-\t-\t%s\n' "$c" "$subj" >> "$tmp/$name.clean"
      else
        what=code
        ! just_tests "$(LC_ALL=C sed -n 's/^diff --git .* b\///p' "$tmp/remerge")" || what=tests
        printf 'm\t%s\t-\t%s\t%s\n' "$c" "$what" "$subj"
      fi
      continue
    fi
    if git -C "$repo" diff --quiet "$c^" "$c" "${only[@]}" 2>/dev/null; then
      printf '%s\t-\t-\t%s\n' "$c" "$subj" >> "$tmp/$name.clean"; continue
    fi
    what=code
    ! just_tests "$(paths_of "$c")" || what=tests
    p=$(patch_id "$c")
    was=
    for r in $(rounds_of "$p" "$(code_id "$c")"); do
      resolved_by_hand "$c" "$r" || { was=$r; break; }
    done
    [ -n "$was" ] || was=$(same_as_reviewed "$c" "$what")
    [ -n "$was" ] || { committed_as_reviewed "$c" && was=-; }
    [ -z "$was" ] || { printf '%s\t%s\t%s\t%s\n' "$c" "${p:--}" "$was" "$subj" >> "$tmp/$name.clean"; continue; }
    printf 'c\t%s\t%s\t%s\t%s\n' "$c" "${p:--}" "$what" "$subj"
  done > "$tmp/$name.units"
  dirty | TESTS="$tests" awk -F'\t' -v led="$led" '
    BEGIN { while ((getline l < led) > 0) if (l ~ /^u [^ ]+ [^ ]+ r/) { split(l, a, " "); p = l; sub(/^u [^ ]+ [^ ]+ [^ ]+ /, "", p); seen[a[2] "\t" p] = 1 } }
    !(($1 "\t" $3) in seen) { printf "u\t%s\t%s\t%s\t%s\n", $1, $2, ($3 ~ ENVIRON["TESTS"] ? "tests" : "code"), $3 }' >> "$tmp/$name.units"
}

# "2 commits (<hash> <subject>, ...), 3 uncommitted files" for the units that are code, or tests, or any
summary() {
  awk -F'\t' -v what="$1" '
    what != "any" && $4 != what { next }
    $1 != "u" { n++; if (n <= 3) list = list (list == "" ? "" : ", ") substr($2, 1, 10) " " substr($5, 1, 70) }
    $1 == "u" { u++ }
    END {
      if (n) s = n " commit" (n > 1 ? "s" : "") " (" list (n > 3 ? ", and " n - 3 " more" : "") ")"
      if (u) s = s (s == "" ? "" : ", ") u " uncommitted file" (u > 1 ? "s" : "")
      print s }' "$tmp/$name.units"
}

# the earlier rounds' findings, one line each, a carried copy left out; a line ends with what triage needs to carry
# the row: its verdict and route, its round and number, its decision
known_findings() {
  [ -f "$out/triage.md" ] || return 0
  awk "$rowlib"'
    /^## [0-9]/ { heading($0); next }
    /^\|[ ]*[0-9]+[ ]*\|/ {
      if (cells($0) < 7 || c[8] ~ /^carried/) next
      printf "- %s — %s [%s %s, r%d #%s, %s]\n", c[2], cut(c[4], 180), c[5], c[6], round, c[1], (c[7] == "" ? "no decision" : c[7])
    }' "$out/triage.md" > "$out/known.md"
  echo "known findings: $(wc -l < "$out/known.md" | tr -d ' ') -> review/known.md"
}

snapshot_all() {
  for rel in "$@"; do
    at_repo
    printf 'head\t%s\t%s\t%s\n' "$rel" "$(branch_of "$repo")" "$(git -C "$repo" rev-parse -q --verify HEAD 2>/dev/null)"
    { dirty; cat "$tmp/$name.links"; } | REL="$rel" awk '{ print "file\t" ENVIRON["REL"] "\t" $0 }'
  done
}

# what differs from outside.next now. A command can switch a repo to another branch. That repo is then no repo: line
# of the State block. So the repos of outside.next are compared too
differences() {
  local repos=("$@") known
  while IFS= read -r rel; do
    for known in "$@"; do [ "$known" = "$rel" ] && continue 2; done
    repos+=("$rel")
  done < <(awk -F'\t' '$1 == "head" { print $2 }' "$out/outside.next")
  snapshot_all "${repos[@]}" > "$tmp/now"
  awk -F'\t' '
    function or_none(v) { return v == "" ? "none" : v }
    $1 == "round" { next }
    $1 == "head" && NR == FNR { branch[$2] = $3; head[$2] = $4; next }
    $1 == "head" {
      if ($3 != branch[$2]) printf "%s: the branch was %s, is %s\n", $2, or_none(branch[$2]), or_none($3)
      if ($4 != head[$2]) printf "%s: HEAD was %s, is %s\n", $2, or_none(head[$2]), or_none($4)
      next
    }
    { path = ($2 == "." ? "" : $2 "/") $5 }
    NR == FNR { blob[path] = $3; next }
    { still[path] = 1 }
    !(path in blob) { print ($4 ~ /^0+$/ ? "new: " : "changed: ") path; next }
    blob[path] != $3 { print "changed: " path }
    END { for (path in blob) if (!(path in still)) print "gone, or as in HEAD again: " path }' "$out/outside.next" "$tmp/now"
}

if [ "$mode" = traces ]; then
  [ -f "$out/outside.next" ] || { echo "traces: no review/outside.next, the outside step has not started"; exit 0; }
  differences "$@" > "$tmp/differences"
  if [ -s "$tmp/differences" ]; then cat "$tmp/differences"; else echo "traces: none"; fi
  exit 0
fi

# a tree like $1 (a commit or a tree) to diff $2 against: each file that a finished round saw uncommitted, as a
# change of the version $1 has, holds what that round saw, so that the diff shows only what came after it
reviewed_base() {
  local idx t mode blob path
  git -C "$repo" -c core.quotePath=false diff-tree -r --no-renames --no-abbrev "$1" "$2" "${only[@]}" 2>/dev/null |
    awk -F'\t' -v led="$led" '
      BEGIN { while ((getline l < led) > 0) if (l ~ /^u [^ ]+ [^ ]+ r/) { split(l, a, " "); p = l; sub(/^u [^ ]+ [^ ]+ [^ ]+ /, "", p); saw[a[3] "\t" p] = a[2] } }
      { split($1, m, " "); k = m[3] "\t" $2
        if ((k in saw) && saw[k] != m[4]) printf "%s\t%s\t%s\n", (m[2] == "000000" ? substr(m[1], 2) : m[2]), saw[k], $2 }' > "$tmp/base.set"
  [ -s "$tmp/base.set" ] && idx=$(mktemp "${TMPDIR:-/tmp}/mw-index.XXXXXX") || { printf '%s\n' "$1"; return; }
  GIT_INDEX_FILE="$idx" git -C "$repo" read-tree "$1" 2>/dev/null
  while IFS="$tab" read -r mode blob path; do
    if [ "$blob" = "$zero" ]; then GIT_INDEX_FILE="$idx" git -C "$repo" update-index --force-remove -- "$path" 2>/dev/null
    elif git -C "$repo" cat-file -e "$blob" 2>/dev/null; then
      GIT_INDEX_FILE="$idx" git -C "$repo" update-index --add --cacheinfo "$mode" "$blob" "$path" 2>/dev/null
    fi
  done < "$tmp/base.set"
  t=$(GIT_INDEX_FILE="$idx" git -C "$repo" write-tree 2>/dev/null)
  rm -f "$idx" "$idx.lock"
  printf '%s\n' "${t:-$1}"
}

if [ -n "$signs" ]; then
  # a finish that ended while the review was dropped reported the commits before it, and its squash mixes reviewed and
  # unreviewed work; the log has no seconds
  since=$(awk '
    { event = $4 " " $5 }
    event == "skip: review" && $6 != "full" { dropped = 1 }
    event == "review: started" { dropped = 0 }
    event == "finish: done" && dropped { since = $2 " " $3 }
    END { print since }' "$work/log.md" 2>/dev/null)
  for rel in "$@"; do
    open_repo || continue
    load_ledger
    find_units
    while IFS="$tab" read -r kind id _ _ text; do
      [ "$kind" != u ] || continue
      [ "$(git -C "$repo" log -1 --no-show-signature --date=format-local:'%Y-%m-%d %H:%M' --format=%cd "$id")" \> "$since" ] || continue
      if [ "$kind" = m ]; then merge_diff "$id"
      else git -C "$repo" -c core.quotePath=false diff "${plain_diff[@]}" "$(reviewed_base "$id^" "$id")" "$id" "${only[@]}"
      fi > "$tmp/commit.diff" 2>/dev/null
      found=$(rollout_signs "$tmp/commit.diff")
      [ -z "$found" ] || printf 'rollout: not checked: %s: %s %s: %s\n' "$name" "${id:0:10}" "$text" "$found"
    done < "$tmp/$name.units"
  done
  exit 0
fi

if [ -n "$unread" ]; then
  for rel in "$@"; do
    open_repo || continue
    load_ledger
    find_units
    awk -F'\t' -v name="$name" '$4 == "code" { print name ": " ($1 == "u" ? $5 " (not committed)" : substr($2, 1, 10) " " $5) }' "$tmp/$name.units"
  done
  exit 0
fi

if [ "$mode" = pending ]; then
  code=0 only_tests=0
  for rel in "$@"; do
    open_repo || continue
    load_ledger next
    find_units
    n=$(awk -F'\t' '$4 == "code"' "$tmp/$name.units" | grep -c .)
    only_tests=$((only_tests + $(awk -F'\t' '$4 == "tests"' "$tmp/$name.units" | grep -c .)))
    [ "$n" = 0 ] || echo "$name: $(summary code)"
    code=$((code + n))
  done
  echo "pending: $code $only_tests"
  exit 0
fi

# the round's sections into <repo>.delta.diff, one per commit, then the uncommitted files; sets dl, its changed lines
write_delta() {
  local kind id alt what text n from paths
  dl=0 paths=()
  : > "$tmp/sections"
  { echo "# What no finished round has reviewed, oldest first, one section each. What a merge brought in is not here."
    echo "# A file that a finished round saw uncommitted is compared with what that round saw."; } > "$tmp/index"
  while IFS="$tab" read -r kind id alt what text; do
    case "$kind" in
      c) from=$(reviewed_base "$id^" "$id"); n=$(size "$from" "$id")
        printf '=== commit %s %s\n' "${id:0:10}" "$text" >> "$tmp/sections"
        git -C "$repo" -c core.quotePath=false diff "${plain_diff[@]}" "$from" "$id" "${only[@]}" >> "$tmp/sections" ;;
      m) if merge_diff "$id" > "$tmp/remerge" 2>/dev/null; then
          n=$(git -C "$repo" show --remerge-diff --format= --numstat "$id" "${only[@]}" 2>/dev/null | lines)
          printf '=== merge %s %s: only what the merge commit itself changed, its conflict resolutions (the "-" lines hold the conflict)\n' "${id:0:10}" "$text" >> "$tmp/sections"
          cat "$tmp/remerge" >> "$tmp/sections"
        else
          n=0
          printf '=== merge %s %s: git show --remerge-diff failed (it needs git 2.36 or newer), so what this merge commit changed by hand is not shown here; read it with: git -C %s show --cc %s\n' "${id:0:10}" "$text" "$repo" "${id:0:10}" >> "$tmp/sections"
          printf '%s: merge %s %s: git show --remerge-diff failed (it needs git 2.36 or newer), so the diff of the new commits cannot show what it changed by hand\n' "$name" "${id:0:10}" "$text" >> "$tmp/notes"
        fi ;;
      u) paths+=("$text"); continue ;;
    esac
    dl=$((dl + n))
    printf '# %s %s: %s changed lines\n' "${id:0:10}" "$text" "$n" >> "$tmp/index"
  done < "$tmp/$name.units"
  if [ "${#paths[@]}" -gt 0 ]; then
    from=$(reviewed_base HEAD "$tree")
    n=$(git -C "$repo" --literal-pathspecs diff --numstat "$from" "$tree" -- "${paths[@]}" 2>/dev/null | lines)
    printf '=== uncommitted: %s file(s) changed in the working tree and not committed\n' "${#paths[@]}" >> "$tmp/sections"
    git -C "$repo" --literal-pathspecs -c core.quotePath=false diff "${plain_diff[@]}" "$from" "$tree" -- "${paths[@]}" >> "$tmp/sections"
    dl=$((dl + n))
    printf '# uncommitted, %s file(s): %s changed lines\n' "${#paths[@]}" "$n" >> "$tmp/index"
  fi
  cat "$tmp/index" "$tmp/sections" > "$to/$name.delta.diff"
}

# what this round's triage will have reviewed: the earlier rounds' lines, every commit on the line, the uncommitted
# files, and the whole change, committed and as the working tree has it; a commit listed without its patch id (the
# older format had none) gets it here
write_next() {
  local t w kind id alt st text
  {
    if [ -n "$base" ]; then echo "b $base - - -"; else grep '^b ' "$led"; fi
    grep -E '^[cwu] [^ ]+ [^ ]+ r[0-9]+ ' "$led"
    awk -F'\t' -v r="r$round" '{ print "c", $1, $2, ($3 == "-" ? r : $3), $4 }' "$tmp/$name.clean"
    awk -F'\t' -v r="r$round" '{ print ($1 == "u" ? "u" : "c"), $2, $3, r, $5 }' "$tmp/$name.units"
    for t in HEAD "$tree"; do
      w=$(patch_id "$mb" "$t")
      [ -z "$w" ] || echo "w $w $(git -C "$repo" rev-parse HEAD) r$round the whole change"
      w=$(code_id "$mb" "$t")
      [ -z "$w" ] || echo "w $w $(git -C "$repo" rev-parse HEAD) r$round the whole change without its tests"
    done | sort -u
  } | while read -r kind id alt st text; do
    if [ "$kind" = c ] && [ "$alt" = - ]; then alt=$(patch_id "$id"); fi
    printf '%s %s %s %s %s\n' "$kind" "$id" "${alt:--}" "$st" "$text"
  done > "$to/$name.reviewed.next"
}

round=$(( $(grep -cE '^## [0-9]{4}-' "$out/triage.md" 2>/dev/null) + 1 ))

if [ "$mode" = outside ]; then
  # a stop between the heading and done leaves outside.next. A review round after the start gives the heading a higher
  # number than the start has
  closed=$(awk -F'\t' '
    NR == FNR { if ($1 == "round") start = $2; next }
    start && /^## [0-9]/ && match($0, /\(round [0-9]+, outside\)/) && substr($0, RSTART + 7) + 0 >= start { heading = $0 }
    END { print heading }' "$out/outside.next" "$out/triage.md" 2>/dev/null)
  [ -z "$closed" ] || { echo "outside: this start is closed, triage.md has its heading: $closed"; exit 0; }
  failed=
  : > "$tmp/change"; : > "$tmp/differences"
  for rel in "$@"; do
    open_repo || { failed=1; continue; }
    dirty > "$tmp/open"
    [ ! -s "$tmp/open" ] && git -C "$repo" diff --quiet "$mb" HEAD "${only[@]}" 2>/dev/null && continue
    { printf '%s: %s\n  commits: %s...%s\n' "$rel" "$repo" "$mb" "$(git -C "$repo" rev-parse HEAD)"
      awk -F'\t' '{ print "  not committed, " ($2 ~ /^0+$/ ? "new: " : "changed: ") $3 }' "$tmp/open"; } >> "$tmp/change"
  done
  [ -z "$failed" ] || { echo "outside: not started, a repo has no merge base"; exit 0; }
  reports=(outside-errors.md outside-code-review.md)
  if [ ! -s "$tmp/change" ]; then
    (cd "$out" && rm -f "${reports[@]}" outside.next)
    echo "outside: round $round, nothing changed against the base"; exit 0
  fi
  state=
  if [ -f "$out/outside.next" ]; then
    differences "$@" > "$tmp/differences"
    state=" goes on, the code did not change"
    [ ! -s "$tmp/differences" ] || state=" starts again, the code changed after its start:"
  fi
  if [ -z "$state" ] || [ -s "$tmp/differences" ]; then
    # the old reports go first: a stop between the two leaves no report that the new start would take as its own
    (cd "$out" && rm -f "${reports[@]}")
    { printf 'round\t%s\n' "$round"; snapshot_all "$@"; } > "$out/outside.next"
  fi
  echo "outside: round $round$state"
  sed 's/^/  /' "$tmp/differences"
  cat "$tmp/change"
  known_findings
  left=
  for f in "${reports[@]}"; do [ -s "$out/$f" ] || left="$left $f"; done
  echo "reports to write:${left:- none}"
  exit 0
fi

full=0 delta=0 units=0 known=0 failed=
# a start can stop at any point, in a fetch for example. So its files go to $tmp, and into review/ only at its end, the
# lists last: before that, no round is started and the old diffs are whole. The files of the start before this one go
# out also for a repo that left the task: done takes each list, rollout_decide each diff
rm -f "$out"/*.reviewed.next "$out/rollout.next" "$out/round.next"
to="$tmp/new"; mkdir "$to"
: > "$tmp/notes"
for rel in "$@"; do
  open_repo || { failed=1; continue; }
  write_diff
  # <repo>.symbols: a round of an earlier version left a map of changed names there, and a stale one would mislead
  rm -f "$out/$name.symbols"
  tree=$(snapshot) || tree=$(git -C "$repo" rev-parse 'HEAD^{tree}')
  fl=$(size "$mb" "$tree")
  [ "$fl" -gt 0 ] || continue
  full=$((full + fl))
  ahead_note >> "$tmp/notes"
  load_ledger && known=$((known + 1))
  find_units
  n=$(awk -F'\t' '$2 == "-"' "$tmp/$name.clean" | grep -c .)
  [ "$n" = 0 ] || echo "$name: $n commit(s) left out: a merge with nothing changed by hand in it, or no code of the task" >> "$tmp/notes"
  if [ -s "$tmp/$name.units" ]; then
    write_delta
    delta=$((delta + dl)) units=$((units + $(grep -c . "$tmp/$name.units")))
    printf '%s: not reviewed yet: %s; %s changed lines\t%s\n' "$name" "$(summary any)" "$dl" "review/$name.delta.diff" >> "$tmp/notes"
  fi
  write_next
done
[ -z "$failed" ] || { echo "round: not started, a repo has no merge base: ask for its base and rerun"; exit 0; }
rm -f "$out"/*.diff "$out"/*.untracked
mv "$to"/*.diff "$to"/*.untracked "$out"

last_kind=$(sed -nE 's/^## [0-9].*\(round [0-9]+, (full|delta)\).*/\1/p' "$out/triage.md" 2>/dev/null | tail -n 1)
why="$delta of $full changed lines are new"
if [ "$full" = 0 ]; then echo "round: nothing changed against the base"; exit 0
elif [ "$known" = 0 ]; then why="first round"
elif [ "$want" = full ]; then why="asked for"
elif [ "$units" = 0 ] && [ "$last_kind" = delta ]; then why="the last round read only new commits"
elif [ "$units" = 0 ]; then
  cut -f1 "$tmp/notes"
  echo "round: nothing to review since round $((round - 1)), every commit of the task is reviewed"
  exit 0
fi
if [ "$units" = 0 ] && [ -f "$out/rollout.done" ]; then rollout="not needed: no new commit since the last round"
else rollout=$(rollout_decide)
fi
printf '%s\n' "$rollout" > "$out/rollout.next"
echo full > "$out/round.next"
if [ "$known" = 0 ] || [ "$want" = full ]; then
  cut -f1 "$tmp/notes"
  # here too, the rollout reviewer reads only the new commits
  case "$rollout" in "due, reads the new commits"*) ;; *) rm -f "$out"/*.delta.diff ;; esac
else awk -F'\t' '{ print $1 ($2 == "" ? "" : " -> " $2) }' "$tmp/notes"
fi
mv "$to"/*.reviewed.next "$out"

echo "rollout: $(rollout_state)"
known_findings
echo "round $round: full ($why)"
exit 0
