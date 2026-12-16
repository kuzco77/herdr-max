#!/usr/bin/env bash
# Popup body. One screen: type the tab + Claude session name, pick an account
# (claude / clj / cls / cld), press Enter. Creates the tab and runs `<alias> -n <name>` in it.
# Matches the herdr-app mod (claude/herdr-app/terminal-max-claude/main.js).
#
# Keys: type = name, backspace / ctrl-u / ctrl-w = edit, up/down or tab/shift-tab
# = account, Enter = open, Esc = cancel.
#
# claude is the plain CLI; clj / cls / cld are zsh functions from ~/.zshrc.local, so the
# command is typed into the new tab's interactive shell via `herdr pane run`.
set -euo pipefail

herdr_bin="${HERDR_BIN_PATH:-herdr}"
workspace="${HERDR_CLAUDE_WORKSPACE:?HERDR_CLAUDE_WORKSPACE not set; open via the plugin action}"

aliases=(claude clj cls cld)
owners=(default jake james daniel)
default_name="claude"

bold=$'\e[1m'; dim=$'\e[2m'; cyan=$'\e[36m'; reset=$'\e[0m'; reverse=$'\e[7m'

name=""
selected=0
input_row=4
input_col=11

draw() {
  printf '\e[H\e[J'
  printf '%s new claude tab %s\n\n' "$bold" "$reset"
  printf '  %stab + session name (empty = "%s")%s\n' "$dim" "$default_name" "$reset"
  printf '  %sname:%s  %s\n\n' "$cyan" "$reset" "$name"
  local i
  for i in "${!aliases[@]}"; do
    if [ "$i" -eq "$selected" ]; then
      printf '  %s›%s %s %-6s %s %s%s%s\n' "$cyan" "$reset" "$reverse" "${aliases[$i]}" "$reset" "$dim" "${owners[$i]}" "$reset"
    else
      printf '     %-6s  %s%s%s\n' "${aliases[$i]}" "$dim" "${owners[$i]}" "$reset"
    fi
  done
  printf '\n  %s↑↓ / tab%s account   %senter%s open   %sesc%s cancel' \
    "$cyan" "$reset" "$cyan" "$reset" "$cyan" "$reset"
  printf '\e[%d;%dH' "$input_row" $((input_col + ${#name}))
}

select_account() {
  local count=${#aliases[@]}
  selected=$(( (selected + $1 + count) % count ))
}

launch() {
  local trimmed label cmd quoted_name tab pane
  trimmed="${name#"${name%%[![:space:]]*}"}"
  trimmed="${trimmed%"${trimmed##*[![:space:]]}"}"
  if [ -z "$trimmed" ]; then
    label="$default_name"
    cmd="${aliases[$selected]}"
  else
    label="$trimmed"
    printf -v quoted_name '%q' "$trimmed"
    cmd="${aliases[$selected]} -n $quoted_name"
  fi

  read -r tab pane < <("$herdr_bin" tab create --workspace "$workspace" --label "$label" \
    | python3 -c 'import sys,json;r=json.load(sys.stdin)["result"];print(r["tab"]["tab_id"],r["root_pane"]["pane_id"])')

  "$herdr_bin" pane run "$pane" "$cmd"
  "$herdr_bin" tab focus "$tab"
  exit 0
}

# Empty result means a bare Esc press, not an escape sequence.
read_escape() {
  local seq="" ch
  while IFS= read -rsn1 -t 0.05 ch; do
    seq+="$ch"
    case "$ch" in
      [A-Za-z~]) break ;;
    esac
  done
  printf '%s' "$seq"
}

while true; do
  draw
  IFS= read -rsn1 -d '' key
  case "$key" in
    $'\r'|$'\n') launch ;;
    $'\t') select_account 1 ;;
    $'\x7f'|$'\b') name="${name%?}" ;;
    $'\x15') name="" ;;
    $'\x17')
      name="${name%"${name##*[![:space:]]}"}"
      name="${name%"${name##*[[:space:]]}"}"
      ;;
    $'\e')
      case "$(read_escape)" in
        "") exit 0 ;;
        "[A"|"OA") select_account -1 ;;
        "[B"|"OB") select_account 1 ;;
        "[Z") select_account -1 ;;
      esac
      ;;
    [[:cntrl:]]) ;;
    *) name+="$key" ;;
  esac
done
