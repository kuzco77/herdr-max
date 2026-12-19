---
name: fork-done
description: Finish a fork branch opened by fork-question. Writes a short summary of what was asked and learned in this branch, sends it back to the parent pane, and closes this pane. Use when the user runs /fork-done or says they are done with the branch.
argument-hint: "[--keep]"
---

# fork-done

Only valid inside a branch pane (env `FORK_SUMMARY`, `FORK_PARENT`, `FORK_MUX` are set). If not,
say so in one line and stop.

## Steps

1. Get the summary path: `echo "$FORK_SUMMARY"`.

2. Write the summary to that path with the Write tool. Cover only the messages after the fork
   point (what the user asked in this branch), not the shared history. Keep it under 15 lines:

   ```markdown
   # Branch: <topic>

   ## Asked
   - <each question asked in this branch, one line each, nested ones included>

   ## Takeaways
   - <at most 5 bullets: the concepts the user now understands, in plain words>

   ## Still open
   - <unresolved points, or "none">
   ```

3. Run the close script. Pass `--keep` only if the user passed it (keeps this pane open):

   ```sh
   bash "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills/fork-done/scripts/fork-close.sh"
   ```

4. Reply with one line. This pane closes about 2 seconds later unless `--keep` was given.

## Rules

- No secrets, credentials, or customer data in the summary.
- On script error, show the error line and the summary path. Do not close the pane another way.
