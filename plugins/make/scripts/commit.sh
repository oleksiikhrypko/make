#!/bin/bash
# The flow's own commits in a task's repo:
#   commit.sh wip <workspace> <task> <label> <repo> <file>...   one "<task>: wip <label>" commit of exactly these files
#   commit.sh squash <workspace> <repo> <message> [<base|->]    the commits after the base, or after the pushed
#                                                               commits and the newest merge after them, into one,
#                                                               with <message>
#   commit.sh plan <workspace> <repo> [<base|->]                what finish will do: the squash, how far the base
#                                                               moved on, a rebase or a merge; changes nothing
# <repo> is a repo: line's path (. is the workspace itself); a <file> is absolute or relative to the workspace;
# <base> only when the task branched from another ref than origin/HEAD: without it a squash would take that ref's
# own commits for the task's.
# A wip commit is a save point that a later squash removes, so it skips the hooks (--no-verify); the squashed commit
# runs them. Nothing here pushes. All refuse the remote's default branch, a detached HEAD and a rebase, merge or
# cherry-pick in progress. The branch's commits on the remote stay as they are: squash takes only the commits after
# them, and after the newest merge that follows them; plan says merge for such a branch, so that no pushed commit is
# rewritten, and rebase for one with no commit on the remote.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/lib.sh"
mode=$1 feature=${2%/}
usage() { echo "usage: commit.sh wip <workspace> <task> <label> <repo> <file>... | squash <workspace> <repo> <message> [<base|->] | plan <workspace> <repo> [<base|->]"; exit 0; }
stop="NOT COMMITTED"
case "$mode" in
  wip) ticket=$3 label=$4 rel=$5; [ "$#" -ge 6 ] || usage; shift 5 ;;
  squash) rel=$3 msg=$4 base=$5; [ "$#" -ge 4 ] && [ "$#" -le 5 ] && [ -n "$msg" ] || usage ;;
  plan) rel=$3 base=$4 stop=STOP; [ "$#" -ge 3 ] && [ "$#" -le 4 ] || usage ;;
  *) usage ;;
esac
repo="$feature/$rel"; repo=${repo%/.}
name=$rel; [ "$rel" = . ] && name=ROOT
[ -e "$repo/.git" ] || { echo "$name: $stop, no repo at $repo"; exit 0; }

branch=$(git -C "$repo" symbolic-ref -q --short HEAD)
default=$(git -C "$repo" symbolic-ref -q --short refs/remotes/origin/HEAD)
default=${default#origin/}
gd=$(git -C "$repo" rev-parse --absolute-git-dir 2>/dev/null)
if [ -z "$branch" ]; then echo "$name: $stop, HEAD is detached"; exit 0; fi
if [ "$branch" = "${default:-main}" ]; then echo "$name: $stop, on the default branch $branch"; exit 0; fi
for f in rebase-merge rebase-apply MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD; do
  [ -e "$gd/$f" ] && { echo "$name: $stop, a rebase, merge or pick is in progress ($f)"; exit 0; }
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
if [ "$mode" = plan ]; then fetch_base "$repo" "$base" || echo "$name: FETCH FAILED: $base may be stale"; fi
mb=$(git -C "$repo" merge-base HEAD "$base" 2>/dev/null) || {
  if [ "$mode" = plan ]; then echo "$name: STOP, no merge base with $base"; else echo "$name: NOT SQUASHED, no merge base with $base"; fi
  exit 0
}

if [ "$mode" = plan ]; then own_spec "$rel"; branch_counts "$repo" "$base" "$mb" "${own[@]}"; fi
squash_point "$repo" "$base" "$mb"
count=$(git -C "$repo" rev-list --count "$point..HEAD")

if [ "$mode" = plan ]; then
  if [ -n "$diverged" ]; then echo "$name: squash: STOP, the branch and its upstream $ref have diverged"
  elif [ "$count" = 0 ]; then echo "$name: squash: nothing"
  else
    echo "$name: squash: $count commit(s) after $(git -C "$repo" rev-parse --short "$point") ($why)"
    git -C "$repo" log --no-show-signature --format='   %h %s' "$point..HEAD"
  fi
  if [ "$behind" -gt 0 ]; then echo "$name: $base is $behind commit(s) ahead of the branch"; else echo "$name: $base did not move"; fi
  if [ "$behind" = 0 ]; then echo "$name: action: none, the base did not move"
  elif [ "$pushed" -gt 0 ]; then echo "$name: action: merge, $pushed of the branch's commits are on the remote $ref"
  else echo "$name: action: rebase, no commit of the branch is on its upstream"
  fi
  [ "$open" = 0 ] || echo "$name: $open tracked file(s) changed and not committed"
  exit 0
fi

[ -z "$diverged" ] || { echo "$name: NOT SQUASHED, the branch and its upstream $ref have diverged"; exit 0; }
[ "$count" -gt 0 ] || { echo "$name: nothing to squash, no commit after $(git -C "$repo" rev-parse --short "$point") ($why)"; exit 0; }
git -C "$repo" diff --cached --quiet || { echo "$name: NOT SQUASHED, the index holds staged changes: commit or unstage them first"; exit 0; }
orig=$(git -C "$repo" rev-parse HEAD)
echo "$name: squashing $count commit(s) since $(git -C "$repo" rev-parse --short "$point"):"
git -C "$repo" log --no-show-signature --format='   %h %s' "$point..HEAD"
git -C "$repo" reset -q --soft "$point"
if out=$(git -C "$repo" commit -q -m "$msg" 2>&1); then
  echo "$name: $(git -C "$repo" log -1 --no-show-signature --format='%h %s'); before the squash: $(git -C "$repo" rev-parse --short "$orig") (in the reflog)"
else
  # a hook refused the commit: put the branch back where it was
  git -C "$repo" reset -q --soft "$orig"
  echo "$name: NOT SQUASHED, the commit failed and the branch is back at $(git -C "$repo" rev-parse --short "$orig"):"
  printf '%s\n' "$out" | head -n 15 | sed 's/^/   /'
fi
exit 0
