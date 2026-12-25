#!/bin/bash
# The lines in the VS Code settings that open the pages of make as a tab. <data> is the data folder of the plugin:
#   vscode.sh check <data>    one line: ok | missing: <the lines> | no: kept | not checked: <why>
#   vscode.sh add             adds the missing lines to the settings of the user, and changes no other text
#   vscode.sh no <data>       keeps the user's no for this computer, so that check does not say missing again
# check always exits 0. When add or no fails, it exits with a code that is not 0.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/lib.sh"

case "$1" in
check)
  why=$(no_python)
  if [ -n "$why" ]; then echo "not checked: $why"; else python vscode.py "$@"; fi ;;
add|no) python vscode.py "$@" ;;
*) echo "usage: vscode.sh check <data> | add | no <data>"; exit 1 ;;
esac
