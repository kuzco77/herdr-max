# Rename herdr-max to terminal-max Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

Status: decided 2026-12-16 (whole-project rename). Runs before `rex-port-batch-1.md`, which
then uses the new names.

**Goal:** Every name this project owns changes from `herdr-max` to `terminal-max`, and
`./setup` moves an existing install over without losing armed panes, keys or layout choices.

**Architecture:** Same pattern as the earlier `herdr-accept-tool` / `herdr-ids` /
`claude-launcher` migration: old names go into the existing legacy lists
(`LEGACY_COMMANDS`, `LEGACY_SECTIONS`, `legacy_plugins`, `legacy_mods`), and `setup`
migrates state before it installs under the new names.

**Tech Stack:** bash, Python 3.9+ stdlib, Node test runner (unchanged).

**Spec:** this file. The user's decision: rename the whole project, with migration in `./setup`.

## Global Constraints

- Name map: `herdr-max` → `terminal-max`, `herdr_max` → `terminal_max`, `Herdr Max` → `Terminal Max`, `HERDR_MAX_` → `TERMINAL_MAX_`.
- "Herdr" as the product (herdr TUI, Herdr app, herdr-core, `herdr-plugin.toml`, `herdr-app/` folders, `HERDR_ACCEPT_STATE_DIR`, `HERDR_APP_HOME`, `herdr_*_config.py`, `herdr_accept_tool.py`) is not ours to rename and stays.
- Persisted names that change and must migrate:

| what | old | new |
|---|---|---|
| state dir | `~/.local/state/herdr-max` | `~/.local/state/terminal-max` |
| launchd label | `dev.kuzco77.herdr-max-supervisor` | `dev.kuzco77.terminal-max-supervisor` |
| systemd unit | `herdr-max-supervisor.service` | `terminal-max-supervisor.service` |
| CLI link | `~/.local/bin/herdr-max-accept` | `~/.local/bin/terminal-max-accept` |
| TUI plugin id | `herdr-max` (state `~/.local/state/herdr/plugins/herdr-max`) | `terminal-max` |
| TUI key commands | `herdr-max.<action>` | `terminal-max.<action>` |
| app mods | `herdr-max-{prefix,accept,ids,claude,claude-restore,nvim}` | `terminal-max-…` |
| app keys | `mod.open:herdr-max-*`, `herdr-max-accept.*`, section `mod:herdr-max-prefix` | `terminal-max` equivalents |
| app layout | `main-herdr-max` | `main-terminal-max` |
| remote checkout | `~/.local/share/herdr-max` | `~/.local/share/terminal-max` |
| config backups | `*.herdr-max-backup` | new backups use `*.terminal-max-backup`; old ones are left alone |

- The local checkout folder and the GitHub repo name are not changed by this plan (the user renames the GitHub repo). Every link `setup` makes points at `$repo`, so re-running `./setup` after a folder rename repairs them.

## Review Focus

- Re-running `./setup` after the migration must be a no-op: no second copy of state, no "removed legacy" lines.
- A machine with both old and new state dirs (partial earlier run) keeps the new one; old is never copied over new.
- `main-terminal-max` copied from `main-herdr-max` must not keep `herdr-max-nvim` in `link_handlers` or `herdr-max-accept` as header (those mods are gone).
- The Herdr app is closed during `./setup`: the supervisor still migrates; the app part waits for the next run with the window open. Old mod links already dangle once this code is checked out (the folders moved), so `setup` prints a line saying to open the app and re-run.
- `./setup uninstall` after migration removes the new names, and also any leftover old supervisor/CLI.

---

### Task 1: Herdr TUI side

**Files:**
- Modify: `herdr-plugin.toml` (id, name, comments), `claude/scripts/open.sh`, `ids/scripts/open.sh`, `ids/scripts/picker.sh` (`--plugin terminal-max`, `TERMINAL_MAX_IDS_PANE`), `ids/scripts/labels.py` (default state dir), `scripts/herdr_tui_config.py`
- Test: `tests/test_herdr_tui_config.py`

- [ ] **Step 1:** Change the test expectations to `terminal-max.*` and add `test_bind_rewrites_herdr_max_commands`: a config with `command = "herdr-max.ids"` and `command = "herdr-max.accept-toggle"` is rewritten to `terminal-max.ids` / `terminal-max.accept-toggle`, output contains `rewrote herdr-max.ids -> terminal-max.ids`, and no duplicate default block is added for those keys. Backup file is `config.toml.terminal-max-backup`.
- [ ] **Step 2:** Run `python3 -m unittest tests.test_herdr_tui_config -v`; expect failures.
- [ ] **Step 3:** In `herdr_tui_config.py`, rename `DEFAULT_KEYS` commands and the `# --- terminal-max ---` marker, and add `herdr-max.<id>` → `terminal-max.<id>` to `LEGACY_COMMANDS` for every action id in `herdr-plugin.toml` (`claude`, `ids`, `ids-labels-on`, `ids-labels-off`, `accept-toggle`, `accept-toggle-permissions`, `accept-arm`, `accept-arm-permissions`, `accept-disarm`, `accept-disarm-all`, `accept-status`). Old `herdr-claude-launcher.*` etc. map straight to `terminal-max.*`.
- [ ] **Step 4:** Run the test again; expect PASS.

### Task 2: Herdr app mods, keys and layout

**Files:**
- Rename (git mv): the six `*/herdr-app/herdr-max-*` folders to `terminal-max-*`
- Modify: every `herdr-max` id, command, `group` and import path inside them and in their JS tests; `scripts/herdr_app_config.py`; `scripts/install-herdr-app.sh`
- Test: `tests/test_herdr_app_config.py`, `tests/test_claude_sessions.py` (import path), `*/tests/js/*.mjs`

**Interfaces:**
- Produces: `herdr_app_config.py remove-link-handler <layout.json> <mod>` (exit 0, prints nothing when absent), used by `install-herdr-app.sh`.

- [ ] **Step 1:** Update test expectations to `terminal-max-*`; add tests:
  - `test_add_keys_replaces_herdr_max_bindings`: keys bound to `mod.open:herdr-max-prefix`, `herdr-max-accept.toggle`, section `mod:herdr-max-prefix` → `add_keys` returns `[]` and binds the `terminal-max` commands.
  - `test_remove_legacy_keys_drops_herdr_max_section`: `remove_legacy_keys` removes `herdr-max-*` commands and deletes the emptied `mod:herdr-max-prefix` section.
  - `test_remove_link_handler`: `["herdr-max-nvim", "x"]` → `["x"]`, returns True; returns False when absent.
- [ ] **Step 2:** Run `python3 -m unittest tests.test_herdr_app_config -v`; expect failures.
- [ ] **Step 3:** `git mv` the six folders; update `KEYS`/`PREFIX_MOD`; add every old `herdr-max` command from the current `KEYS` to `LEGACY_COMMANDS` and `mod:herdr-max-prefix` to `LEGACY_SECTIONS`; add `remove_link_handler(layout, mod) -> bool` and its CLI command.
- [ ] **Step 4:** In `install-herdr-app.sh`: new names; state and layout-backup dirs under `terminal-max`; after `set-header`, call `remove-link-handler "$layout" herdr-max-nvim`.
- [ ] **Step 5:** Run all Python tests and `node --test accept/tests/js/*.mjs claude/tests/js/*.mjs ids/tests/js/*.mjs nvim/tests/js/*.mjs`; expect PASS.

### Task 3: Accept supervisor, CLI and state dir

**Files:**
- Modify: `accept/scripts/accept_state.py`, `accept/scripts/install-supervisor.sh`, `accept/scripts/startup.sh`, `accept/scripts/toggle.py`, `accept/herdr_accept_tool.py` (`prog`), `accept/herdr-app/terminal-max-accept/{main.js,state.js}` (state path)
- Test: `accept/tests/js/accept_state.test.mjs`, `accept/tests` Python suite

- [ ] **Step 1:** Update `accept_state.test.mjs` to expect `.local/state/terminal-max/accept/core.ok`; run; expect FAIL.
- [ ] **Step 2:** Replace label, unit, state dir and CLI name. `install-supervisor.sh --uninstall` also boots out and deletes the old `dev.kuzco77.herdr-max-supervisor` plist / `herdr-max-supervisor.service` when present.
- [ ] **Step 3:** Run both accept suites; expect PASS.

### Task 4: setup migration

**Files:** Modify `setup`.

- [ ] **Step 1:** Add `migrate_herdr_max` (called first in `setup_node`, before `migrate_legacy_supervisor`):
  1. Old supervisor: `launchctl bootout gui/$UID/dev.kuzco77.herdr-max-supervisor` and delete its plist; on Linux `systemctl --user disable --now herdr-max-supervisor.service` and delete the unit file, then `daemon-reload`.
  2. State: when `~/.local/state/herdr-max` exists and `~/.local/state/terminal-max` does not, `cp -Rp` it over (copy, not move: a running Herdr app mod still reads the old path until it reloads). `herdr-app-prev-layout` is copied as is; `install_app` already rewrites it when it names a legacy layout, and `main-herdr-max` joins `main-accept` in that check.
  3. Remove `~/.local/bin/herdr-max-accept` when it is a link to `herdr_accept_tool.py`.
  4. Print one `✓` line per step done; nothing when there is nothing to do.
- [ ] **Step 2:** `install_tui`: add `herdr-max` to `legacy_plugins`; copy `~/.local/state/herdr/plugins/herdr-max/labels.json` to `…/terminal-max/` when the new one is missing.
- [ ] **Step 3:** `install_app`: add the six `herdr-max-*` names to `legacy_mods`; copy `main-herdr-max.json` to `main-terminal-max.json` when the new one is missing; remove `main-herdr-max.json` once the shown layout is not it (same as the `main-accept` rule). The `main-accept` → `main-herdr-max` copy becomes `main-accept` → `main-terminal-max`.
- [ ] **Step 4:** Rename `remote_dir`, the `REMOTE_UNPACK` dest, status and uninstall texts; `status_local` lists `terminal-max-*` mods and flags old label / old CLI as `legacy … (run ./setup)`; `uninstall` also removes the old CLI link.
- [ ] **Step 5:** `bash -n setup` and `shellcheck setup` (if installed); expect no errors.

### Task 5: Docs and leftovers

**Files:** `README.md`, `docs/plans/rex-port-batch-1.md`, comments anywhere.

- [ ] **Step 1:** README: title and text to terminal-max; a short "Renamed from herdr-max" note saying `./setup` migrates and the old checkout folder can be renamed afterwards (re-run `./setup`).
- [ ] **Step 2:** Rex plan: `rex/terminal_max/`, category `Terminal Max`, backup `init.lua.terminal-max-backup`.
- [ ] **Step 3:** `git grep -n -i -E 'herdr[-_ ]?max'` lists only legacy lists, migration code, the README note and this plan.
- [ ] **Step 4:** All three test suites pass.

### Task 6: Run the migration on this machine (needs the user's go-ahead)

- [ ] `./setup`, then `./setup status`: supervisor running under the new label, heartbeat fresh, CLI `terminal-max-accept`, app mods `terminal-max-*`, layout `main-terminal-max`, `armed.json` content unchanged.
- [ ] `./setup` again: no `✓` migration lines.
