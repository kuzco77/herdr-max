#!/usr/bin/env bash
# Report a finished fork branch back to its parent pane, then close this pane.
# Usage: fork-close.sh [--keep]
set -euo pipefail

die() { echo "fork-close: $*" >&2; exit 1; }

keep=false
[[ "${1:-}" == "--keep" ]] && keep=true
delay="${FORK_CLOSE_DELAY:-2}"

summary="${FORK_SUMMARY:-}"
parent="${FORK_PARENT:-}"
mux="${FORK_MUX:-}"
[[ -n "$summary" && -n "$parent" && -n "$mux" ]] || die "this pane is not a fork branch (FORK_* not set)"
[[ -s "$summary" ]] || die "summary not written yet: $summary"

# This pane's own address, checked before anything is sent.
case "$mux" in
  rex) self="${REX_BLOCK:-}" ;;
  herdr) self="${HC_TERMINAL_ID:-}" ;;
  *) die "unknown FORK_MUX: $mux" ;;
esac
$keep || [[ -n "$self" ]] || die "cannot tell which pane to close (no REX_BLOCK / HC_TERMINAL_ID); rerun with --keep"

msg="[fork-return] Branch finished. Read $summary and reply with a recap of at most 5 lines, then one line on where we left off in this conversation."

# The close runs detached and late, so this script (and Claude's turn) can finish first.
if [[ "$mux" == rex ]]; then
  rex block inspect "$parent" >/dev/null 2>&1 || die "parent pane $parent is gone; summary kept at $summary"
  rex send -b "$parent" "$msg"
  rex send-key -b "$parent" enter
  $keep || nohup sh -c 'sleep "$1"; rex block close "$2"' _ "$delay" "$self" >/dev/null 2>&1 &
else
  hc send "$parent" "$msg" >/dev/null || die "could not reach parent terminal $parent; summary kept at $summary"
  $keep || nohup sh -c 'sleep "$1"; hc kill "$2"' _ "$delay" "$self" >/dev/null 2>&1 &
fi

echo "reported to $parent (mux=$mux, keep=$keep)"
