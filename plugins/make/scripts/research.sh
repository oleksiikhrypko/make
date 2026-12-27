#!/bin/bash
# The folders of /make:research, <workspace>/context/research/<name>-<date>_<time>, and the code that a research reads:
#   research.sh start <workspace> <name>
#   research.sh list <workspace>
#   research.sh code <folder> <dir>... | <repo>@<version>
# start makes the folder and prints folder= and page=, the folder of its page. It never takes a folder that is there.
# list prints one line for each research, the newest first: <date> <time> <state>: <folder>. It leaves out a folder with
# no request.md, which has no words to go on with, and a folder with no time at the end of its name.
# code fetches the default branch of origin and prints one line for each repo at or below each <dir>:
#   <repo>: <sha> is origin/<branch> of <date>; <n> file(s) differ in the folder: <list>[; <note>]
# With <repo>@<version>, the commit is the one of a branch or a tag of origin, or of a commit id. A branch can also have the
# form origin/<branch>. For an id that the clone does not know, it fetches all branches of origin. <list> is a file in
# <folder>/differs, one for each repo and commit: the tracked and untracked files whose text in the folder is not the one
# of the commit, and each tracked file with a flag that hides its changes from git. A <note> says what origin did not
# answer; the commit is then the last one that the clone knows. A <note> also says that a branch and a tag have this name,
# or that only the clone has it, for example as a local branch. It names each submodule with the commit that <sha> pins:
# "it pins <path> at <commit>". The checkout, the local branches and the tags stay as they are.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/lib.sh"
mode=$1
[ "$#" -gt 0 ] && shift

usage() { echo "usage: research.sh start <workspace> <name> | list <workspace> | code <folder> <dir>... | code <folder> <repo>@<version>"; exit 1; }
failed() { echo "FAILED: $1"; exit 1; }

no_list="FETCH FAILED: origin did not list its branches and tags"
commit_at() { git -C "$1" rev-parse -q --verify "$2^{commit}" 2>/dev/null; }

# fetch_default <repo>: sets name, origin/<its default branch>, why when origin did not give its newest commit, and guess
# when neither origin nor the clone names this branch. Fails with no answer of origin: each further try can wait for the
# timeout of the system again. origin names the branch, because origin/HEAD of a clone can be missing or old
fetch_default() {
  local repo=$1 main err
  name=$(default_base "$repo")
  git -C "$repo" remote get-url origin >/dev/null 2>&1 || { why="no origin"; return 1; }
  git -C "$repo" symbolic-ref -q refs/remotes/origin/HEAD >/dev/null || guess="the clone does not know the default branch, and $name is a guess"
  main=$(origin_git "$repo" ls-remote --symref origin HEAD 2>&1) || {
    err=$(git_reason "$main") why=$no_list
    [ -z "$err" ] || why="FETCH FAILED: $err"
    return 1
  }
  main=$(printf '%s\n' "$main" | sed -nE 's|^ref: refs/heads/(.*)[[:space:]]HEAD$|\1|p')
  if [ -n "$main" ]; then name=origin/$main guess=
  else why="origin did not name its default branch"
  fi
  err=$(fetch_branch "$repo" "${name#origin/}" --no-tags) || why="FETCH FAILED: $err"
}

# find_version <repo> <version>: sets sha, and why when origin did not name it. A version can come from a ticket, and
# x:refs/heads/y in a fetch would write a branch of the user. ls-remote gives the commit, because another fetch can
# write FETCH_HEAD in between. With an empty $answers, it does not ask origin. origin/<branch> is the name of a clone for a
# branch of origin
find_version() {
  local repo=$1 version=$2 head=${2#origin/} found ref err tag branch
  case "$version" in -*) why="no name for a version"; return ;; esac
  git check-ref-format "refs/heads/$head" || { why="no name for a version"; return; }
  if [ -n "$answers" ] && found=$(origin_git "$repo" ls-remote origin "refs/heads/$head" "refs/tags/$version" "refs/tags/$version^{}" 2>/dev/null); then
    # ls-remote also gives a ref that only ends with the name, for example refs/original/refs/heads/main
    found=$(printf '%s\n' "$found" | awk -v branch="refs/heads/$head" -v tag="refs/tags/$version" '$2 == branch || $2 == tag || $2 == tag "^{}"')
    # the last line is the commit of an annotated tag
    read -r sha ref <<< "$(printf '%s\n' "$found" | tail -n 1)"
    if [ -n "$sha" ]; then
      why=
      # the first line is the branch, when there is one
      case "$found" in *refs/heads/*refs/tags/*)
        [ "${found%%[[:space:]]*}" = "$sha" ] || why="origin also has a branch of this name at a different commit; this is the tag" ;;
      esac
      commit_at "$repo" "$sha" >/dev/null ||
        origin_git "$repo" fetch -q --no-tags --no-recurse-submodules origin "${ref%^\{\}}" 2>/dev/null
      sha=$(commit_at "$repo" "$sha") || why="origin has $version, and its fetch failed"
      return
    fi
    # an id of a commit that only another branch of origin has
    if [[ $version =~ ^[[:xdigit:]]{7,40}$ ]] && ! commit_at "$repo" "$version" >/dev/null; then
      err=$(fetch_branch "$repo" "*" --no-tags) || why="FETCH FAILED: $err"
    fi
    why="${why:+$why; }origin has no branch and no tag of this name"
  else why=${why:-$no_list}
  fi
  # the tag first, as with an answer of origin
  tag=$(commit_at "$repo" "refs/tags/$version") branch=$(commit_at "$repo" "refs/remotes/origin/$head")
  [ -z "$tag" ] || [ "${branch:-$tag}" = "$tag" ] || why="$why; the clone also has a branch of this name at a different commit; this is the tag"
  sha=${tag:-$branch}
  [ -z "$sha" ] || return 0
  sha=$(commit_at "$repo" "$version") || return 0
  # empty for a commit id
  ref=$(git -C "$repo" rev-parse --symbolic-full-name "$version" 2>/dev/null)
  [ -z "$ref" ] || [ "$why" = "no origin" ] || why="$why; this is $ref of the clone, and not of origin"
}

# list_differs <repo> <sha> <list>: writes the list, or fails and leaves none
list_differs() {
  local repo=$1 top own=()
  top=$(cd "$repo" && pwd -P)
  # context/ is left out only in the repo that holds this research
  case "$task_files" in "$top"/*) own=(-- . ":(exclude,literal)${task_files#"$top"/}") ;; esac
  # --no-renames, because git names a renamed file only by its new name. A repo inside this one shows as a folder. git diff
  # does not compare a file with the flag skip-worktree (S) or assume-unchanged (a small letter)
  mkdir -p "${3%/*}" && (
    set -o pipefail
    export LC_ALL=C
    { git -C "$repo" diff --name-only -z --no-renames "$2" "${own[@]}" &&
      git -C "$repo" ls-files -z --others --exclude-standard "${own[@]}" &&
      git -C "$repo" ls-files -v -z "${own[@]}" | tr '\0' '\n' | sed -n 's/^[Sa-z] //p'; } 2>/dev/null |
      tr '\0' '\n' | sed '/\/$/d' | sort -u > "$3"
  ) || { rm -f "$3"; return 1; }
}

# code_of <repo> [<version>]: prints the line of one repo
code_of() {
  local repo=$1 version=$2 name sha= why= guess= answers=yes list line pin
  fetch_default "$repo" || answers=
  if [ -n "$version" ]; then name=$version; find_version "$repo" "$version"
  else sha=$(commit_at "$repo" "refs/remotes/$name") why="$why${guess:+; $guess}"
  fi
  [ -n "$sha" ] || { echo "$repo: NO COMMIT of $name: $why"; return; }
  # the mode 160000 is a submodule
  while IFS= read -r pin; do why="${why:+$why; }$pin"; done < <(
    git -C "$repo" ls-tree -r -z "$sha" 2>/dev/null | tr '\0' '\n' | LC_ALL=C sed -nE 's/^160000 commit ([0-9a-f]+).(.*)$/it pins \2 at \1/p')
  list="$folder/differs$repo@${sha:0:12}.txt"
  line="$repo: $sha is $name of $(git -C "$repo" log -1 --no-show-signature --format=%cs "$sha")"
  if list_differs "$repo" "$sha" "$list"; then line="$line; $(grep -c '' "$list") file(s) differ in the folder: $list"
  else line="$line; the files that differ are not known"
  fi
  echo "$line${why:+; $why}"
}

case "$mode" in
start)
  [ "$#" -eq 2 ] || usage
  ws=${1%/}
  [ -d "$ws" ] || failed "no folder $ws"
  root="$ws/$ctxname/research"
  mkdir -p "$root" 2>/dev/null || failed "cannot make $root"
  name=$(printf '%s' "$2" | LC_ALL=C tr -c 'A-Za-z0-9._-' - | sed -E 's/^[-.]+//; s/^(.{60}).*/\1/; s/[-.]+$//')
  first=${name:-research}-$(date '+%F_%H-%M-%S') name=$first n=1
  # mkdir with no -p fails on a folder that is there, so two calls never share one
  until mkdir "$root/$name" 2>/dev/null; do
    [ -e "$root/$name" ] || failed "cannot make $root/$name"
    n=$((n + 1)) name=$first-$n
  done
  printf 'folder=%s\npage=%s\n' "$root/$name" "$ws/$ctxname/show/$name"
  if top=$(not_ignored "$ws" "research/$name/x"); then
    echo "NOT IGNORED: git does not ignore $ctxname/ in $top; the research shows in git status"
  fi
  why=$(no_python)
  [ -z "$why" ] || echo "no page: $why"
  ;;
list)
  [ "$#" -eq 1 ] || usage
  stamp='-([0-9]{4}-[0-9]{2}-[0-9]{2})_([0-9]{2})-([0-9]{2})-([0-9]{2})(-[0-9]+)?$'
  for folder in "${1%/}/$ctxname/research"/*/; do
    folder=${folder%/}
    [ -f "$folder/request.md" ] && [[ $folder =~ $stamp ]] || continue
    if [ ! -f "$folder/report.md" ]; then state="unfinished, no report"
    elif grep -q '^\*\*Status\*\*: checked' "$folder/report.md"; then state=finished
    else state="unfinished, the report is not checked"
    fi
    echo "${BASH_REMATCH[1]} ${BASH_REMATCH[2]}:${BASH_REMATCH[3]}:${BASH_REMATCH[4]} $state: $folder"
  done | sort -r
  ;;
code)
  [ "$#" -ge 2 ] || usage
  folder=$(cd "$1" 2>/dev/null && pwd) || failed "no folder $1"
  task_files=$(cd "$folder/../.." && pwd -P)
  shift
  # git waits with no end for an HTTP origin that takes the connection and stays silent, for example behind a proxy
  export GIT_HTTP_LOW_SPEED_LIMIT=1 GIT_HTTP_LOW_SPEED_TIME="${GIT_HTTP_LOW_SPEED_TIME:-30}"
  for word in "$@"; do
    if [ -d "$word" ]; then
      dir=$(cd "$word" && pwd) repos=()
      while IFS= read -r repo; do repos+=("$repo"); done < <(scan_repos "$dir")
      [ "${#repos[@]}" -gt 0 ] || echo "$dir: NO REPO"
      for repo in "${repos[@]}"; do
        repo=$dir/$repo
        code_of "${repo%/.}"
      done
      continue
    fi
    # a path can have an @, and a version too: the longest name of a folder that is there
    dir=${word%@*}
    while [ ! -d "$dir" ] && [[ $dir == *@* ]]; do dir=${dir%@*}; done
    version=${word#"$dir"@}
    if [ "$dir" = "$word" ] || [ ! -d "$dir" ]; then echo "$word: NO SUCH FOLDER"
    elif [ ! -e "$dir/.git" ]; then echo "$dir: NO REPO"
    else code_of "$(cd "$dir" && pwd)" "$version"
    fi
  done
  ;;
*) usage ;;
esac
