#!/usr/bin/env bash
# Resume the current Claude Code session under another account, in the same Rex tab.
#
# usage: switch.sh [--dry-run] <claude|clj|cls|cld>
#
# The accounts share one projects folder (~/.claude-<owner>/projects links to
# ~/.claude/projects), so `<alias> --resume <id>` finds a session any account started.
# A new pane opens beside this one and waits for this Claude to exit before resuming,
# so two Claudes never write the transcript at once; then this pane is closed. The new
# pane ends in an interactive zsh, like a ctrl+a c tab.
#
# --dry-run prints the resolved plan and the new pane's argv, one per line, and changes
# nothing.
set -euo pipefail

die() { echo "switch-account: $*" >&2; exit 1; }

dry_run=0
if [[ "${1:-}" == "--dry-run" ]]; then
  dry_run=1
  shift
fi
alias_name="${1:-}"

# alias -> config dir, the same table as sessions.py and the clj / cls / cld functions.
case "$alias_name" in
  claude) target_dir="$HOME/.claude" ;;
  clj) target_dir="$HOME/.claude-jake" ;;
  cls) target_dir="$HOME/.claude-james" ;;
  cld) target_dir="$HOME/.claude-daniel" ;;
  "") die "usage: switch.sh [--dry-run] <claude|clj|cls|cld>" ;;
  *) die "unknown account '$alias_name'; use claude, clj, cls or cld" ;;
esac

session_id="${CLAUDE_CODE_SESSION_ID:-}"
[[ -n "$session_id" ]] || die "CLAUDE_CODE_SESSION_ID is not set; run this from inside Claude Code"

config_dir="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
if [[ "${config_dir%/}" == "$target_dir" ]]; then
  die "this session already runs as $alias_name"
fi

transcript="$(find -H "$config_dir/projects" -maxdepth 2 -name "$session_id.jsonl" -print -quit 2>/dev/null || true)"
[[ -n "$transcript" ]] || die "no transcript for session $session_id under $config_dir/projects"

# --resume only finds a session from the folder it was started in.
session_cwd="$(grep -o -m1 '"cwd": *"[^"]*"' "$transcript" | head -1 | sed 's/^"cwd": *"//; s/"$//' || true)"
[[ -d "$session_cwd" ]] || die "cannot resolve the session's folder from $transcript"

old_block="${REX_BLOCK:-}"
if [[ $dry_run -eq 0 ]]; then
  [[ -n "$old_block" ]] || die "not inside a Rex pane (REX_BLOCK is not set)"
  command -v rex >/dev/null || die "rex not found on PATH"
fi

# $1 session id, $2 pid to wait for (empty: no wait). The aliases are zsh functions, so
# this runs in an interactive zsh; values arrive as arguments, never parsed as shell.
script='while [ -n "$2" ] && kill -0 "$2" 2>/dev/null; do sleep 0.2; done; unset CLAUDE_CONFIG_DIR CLAUDECODE CLAUDE_CODE_SESSION_ID CLAUDE_CODE_ENTRYPOINT; '"$alias_name"' --resume "$1"; exec zsh -i'
argv=(zsh -ic "$script" switch-account "$session_id" "${CLAUDE_PID:-}")

if [[ $dry_run -eq 1 ]]; then
  printf 'session=%s\ncwd=%s\nalias=%s\n' "$session_id" "$session_cwd" "$alias_name"
  printf '%s\n' "${argv[@]}"
  exit 0
fi

new_block="$(rex split -b "$old_block" -c "$session_cwd" --json -- "${argv[@]}" | jq -r '.block_ids[0] // empty')"
[[ -n "$new_block" ]] || die "rex split did not return a block"

echo "switching to $alias_name: session $session_id resumes in $new_block; closing $old_block"

# Detached so this command returns and Claude records its result before the pane closes.
nohup sh -c 'sleep 1; rex block close "$1"' switch-account "$old_block" >/dev/null 2>&1 &
disown
