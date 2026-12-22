#!/bin/bash
# The state of a plugin of the official catalog, and its install:
#   plugin.sh state <plugin>...
#   plugin.sh add <plugin>
# state prints one line per plugin: on, off, not installed, or not checked with the reason. It also names a catalog
# that is not there, when a plugin is not installed. add enables a plugin that is off, or installs a plugin that is
# not there, for all projects of the user. Before an install it adds a catalog that is not there. A failure prints
# the error text of the CLI. It always exits 0.
catalog=claude-plugins-official
# a VS Code session can have only the CLI inside the extension
cli=$(command -v claude) || cli=$CLAUDE_CODE_EXECPATH

usage() { echo "usage: plugin.sh state <plugin>... | add <plugin>"; exit 0; }

# entries <list command>...: "<id or name> on|off" for each entry of a JSON list of the CLI; fails when it is no list
entries() {
  "$cli" plugin "$@" --json </dev/null 2>/dev/null | python3 -I -c '
import json, sys
for entry in json.load(sys.stdin):
    print(entry.get("id") or entry["name"], "on" if entry.get("enabled") else "off")' 2>/dev/null
}

# sets list, the plugins that are there, or why, the reason that there is no list
load() {
  list= why=
  if [ -z "$cli" ]; then why="no claude command"
  elif ! command -v python3 >/dev/null; then why="no python3 to read the plugin list"
  else list=$(entries list) || why="claude plugin list gave no list that make can read"
  fi
}

# a plugin can have an entry per scope, so on goes first
state_of() {
  if [ -n "$why" ]; then echo "not checked: $why"
  elif grep -qxF "$1@$catalog on" <<< "$list"; then echo on
  elif grep -qxF "$1@$catalog off" <<< "$list"; then echo off
  else echo "not installed"
  fi
}

# a list of catalogs that make cannot read does not show that the catalog is absent
no_catalog() {
  local names
  names=$(entries marketplace list) && ! grep -q "^$catalog " <<< "$names"
}

install() {
  if no_catalog; then "$cli" plugin marketplace add "anthropics/$catalog" </dev/null || return; fi
  "$cli" plugin install "$1@$catalog" </dev/null
}

mode=$1
[ "$#" -gt 0 ] && shift
case "$mode" in
state)
  [ "$#" -gt 0 ] || usage
  load
  absent=
  for plugin in "$@"; do
    state=$(state_of "$plugin")
    echo "$plugin: $state"
    [ "$state" != "not installed" ] || absent=1
  done
  if [ -n "$absent" ] && no_catalog; then echo "catalog: $catalog is not there"; fi
  ;;
add)
  [ "$#" -eq 1 ] || usage
  load
  text=
  case "$(state_of "$1")" in
  off) text=$("$cli" plugin enable "$1@$catalog" </dev/null 2>&1) ;;
  "not installed") text=$(install "$1" 2>&1) ;;
  esac
  load
  state=$(state_of "$1")
  if [ "$state" = on ]; then echo "$1: on; a new session sees it, and this one after /reload-plugins"
  else
    echo "$1: FAILED, $state"
    [ -z "$text" ] || printf '%s\n' "$text" | sed 's/^/  /'
  fi
  ;;
*) usage ;;
esac
exit 0
