---
name: fork-question
description: Open a side branch of the current Claude conversation in a split Rex or Herdr pane, so the user can ask nested follow-up questions while the current answer stays on screen. Use when the user runs /fork-question, or asks to fork, branch off, or ask a side question in a new pane.
argument-hint: "[--right|--below] [question]"
---

# fork-question

Open a forked copy of this session (full history) beside the current pane. The user asks the
side question there; this pane stays untouched.

## Steps

1. Run the script with the user's question as one single-quoted argument (or no argument if
   none was given). Inside the single quotes, write every `'` in the question as `'\''`
   (`what's` becomes `'what'\''s'`). Nothing else needs escaping: `$`, `"`, `!` and
   backticks stay as they are.

   ```sh
   bash "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills/fork-question/scripts/fork-open.sh" '<question>'
   ```

   If the user's arguments start with `--right` or `--below`, pass that flag first, unquoted
   and separate from the question:

   ```sh
   bash "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills/fork-question/scripts/fork-open.sh" --below '<question>'
   ```

   Without a flag the branch opens to the right, or below when this pane is already a branch.

2. On success, reply with one line only, e.g.
   `Branch opened beside this pane. Run /fork-done there when finished.`

## Rules

- Do NOT answer the question in this pane. The branch answers it. Answering here defeats the
  purpose (it pushes the current answer off screen).
- On failure, show the script's error line. Do not retry with a different mechanism.
- Nesting works: running /fork-question inside a branch opens a branch of that branch.
