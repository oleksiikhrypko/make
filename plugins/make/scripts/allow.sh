#!/bin/bash
# The two lines in the settings of Claude Code that let make run its scripts and read its files with no question in the
# modes default and acceptEdits. <data> is the data folder of the plugin:
#   allow.sh check <data>    one line: ok | missing: <the lines> | no: kept | broken: <why>; the lines: <the lines> |
#                            not checked: <why>
#   allow.sh add             adds the missing lines to the settings of the user, and changes no other text
#   allow.sh no <data>       keeps the user's no for this computer, so that check does not say missing again
# check always exits 0. When add or no fails, it exits with a code that is not 0.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/lib.sh"

case "$1" in
check)
  why=$(no_python)
  if [ -n "$why" ]; then echo "not checked: $why"; else python allow.py "$@"; fi ;;
add|no) python allow.py "$@" ;;
*) echo "usage: allow.sh check <data> | add | no <data>"; exit 1 ;;
esac
