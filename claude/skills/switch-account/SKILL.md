---
name: switch-account
description: Resume this Claude Code session under another account (claude, clj, cls or cld) in the same Rex tab. Use when the user runs /switch-account, or asks to switch, move or continue this session on another Claude account.
argument-hint: "<claude|clj|cls|cld>"
---

# switch-account

Reopen this exact session (same id, history and name) under another account. The tab
stays; this pane closes and a new pane resumes the session as the chosen account.

## Steps

1. Take the account from the argument: `claude`, `clj`, `cls` or `cld`. If none was
   given, ask the user which one with AskUserQuestion, one option per account.

2. Run the script with that account as its only argument:

   ```sh
   bash "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills/switch-account/scripts/switch.sh" <account>
   ```

3. On success, reply with one line only, e.g. `Switching to cld. This pane closes now.`

## Rules

- Run nothing after the script succeeds. This pane closes about a second later.
- On failure, show the script's error line. Do not retry another way.
- Rex only. Outside a Rex pane the script stops with an error.
