# Rex port, batch 1 (terminal-max): prefix keys, Claude launcher, ids, link opener

Status: approved 2026-12-16. Implementation not started.

## Context

Rex (https://www.superlogical.com/rex) cannot load Herdr app mods (JS + gpui-kit).
Its extension points are Lua in `~/.config/rex/init.lua`: `rex.action` (listed in the
command palette under its `category`), `rex.bind` with `ctrl+a>KEY` sequences and
modes, `rex.ui.input` / `rex.ui.pick` palette prompts, `rex.exec` / `rex.exec.session`,
block labels, and `rex.on` events in long-running `rex do` scripts.

Verified on Rex 1.0.1 (MacBook server, Mac app on the Mac Mini over ssh):

| check | result |
|---|---|
| `rex.ui.pick` / `pick multiple` / `input` with `value`, from a key-bound config action | works; `ctx` has `block_id`, `session_id`, `client_id`, `origin = "key"` |
| 30 s config-action limit | prompt waiting does not count (runs of 47 s and 80 s succeeded) |
| `rex.exec{"sh","-c","... \| pbcopy"}` | works (`ok = true`) |
| `rex.ui.*` under `rex do` | `nil, "unsupported"` |
| `terminal.url_clicked` on Cmd-click | never emitted; the app opens links itself |
| Cmd-click behavior | absolute file paths and OSC 8 file links open in the client machine's default app (line/col lost); `README.md:20` (relative) is not clickable; https links open in the browser |
| `rex.on("terminal.title_changed")` in `rex do -s SESSION` | works; `rex do --all` did not deliver terminal events |
| `require` | resolves modules next to the script |
| shell block options | `args`, `command`, `cwd`, `env`, `exit`, `initial_input`, `interactive`, `login`, `path_prepend`, `shell`, `size`, `theme` |
| Program Resume | built-in `claude` rule (`claude --resume <uuid>`, keeps `CLAUDE_CONFIG_DIR`); Claude Code 2.1.347 reported no resume records in a test pane |

Consequences: the click-based Neovim link handler and the custom pane header cannot be
ported. A key-based link opener replaces the click handler.

## Scope

In: prefix keys, Claude launcher, ids, key-based link opener, automatic install from
`./setup`, README section.

Out (batch 2): Claude restore, auto-accept supervisor Rex backend, auto-accept marker
in block labels.

## Files

| file | role |
|---|---|
| `rex/terminal_max/init.lua` | entry: requires modules, defines actions, binds keys |
| `rex/terminal_max/prefix.lua` | binding table (key, title, action, args) and the `?` help action |
| `rex/terminal_max/claude.lua` | launcher action; `launch_argv(alias, name)` ported from `claude/herdr-app/terminal-max-claude/command.js` (TIOCSTI prefill kept) |
| `rex/terminal_max/ids.lua` | `id_rows(view, block, status)`, `all_line(rows)`, action |
| `rex/terminal_max/links.lua` | `find_links(text, pwd)`, `open_keys`, `nvim_argv`, `FIND_SOCKET` (ported from `nvim/herdr-app/terminal-max-nvim/open.js`), action |
| `rex/tests/run.lua`, `rex/tests/*_test.lua` | unit tests for the pure functions, run with `rex do rex/tests/run.lua` (Rex's own Lua) |
| `scripts/rex_config.py`, `tests/test_rex_config.py` | idempotent add/remove of one marked `require("terminal_max")` block in `~/.config/rex/init.lua`; one-time backup `init.lua.terminal-max-backup`; refuses when a key is already bound elsewhere (`rex keymap --json`) |
| `setup` | installs the Rex part automatically when `rex` is on PATH; `uninstall` and `status` cover it |
| `README.md` | Rex section |

## Prefix (`ctrl+a` then key)

| key | Rex action |
|---|---|
| `t` / `T` / `X` | `client.tab.new` / `client.tab.rename` / `client.tab.close` |
| `1`-`9` | `client.tab.goto index=N` |
| `v` / `h` | `pane.split direction=right` / `down` |
| `x` / `z` | `pane.close` / `pane.zoom` |
| arrows | `pane.focus` |
| `H` `J` `K` `L` | `pane.move` (Herdr swaps; Rex moves) |
| `N` / `W` / `D` | `session.new` / `session.rename` / `session.close` |
| `w` / `g` | `session.switch` |
| `s` / `b` | `client.settings` / `client.sidebar.toggle` |
| `c` | Claude launcher (Lua) |
| `i` | ids (Lua) |
| `o` | link opener (Lua, new) |
| `G` | new worktree: `rex.ui.input` name, then `git twig new` (Lua) |
| `?` | pick list of all bindings; choosing one runs it (Lua) |

Each Lua action is also in the command palette under category `Terminal Max`.

Existing `~/.config/rex/init.lua` bindings stay. `h` and `t` already match. The
`ctrl+a r` repeat mode is untouched in this batch; repeated focus uses it instead of
Herdr's 500 ms repeat window. `ctrl+a r` for Claude restore is decided in batch 2.

## Claude launcher

1. `rex.ui.input` for the name (empty allowed).
2. `rex.ui.pick` for the account: `claude`, `clj`, `cls`, `cld`.
3. `rex.session.new_window` with `window_label` = name (or `claude`), a shell block
   with `cwd` = focused block's pwd, running `zsh -ic` with `launch_argv`.

Acceptance: an empty name opens a tab `claude`; a typed name opens Claude with the
name in its prompt, not sent.

## ids

`rex.ui.pick` rows: session, window, block and client ids with labels, agent and state
from `program_status`, pwd. Choosing a row copies its value via `pbcopy`; an `All`
row copies `label=value` pairs; `Go to…` takes a typed id through `rex.ui.input`,
resolves it with `target.resolve`, then focuses it.

Acceptance: copied values match `rex whoami --json`; `Go to…` reaches a block in
another window.

## Link opener (`ctrl+a o`)

1. Read the focused block with `com.superlogical.terminal.format` (plain, trimmed):
   the screen plus the last 200 lines.
2. Extract paths with optional `:line` / `:line:col`; resolve relative paths against
   the block's `pwd`; keep only files that exist.
3. Order newest (bottom of screen) first and dedupe. One match opens directly,
   several go through `rex.ui.pick`.
4. Find a block in the session whose foreground process is `nvim` (`process`), find
   its socket with `FIND_SOCKET`, send `nvim --server SOCK --remote-send` with
   `open_keys`, focus that block. With no Neovim, open a new window `editor` running
   `nvim_argv`.

Acceptance: `README.md:20` opens at line 20 in the session's Neovim; a session without
Neovim gets an `editor` window; a session on another host reports "not supported yet".

## Order

1. `scripts/rex_config.py` with tests first.
2. `links.lua`, `ids.lua`, `claude.lua` pure functions with Lua tests.
3. Actions and `init.lua`; `rex config check` loads with no errors.
4. `setup` and README.
5. Manual pass on the MacBook and the Mac Mini.

## Verification

- `rex do rex/tests/run.lua`
- `python3 -m unittest discover -s tests -v` and `(cd accept && python3 -m unittest discover -s tests -v)`
- `node --test accept/tests/js/*.mjs claude/tests/js/*.mjs ids/tests/js/*.mjs nvim/tests/js/*.mjs`
- `rex config check`
- Manual: every prefix key and every `Terminal Max` palette entry.

## Risks and open items

- Client actions run from Lua (`rex.client.queue`, used by `?` and `Go to…`) may need
  the app's Remote Control setting. Fallback: `?` lists bindings without running them.
- From the iPad, actions run on the Mac's server, so `pbcopy` fills the Mac clipboard.
- Not yet verified: Lua-function `rex.bind`, and how an action's error is shown to the
  user.
- The test pane showed no Program Resume records for Claude Code 2.1.347; recheck
  before relying on built-in resume in batch 2.
