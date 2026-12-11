#!/usr/bin/env bash
# Install (or remove) the auto-accept supervisor as a user service.
#
#   accept/scripts/install-supervisor.sh              install / reinstall and start
#   accept/scripts/install-supervisor.sh --uninstall
#
# macOS: launchd user agent ~/Library/LaunchAgents/dev.kuzco77.herdr-max-supervisor.plist
# Linux: systemd user unit ~/.config/systemd/user/herdr-max-supervisor.service
# Both restart it after a crash or reboot. It runs supervisor.py from this checkout,
# so re-run this after moving the checkout.
# Logs: ~/.local/state/herdr-max/accept/supervisor.log
set -euo pipefail

label="dev.kuzco77.herdr-max-supervisor"
unit="herdr-max-supervisor.service"
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
state_dir="${HERDR_ACCEPT_STATE_DIR:-$HOME/.local/state/herdr-max/accept}"
plist="$HOME/Library/LaunchAgents/$label.plist"
unit_file="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/$unit"
os="$(uname)"

# Services start with a bare PATH; ~/.local/bin is where herdr, hc and herdr-core usually live.
export PATH="$HOME/.local/bin:$PATH"

die() {
  echo "$*" >&2
  exit 1
}

uninstall() {
  case "$os" in
    Darwin)
      launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
      rm -f "$plist"
      ;;
    Linux)
      systemctl --user disable --now "$unit" 2>/dev/null || true
      rm -f "$unit_file"
      systemctl --user daemon-reload 2>/dev/null || true
      ;;
  esac
  echo "removed supervisor"
}

if [ "${1:-}" = "--uninstall" ]; then
  uninstall
  exit 0
fi

python3_bin="$(command -v python3)" || die "python3 not on PATH"
herdr_bin="$(command -v herdr || true)"
hc_bin="$(command -v hc || command -v herdr-core || true)"
[ -n "$herdr_bin" ] || [ -n "$hc_bin" ] || die "neither herdr nor hc/herdr-core found; nothing for the supervisor to watch"
[ -n "$herdr_bin" ] || echo "note: no herdr TUI binary; only herdr-core terminals will be answered" >&2
[ -n "$hc_bin" ] || echo "note: no hc/herdr-core binary; only herdr TUI panes will be answered" >&2

service_path="$HOME/.local/bin:/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin"
mkdir -p "$state_dir"

install_launchd() {
  local env_entries=""
  [ -n "$herdr_bin" ] && env_entries+="<key>HERDR_BIN_PATH</key><string>$herdr_bin</string>"
  [ -n "$hc_bin" ] && env_entries+="<key>HERDR_CORE_BIN</key><string>$hc_bin</string>"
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
  local domain
  domain="gui/$(id -u)"
  launchctl bootout "$domain/$label" 2>/dev/null || true
  launchctl bootstrap "$domain" "$plist"
  launchctl kickstart -k "$domain/$label"
}

install_systemd() {
  command -v systemctl >/dev/null || die "systemctl not found; run $repo/scripts/supervisor.py under your own service manager"
  local env_lines=""
  [ -n "$herdr_bin" ] && env_lines+="Environment=HERDR_BIN_PATH=$herdr_bin"$'\n'
  [ -n "$hc_bin" ] && env_lines+="Environment=HERDR_CORE_BIN=$hc_bin"$'\n'
  mkdir -p "$(dirname "$unit_file")"
  cat >"$unit_file" <<UNIT
[Unit]
Description=herdr-max auto-accept supervisor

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

case "$os" in
  Darwin) install_launchd ;;
  Linux) install_systemd ;;
  *) die "unsupported OS $os; run $repo/scripts/supervisor.py under your own service manager" ;;
esac

echo "installed supervisor ($os)"
echo "log: $state_dir/supervisor.log"
