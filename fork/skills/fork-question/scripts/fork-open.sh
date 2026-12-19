#!/usr/bin/env bash
# Open a forked branch of the current Claude Code session in a split pane (Herdr or Rex).
# Usage: fork-open.sh [--right|--below] [question...]
#   Default: right for a first branch, below for a branch of a branch.
set -euo pipefail

die() { echo "fork-open: $*" >&2; exit 1; }

split=""
case "${1:-}" in
  --right) split=right; shift ;;
  --below) split=below; shift ;;
esac
question="${*:-}"
parent_sid="${CLAUDE_CODE_SESSION_ID:-}"
[[ -n "$parent_sid" ]] || die "CLAUDE_CODE_SESSION_ID is not set; run this from inside Claude Code"
config_dir="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
claude_bin="$(command -v claude)" || die "claude not found on PATH"

# projects/ is often a link shared by several accounts; -H follows it.
transcript="$(find -H "$config_dir/projects" -maxdepth 2 -name "$parent_sid.jsonl" -print -quit 2>/dev/null || true)"
[[ -n "$transcript" ]] || die "no transcript for session $parent_sid under $config_dir/projects"

# --resume only finds a session from the folder it was started in.
session_cwd="$(python3 -c '
import json, sys
with open(sys.argv[1], encoding="utf-8", errors="replace") as f:
    for line in f:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and entry.get("cwd"):
            print(entry["cwd"])
            break
' "$transcript")"
[[ -n "$session_cwd" && -d "$session_cwd" ]] || die "cannot resolve the session's working directory from $transcript"

branch_sid="$(python3 -c 'import uuid; print(uuid.uuid4())')"
depth=$(( ${FORK_DEPTH:-0} + 1 ))
if [[ -z "$split" ]]; then
  split=right
  (( depth > 1 )) && split=below
fi
forks_dir="$config_dir/forks"
mkdir -p "$forks_dir"
summary="$forks_dir/$branch_sid.md"

# Character-safe (not bytes) and on one line, whatever the locale.
label="$(python3 -c '
import sys
text = " ".join(sys.argv[1].split())
print("fork: " + text[:40] if text else "fork")
' "$question")"

claude_args=(--resume "$parent_sid" --fork-session --session-id "$branch_sid" --name "$label")
[[ -n "$question" ]] && claude_args+=(-- "$question")

# A new pane starts from the login environment, so the fork state goes in explicitly.
# CLAUDE_CONFIG_DIR only when the parent has one: setting it to ~/.claude is not the same
# as leaving it unset (Claude Code then keeps its global state and login elsewhere).
fork_env=("FORK_DEPTH=$depth" "FORK_SUMMARY=$summary")
[[ -n "${CLAUDE_CONFIG_DIR:-}" ]] && fork_env+=("CLAUDE_CONFIG_DIR=$CLAUDE_CONFIG_DIR")

# herdr-core wins over Rex when both are set, as everywhere else in terminal-max.
if [[ -n "${HC_TERMINAL_ID:-}" ]] && command -v herdr-app >/dev/null; then
  place=right
  [[ "$split" == below ]] && place=down
  argv_json="$(python3 -c 'import json, sys; print(json.dumps(sys.argv[1:]))' \
    env FORK_MUX=herdr "FORK_PARENT=$HC_TERMINAL_ID" "${fork_env[@]}" "$claude_bin" "${claude_args[@]}")"
  # terminal.open splits the focused pane; focus may have moved during Claude's turn.
  herdr-app "do" pane.focus --terminal "$HC_TERMINAL_ID" >/dev/null
  herdr-app "do" terminal.open --place "$place" --folder "$session_cwd" --name "$label" --argv "$argv_json" >/dev/null
  where="label=$label"
  mux=herdr
elif [[ -n "${REX_BLOCK:-}" ]] && command -v rex >/dev/null; then
  direction="$split"
  rex_env=(--env FORK_MUX=rex --env "FORK_PARENT=$REX_BLOCK")
  for kv in "${fork_env[@]}"; do rex_env+=(--env "$kv"); done
  block="$(rex split -b "$REX_BLOCK" --split="$direction" -c "$session_cwd" --label "$label" \
    "${rex_env[@]}" --json -- "$claude_bin" "${claude_args[@]}" \
    | python3 -c 'import json, sys; print((json.load(sys.stdin).get("block_ids") or [""])[0])')"
  where="pane=$block"
  mux=rex
else
  die "not inside Herdr (HC_TERMINAL_ID) or Rex (REX_BLOCK)"
fi

echo "branch=$branch_sid parent=$parent_sid depth=$depth mux=$mux $where summary=$summary"
