# terminal-max

Three herdr tools in one plugin, for both the herdr TUI and the Herdr desktop app
(herdr-app / herdr-core):

| tool | folder | what it does |
|---|---|---|
| claude | `claude/` | popup: type a tab + Claude session name, pick plain `claude` or an account (`clj` / `cls` / `cld`), Enter opens a new tab running `<alias> -n <name>` |
| ids | `ids/` | popup listing the focused pane's workspace / tab / pane / agent ids, press a number to copy one; labels every TUI pane border `<name> - <pane id>` |
| accept | `accept/` | auto-answer Claude Code and Antigravity CLI prompts on armed panes (all dialogs `⚡` or permissions only `🔐`), driven by a launchd supervisor |
| nvim | `nvim/` | Herdr app only: Ctrl/Cmd-clicking a file link in a terminal opens it at its `:line:column` in the space's Neovim, or in a new `editor` tab when the space has none |
| fork | `fork/` | Claude Code skills `/fork-question` and `/fork-done`: ask a side question in a forked copy of the conversation in a split pane (Rex or Herdr app), then send a short summary back to the original pane |

Renamed from **herdr-max** on 2026-12-16 (repo `kuzco77/terminal-max`). Run `./setup`
right after pulling, with the Herdr window open, to move an existing install over: it
stops the `herdr-max` supervisor, merges `~/.local/state/herdr-max` into
`~/.local/state/terminal-max` (armed panes from both are kept; the old folder stays as
`herdr-max.migrated`), and replaces the CLI, TUI plugin, app mods, keys and layout with
the `terminal-max` names. Old config backups (`*.herdr-max-backup`) are left alone. The
old app mod links stop working as soon as the checkout has the new folder names, so do
not wait. Then run `./setup remote --all`: until a remote is set up again, arming a pane
there shows "supervisor not running" even though its old supervisor still answers. If
you rename the checkout folder later, run `./setup` again to repoint the links.

## Setup

One script, safe to re-run. It checks each piece and only changes what is missing.

```bash
./setup                      # this machine: everything that applies here
./setup remote --all         # every machine in `hc machine ls` (or: ./setup remote mac-mini-tvf)
./setup status --all         # health on every remote; ./setup status for this machine
```

`./setup` on this machine installs:

| piece | when |
|---|---|
| auto-accept supervisor (launchd on macOS, systemd user unit on Linux) | always |
| `terminal-max-accept` CLI in `~/.local/bin` | always |
| `terminal-max` CLI in `~/.local/bin` (the ctrl-a menu as shell commands) | `./setup` on this machine, not on remotes |
| herdr TUI plugin `terminal-max` + default keys in `~/.config/herdr/config.toml` | herdr TUI is installed and its server is running (optional) |
| Herdr app mods, keys and layout `main-terminal-max` | Herdr window is open |
| Rex `ctrl+a` keys and Terminal Max actions in `~/.config/rex/init.lua` | a Rex server is running |
| Claude Code skills `fork-question`, `fork-done` and `switch-account`, linked into `<config>/skills/` | for each Claude config folder here (`~/.claude` and every `~/.claude-<name>` with a `settings.json`), not on remotes |
| auto-update job (launchd agent `dev.kuzco77.terminal-max-update`, systemd user timer `terminal-max-update`) | this is a git checkout and auto-update is not off |

Keys already bound to something else are left alone and reported. Earlier installs
of herdr-accept-tool, herdr-ids and herdr-claude-launcher are migrated (armed panes,
layout, keys) and removed.

`./setup remote <machine>` needs nothing on the remote except `hc`, `python3` and
`bash`: it copies this checkout over `hc` to `~/.local/share/terminal-max` there and runs
`./setup node` (supervisor + CLI only, the part that answers that machine's armed
terminals). Re-run it after changing this checkout to update the remotes.

`./setup uninstall` removes terminal-max from this machine and keeps config backups
(`*.terminal-max-backup`) and state.

### Auto-update

Every 6 hours the job runs `./setup update`, which fetches `origin/main` and
fast-forwards this checkout only when it is on `main`, has no uncommitted changes and
no commits of its own. Anything else is logged as a skip and left alone. After a
fast-forward it runs the new `./setup` (supervisor, mods, Rex reload) and re-ships the
`hc` machines that already have a `./setup remote` copy. Copies are not git checkouts,
so they get no job of their own.

```bash
./setup update             # the same, now
./setup auto-update off    # remove the job; stays off when ./setup runs again
./setup auto-update on
```

The log is `~/.local/state/terminal-max/update.log`; `./setup status` shows the last
result. Auto-update runs whatever is pushed to `main` on every machine with the job,
the auto-accept supervisor included, so only people you trust should be able to push
to `main`.

Requirements: Python 3.9+ (stdlib only), bash, the Herdr app (open it once so it
installs `hc` and `herdr-app` in `~/.local/bin`), and the `clj` / `cls` / `cld` zsh
functions for the claude launcher (`~/.zshrc.local`). The herdr TUI (`herdr`) is
optional: install it only if you use the TUI plugin.

## herdr TUI

Plugin id `terminal-max`. Bind actions in `~/.config/herdr/config.toml`:

```toml
[[keys.command]]
key = "prefix+c"
type = "plugin_action"
command = "terminal-max.claude"
description = "new claude tab (pick account + name)"

[[keys.command]]
key = "prefix+i"
type = "plugin_action"
command = "terminal-max.ids"
description = "pane/tab/agent ids"

[[keys.command]]
key = "prefix+y"
type = "plugin_action"
command = "terminal-max.accept-toggle"
description = "auto-accept: toggle this pane (all dialogs)"

[[keys.command]]
key = "prefix+u"
type = "plugin_action"
command = "terminal-max.accept-toggle-permissions"
description = "auto-accept: toggle this pane (permissions only)"

[[keys.command]]
key = "prefix+shift+y"
type = "plugin_action"
command = "terminal-max.accept-disarm-all"
description = "auto-accept: off everywhere"
```

All actions:

| action | effect |
|---|---|
| `claude` | claude launcher popup |
| `ids` | ids popup |
| `ids-labels-on` / `ids-labels-off` | turn pane-id border labels on / off |
| `accept-toggle` / `accept-toggle-permissions` | arm or disarm the focused pane (`⚡` / `🔐`); toggling in the other mode switches mode |
| `accept-arm` / `accept-arm-permissions` / `accept-disarm` | explicit arm / disarm |
| `accept-disarm-all` | disarm every pane |
| `accept-status` | toast listing armed panes |

Show pane borders always so the `⚡` / `🔐` marker and id labels are visible on
single-pane tabs: `[ui] pane_borders = "always"`.

## Herdr app

`scripts/install-herdr-app.sh` links `terminal-max-prefix`, `terminal-max-accept`, `terminal-max-ids`,
`terminal-max-claude`, `terminal-max-claude-restore` and `terminal-max-nvim` into
`~/.config/herdr-app/mods`, clones the
`main` layout as `main-terminal-max` with `terminal-max-accept` as the pane header,
`terminal-max-nvim` in its `link_handlers` and an "Open file links in" option, and binds:

| key | effect |
|---|---|
| `ctrl-a` | prefix popup (`mod.open:terminal-max-prefix`), tmux-style, see below |
| `ctrl-a c` | claude launcher (`mod.open:terminal-max-claude`) |
| `ctrl-a r` | restore Claude sessions into their tabs (`mod.open:terminal-max-claude-restore`) |
| `ctrl-a i` | ids popup (`mod.open:terminal-max-ids`); `g` there goes to a typed id |
| `ctrl-a y` | auto-accept: toggle all dialogs on the focused pane (`⚡`) |
| `ctrl-a u` | auto-accept: toggle permissions only (`🔐`) |
| `ctrl-a shift-y` | auto-accept: disarm every herdr-core terminal |

The same actions are in the command palette under "Terminal Max" (New Claude tab,
Restore Claude sessions, Show pane / tab / agent ids, and the three auto-accept
toggles), declared by `"palette"` in each mod's `mod.json`. Every title starts with
`TM: `, so typing `tm` lists them all.

Herdr never updates a cloned layout. When `main-terminal-max` was cloned from an
older Herdr (`cloned_from.version` below `herdr-app --version`), the installer
rebuilds it from the shipped `main` and re-applies the header, link handler and
option. Your sizes and Settings > Look choices are kept, because Herdr stores them
by layout name. The old file is kept in `~/.local/state/terminal-max/layouts/`.
The `terminal-max-accept` header draws like the shipped one (program color, `folder ·
branch`, zoom pill) and adds the terminal address and the auto-accept marker.

`ctrl-a` is bound in the `global` and `terminal` sections. Inside the popup,
`ctrl-a` again sends a literal `ctrl-a` to the focused terminal
(`mod:terminal-max-prefix` section). The popup waits for one key:

| key | effect |
|---|---|
| `t` / `T` / `X` | new / rename / close tab |
| `1`-`9` | select tab 1-9 |
| `v` / `h` | split right / down |
| `x` / `z` | close / zoom pane |
| arrows | focus pane (repeatable for 500 ms) |
| `H` `J` `K` `L` | swap pane left / down / up / right (repeatable) |
| `N` / `W` / `D` | new / rename / close space |
| `G` | new worktree |
| `w` / `g` | space picker |
| `s` / `b` | settings / toggle sidebar |
| `c` `r` `i` `y` `u` `Y` | the terminal-max actions in the table above |
| `?` | show every binding |

The bindings live in `BINDINGS` in `prefix/herdr-app/terminal-max-prefix/main.js`.
An older personal `tmux-prefix` mod is replaced: its `keys.json` bindings are
rebound to `terminal-max-prefix`, and its folder is left in place unused.

The installer checks `keys.json` first and stops before changing anything when
the file is missing, invalid, or already binds one of the keys to something else.
The original is copied once to `keys.json.terminal-max-backup`; the layout shown
before the switch is saved in `~/.local/state/terminal-max/accept/herdr-app-prev-layout`.

`--uninstall` first disarms every armed herdr-core terminal (it exits 1 and
removes nothing if one cannot be disarmed), switches back to the saved layout,
then removes `main-terminal-max`, the mod links and the keys.

### Without the ctrl-a menu: `terminal-max`

The Herdr iOS / iPad app talks to herdr-core directly, so it has no ctrl-a menu and
runs no mods. `terminal-max` (`scripts/terminal_max.py`, linked into `~/.local/bin` by
`./setup`) does the terminal-max menu entries from a shell in any Herdr terminal, with
the same keys. With no argument it shows the menu and reads one key;
`terminal-max --help` lists the commands:

| key | command | does |
|---|---|---|
| `c` | `claude [ACCOUNT] [NAME]` | new tab in this space running `ACCOUNT -n NAME` (named like the session, so restore finds it) |
| `r` | `restore [all\|tab]` | resume Claude in named tabs whose Claude is gone; no argument lists them, then asks |
| `v` | `split-right [TERMINAL]` | split the pane right (side by side); the new shell starts in its folder |
| `h` | `split-down [TERMINAL]` | split the pane down (stacked); the new shell starts in its folder |
| `i` | `ids [TERMINAL]` | space, tab, pane, terminal, agent, status and folder ids |
| `y` | `accept [TERMINAL]` | toggle auto-accept, every dialog `⚡` |
| `u` | `permissions [TERMINAL]` | toggle auto-accept, permission prompts only `🔐` |
| | `off [TERMINAL]` | auto-accept off |
| `Y` | `off-all` | auto-accept off on every terminal, remote machines too |
| | `ls` | agents in this space, with their address |

TERMINAL defaults to the terminal the command runs in (`$HC_TERMINAL_ID`). Inside
Claude Code, prefix the command with `!` (`! terminal-max y`) to arm that Claude. Run
from a shell, `y` and `u` ask which agent of the space to arm. It uses `hc` and
`herdr-app`, so it runs on the computer that shows the Herdr window, with the window
open; `./setup remote` does not install it.

## claude

Popup: the name field is focused on open. Type the name, `↑↓` / `tab` picks the
account, Enter opens the tab, Esc cancels. An empty name opens a tab called
`claude` with no session name. The aliases are zsh functions, so the TUI types
the command into the new tab's shell and the app runs it via `zsh -ic`.

In the app, Claude opens with the name already typed in its prompt, not sent, so
you can add detail and press Enter. The name is queued as terminal input before
Claude starts (`TIOCSTI`); where the OS refuses that (Linux 6.2+ by default) the
prompt opens empty. The TUI popup does not prefill.

### Restore Claude sessions (app only)

When Claude has exited but its tabs remain (a restart, a crash), the tabs keep a
shell but no Claude. `ctrl-a r` lists every named tab, local or remote, that runs
no Claude and whose name is a Claude session name (`-n` from the launcher, or
`/rename`). `Enter` / `a` restores all of them, `t` only the current tab, `Esc`
cancels. Each tab's shell runs `cd <session folder> && <alias> --resume <session id>`.

- The alias is the account that owns the session: its `session-owner` record is
  matched, on the tab's machine, against `oauthAccount.accountUuid` in
  `~/.claude-jake/.claude.json` (`clj`), `~/.claude-james` (`cls`),
  `~/.claude-daniel` (`cld`), then `~/.claude.json` (`claude`). No owner falls
  back to `claude`.
- When several sessions share the name, the most recently written one wins.
- A name still used by a tab running Claude on the same machine is skipped, so a
  live session is never opened twice. Of idle tabs sharing a name, the current tab
  wins, else the first.
- `sessions.py` reads `~/.claude/projects` on each machine that has candidate
  tabs, sent as `python3 -c` through `hc`, so a remote needs only `python3`. On a
  large history the lookup takes a few seconds. A machine that cannot be reached
  is reported in the dialog; the other machines' tabs still restore.

### Switch account: `/switch-account` (Rex only)

A Claude Code skill. Inside a running Claude, `/switch-account cld` (or `claude`,
`clj`, `cls`; no argument asks) resumes this same session, with its id, history and
name, as that account, in the same tab. `./setup` links it into every Claude config
folder on this machine, like the fork skills.

The accounts share one projects folder, so `<alias> --resume <id>` finds a session
any account started. `claude/skills/switch-account/scripts/switch.sh` splits a new
pane beside the current one, in the session's folder. That pane waits for the old
Claude to exit, then runs `<alias> --resume <id>` and ends in a zsh. About a second
later the old pane is closed, which ends the old Claude. A switch to the account the
session already runs as is refused.

## ids

Popup: press `1`-`7` to copy one id, `a` for all on one line, `q` / Esc to close.
In the Herdr app, `g` opens an input: type a terminal address (`t11s`,
`machine/t11s`), a pane, tab or space id, or a copied `label=value`, and Enter
shows its space and tab and focuses its pane. A terminal with no pane opens as a
peek. Esc goes back to the list.
In the TUI, startup and pane / tab / workspace events relabel every pane border
`<name> - <pane id>` (ids compact when panes close). `<name>` is your manual label,
else the agent, else the foreground process. State lives in the plugin state dir
(`~/.local/state/herdr/plugins/terminal-max/`).

## nvim

Ctrl-click (Cmd-click on macOS) a file path in a terminal, such as `src/app.ts:42:7`
or `README.md#L12`. The link opens in the first Neovim found in the clicked
terminal's space, searching tabs left to right, and that pane gets focus. When the
space has no Neovim, or it refuses the file, a new `editor` tab starts
`nvim +call cursor(L,C) <file>` in the space's folder.

Settings > Look > "Open file links in" picks where file links go:

| choice | click |
|---|---|
| Neovim (default) | as above |
| System default | passes to Herdr's usual opener (Finder or the file's default app on macOS) |
| Ask each time | a popup at the pointer: `1`/`n`/Enter opens in Neovim, `2`/`s` with the machine's default app (`open`, `xdg-open` or `start`), Esc closes |

The choice applies at once and is saved in `settings.json`. The option is declared
on the `main-terminal-max` layout; other layouts keep Neovim. The system opener ignores
`:line:column`.

No Neovim config is needed. Every Neovim listens on its default server socket
`$TMPDIR/nvim.$USER/<random>/nvim.<pid>.0`. The mod takes the pane's foreground
pid from `hc get`, finds the socket of that process or its `nvim --embed` child,
and sends the file with `nvim --server <socket> --remote-send`.

URLs and links in remote terminals pass to the next handler, so Herdr's usual
opener handles them. A Neovim started with a custom `--listen` path is not found,
so a new tab opens instead. The new tab runs Neovim without a shell, so quitting
Neovim ends the tab.

## fork

Two Claude Code skills for following a side question without losing your place in
the main answer. Run them inside Claude Code in a Rex pane or a Herdr app terminal.

- `/fork-question <question>` opens a split beside the current pane. It runs
  `claude --resume <this session> --fork-session`, so the branch has the full
  history and answers the question there. The current pane neither answers nor
  scrolls. Leave out the question to open an empty branch.
- `/fork-question` inside a branch opens a branch of that branch. Those split
  below instead of right, so panes do not get too narrow.
- `/fork-question --right <question>` or `--below <question>` picks the split
  yourself (side by side, or one above the other).
- `/fork-done` in a branch writes a short summary (questions asked, takeaways,
  open points) to `<config>/forks/<branch session>.md`. It then types a
  `[fork-return]` message into the parent pane, which replies with a recap of
  at most 5 lines, and the branch pane closes 2 seconds later. `/fork-done --keep`
  sends the summary and leaves the branch open.

Every branch is an ordinary saved session. Reopen one later with `claude --resume`
(its name starts with `fork:`).

The branch starts in the folder where the parent session started. It keeps the same
account (`CLAUDE_CONFIG_DIR` is passed on when the parent has one), but not the flags
of the account alias (`clj` / `cls` / `cld`). Inside a Herdr terminal that also has
`REX_BLOCK`, Herdr wins, as for the rest of terminal-max. Each branch sends the whole history to the model again; prompt
caching covers most of it when you fork soon after the last message.

`./setup` links both skills into every Claude config folder on this machine. A
folder with the same name that is not terminal-max's link is left alone and
reported. Remove that folder and run `./setup` again to take the linked copy.

## accept

Whenever an armed pane shows a choice dialog, the tool picks an option and
confirms it.

| mode | CLI | action | label | answers |
|---|---|---|---|---|
| all (default) | `--mode all` | `accept-toggle`, `accept-arm` | `⚡` | every dialog |
| permissions only | `--mode permissions` | `accept-toggle-permissions`, `accept-arm-permissions` | `🔐` | permission and approval prompts; questions the agent asks you stay on screen |

A dialog is a *question* when it carries a marker only `AskUserQuestion` /
`ask_question` render (`Type something`, `Chat about this`, `Submit answers`,
`Write-in...`, checkboxes, `Question n/m:`). It is a *permission* when it is the
Antigravity artifact panel or has a Yes-style option and none of those markers.
Anything else counts as a question, so permissions mode never answers a dialog
it cannot classify.

Choice order: first option matching `--prefer` (default `Recommended`,
`Khuyến nghị`, `Đề xuất`, `Nên chọn`), else the first option starting with `Yes`,
`Có`, `Đồng ý`, `Tiếp tục`, `Chấp nhận` or `OK`, else option 1.

### CLI

```bash
terminal-max-accept w26:p42                      # by pane id
terminal-max-accept my-agent                     # by agent name
terminal-max-accept my-agent --mode permissions  # leave questions for me
terminal-max-accept core:t17                     # herdr-core terminal
terminal-max-accept my-agent --once | --dry-run | --timeout 1800
```

| flag | default | meaning |
|---|---|---|
| `--interval` | 1.0 | seconds between screen polls |
| `--settle` | 1.5 | pause after sending keys |
| `--cooldown` | 10 | seconds before re-answering an identical dialog |
| `--lines` | 80 | screen lines read per poll |
| `--prefer` | `Recommended\|Khuyến nghị` | regex for the preferred option |
| `--mode` | `all` | `all` or `permissions` |
| `--once` | off | exit after the first answer |
| `--dry-run` | off | detect and log only |
| `-q` | off | silence the log |

Exit code 2 means the target could not be resolved.

### Supervisor

`./setup` installs it with `accept/scripts/install-supervisor.sh`: on macOS
`~/Library/LaunchAgents/dev.kuzco77.terminal-max-supervisor.plist`, on Linux
`~/.config/systemd/user/terminal-max-supervisor.service` (needs user lingering to
survive logout; the installer warns when it is off). It runs from this checkout,
so re-run `./setup` after moving it.

TUI panes are armed in `~/.local/state/terminal-max/accept/armed.json`. herdr-core
terminals are armed by labels on the terminal itself (`accept=all|permissions`,
`accept.at=<epoch>`). Remote terminals (`machine/tN`) are answered by the
supervisor on their own machine (`./setup remote <machine>`); the local
supervisor skips them unless `HERDR_ACCEPT_REMOTE=1`.

The supervisor also follows `hc events`. While that stream is live, an armed
agent that reports its status has its screen read when it is `blocked`, when its
status changes, and otherwise every 10 s (`--safety-read`). The loop wakes on each
change instead of every second. TUI panes, agents that report no status, and
everything while the stream is down are read every second as before.
`--no-events` turns the stream off.

Safety rules:

- A pane only gets keys while its foreground process is a known agent
  (`claude`, `agy`, `antigravity`; override `HERDR_ACCEPT_AGENTS`).
- Each pane auto-disarms after a TTL (12 h, override `HERDR_ACCEPT_TTL` seconds).
- Everything answered is logged to `~/.local/state/terminal-max/accept/supervisor.log`.
- The arming toast warns when the supervisor heartbeat is stale, and in the app
  when `core.ok` is missing or older than 90 s.

Caveats: both modes approve whatever permission the agent asks for, including
shell commands, so arm only panes whose work may run unattended. Rendering
changes in Claude Code or Antigravity may need the regexes in
`accept/herdr_accept_tool.py` updated; sample screens live in
`accept/tests/test_parse.py` and `accept/tests/test_antigravity.py`.

## Rex

[Rex](https://www.superlogical.com/rex) runs no Herdr mods; its extension point is Lua in
`~/.config/rex/init.lua`. `./setup` links `~/.config/rex/terminal_max` to
`rex/terminal_max/` in this checkout, adds one marked block that runs
`pcall(require, "terminal_max")` (a moved checkout leaves only these keys out), and runs
`rex config reload`. It works on the config file the running server reports loading,
asks the server for its keymap first, and on the first install changes nothing when one
of the keys below is bound to something else. `init.lua` is copied once to
`init.lua.terminal-max-backup`. `./setup uninstall` removes the block and the link.

The keys follow the Herdr prefix menu (`rex/terminal_max/bindings.json`):

| `ctrl+a` then | does |
|---|---|
| `t` / `T` / `X` | new tab / rename tab / close tab |
| `1`-`9` | go to tab N |
| `v` / `h` | split right / split down |
| `x` / `z` | close pane / zoom pane |
| arrows | focus pane |
| `H` `J` `K` `L` | move the pane (Rex moves it; Herdr swaps) |
| `N` / `W` / `D` | new / rename / close session (a Herdr space) |
| `w` / `g` | change session |
| `s` / `b` | settings / sidebar |
| `c` | new Claude tab: type the tab + session name, pick `claude`, `clj`, `cls` or `cld`; the window starts in the focused pane's folder |
| `r` | restore Claude sessions: tabs (windows) named like a Claude session whose Claude is gone get `cd <folder> && <account> --resume <id>` typed into their shell; a list, all ticked, current tab first |
| `i` | ids of the focused pane (session, window, block, client, agent, state, pwd): choose one to copy it, `All` for `label=value` pairs, `Go to…` to focus a typed id |
| `o` | open a file path shown in the pane (with `:line` or `:line:col`) in the session's Neovim, or in a new `editor` window when none runs; several paths: pick one |
| `y` / `u` | auto-accept on this pane: toggle every dialog `⚡` / permission prompts only `🔐`; the pane label gets the marker |
| `Y` | auto-accept off on every Rex pane and Herdr terminal |
| `G` | new git worktree for a typed branch in `~/.herdr/worktrees/<repo>/<branch>` (the Herdr dialog's folder), opened in a new window |
| `?` | every key above in a list; choosing one runs it |
| `ctrl+a` | sends `ctrl+a` to the program |

`c`, `r`, `i`, `o`, `G`, `?`, `y`, `u` and `Y` are also in the command palette under
**Terminal Max**, each titled `TM: …`.

`terminal-max c [ACCOUNT] [NAME]` inside a Rex pane opens a window in that pane's
session, in the shell's current folder, running Claude like `ctrl+a c`.

Auto-accept in Rex: `y` / `u` run `terminal-max accept|permissions rex:<block>` (so
`terminal-max y|u|off|Y` inside a Rex pane does the same), which records the block in
`~/.local/state/terminal-max/accept/rex_armed.json` and puts `⚡ ` / `🔐 ` in front of
the block label (restored on disarm, TTL expiry or close). The supervisor answers Rex
panes as a third source next to the herdr TUI and herdr-core: it reads the screen as
the last rows of the block's output and presses keys with `rex send-key`. Rex panes are
polled every second while armed (no Rex event stream yet). For a pane in a session on
another host (the Rex Mac app showing a remote server), the keys ask that host's Rex
server to run its own action, so that host's supervisor answers; it needs terminal-max
and its Rex config there too. `Y` turns auto-accept off here and on that host. `./setup` gives the
supervisor the Rex CLI's path (`REX_BIN`). A pane still on Rex's default label shows
its terminal title in the header, so it is marked as `⚡ <title>` and the label follows
the title while armed.

Claude Code's status line shows `⚡ auto-accept` / `🔐 permissions` while its terminal
is armed (Rex pane, Herdr app terminal or herdr TUI pane): `terminal-max statusline`.
`./setup` sets it as the status line only when none is set; to keep an existing one
(such as ccstatusline) and put the marker in front, run
`terminal-max statusline-install --wrap` (one-time backup
`~/.claude/settings.json.terminal-max-backup`).
`o` reads the screen and 200 lines above it. Not ported: the pane header, since Rex draws its own;
Cmd-click on a file link opens it in the system app, since Rex sends no click event.
`o` and `G` do not support sessions on another host yet, and `i` copies with `pbcopy` on the
machine whose Rex config runs the action.

## Tests

```bash
(cd accept && python3 -m unittest discover -s tests -v)
python3 -m unittest discover -s tests -v
node --test accept/tests/js/*.mjs claude/tests/js/*.mjs ids/tests/js/*.mjs nvim/tests/js/*.mjs
rex do rex/tests/run.lua    # the Rex Lua, in Rex's own Lua
```

## License

MIT
