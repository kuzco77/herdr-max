#!/usr/bin/env bash
# Action entrypoint. Resolve the focused workspace before the popup steals focus,
# then open the picker popup with that workspace id in its environment.
set -euo pipefail

herdr_bin="${HERDR_BIN_PATH:-herdr}"

workspace=$("$herdr_bin" workspace list \
  | python3 -c 'import sys,json;print(next((w["workspace_id"] for w in json.load(sys.stdin)["result"]["workspaces"] if w.get("focused")),""))')

if [ -z "$workspace" ]; then
  "$herdr_bin" notification show "no focused workspace" --position top-right --sound none >/dev/null 2>&1 || true
  exit 1
fi

exec "$herdr_bin" plugin pane open \
  --plugin terminal-max \
  --entrypoint claude \
  --placement popup \
  --width 60 \
  --height 14 \
  --env "HERDR_CLAUDE_WORKSPACE=$workspace" \
  --focus
