#!/bin/bash
# The plugin's UserPromptSubmit hook: title.sh < <the hook's JSON input>
# For a prompt with a line that starts with /make:task, it prints the JSON that sets the session title to
# "<task>: <next>". It runs on every prompt of every project, so any other prompt, and a State block with no task,
# print nothing. It always exits 0: an exit 2 blocks the prompt.

# bash prints a job message such as "Terminated: 15" when it kills a background job, also with no wait
exec 2>/dev/null
# read takes a pipe one byte at a time. In a UTF-8 locale, the time of a case in bash 3.2 grows with the square of the size.
input=$(cat)
has_command() { local LC_ALL=C; case $input in *"/make:task"*) return 0 ;; esac; return 1; }
has_command || exit 0
[ -n "$CLAUDE_PROJECT_DIR" ] && [ -d "$CLAUDE_PROJECT_DIR" ] || exit 0

# a "prompt" key that follows {, a comma or white space: inside a JSON string each quote is escaped
printf '%s' "$input" | awk '
  { text = text (NR > 1 ? "\n" : "") $0 }
  END {
    if (!match(text, /(^|[{,[:space:]])"prompt"[[:space:]]*:[[:space:]]*"/)) exit 1
    rest = substr(text, RSTART + RLENGTH)
    if (!match(rest, /^([^"\\]|\\.)*"/)) exit 1
    prompt = substr(rest, 1, RLENGTH - 1)
    # the prompt stays escaped: gsub in macOS awk takes a time that grows with the square of its matches.
    # A line starts after \n, unless the backslash of that \n is itself escaped.
    exit !match(prompt, /(^|\n|(^|[^\\])(\\\\)*\\n)\\?\/make:task([[:space:]]|\\[nrt]|$)/)
  }' || exit 0

here=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp "${TMPDIR:-/tmp}/mw-title.XXXXXX") || exit 0
"$here/resolve.sh" "$CLAUDE_PROJECT_DIR" > "$tmp" &
pid=$!
( sleep 5; kill "$pid" ) >/dev/null &
dog=$!
wait "$pid"
rc=$?
kill "$dog"
# the State block ends at next:; at next: spec, task.md follows it
title=$(awk '/^task=/ && task == "" { task = substr($0, 6) }
             /^next: / { next_step = substr($0, 7); exit }
             END {
               if (task == "" || next_step == "") exit
               title = next_step ~ /^none($|:)/ ? task : task ": " next_step
               gsub(/\\/, "\\\\", title); gsub(/"/, "\\\"", title)
               print title
             }' "$tmp")
rm -f "$tmp"
[ "$rc" = 0 ] && [ -n "$title" ] || exit 0
printf '{"hookSpecificOutput":{"hookEventName":"UserPromptSubmit","sessionTitle":"%s"}}\n' "$title"
exit 0
