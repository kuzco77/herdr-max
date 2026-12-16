# Rex port, batch 2: auto-accept in Rex panes, armed markers, Claude restore

Status: approved 2026-12-16. Implementation not started. Follows
[batch 1](rex-port-batch-1.md).

## Why

`terminal-max u` in a Rex pane fails with `not inside a Herdr terminal
($HC_TERMINAL_ID is unset): pass a TERMINAL`. The supervisor reads and answers only
herdr TUI panes (`herdr`) and herdr-core terminals (`hc`), so Rex panes cannot be
armed. Batch 2 adds Rex as a third source and shows the armed state where the user
looks: the pane label and Claude Code's status line.

## Before starting

Done: #13 rebased batch 1 and the rename onto `main` (with #10-#12), so the paths
below are the ones on `main`.

## Facts this plan relies on (Rex 1.0.1)

| fact | source |
|---|---|
| Claude Code reports `program_status` records (`state`: `working`, `done`, ...; `app: claude-code`) | `rex block call -b BLOCK program_status` on live panes |
| `terminal.program_status_changed` is delivered to `rex do -s SESSION` / `rex events -s SESSION`; `--all` did not deliver terminal events | batch 1 tests |
| A block label is separate from the terminal title (`session.set_block_label`) | API docs |
| Claude Code rewrites the terminal title, so a marker in the title would not stay | observed |
| `rex send-key` accepts `enter`, `up`, `down`, `tab`, `space`, `escape`, letters, digits | `rex send-key --help` |
| A Rex terminal exports `REX_BLOCK`; child processes (Claude's status line command) inherit it | Rex docs, `REX_BLOCK` in this pane |
| The Mac app shows the block label in the pane header, after the program icon; the sidebar lists window labels only, not block labels | `rex block rename BLOCK '🔐 label-test'`, viewed from the Mac app on the Mac Mini (2026-12-16) |
| The block label stays while Claude Code starts and sets its own title | same test pane, `claude` started in it |
| `🔐`, `⚡︎`, `◆`, `●`, `[perm]` and `⏻` all render in the header; header text looks soft on the Mac Mini for Rex's own titles too, so the glyph choice does not matter. Markers stay `⚡ ` / `🔐 ` | same test |

Checked in step 1 (2026-12-16): `format` has no row limit in Rex 1.0.1; it returns the
whole scrollback without the blank rows at the bottom of the screen (with or without
`trim`), and `size` gives the screen's rows. The screen is read as the last `rows`
lines of `format`, fetched from the end with `max_bytes` + `blob_read`. When a program
erased rows at the bottom, up to that many lines from just above the screen are
included too. A missing block makes `rex block call` exit 3 ("not found");
`rex block inspect BLOCK --json` gives the label; `rex block ls --json` needs one
session, so blocks are checked one by one.

## Scope

In:

1. `RexSource` and `RexBackend` in the supervisor (local Rex server).
2. Arm/disarm for Rex blocks: `terminal-max y|u|off|Y` inside Rex, and Rex keys
   `ctrl+a y`, `ctrl+a u`, `ctrl+a shift+y` plus palette entries.
3. Armed marker in the block label (`⚡ ` / `🔐 ` prefix, restored on disarm).
4. Armed marker in Claude Code's status line.
5. Claude restore as a Rex action.

Out: Rex panes on other hosts (`rex -S HOST`); a follow-up can add `rex:HOST/BLOCK`
targets.

## Design

### State

New file `~/.local/state/terminal-max/accept/rex_armed.json`, same `Armed` record as
`armed.json` (pane_id = full Rex block id, `label_before`, `mode`, `ttl`). A separate
file keeps `TuiSource`, which treats every `armed.json` key as a herdr pane, unchanged.
Functions in `accept_state.py` take the file path, defaulting to `STATE_FILE`.

Target syntax for the CLI and `resolve_target`: `rex:<block_id>`, next to the existing
`core:<address>`.

### RexBackend (`accept/herdr_accept_tool.py`)

- `read_screen(block, lines)`: `rex block call -b BLOCK format` (plain, trimmed), last
  `lines` rows of the visible screen.
- `send_keys(block, keys)`: `rex send-key -b BLOCK` with lowercased key names, the same
  mapping `CoreBackend` uses.
- Errors raise `HerdrError` so the supervisor's back-off and logging apply unchanged.

### RexSource (`accept/scripts/supervisor.py`, `accept/scripts/rex_api.py`)

- `snapshot()`: load `rex_armed.json`, drop blocks that no longer exist
  (`rex block ls --json`), return `(armed, records, process_name)` like `CoreSource`.
- `agent_state(record)`: `state` from `program_status` (`working`, `blocked`, `done`).
- `disarm()`: remove the entry and restore `label_before`.
- `evented = True` through `rex_events.py`: one `rex events -s <block> --json` process
  per session that holds an armed block; wakes the cycle on
  `program_status_changed`, `child_exited` and `block_closed` for armed blocks. While
  the stream is down, the supervisor polls as today.
- Enabled when `rex` is on PATH; logs `sources tui, core, rex` at start.

### Arm and disarm

- `terminal_max.py`: when `HC_TERMINAL_ID` is unset and `REX_BLOCK` is set, `y`, `u`,
  `off` act on `rex:$REX_BLOCK`; `Y` (off-all) also clears `rex_armed.json`. The error
  message names both variables when neither is set.
- `toggle.py`: `rex:` targets read and write `rex_armed.json` and set the label.
- Rex keys and palette (batch 1 Lua module, `rex/terminal_max/accept.lua`): actions call
  `rex.exec{"python3", REPO .. "/scripts/terminal_max.py", COMMAND, "rex:" .. ctx.block_id}`
  (`accept`, `permissions`, `off-all`), so the toggle rules and messages are the CLI's.
  Bound to `ctrl+a>y`, `ctrl+a>u`, `ctrl+a>shift+y`; category `Terminal Max`.

### Marker in the block label

On arm: `label_before` = current label (or `nil`), new label = `marked_label(...)`, so
`⚡ claude-fix-login` / `🔐 claude-fix-login`. On disarm, TTL expiry or block close:
`unmarked_label(...)`. The window (tab) label is not touched, because Claude restore
matches tabs by name.

### Marker in Claude Code's status line

`terminal-max statusline` (new subcommand):

- reads Claude's status JSON from stdin (ignored except for passing through);
- `REX_BLOCK` set: looks it up in `rex_armed.json`; `HC_TERMINAL_ID` set: reads the
  `accept` label with `hc get` (300 ms timeout, no marker on timeout);
- prints `⚡ auto-accept`, `🔐 permissions`, or nothing;
- `--wrap "<command>"` runs an existing status line command with the same stdin and
  prints the marker before its output, so an existing status line keeps working.

Install: `./setup` sets `statusLine` in `~/.claude/settings.json` only when none is set,
with a one-time backup. When one is set it prints the `--wrap` line to use and changes
nothing. File reads only, no network; target under 50 ms.

### Claude restore (`ctrl+a r`)

Rex action in `rex/terminal_max/restore.lua`:

1. `session.view` for windows and blocks; a window is a candidate when its label is a
   Claude session name and none of its blocks runs Claude (`process` foreground, or a
   `program_status` record with `app = claude-code`).
2. `rex.exec{"python3", ".../sessions.py", ...}` (existing script, local machine)
   finds each name's session id, folder and owning account.
3. `rex.ui.pick{ multiple = true }` with every candidate pre-selected.
4. `block:write` types `cd <folder> && <alias> --resume <id>` and Enter.

Rex's built-in resume rule for `claude` keeps `CLAUDE_CONFIG_DIR`, but no resume
records were seen for Claude Code 2.1.347; recheck before relying on it. If it reports
records by then, restore prefers the built-in record.

Key: `ctrl+a r` (no repeat mode is bound in `~/.config/rex/init.lua` any more).

## Files

| file | change |
|---|---|
| `accept/herdr_accept_tool.py` | `RexBackend`, `rex:` in `resolve_target` |
| `accept/scripts/rex_api.py` (new) | `rex` CLI calls: block list, program status, label get/set |
| `accept/scripts/rex_events.py` (new) | per-session event follower |
| `accept/scripts/accept_state.py` | state file parameter, `REX_STATE_FILE` |
| `accept/scripts/supervisor.py` | `RexSource` |
| `accept/scripts/toggle.py` | `rex:` targets |
| `scripts/terminal_max.py` | `REX_BLOCK` fallback, `statusline` subcommand |
| `rex/terminal_max/accept.lua`, `rex/terminal_max/restore.lua` (new) | Rex actions and keys |
| `setup` | status line install, Rex keys |
| tests | `accept/tests/test_rex.py`, `accept/tests/test_rex_events.py`, `tests/test_terminal_max_statusline.py`, Lua tests for restore candidates |
| `README.md` | Rex auto-accept and status line |

## Order

1. Verify the open fact above (visible-screen read). Done.
2. `RexBackend` and `rex:` targets, test first with a fake `rex` runner.
3. `rex_armed.json` state, `toggle.py`, `terminal_max.py` fallback; label marker.
4. `RexSource` with polling, then `rex_events.py`.
5. Status line subcommand and its install in `setup`.
6. Rex keys and palette entries.
7. Claude restore.
8. Manual pass on the MacBook and from the Mac Mini.

## Acceptance

- `terminal-max u` in a Rex pane running Claude arms it: the label shows `🔐 `, the
  status line shows `🔐 permissions`, and a permission prompt is answered while a
  question is left on screen.
- `ctrl+a y` toggles `⚡`; `ctrl+a shift+y` disarms every Rex and Herdr terminal.
- Closing an armed block or TTL expiry removes the entry and restores the label.
- An existing `statusLine` is never overwritten.
- Herdr TUI and herdr-core behavior is unchanged: all existing tests pass.
- `ctrl+a r` restores idle named Claude tabs into their folders with the right account.

## Risks

- Reading the screen through `format` costs one CLI call per armed block per cycle;
  events keep idle cycles cheap, but many armed blocks raise CPU. Measure with 5 armed
  blocks.
- The supervisor runs under launchd; `install-supervisor.sh` passes the Rex CLI's path
  as `REX_BIN` (on a Mac it lives inside the Rex Server app, not on PATH).
- Labels set by the user while a block is armed are overwritten on disarm by
  `label_before`.
