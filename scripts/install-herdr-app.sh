#!/usr/bin/env bash
# Install (or remove) terminal-max in the Herdr desktop app (herdr-app).
#
#   scripts/install-herdr-app.sh              install / reinstall
#   scripts/install-herdr-app.sh --uninstall
#
# Links the terminal-max-prefix, terminal-max-accept, terminal-max-ids, terminal-max-claude,
# terminal-max-claude-restore and terminal-max-nvim mods into the app, clones the main layout
# as main-terminal-max with terminal-max-accept as the pane header, terminal-max-nvim in its
# link_handlers and a Settings > Look option "Open file links in" (Neovim / System
# default / Ask), and binds
# ctrl-a (prefix popup: tabs, panes, spaces, ...), ctrl-a y / u / shift-y (accept),
# ctrl-a i (ids), ctrl-a c (claude), ctrl-a r (restore Claude sessions).
# Bindings of the old tmux-prefix mod are replaced, not reported as conflicts.
# The Herdr window must be open (layout commands go through it). Answering is
# done by the supervisor: accept/scripts/install-supervisor.sh.
#
# main-terminal-max is a clone of main, and Herdr never updates clones. When it was
# cloned from an older Herdr, install rebuilds it from the shipped main (keeping
# its clicks and Settings > Look choices, which Herdr stores by layout name) and
# keeps the old file in $layout_backup_dir.
#
# Install records the layout shown before switching in
# $state_dir/herdr-app-prev-layout; uninstall switches back to it (else main).
# keys.json is copied once to keys.json.terminal-max-backup before the first edit.
#
# --uninstall first disarms every armed herdr-core terminal (local and remote).
# If one cannot be disarmed it exits 1 and removes nothing.
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
app_home="${HERDR_APP_HOME:-$HOME/.config/herdr-app}"
state_dir="${HERDR_ACCEPT_STATE_DIR:-$HOME/.local/state/terminal-max/accept}"
prev_layout_file="$state_dir/herdr-app-prev-layout"
layout_backup_dir="$HOME/.local/state/terminal-max/layouts"
mod="terminal-max-accept"
mod_sources=(
  "prefix/herdr-app/terminal-max-prefix"
  "accept/herdr-app/terminal-max-accept"
  "ids/herdr-app/terminal-max-ids"
  "claude/herdr-app/terminal-max-claude"
  "claude/herdr-app/terminal-max-claude-restore"
  "nvim/herdr-app/terminal-max-nvim"
)
link_mod="terminal-max-nvim"
layout_name="main-terminal-max"
layout="$app_home/layouts/$layout_name.json"
keys="$app_home/keys.json"
config="$repo/scripts/herdr_app_config.py"

die() {
  echo "$*" >&2
  exit 1
}

read_status() {
  status="$(herdr-app status 2>&1)" || {
    echo "herdr-app status failed; open the Herdr window and run this again:" >&2
    echo "$status" >&2
    exit 1
  }
}

# `herdr-app do` prints its error JSON on stdout, so keep the output and show it on failure.
app_do() {
  local output
  output="$(herdr-app "do" "$@" 2>&1)" || {
    echo "herdr-app do $* failed:" >&2
    echo "$output" >&2
    return 1
  }
}

current_layout() {
  python3 "$config" status-layout <<<"$status"
}

# Clears the accept labels on every armed herdr-core terminal. Returns 1 when any
# listing or disarm fails; the caller must then keep the mod and keys installed.
disarm_core_terminals() {
  local hc_bin mode listing addresses address disarmed=0 failed=0
  hc_bin="${HERDR_CORE_BIN:-$(command -v hc || command -v herdr-core || true)}"
  if [ -z "$hc_bin" ]; then
    echo "no hc/herdr-core binary found; cannot check for armed terminals (set HERDR_CORE_BIN)" >&2
    return 0
  fi
  for mode in all permissions; do
    listing="$("$hc_bin" ls --json --label "accept=$mode")" || {
      echo "could not list terminals armed with accept=$mode: $listing" >&2
      return 1
    }
    addresses="$(python3 "$config" terminal-addresses <<<"$listing")" || {
      echo "could not read the list of terminals armed with accept=$mode" >&2
      return 1
    }
    while IFS= read -r address; do
      [ -n "$address" ] || continue
      if "$hc_bin" label "$address" accept= accept.at= >/dev/null; then
        disarmed=$((disarmed + 1))
      else
        echo "could not disarm $address" >&2
        failed=$((failed + 1))
      fi
    done <<<"$addresses"
  done
  if [ "$failed" -gt 0 ]; then
    echo "$failed armed terminal(s) could not be disarmed; nothing was removed. Disarm them, then run --uninstall again." >&2
    return 1
  fi
  echo "disarmed $disarmed herdr-core terminal(s)"
}

uninstall() {
  local current target switched=""
  disarm_core_terminals
  read_status
  current="$(current_layout)"
  target=main
  if [ -s "$prev_layout_file" ]; then
    target="$(<"$prev_layout_file")"
  fi

  if [ "$current" = "$layout_name" ]; then
    app_do layout.switch --name "$target" || {
      echo "could not switch back to layout '$target'; $layout, the mod link and the keys are kept." >&2
      echo "Fix the cause above, or delete $prev_layout_file to fall back to 'main', then run --uninstall again." >&2
      exit 1
    }
    switched=" (layout shown: $target)"
  fi

  if [ -f "$keys" ]; then
    python3 "$config" remove-keys "$keys"
  else
    echo "no $keys; no keys to remove"
  fi
  rm -f "$layout" "$prev_layout_file"
  local source link
  for source in "${mod_sources[@]}"; do
    link="$app_home/mods/$(basename "$source")"
    if [ -L "$link" ]; then
      rm "$link"
    fi
  done
  echo "removed terminal-max mods, $layout_name and its keys$switched"
}

# Polls the app's own error list: it re-reads edited files live, so give it a moment.
wait_for_clean_status() {
  local _
  for _ in 1 2 3 4 5 6; do
    read_status
    python3 "$config" status-errors <<<"$status" >&2 || die "herdr-app reported errors after the install (above); run --uninstall to roll back"
    sleep 0.5
  done
}

install() {
  local current
  read_status
  # Fail before touching anything: a key conflict or bad keys.json must not leave a half-installed layout.
  python3 "$config" check-keys "$keys"

  local source link
  for source in "${mod_sources[@]}"; do
    link="$app_home/mods/$(basename "$source")"
    if [ -e "$link" ] && [ ! -L "$link" ]; then
      die "$link exists and is not our link; move it away first"
    fi
  done
  mkdir -p "$app_home/mods"
  for source in "${mod_sources[@]}"; do
    link="$app_home/mods/$(basename "$source")"
    ln -sfn "$repo/$source" "$link"
    herdr-app check "$link"
  done

  current="$(current_layout)"
  if [ "$current" != "$layout_name" ]; then
    mkdir -p "$state_dir"
    printf '%s\n' "$current" >"$prev_layout_file"
  fi

  if [ ! -f "$layout" ]; then
    app_do layout.clone --name main --as "$layout_name"
    [ -f "$layout" ] || die "layout.clone reported success but $layout does not exist"
  else
    python3 "$config" refresh-layout "$layout" "$app_home/layouts/main.json" "$(herdr-app --version)" "$layout_backup_dir"
  fi
  python3 "$config" set-header "$layout" "$mod"
  python3 "$config" add-link-handler "$layout" "$link_mod"
  # A layout copied from main-herdr-max still lists the mod's name from before the rename.
  python3 "$config" remove-link-handler "$layout" herdr-max-nvim
  python3 "$config" set-file-links-option "$layout"
  app_do layout.switch --name "$layout_name"

  python3 "$config" add-keys "$keys"
  wait_for_clean_status

  echo "installed terminal-max mods (layout $layout_name, keys ctrl-a and ctrl-a y / u / shift-y / i / c / r, file links: Settings > Look > Open file links in)"
}

command -v herdr-app >/dev/null || die "herdr-app not on PATH"

if [ "${1:-}" = "--uninstall" ]; then
  uninstall
else
  install
fi
