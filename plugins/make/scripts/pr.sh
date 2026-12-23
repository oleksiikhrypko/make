#!/bin/bash
# One pull request for make:task's comments step and for make:review. fetch writes its review comments to <ctx>/review/; meta prints its data:
#   pr.sh fetch <workspace> <ctx> <number|url|-> <repo>...   <name>.threads.md, <name>.body.md and <name>.seen.next
#   pr.sh done <ctx> <name>                                   the round's rows are in triage.md
#   pr.sh meta <workspace> <number|url> <repo>...             the PR's data as key=value lines; writes nothing
# <repo> is a repo: line's path (. is the workspace itself); - finds the open PR of each repo's branch. <name> is pr-<N> on
# GitHub (gh) and mr-<N> on GitLab (glab). It only reads the host: nothing is posted, resolved or fetched into git.
# <name>.seen lists the comments the last finished round saw; <name>.seen.next is this round's, so a round that dies
# before its triage is offered the same threads again.
mode=$1
[ "$#" -gt 0 ] && shift

if [ "$mode" = done ]; then
  f="${1%/}/review/$2.seen.next"
  [ -n "$2" ] && [ -e "$f" ] && mv -f "$f" "${f%.next}"
  exit 0
fi

if [ "$mode" = fetch ] && [ "$#" -ge 4 ]; then feature=${1%/} work=${2%/} target=$3; shift 3
elif [ "$mode" = meta ] && [ "$#" -ge 3 ]; then feature=${1%/} target=$2; shift 2
else echo "usage: pr.sh fetch <workspace> <ctx> <number|url|-> <repo>... | done <ctx> <name> | meta <workspace> <number|url> <repo>..."; exit 0
fi
command -v jq >/dev/null || { echo "FETCH FAILED: no jq"; exit 0; }
out="$work/review"
tmp=$(mktemp -d "${TMPDIR:-/tmp}/mw-pr.XXXXXX") || exit 0
trap 'rm -rf "$tmp"' EXIT

lower() { printf '%s' "$1" | tr '[:upper:]' '[:lower:]'; }
# glab's error box starts with a blank line and a bare ERROR line
errline() { grep -vE '^\[glab\]|^[[:space:]]*(ERROR)?[[:space:]]*$' "$tmp/err" 2>/dev/null | head -n 1 | sed 's/^[[:space:]]*//; s/[[:space:]]*$//'; }
failed() { echo "FETCH FAILED ($1): $(errline)"; exit 0; }

want_num= want_slug=
case "$target" in
  -) ;;
  *://*)
    want_num=$(printf '%s' "$target" | sed -nE 's#.*/(pull|merge_requests)/([0-9]+).*#\2#p')
    want_slug=$(printf '%s' "$target" | sed -E 's#^[a-z]+://[^/]+/##; s#/(-/)?(pull|merge_requests)/.*##')
    [ -n "$want_num" ] || { echo "NO PR: $target names no pull or merge request"; exit 0; } ;;
  *)
    want_num=$(printf '%s' "$target" | tr -d '#!')
    case "$want_num" in ''|*[!0-9]*) echo "NO PR: $target is neither a number nor a URL"; exit 0 ;; esac ;;
esac

IFS= read -r -d '' META_GH <<'JQ'
def checks:
  (.statusCheckRollup // []) as $c
  | [ $c[] | { n: (.name // .context // "?"),
               s: (if .__typename == "CheckRun"
                   then (if .status != "COMPLETED" then "pending" else ((.conclusion // "") | ascii_downcase) end)
                   else ((.state // "") | ascii_downcase) end) } ] as $x
  | ($x | map(select(.s == "success" or .s == "neutral")) | length) as $ok
  | ($x | map(select(.s == "skipped")) | length) as $skip
  | ($x | map(select(.s == "pending" or .s == "expected" or .s == "queued" or .s == "in_progress")) | map(.n)) as $wait
  | ($x | map(select(.s != "success" and .s != "neutral" and .s != "skipped" and .s != "pending" and .s != "expected"
                     and .s != "queued" and .s != "in_progress")) | map(.n)) as $bad
  | if ($x | length) == 0 then "none"
    else "\($ok) passed, \($bad | length) failed\(if ($bad | length) > 0 then " (" + ($bad | join(", ")) + ")" else "" end), "
       + "\($wait | length) pending\(if ($wait | length) > 0 then " (" + ($wait | join(", ")) + ")" else "" end), \($skip) skipped"
    end;
{ host: "github", sign: "#", name: ("pr-" + (.number | tostring)), number, url, title,
  state: (.state | ascii_downcase), draft: (.isDraft // false), author: (.author.login // ""),
  base: .baseRefName, head: .headRefName, headOid: (.headRefOid // ""),
  decision: ("review decision " + ((.reviewDecision // "") | if . == "" then "none" else . end)),
  checks: checks, body: (.body // "") }
JQ

IFS= read -r -d '' META_GLAB <<'JQ'
{ host: "gitlab", sign: "!", name: ("mr-" + (.iid | tostring)), number: .iid, url: .web_url, title,
  state: (.state | sub("^opened$"; "open")), draft: (.draft // .work_in_progress // false),
  author: (.author.username // ""), base: .target_branch, head: .source_branch,
  headOid: (.diff_refs.head_sha // .sha // ""),
  decision: ("merge status " + (.detailed_merge_status // .merge_status // "unknown")),
  checks: ("pipeline " + (.head_pipeline.status // .pipeline.status // "none")), body: (.description // "") }
JQ

IFS= read -r -d '' THREADS_GQL <<'GQL'
query($owner: String!, $name: String!, $number: Int!, $endCursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviewThreads(first: 50, after: $endCursor) {
        pageInfo { hasNextPage endCursor }
        nodes {
          isResolved isOutdated path line originalLine startLine originalStartLine
          comments(first: 50) {
            totalCount
            nodes { databaseId url author { login __typename } createdAt body diffHunk originalCommit { oid } commit { oid } }
          }
        }
      }
    }
  }
}
GQL

IFS= read -r -d '' NORM_GH <<'JQ'
def bot: ((.__typename // "") == "Bot") or ((.login // "") | endswith("[bot]"));
{ meta: $m[0],
  threads: (
    [ $t[].data.repository.pullRequest.reviewThreads.nodes[]
      | { kind: "inline", note: "", path, line: (.line // .originalLine), start: (.startLine // .originalStartLine),
          resolved: .isResolved, outdated: .isOutdated,
          commit: (.comments.nodes[0].originalCommit.oid // .comments.nodes[0].commit.oid // ""),
          hunk: (.comments.nodes[0].diffHunk // ""), missing: (.comments.totalCount - (.comments.nodes | length)),
          comments: [ .comments.nodes[]
            | { id: ("r" + (.databaseId | tostring)), url, author: (.author.login // "ghost"),
                bot: ((.author // {}) | bot), at: .createdAt, body: (.body // "") } ] } ]
    + ( [ ($v | add // [])[] | select((.body // "") != "" and .state != "PENDING")
          | { kind: "review", note: (.state | ascii_downcase), path: null, line: null, start: null,
              resolved: false, outdated: false, commit: (.commit_id // ""), hunk: "", missing: 0,
              comments: [ { id: ("v" + (.id | tostring)), url: .html_url, author: (.user.login // "ghost"),
                            bot: (.user.type == "Bot"), at: .submitted_at, body } ] } ]
      + [ ($i | add // [])[]
          | { kind: "general", note: "", path: null, line: null, start: null,
              resolved: false, outdated: false, commit: "", hunk: "", missing: 0,
              comments: [ { id: ("c" + (.id | tostring)), url: .html_url, author: (.user.login // "ghost"),
                            bot: (.user.type == "Bot"), at: .created_at, body: (.body // "") } ] } ]
      | sort_by(.comments[0].at) ) ) }
JQ

IFS= read -r -d '' NORM_GLAB <<'JQ'
$m[0] as $meta
| { meta: $meta,
    threads: [ ($d | add // [])[]
      | (.notes | map(select(.system | not))) as $n
      | select(($n | length) > 0)
      | $n[0] as $f
      | { kind: (if $f.type == "DiffNote" then "inline" else "general" end), note: "",
          path: ($f.position.new_path // $f.position.old_path), line: ($f.position.new_line // $f.position.old_line),
          start: ($f.position.line_range.start.new_line // $f.position.line_range.start.old_line),
          resolved: (($f.resolvable // false) and ($n | map(select(.resolvable)) | all(.resolved))),
          outdated: ($f.type == "DiffNote" and ($f.position.head_sha // $meta.headOid) != $meta.headOid),
          commit: ($f.position.head_sha // ""), hunk: "", missing: 0,
          comments: [ $n[]
            | { id: ("n" + (.id | tostring)), url: ($meta.url + "#note_" + (.id | tostring)),
                author: (.author.username // "ghost"), bot: (.author.bot // false), at: .created_at, body: (.body // "") } ] } ] }
JQ

# marks every thread against the last finished round ($seen), the comments file ($file) and the checkout ($changed);
# a thread no finished round has seen is covered as far as the file holds its comments' links
IFS= read -r -d '' MARK <<'JQ'
( $seen | split("\n") | map(select(length > 0) | split("\t"))
  | map({ key: .[0], value: ((.[2] // "") | split(",")) }) | from_entries ) as $old
| ( $changed | split("\n") | map(select(length > 0)) ) as $diff
| .meta as $meta
| .threads |= [ to_entries[] | .value + { n: (.key + 1) }
    | ($old[.comments[0].id]) as $ids
    | .infile = (.comments[0].url as $u | $file | contains($u))
    | ( if $ids != null then [ .comments[] | select(.id as $c | ($ids | index($c)) == null) ]
        elif .infile then [ .comments[] | select(.url as $u | $file | contains($u) | not) ]
        else [] end ) as $fresh
    | .others = ([ .comments[] | select(.author != $meta.author) ] | length)
    | .freshOthers = ([ $fresh[] | select(.author != $meta.author) ] | length)
    | .state = ( if .resolved then "resolved"
                 elif .others == 0 then "own"
                 elif $ids == null and (.infile | not) then "new"
                 elif .freshOthers > 0 then "followup"
                 elif $ids == null then "untriaged"
                 else "seen" end )
    | .where = ( if .kind == "inline" then
                   $prefix + .path
                   + ( if .line == null then ""
                       elif .start != null and .start != .line then ":\(.start)-\(.line)"
                       else ":\(.line)" end )
                 elif .kind == "review" then "review summary (" + .note + ")"
                 else "general comment" end )
    | .code = ( if .kind != "inline" then ""
                elif $headlocal != "1" then "the PR head is not in the local repo"
                elif (.path as $p | $diff | index($p)) != null then "differs from the PR head in the checkout, the line may have moved"
                else "same as the PR head" end ) ]
| .counts = ( .threads as $t
    | { inline: ([ $t[] | select(.kind == "inline") ] | length),
        open: ([ $t[] | select(.kind == "inline" and (.resolved | not)) ] | length),
        resolved: ([ $t[] | select(.kind == "inline" and .resolved) ] | length),
        outdated: ([ $t[] | select(.kind == "inline" and .outdated) ] | length),
        general: ([ $t[] | select(.kind == "general") ] | length),
        review: ([ $t[] | select(.kind == "review") ] | length),
        new: ([ $t[] | select(.state == "new") ] | length),
        followup: ([ $t[] | select(.state == "followup") ] | length),
        untriaged: ([ $t[] | select(.state == "untriaged") ] | length),
        seen: ([ $t[] | select(.state == "seen") ] | length) } )
JQ

IFS= read -r -d '' HEADER <<'JQ'
.meta as $m | .counts as $c
| "Code: " + $code,
  ( if $descr != "" then "Description: " + $descr else empty end ),
  "Threads: \($c.inline) inline (\($c.open) open, \($c.resolved) resolved, \($c.outdated) outdated), \($c.general) general comment(s), \($c.review) review summary(ies)",
  "To analyze: \($c.new + $c.followup) (\($c.new) new, \($c.followup) with new comments); in \($m.name)-comments.md without a finished round: \($c.untriaged); seen before and unchanged: \($c.seen)"
JQ

IFS= read -r -d '' RENDER <<'JQ'
def ts: (. // "") | .[0:16] | sub("T"; " ") | . + " UTC";
def quote: gsub("\r"; "") | split("\n") | map("> " + .) | join("\n");
.meta as $m
| def mark:
  ( if .resolved then "resolved" else "open" end )
  + ( if .outdated then ", outdated" else "" end )
  + ( if .state == "new" then ", new"
      elif .state == "followup" then ", \(.freshOthers) new comment(s)"
      elif .state == "untriaged" then ", in the comments file, no finished round"
      elif .state == "seen" then ", seen"
      elif .state == "own" then ", the PR author's own"
      else "" end )
  + ( if (.state == "new" or .state == "followup" or .state == "untriaged") and .comments[-1].author == $m.author then ", the PR author commented last" else "" end );
  "# \($m.name): review threads",
  "",
  "\($m.url) — \"\($m.title)\"",
  "Fetched \($now): \($m.state)\(if $m.draft then ", draft" else "" end), base \($m.base) <- head \($m.head) at \($m.headOid[0:10]), \($m.decision), checks: \($m.checks), author \($m.author)",
  $header,
  "Round: \($round)",
  "Marks: new = no finished round has seen the thread; \"<k> new comment(s)\" = added since the last finished round, or, for a thread none has seen, not in the comments file; a file that differs from the PR head is read there with show.sh <repo>@\($m.headOid[0:10]):<path> <from> <to>",
  ( .threads[]
    | "",
      "## T\(.n) \(.where) — \(mark)",
      ( if .kind == "inline" then
          "file: \(.code)\(if .commit != "" and (.outdated or .commit != $m.headOid) then "; commented at \(.commit[0:10])" else "" end)"
        else empty end ),
      ( if .hunk != "" then "", "````diff", (.hunk | gsub("\r"; "") | split("\n") | .[-8:] | join("\n")), "````" else empty end ),
      ( .comments[]
        | "",
          "**\(.author)**\(if .author == $m.author then " (the PR author)" else "" end)\(if .bot then " (bot)" else "" end), \(.at | ts) — \(.url)",
          (.body | quote) ),
      ( if .missing > 0 then "", "\(.missing) more comment(s) of this thread were not fetched" else empty end ) )
JQ

rname() { if [ "$1" = . ]; then echo ROOT; else printf '%s' "${1/#./_}" | tr / _; fi; }

# meta <tool> <repo dir> <slug> <number>: the PR as one JSON object, nothing when it does not exist
meta() {
  if [ "$1" = gh ]; then
    gh pr view "$4" --repo "$3" --json number,title,state,isDraft,author,baseRefName,headRefName,headRefOid,url,updatedAt,reviewDecision,statusCheckRollup,body 2>"$tmp/err" | jq -c "$META_GH" 2>/dev/null
  else
    (cd "$2" && glab mr view "$4" -F json 2>"$tmp/err") | jq -c "$META_GLAB" 2>/dev/null
  fi
}

: > "$tmp/cand"
looked=
for rel in "$@"; do
  repo="$feature/$rel"; repo=${repo%/.}
  url=$(git -C "$repo" remote get-url origin 2>/dev/null) || { looked="$looked $rel (no origin)"; continue; }
  case "$url" in *github.com*) tool=gh ;; *) tool=glab ;; esac
  slug=$(printf '%s' "$url" | sed -E 's#^[a-z+]+://([^@/]*@)?[^/]+/##; s#^[^@/]*@[^:/]+:##; s#\.git$##; s#/$##')
  if [ -n "$want_slug" ] && [ "$(lower "$slug")" != "$(lower "$want_slug")" ]; then continue; fi
  command -v "$tool" >/dev/null || { echo "FETCH FAILED: no $tool for $rel"; exit 0; }
  br=$(git -C "$repo" branch --show-current 2>/dev/null)
  def=$(git -C "$repo" symbolic-ref -q --short refs/remotes/origin/HEAD); def=${def#origin/}; def=${def:-main}
  src=$([ -z "$br" ] || git -C "$repo" config "branch.$br.merge"); src=${src#refs/heads/}
  # a worktree cut from origin/main tracks main until it is pushed with -u
  [ -n "$src" ] && [ "$src" != "$def" ] || src=$br
  if [ -n "$want_num" ]; then nums=$want_num
  elif [ -z "$src" ]; then looked="$looked $rel (detached)"; continue
  elif [ "$tool" = gh ]; then
    nums=$(gh pr list --repo "$slug" --state open --head "$src" --json number --jq '.[].number' 2>"$tmp/err") || failed gh
  else
    nums=$( (cd "$repo" && glab mr list --source-branch "$src" -F json 2>"$tmp/err") | jq -r '.[].iid' 2>/dev/null)
    [ -n "$nums" ] || [ ! -s "$tmp/err" ] || failed glab
  fi
  looked="$looked $rel ($src)"
  for n in $nums; do
    m=$(meta "$tool" "$repo" "$slug" "$n")
    [ -n "$m" ] || continue
    printf '%s\n' "$m" > "$tmp/meta.$(rname "$rel").$n.json"
    own=0; [ "$(printf '%s' "$m" | jq -r .head)" = "$src" ] && own=1
    printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$rel" "$tool" "$slug" "$n" "$own" "${src:--}" >> "$tmp/cand"
  done
done

# a bare number can exist in several repos of the task: the one whose head is the repo's branch is meant
if [ -n "$want_num" ] && [ "$(awk -F'\t' '$5 == 1' "$tmp/cand" | grep -c .)" = 1 ]; then
  awk -F'\t' '$5 == 1' "$tmp/cand" > "$tmp/cand.own" && mv "$tmp/cand.own" "$tmp/cand"
fi
count=$(grep -c . "$tmp/cand")
if [ "$count" = 0 ]; then
  if [ -n "$want_num" ]; then echo "NO PR: ${want_slug:+$want_slug }$want_num was not found in:${looked:- none of the repos}$(e=$(errline); [ -z "$e" ] || echo " ($e)")"
  else echo "NO PR: no open pull or merge request for the branch of:${looked:- none of the repos}"
  fi
  exit 0
fi
if [ "$count" -gt 1 ]; then
  echo "SEVERAL PRS: name one by number or URL"
  while IFS=$'\t' read -r rel tool slug n own src; do
    jq -r --arg rel "$rel" '"  \($rel): \(.sign)\(.number) \(.state) \"\(.title)\" (head \(.head)) \(.url)"' "$tmp/meta.$(rname "$rel").$n.json"
  done < "$tmp/cand"
  exit 0
fi

IFS=$'\t' read -r rel tool slug num own src < "$tmp/cand"
repo="$feature/$rel"; repo=${repo%/.}
shown=$rel; [ "$rel" = . ] && shown=ROOT
cp "$tmp/meta.$(rname "$rel").$num.json" "$tmp/meta.json"
if [ "$mode" = meta ]; then
  jq -r --arg rel "$rel" '"repo=\($rel)", "number=\(.number)", "name=\(.name)", "state=\(.state)", "draft=\(.draft)",
    "base=\(.base)", "head=\(.head)", "head_oid=\(.headOid)", "url=\(.url)", "title=\(.title)"' "$tmp/meta.json"
  exit 0
fi
[ "$own" = 1 ] || echo "note: its head branch $(jq -r .head "$tmp/meta.json") is not the branch of $shown ($src)"
if [ "$tool" = gh ]; then
  gh api graphql --paginate -f owner="${slug%%/*}" -f name="${slug#*/}" -F number="$num" -f query="$THREADS_GQL" > "$tmp/threads.json" 2>"$tmp/err" || failed gh
  gh api --paginate "repos/$slug/issues/$num/comments?per_page=100" > "$tmp/issue.json" 2>"$tmp/err" || failed gh
  gh api --paginate "repos/$slug/pulls/$num/reviews?per_page=100" > "$tmp/reviews.json" 2>"$tmp/err" || failed gh
  jq -n --slurpfile m "$tmp/meta.json" --slurpfile t "$tmp/threads.json" --slurpfile i "$tmp/issue.json" --slurpfile v "$tmp/reviews.json" "$NORM_GH" > "$tmp/norm.json" 2>"$tmp/err" || failed jq
else
  enc=$(jq -rn --arg p "$slug" '$p | @uri')
  (cd "$repo" && glab api --paginate "projects/$enc/merge_requests/$num/discussions?per_page=100") > "$tmp/disc.json" 2>"$tmp/err" || failed glab
  jq -n --slurpfile m "$tmp/meta.json" --slurpfile d "$tmp/disc.json" "$NORM_GLAB" > "$tmp/norm.json" 2>"$tmp/err" || failed jq
fi

name=$(jq -r .meta.name "$tmp/norm.json")
head=$(jq -r .meta.headOid "$tmp/norm.json")
short=${head:0:10}
mkdir -p "$out"

: > "$tmp/changed"
headlocal=0
if [ -n "$head" ] && git -C "$repo" cat-file -e "$head^{commit}" 2>/dev/null; then
  headlocal=1
  ahead=$(git -C "$repo" rev-list --count "$head..HEAD" 2>/dev/null || echo 0)
  behind=$(git -C "$repo" rev-list --count "HEAD..$head" 2>/dev/null || echo 0)
  if [ "$ahead" = 0 ] && [ "$behind" = 0 ]; then code="the checkout of $shown is at the PR head $short"
  elif [ "$behind" = 0 ]; then code="the checkout of $shown is the PR head $short plus $ahead local commit(s)"
  elif [ "$ahead" = 0 ]; then code="the checkout of $shown is $behind commit(s) behind the PR head $short"
  else code="the checkout of $shown and the PR head $short have diverged: $ahead commit(s) only local, $behind only on the PR (a rebase or an amend that is not pushed?)"
  fi
  git -C "$repo" -c core.quotePath=false diff --name-only "$head" -- > "$tmp/changed" 2>/dev/null
  code="$code; $(grep -c . "$tmp/changed") file(s) differ from the PR head, uncommitted changes included"
  base=$(jq -r .meta.base "$tmp/norm.json")
  mb=$(git -C "$repo" merge-base "$head" "origin/$base" 2>/dev/null) && code="$code; merge base with origin/$base ${mb:0:10}"
else
  code="the PR head $short is not in the local repo of $shown: the commented lines cannot be compared with the checkout until it is fetched"
fi

jq -r '.meta.body' "$tmp/norm.json" | tr -d '\r' > "$out/$name.body.md"
descr=
# record writes description.md, or description.<repo>.md when several repos have work
local_descr="$work/description.$(rname "$rel").md"
[ -f "$local_descr" ] || local_descr="$work/description.md"
if [ -f "$local_descr" ]; then
  # command substitution drops the trailing newlines, which differ between the host and the saved file
  if [ "$(cat "$out/$name.body.md")" = "$(tr -d '\r' < "$local_descr")" ]; then descr="the PR body is ${local_descr##*/}"
  else descr="the PR body (review/$name.body.md) differs from ${local_descr##*/}"
  fi
fi

seen="$out/$name.seen"; [ -f "$seen" ] || seen=/dev/null
file="$out/$name-comments.md"; [ -f "$file" ] || file=/dev/null
prefix="$rel/"; [ "$rel" = . ] && prefix=
jq --rawfile seen "$seen" --rawfile file "$file" --rawfile changed "$tmp/changed" --arg prefix "$prefix" \
  --arg headlocal "$headlocal" "$MARK" "$tmp/norm.json" > "$tmp/full.json" 2>"$tmp/err" || failed jq
header=$(jq -r --arg code "$code" --arg descr "$descr" "$HEADER" "$tmp/full.json")
round=$(( $(grep -cE '^## [0-9]{4}-' "$out/triage.md" 2>/dev/null) + 1 ))
todo=$(jq -r '.counts | .new + .followup + .untriaged' "$tmp/full.json")
if [ "$todo" = 0 ]; then shown_round="none, nothing to do"; else shown_round="$round, its heading in review/triage.md is (round $round, ${name%%-*} $num)"; fi
jq -r --arg now "$(date '+%F %H:%M')" --arg header "$header" --arg round "$shown_round" "$RENDER" "$tmp/full.json" > "$out/$name.threads.md"

echo "$name: $(jq -r '.meta | "\(.url) \(.state), \(.decision), checks: \(.checks)"' "$tmp/full.json")"
printf '%s\n' "$header"
echo "written: review/$name.threads.md, review/$name.body.md"
if [ "$todo" = 0 ]; then
  rm -f "$out/$name.seen.next"
  echo "round: nothing to do, no open thread is new or has a new comment"
  exit 0
fi
jq -r '.threads[] | [.comments[0].id, (if .resolved then "1" else "0" end), (.comments | map(.id) | join(","))] | @tsv' "$tmp/full.json" > "$out/$name.seen.next"
echo "round $round: ${name%%-*} $num"
exit 0
