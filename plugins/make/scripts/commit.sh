#!/bin/bash
# The flow's own commits in a task's repo:
#   commit.sh wip <workspace> <task> <label> <repo> <file>...   one "<task>: wip <label>" commit of exactly these files
#   commit.sh squash <workspace> <repo> <message> [<base|->]    every commit since the base into one, with <message>
# <repo> is a repo: line's path (. is the workspace itself); a <file> is absolute or relative to the workspace;
# <base> only when the task branched from another ref than origin/HEAD: without it a squash would take that ref's
# own commits for the task's.
# A wip commit is a save point that a later squash removes, so it skips the hooks (--no-verify); the squashed commit
# runs them. Nothing here pushes. Both refuse the remote's default branch, a detached HEAD and a rebase, merge or
# cherry-pick in progress; squash also refuses commits that are already on the upstream branch.
mode=$1 feature=${2%/}
usage() { echo "usage: commit.sh wip <workspace> <task> <label> <repo> <file>... | squash <workspace> <repo> <message> [<base|->]"; exit 0; }
case "$mode" in
  wip) ticket=$3 label=$4 rel=$5; [ "$#" -ge 6 ] || usage; shift 5 ;;
  squash) rel=$3 msg=$4 base=$5; [ "$#" -ge 4 ] && [ "$#" -le 5 ] && [ -n "$msg" ] || usage ;;
  *) usage ;;
esac
repo="$feature/$rel"; repo=${repo%/.}
name=$rel; [ "$rel" = . ] && name=ROOT
[ -e "$repo/.git" ] || { echo "$name: NOT COMMITTED, no repo at $repo"; exit 0; }

branch=$(git -C "$repo" symbolic-ref -q --short HEAD)
default=$(git -C "$repo" symbolic-ref -q --short refs/remotes/origin/HEAD)
default=${default#origin/}
gd=$(git -C "$repo" rev-parse --absolute-git-dir 2>/dev/null)
if [ -z "$branch" ]; then echo "$name: NOT COMMITTED, HEAD is detached"; exit 0; fi
if [ "$branch" = "${default:-main}" ]; then echo "$name: NOT COMMITTED, on the default branch $branch"; exit 0; fi
for f in rebase-merge rebase-apply MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD; do
  [ -e "$gd/$f" ] && { echo "$name: NOT COMMITTED, a rebase, merge or pick is in progress ($f)"; exit 0; }
done

if [ "$mode" = wip ]; then
  paths=()
  for f in "$@"; do
    case "$f" in
      "$repo"/*) p=${f#"$repo"/} ;;
      /*) echo "$name: left out, not in this repo: $f"; continue ;;
      *) if [ "$rel" = . ]; then p=$f; else case "$f" in "$rel"/*) p=${f#"$rel"/} ;; *) echo "$name: left out, not in this repo: $f"; continue ;; esac; fi ;;
    esac
    # the workspace itself: the task files are never committed
    if [ "$rel" = . ]; then
      case "$p" in context/*) echo "$name: left out, not the task's code: $p"; continue ;; esac
    fi
    paths+=("$p")
  done
  [ "${#paths[@]}" -gt 0 ] || { echo "$name: nothing to commit, no file of this repo was named"; exit 0; }
  git -C "$repo" --literal-pathspecs add -A -- "${paths[@]}" 2>&1 | sed "s|^|$name: |"
  if git -C "$repo" --literal-pathspecs diff --cached --quiet -- "${paths[@]}"; then
    echo "$name: nothing to commit, the named files have no change"
  else
    if out=$(git -C "$repo" --literal-pathspecs commit --no-verify -q -m "$ticket: wip $label" --only -- "${paths[@]}" 2>&1); then
      echo "$name: $(git -C "$repo" log -1 --no-show-signature --format='%h %s') ($(git -C "$repo" show --stat --format= HEAD | tail -n 1 | sed 's/^ *//'))"
    else
      echo "$name: NOT COMMITTED: $(printf '%s' "$out" | head -n 3 | tr '\n' ' ')"
    fi
  fi
  left=$(git -C "$repo" status --porcelain -unormal 2>/dev/null)
  [ -z "$left" ] || { echo "$name: left uncommitted ($(printf '%s\n' "$left" | grep -c .)):"; printf '%s\n' "$left" | head -n 12 | sed 's/^/   /'; }
  exit 0
fi

[ "$base" = - ] && base=
base=${base:-origin/${default:-main}}
mb=$(git -C "$repo" merge-base HEAD "$base" 2>/dev/null) || { echo "$name: NOT SQUASHED, no merge base with $base"; exit 0; }
count=$(git -C "$repo" rev-list --count "$mb..HEAD")
[ "$count" -gt 0 ] || { echo "$name: nothing to squash, no commit since the base"; exit 0; }
# of the commits to squash, those the upstream already has. The upstream's other commits are not the branch's: a
# worktree cut from origin/<default> tracks that branch until its first push with -u, and the base moves on
if up=$(git -C "$repo" rev-parse -q --verify '@{u}' 2>/dev/null); then
  pushed=$((count - $(git -C "$repo" rev-list --count HEAD --not "$up" "$mb")))
  if [ "$pushed" -gt 0 ]; then
    echo "$name: NOT SQUASHED, $pushed of this branch's commits are on its upstream: a squash would need a force-push, which is the user's call"
    exit 0
  fi
fi
git -C "$repo" diff --cached --quiet || { echo "$name: NOT SQUASHED, the index holds staged changes: commit or unstage them first"; exit 0; }
orig=$(git -C "$repo" rev-parse HEAD)
echo "$name: squashing $count commit(s) since $(git -C "$repo" rev-parse --short "$mb"):"
git -C "$repo" log --no-show-signature --format='   %h %s' "$mb..HEAD"
git -C "$repo" reset -q --soft "$mb"
if out=$(git -C "$repo" commit -q -m "$msg" 2>&1); then
  echo "$name: $(git -C "$repo" log -1 --no-show-signature --format='%h %s'); before the squash: $(git -C "$repo" rev-parse --short "$orig") (in the reflog)"
else
  # a hook refused the commit: put the branch back where it was
  git -C "$repo" reset -q --soft "$orig"
  echo "$name: NOT SQUASHED, the commit failed and the branch is back at $(git -C "$repo" rev-parse --short "$orig"):"
  printf '%s\n' "$out" | head -n 15 | sed 's/^/   /'
fi
exit 0
