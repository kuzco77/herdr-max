#!/usr/bin/env bash
# Install (or remove) the auto-accept supervisor as a user service.
#
#   accept/scripts/install-supervisor.sh              install / reinstall and start
#   accept/scripts/install-supervisor.sh --uninstall
#   accept/scripts/install-supervisor.sh --remove-old   only remove the herdr-max service
#
# macOS: launchd user agent ~/Library/LaunchAgents/dev.kuzco77.terminal-max-supervisor.plist
# Linux: systemd user unit ~/.config/systemd/user/terminal-max-supervisor.service
# Both restart it after a crash or reboot. It runs supervisor.py from this checkout,
# so re-run this after moving the checkout.
# Logs: ~/.local/state/terminal-max/accept/supervisor.log
# Install and --uninstall both remove the service under its name from before the
# rename (herdr-max), so two supervisors never answer the same prompt.
set -euo pipefail

label="dev.kuzco77.terminal-max-supervisor"
unit="terminal-max-supervisor.service"
old_label="dev.kuzco77.herdr-max-supervisor"
old_unit="herdr-max-supervisor.service"
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
state_dir="${HERDR_ACCEPT_STATE_DIR:-$HOME/.local/state/terminal-max/accept}"
plist="$HOME/Library/LaunchAgents/$label.plist"
unit_file="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/$unit"
os="$(uname)"

# Services start with a bare PATH; ~/.local/bin is where herdr, hc and herdr-core usually live.
export PATH="$HOME/.local/bin:$PATH"

die() {
  echo "$*" >&2
  exit 1
}

# remove_service <launchd label> <systemd unit>: stop it and delete its file. Prints
# "removed <name>" when there was one.
remove_service() {
  local file
  case "$os" in
    Darwin)
      file="$HOME/Library/LaunchAgents/$1.plist"
      [ -f "$file" ] || return 0
      launchctl bootout "gui/$(id -u)/$1" 2>/dev/null || true
      rm -f "$file"
      echo "removed $1"
      ;;
    Linux)
      file="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/$2"
      [ -f "$file" ] || return 0
      systemctl --user disable --now "$2" 2>/dev/null || true
      rm -f "$file"
      systemctl --user daemon-reload 2>/dev/null || true
      echo "removed $2"
      ;;
  esac
}

uninstall() {
  remove_service "$old_label" "$old_unit"
  remove_service "$label" "$unit" >/dev/null
  echo "removed supervisor"
}

if [ "${1:-}" = "--uninstall" ]; then
  uninstall
  exit 0
fi
# --remove-old: only stop and remove the herdr-max service (setup does this before it
# moves the old state, so the old supervisor cannot write to it during the move).
if [ "${1:-}" = "--remove-old" ]; then
  remove_service "$old_label" "$old_unit"
  exit 0
fi

python3_bin="$(command -v python3)" || die "python3 not on PATH"
herdr_bin="$(command -v herdr || true)"
hc_bin="$(command -v hc || command -v herdr-core || true)"
[ -n "$herdr_bin" ] || [ -n "$hc_bin" ] || die "hc (herdr-core) not found in ~/.local/bin or PATH. Open the Herdr app once so it installs hc, then run this again. (The herdr TUI is not needed.)"
[ -n "$hc_bin" ] || echo "note: no hc/herdr-core binary; only herdr TUI panes will be answered" >&2
# The Rex CLI, for Rex panes armed with ctrl+a y / u. On a Mac it lives inside the Rex
# Server app, which no service PATH has.
rex_mac_bin="$HOME/Library/Application Support/com.superlogical.rex/RexServer/Versions/Current/Rex Server.app/Contents/MacOS/rex"
rex_bin="$(command -v rex || true)"
[ -n "$rex_bin" ] || { [ -x "$rex_mac_bin" ] && rex_bin="$rex_mac_bin"; } || true

service_path="$HOME/.local/bin:/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin"
mkdir -p "$state_dir"

install_launchd() {
  local env_entries=""
  [ -n "$herdr_bin" ] && env_entries+="<key>HERDR_BIN_PATH</key><string>$herdr_bin</string>"
  [ -n "$hc_bin" ] && env_entries+="<key>HERDR_CORE_BIN</key><string>$hc_bin</string>"
  [ -n "$rex_bin" ] && env_entries+="<key>REX_BIN</key><string>$rex_bin</string>"
  mkdir -p "$(dirname "$plist")"
  cat >"$plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$label</string>
  <key>ProgramArguments</key>
  <array>
    <string>$python3_bin</string>
    <string>$repo/scripts/supervisor.py</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>$service_path</string>
    $env_entries
    <key>HERDR_ACCEPT_STATE_DIR</key><string>$state_dir</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>5</integer>
  <key>StandardOutPath</key><string>$state_dir/supervisor.log</string>
  <key>StandardErrorPath</key><string>$state_dir/supervisor.log</string>
</dict>
</plist>
PLIST
  local domain tries=0 error
  domain="gui/$(id -u)"
  launchctl bootout "$domain/$label" 2>/dev/null || true
  # bootout can return while a busy supervisor is still exiting; bootstrap then fails
  # with "5: Input/output error". Wait up to 10s for launchd to drop the job, then retry.
  while launchctl print "$domain/$label" >/dev/null 2>&1 && [ "$tries" -lt 20 ]; do
    tries=$((tries + 1))
    sleep 0.5
  done
  tries=0
  until error="$(launchctl bootstrap "$domain" "$plist" 2>&1)"; do
    tries=$((tries + 1))
    [ "$tries" -lt 5 ] || die "launchctl bootstrap failed 5 times: $error"
    sleep 1
  done
  launchctl kickstart -k "$domain/$label"
}

install_systemd() {
  command -v systemctl >/dev/null || die "systemctl not found; run $repo/scripts/supervisor.py under your own service manager"
  local env_lines=""
  [ -n "$herdr_bin" ] && env_lines+="Environment=HERDR_BIN_PATH=$herdr_bin"$'\n'
  [ -n "$hc_bin" ] && env_lines+="Environment=HERDR_CORE_BIN=$hc_bin"$'\n'
  [ -n "$rex_bin" ] && env_lines+="Environment=\"REX_BIN=$rex_bin\""$'\n'
  mkdir -p "$(dirname "$unit_file")"
  cat >"$unit_file" <<UNIT
[Unit]
Description=terminal-max auto-accept supervisor

[Service]
ExecStart=$python3_bin $repo/scripts/supervisor.py
Environment=PATH=$service_path
${env_lines}Environment=HERDR_ACCEPT_STATE_DIR=$state_dir
Restart=always
RestartSec=5
StandardOutput=append:$state_dir/supervisor.log
StandardError=append:$state_dir/supervisor.log

[Install]
WantedBy=default.target
UNIT
  systemctl --user daemon-reload
  systemctl --user enable "$unit" >/dev/null 2>&1
  systemctl --user restart "$unit"
  if [ "$(loginctl show-user "$(id -un)" -p Linger --value 2>/dev/null || true)" != "yes" ]; then
    echo "warning: user lingering is off, so the supervisor stops when you log out." >&2
    echo "Enable it with: loginctl enable-linger $(id -un)" >&2
  fi
}

remove_service "$old_label" "$old_unit"

case "$os" in
  Darwin) install_launchd ;;
  Linux) install_systemd ;;
  *) die "unsupported OS $os; run $repo/scripts/supervisor.py under your own service manager" ;;
esac

echo "installed supervisor ($os)"
echo "log: $state_dir/supervisor.log"
