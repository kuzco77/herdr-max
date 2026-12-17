#!/usr/bin/env python3
"""terminal-max from a shell: the ctrl-a menu of the Herdr app for places without it
(the iOS / iPad app, SSH). Same keys as the menu; run `terminal-max --help`.

Talks to herdr-core with `hc` and to the open Herdr window with `herdr-app`, so it runs
on the computer that shows the window. TERMINAL is a herdr-core address (`t13b`,
`machine/t7`) or name; it defaults to the terminal the command runs in ($HC_TERMINAL_ID).
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "accept" / "scripts"))
sys.path.insert(0, str(REPO / "claude" / "herdr-app" / "terminal-max-claude-restore"))

import accept_state  # noqa: E402
import rex_api  # noqa: E402
import sessions  # noqa: E402

MODE_ALL = accept_state.MODE_ALL
MODE_PERMISSIONS = accept_state.MODE_PERMISSIONS
MARKERS = {MODE_ALL: "⚡", MODE_PERMISSIONS: "🔐"}
LABEL_MODE = "accept"
LABEL_AT = "accept.at"
SPACE_LABEL = "herdr.space"
ACCOUNTS = ["claude", "clj", "cls", "cld"]
DEFAULT_TAB_NAME = "claude"
CLAUDE_APP = "claude-code"
SHELLS = {"zsh", "bash", "sh", "fish", "dash", "ksh", "nu"}
REX_PREFIX = "rex:"

HELP = """\
terminal-max: the ctrl-a menu of the Herdr app, from a shell.

usage: terminal-max                       menu: press one of the keys below
       terminal-max <command> [args]

  c, claude [ACCOUNT] [NAME]   new tab in this space running Claude as `ACCOUNT -n NAME`
                               (ACCOUNT: claude clj cls cld, default claude); a NAME a
                               live Claude or a tab already has becomes NAME-2, NAME-3, …
  r, restore [all|tab]         resume Claude in named tabs whose Claude is gone, from the
                               session named like the tab; no argument: list, then ask
  v, split-right [TERMINAL]    split the pane right (side by side), new shell in its folder
  h, split-down [TERMINAL]     split the pane down (stacked), new shell in its folder
  i, ids [TERMINAL]            space, tab, pane, terminal, agent, status and folder ids
  y, accept [TERMINAL]         toggle auto-accept: answer every dialog (⚡)
  u, permissions [TERMINAL]    toggle auto-accept: permission prompts only (🔐)
     off [TERMINAL]            auto-accept off
  Y, off-all                   auto-accept off on every terminal, remote machines too
     ls                        agents in this space, with their TERMINAL address
     statusline-install [--wrap]  set Claude Code's statusLine (~/.claude/settings.json)
                               to this; with --wrap, wrap the one set now
     free-name NAME [TAKEN...]  NAME, or NAME-2, NAME-3, … when a live Claude session on
                               this machine or one of TAKEN already has it
     statusline [--wrap CMD]   for Claude Code's status line: ⚡ auto-accept / 🔐 permissions
                               when this terminal is armed; --wrap runs CMD (an existing
                               status line) with the same input and prints the marker first
  -h, --help                   this help

TERMINAL defaults to the terminal the command runs in. Inside Claude Code, prefix a
command with `!` (`! terminal-max y`) to act on that Claude. In a Rex pane, y, u, off
and Y act on the pane (rex:$REX_BLOCK); TERMINAL can also be rex:block:…; c opens
a window in the pane's session, in this folder.
"""


class HerdrError(Exception):
    pass


# ---------------------------------------------------------------- hc / herdr-app

def _run(argv: Sequence[str], timeout: float = 30) -> str:
    try:
        result = subprocess.run(list(argv), capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise HerdrError("%s: %s" % (argv[0], error)) from error
    if result.returncode != 0:
        raise HerdrError(_error_message(argv[0], result.stdout, result.stderr, result.returncode))
    return result.stdout


def _error_message(program: str, stdout: str, stderr: str, code: int) -> str:
    try:
        error = json.loads(stdout).get("error")
    except (ValueError, AttributeError):
        error = None
    if isinstance(error, dict):
        error = error.get("message")
    detail = error or stderr.strip() or stdout.strip() or "exited with code %d" % code
    return "%s: %s" % (program, detail)


def _json(argv: Sequence[str], timeout: float = 30):
    text = _run(argv, timeout)
    try:
        return json.loads(text)
    except ValueError as error:
        raise HerdrError("%s: not JSON: %s" % (argv[0], text[:200])) from error


def hc(*args: str, timeout: float = 30):
    return _json(["hc", *args, "--json"], timeout)


def app_spaces() -> List[dict]:
    return _json(["herdr-app", "ls"]).get("spaces") or []


def app_do(command: str, **args) -> None:
    argv = ["herdr-app", "do", command]
    for key, value in args.items():
        argv += ["--" + key, value if isinstance(value, str) else json.dumps(value)]
    _run(argv)


# ---------------------------------------------------------------- pure rules

def next_mode(current: Optional[str], command: str) -> Optional[str]:
    """The mode after a toggle; None is off. Same rules as the terminal-max-accept mod."""
    if command == "toggle":
        return None if current == MODE_ALL else MODE_ALL
    if command == "toggle-permissions":
        return None if current == MODE_PERMISSIONS else MODE_PERMISSIONS
    return None


def label_args(address: str, mode: Optional[str], now: float) -> List[str]:
    if not mode:
        return ["label", address, LABEL_MODE + "=", LABEL_AT + "="]
    return ["label", address, "%s=%s" % (LABEL_MODE, mode), "%s=%d" % (LABEL_AT, now)]


def mode_of(record: dict) -> Optional[str]:
    mode = (record.get("labels") or {}).get(LABEL_MODE)
    return mode if mode in (MODE_ALL, MODE_PERMISSIONS) else None


# Run in the new tab before Claude starts: queues the name as typed input (TIOCSTI), so
# Claude opens with it in the prompt, not sent. Same code as terminal-max-claude/command.js.
PREFILL = """
import fcntl, sys, termios
text = "".join(c for c in sys.argv[1] if c.isprintable()).encode()
try:
    attrs = termios.tcgetattr(0)
    quiet = attrs[:]
    quiet[3] &= ~termios.ECHO
    termios.tcsetattr(0, termios.TCSANOW, quiet)
    try:
        for b in text:
            fcntl.ioctl(0, termios.TIOCSTI, bytes([b]))
    finally:
        termios.tcsetattr(0, termios.TCSANOW, attrs)
except (OSError, termios.error):
    pass
"""


def launch_argv(alias: str, name: str) -> List[str]:
    """argv of the new tab, as terminal-max-claude/command.js builds it: the name reaches the
    script as $1, so it is never parsed as shell."""
    if not name:
        return ["zsh", "-ic", alias]
    script = 'python3 -c "$2" "$1" 2>/dev/null; %s -n "$1"' % alias
    return ["zsh", "-ic", script, "terminal-max-claude", name, PREFILL]


def live_claude_names(home: Path) -> set:
    """Names of the Claude sessions running on this machine, every account. Claude renames
    a new session that takes one of these (`name-wobbly-map`), so the tab would no longer
    match it."""
    names = set()
    for path in home.glob(".claude*/sessions/*.json"):
        try:
            record = json.loads(path.read_text())
            os.kill(int(record["pid"]), 0)
        except PermissionError:
            pass
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if isinstance(record.get("name"), str) and record["name"]:
            names.add(record["name"])
    return names


def free_name(name: str, taken: set) -> str:
    if name not in taken:
        return name
    number = 2
    while "%s-%d" % (name, number) in taken:
        number += 1
    return "%s-%d" % (name, number)


def rex_window_labels() -> List[str]:
    """Labels of the windows in this Rex pane's session."""
    session = _json(["rex", "block", "inspect", os.environ["REX_BLOCK"], "--json"])["session_id"]
    view = _json(["rex", "api", "call", "session.view", json.dumps({"session_id": session})])
    return [window.get("label") or "" for window in view.get("windows") or []]


def split_claude_args(args: Sequence[str]) -> Tuple[str, str]:
    """(account, name) from `[ACCOUNT] [NAME...]`."""
    if args and args[0] in ACCOUNTS:
        return args[0], " ".join(args[1:]).strip()
    return ACCOUNTS[0], " ".join(args).strip()


def locate(spaces: List[dict], terminal: str) -> Optional[Tuple[dict, dict, int, dict]]:
    """(space, tab, tab position from 1, terminal entry) that shows `terminal`."""
    for space in spaces:
        for position, tab in enumerate(space.get("tabs") or [], start=1):
            for entry in tab.get("terminals") or []:
                if entry.get("terminal") == terminal:
                    return space, tab, position, entry
    return None


def tab_named(tab: dict, position: int) -> bool:
    """`herdr-app ls` shows an unnamed tab by its position."""
    name = (tab.get("name") or "").strip()
    return bool(name) and name != str(position)


def candidate_tabs(spaces: List[dict], programs: Dict[str, str], prefer_tab: Optional[str] = None) -> List[dict]:
    """Named tabs whose Claude is gone, with a shell to type into. Same rules as
    terminal-max-claude-restore/restore.js: names compared per machine; a name a live Claude
    tab still uses is skipped; of tabs sharing a name, `prefer_tab` wins, else the first.
    `programs` maps a terminal address to its foreground program name."""
    tabs = []
    for space in spaces:
        for position, tab in enumerate(space.get("tabs") or [], start=1):
            if tab_named(tab, position):
                tabs.append((space, tab))

    def key(space: dict, tab: dict) -> Tuple[str, str]:
        return space.get("machine") or "", tab["name"].strip()

    def runs_claude(entry: dict) -> bool:
        return entry.get("app") == CLAUDE_APP or programs.get(entry.get("terminal") or "") == "claude"

    live = {key(s, t) for s, t in tabs if any(runs_claude(e) for e in t.get("terminals") or [])}
    ordered = [st for st in tabs if st[1]["id"] == prefer_tab] + [st for st in tabs if st[1]["id"] != prefer_tab]
    seen = set()
    found = []
    for space, tab in ordered:
        k = key(space, tab)
        if k in live or k in seen:
            continue
        shell = next((e["terminal"] for e in tab.get("terminals") or [] if programs.get(e.get("terminal") or "") in SHELLS), None)
        if not shell:
            continue
        seen.add(k)
        found.append({"tab": tab["id"], "name": k[1], "space": space.get("name"), "machine": space.get("machine"), "terminal": shell})
    order = [t["id"] for _, t in tabs]
    return sorted(found, key=lambda c: order.index(c["tab"]))


def restorable(candidates: List[dict], found: Dict[str, dict]) -> List[dict]:
    return [dict(c, **found[c["name"]]) for c in candidates if c["name"] in found and found[c["name"]].get("alias") in ACCOUNTS]


def resume_command(row: dict) -> str:
    return "cd %s && %s --resume %s" % (shlex.quote(row["cwd"]), row["alias"], shlex.quote(row["session"]))


def id_rows(spaces: List[dict], terminal: str, record: dict) -> List[Tuple[str, str, str]]:
    """(label, value, note) of every id of `terminal` that has a value."""
    where = locate(spaces, terminal)
    space, tab, _, entry = where if where else ({}, {}, 0, {})
    cwd = (record.get("foreground") or {}).get("cwd") or record.get("cwd")
    rows = [
        ("space", space.get("id"), space.get("name")),
        ("tab", tab.get("id"), tab.get("name")),
        ("pane", entry.get("pane"), None),
        ("terminal", terminal, record.get("name")),
        ("agent", entry.get("app"), None),
        ("status", entry.get("status"), None),
        ("cwd", cwd, None),
    ]
    return [(label, value, note or "") for label, value, note in rows if value]


# ---------------------------------------------------------------- terminal input

def interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def read_key() -> str:
    """One key press, without Enter; Esc and Ctrl-C come back as "esc"."""
    import termios
    import tty

    fd = sys.stdin.fileno()
    saved = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        key = os.read(fd, 1).decode(errors="replace")
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)
    return "esc" if key in ("\x1b", "\x03", "\x04") else key


def ask(prompt: str) -> Optional[str]:
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        return None


# ---------------------------------------------------------------- commands

def self_terminal() -> Optional[str]:
    return os.environ.get("HC_TERMINAL_ID") or None


def self_target() -> Optional[str]:
    """This terminal for auto-accept: herdr-core's, else this Rex pane's (rex:block:…)."""
    block = os.environ.get("REX_BLOCK")
    return self_terminal() or (REX_PREFIX + block if block else None)


def rex_block(address: str) -> Optional[str]:
    return address[len(REX_PREFIX):] if address.startswith(REX_PREFIX) else None


def agents_in(space: dict) -> List[Tuple[str, dict]]:
    """("tab N name", entry) of each agent terminal in `space`."""
    rows = []
    for position, tab in enumerate(space.get("tabs") or [], start=1):
        for entry in tab.get("terminals") or []:
            if entry.get("app"):
                label = "tab %d %s" % (position, tab["name"]) if tab_named(tab, position) else "tab %d" % position
                rows.append((label.strip(), entry))
    return rows


def armed_terminals() -> Dict[str, str]:
    """address -> mode of every armed terminal, remote ones as `machine/tN`."""
    armed = {}
    for mode in (MODE_ALL, MODE_PERMISSIONS):
        for row in hc("ls", "--label", "%s=%s" % (LABEL_MODE, mode)).get("terminals") or []:
            armed[row["address"]] = mode
    return armed


def cmd_ls(_args: Sequence[str]) -> int:
    me = _require_self()
    where = locate(app_spaces(), me)
    if not where:
        raise HerdrError("%s is not shown in the Herdr window" % me)
    space = where[0]
    armed = armed_terminals()
    rows = agents_in(space)
    print("agents in %s:" % space.get("name"))
    if not rows:
        print("  none")
    for tab_label, entry in rows:
        marker = MARKERS.get(armed.get(entry["terminal"], ""), " ")
        status = entry.get("status") or ""
        print("  %s %-6s %-11s %-8s %s" % (marker, entry["terminal"], entry["app"], status, tab_label))
    return 0


def pick_agent() -> Optional[str]:
    """Ask which agent of this space to act on, when the command runs in a shell."""
    me = self_terminal()
    where = locate(app_spaces(), me) if me else None
    if not where:
        return None
    rows = agents_in(where[0])
    if not rows:
        print("no agents in %s" % where[0].get("name"))
        return None
    for index, (tab_label, entry) in enumerate(rows, start=1):
        print("  %d  %-6s %s" % (index, entry["terminal"], tab_label))
    answer = ask("agent number: ")
    if not answer or not answer.strip().isdigit() or not 1 <= int(answer) <= len(rows):
        return None
    return rows[int(answer) - 1][1]["terminal"]


def resolve_target(args: Sequence[str]) -> Optional[str]:
    if args:
        return args[0][len("core:"):] if args[0].startswith("core:") else args[0]
    me = self_target()
    if not me:
        raise HerdrError("not inside a Herdr terminal or a Rex pane ($HC_TERMINAL_ID and $REX_BLOCK are unset): pass a TERMINAL")
    if rex_block(me) or not interactive():
        return me
    record = hc("get", me)
    program = (record.get("foreground") or {}).get("name")
    if program in SHELLS:
        print("this terminal runs %s; pick an agent:" % program)
        return pick_agent()
    return me


def set_mode(address: str, mode: Optional[str]) -> None:
    block = rex_block(address)
    if block and mode:
        rex_api.arm(block, mode)
    elif block:
        rex_api.disarm(block)
    else:
        hc(*label_args(address, mode, time.time()))
    if mode:
        line = "auto-accept %s %s: %s" % (MARKERS[mode], accept_state.MODE_TITLES[mode], address)
        if "/" not in address and not accept_state.supervisor_alive():
            line += "  (supervisor not running: run ./setup)"
        print(line)
    else:
        print("auto-accept off: %s" % address)


def accept_command(command: str) -> Callable[[Sequence[str]], int]:
    def run(args: Sequence[str]) -> int:
        address = resolve_target(args)
        if not address:
            return 1
        if command == "off":
            set_mode(address, None)
            return 0
        block = rex_block(address)
        current = rex_api.mode_of(block) if block else mode_of(hc("get", address))
        set_mode(address, next_mode(current, command))
        return 0

    return run


def cmd_off_all(_args: Sequence[str]) -> int:
    """Every armed Rex block, then every armed herdr-core terminal. Without herdr-core
    installed (Rex only) the Rex part still runs."""
    armed = [REX_PREFIX + block for block in rex_api.armed()]
    try:
        armed += list(armed_terminals())
    except HerdrError as error:
        if not str(error).startswith("cannot run hc"):
            print("herdr-core terminals not checked: %s" % error, file=sys.stderr)
            for address in armed:
                set_mode(address, None)
            return 1
    if not armed:
        print("no armed terminals")
    failed = []
    for address in armed:
        try:
            set_mode(address, None)
        except HerdrError as error:
            failed.append("%s (%s)" % (address, error))
    if failed:
        print("still armed: " + ", ".join(failed), file=sys.stderr)
        return 1
    return 0


def cmd_claude(args: Sequence[str]) -> int:
    account, name = split_claude_args(args)
    if not args and interactive():
        for index, alias in enumerate(ACCOUNTS, start=1):
            print("  %d  %s" % (index, alias))
        answer = ask("account [1]: ")
        if answer is None:
            return 1
        if answer.strip():
            if not answer.strip().isdigit() or not 1 <= int(answer) <= len(ACCOUNTS):
                raise HerdrError("no account %r" % answer.strip())
            account = ACCOUNTS[int(answer) - 1]
        typed = ask("tab + session name: ")
        if typed is None:
            return 1
        name = typed.strip()
    in_rex = not self_terminal() and bool(os.environ.get("REX_BLOCK"))
    if name:
        name = free_name(name, live_claude_names(Path.home()) | set(rex_window_labels() if in_rex else ()))
    tab = name or DEFAULT_TAB_NAME
    if in_rex:
        _run(["rex", "window", "new", tab, "--cwd", os.getcwd(), "--", *launch_argv(account, name)])
        print("new Claude window %r (%s)" % (tab, account))
        return 0
    me = _require_self()
    record = hc("get", me)
    space = (record.get("labels") or {}).get(SPACE_LABEL)
    if not space:
        raise HerdrError("%s is not in a Herdr space" % me)
    # The terminal's folder is on the space's machine, unlike this process's when it is remote.
    folder = (record.get("foreground") or {}).get("cwd") or record.get("cwd") or os.getcwd()
    app_do("tab.new", name=tab, space=space, folder=folder, argv=launch_argv(account, name))
    print("new Claude tab %r (%s)" % (tab, account))
    return 0


def foreground_programs(spaces: List[dict]) -> Dict[str, str]:
    """address -> foreground program of every terminal in the window."""
    programs = {row["address"]: row.get("agent") or "" for row in hc("ls").get("terminals") or []}
    for space in spaces:
        if not space.get("machine"):
            continue
        for tab in space.get("tabs") or []:
            for entry in tab.get("terminals") or []:
                address = entry.get("terminal")
                if address and address not in programs:
                    try:
                        programs[address] = (hc("get", address).get("foreground") or {}).get("name") or ""
                    except HerdrError:
                        programs[address] = ""
    return programs


def find_sessions(machine: Optional[str], names: List[str]) -> Dict[str, dict]:
    if not machine:
        return sessions.find_sessions(Path.home(), names)
    source = Path(sessions.__file__).read_text()
    out = _run(["hc", "exec", "--on", machine, "python3", "-c", source, *names], timeout=60)
    return json.loads(out)


def cmd_restore(args: Sequence[str]) -> int:
    choice = args[0] if args else None
    if choice not in (None, "all", "tab"):
        raise HerdrError("restore takes all or tab, not %r" % choice)
    spaces = app_spaces()
    me = self_terminal()
    where = locate(spaces, me) if me else None
    current = where[1]["id"] if where else None
    candidates = candidate_tabs(spaces, foreground_programs(spaces), current)
    rows: List[dict] = []
    machines: Dict[Optional[str], List[dict]] = {}
    for candidate in candidates:
        machines.setdefault(candidate["machine"], []).append(candidate)
    for machine, group in machines.items():
        try:
            rows += restorable(group, find_sessions(machine, [c["name"] for c in group]))
        except (HerdrError, ValueError) as error:
            print("%s: %s" % (machine or "this computer", error), file=sys.stderr)
    if not rows:
        print("nothing to restore: no named tab with a shell matches a Claude session")
        return 0
    for row in rows:
        mark = "*" if row["tab"] == current else " "
        print("%s %-28s %-16s %s" % (mark, row["name"][:28], (row["space"] or "")[:16], row["alias"]))
    if choice is None:
        if not interactive():
            print("run `terminal-max restore all` or `terminal-max restore tab` to resume them")
            return 0
        print("a / Enter: restore all · t: this tab (*) · Esc: cancel")
        key = read_key()
        choice = {"a": "all", "\r": "all", "\n": "all", "t": "tab"}.get(key)
        if not choice:
            return 1
    if choice == "tab":
        rows = [row for row in rows if row["tab"] == current]
        if not rows:
            raise HerdrError("this tab has nothing to restore")
    failed = 0
    for row in rows:
        try:
            _run(["hc", "send", row["terminal"], resume_command(row)])
            print("restored %s" % row["name"])
        except HerdrError as error:
            failed += 1
            print("%s: %s" % (row["name"], error), file=sys.stderr)
    return 1 if failed else 0


def cmd_ids(args: Sequence[str]) -> int:
    terminal = args[0] if args else _require_self()
    rows = id_rows(app_spaces(), terminal, hc("get", terminal))
    width = max(len(label) for label, _, _ in rows)
    for label, value, note in rows:
        print("%s  %s%s" % (label.ljust(width), value, "  (%s)" % note if note else ""))
    print("all: " + " ".join("%s=%s" % (label, value) for label, value, _ in rows))
    return 0


def split_command(direction: str) -> Callable[[Sequence[str]], int]:
    """Split the pane of TERMINAL (default: this one); the new shell starts in its folder."""

    def run(args: Sequence[str]) -> int:
        terminal = args[0] if args else _require_self()
        where = locate(app_spaces(), terminal)
        if not where:
            raise HerdrError("%s is not shown in the Herdr window" % terminal)
        app_do("pane.split", direction=direction, pane=where[3]["pane"])
        print("split %s: %s" % (direction, terminal))
        return 0

    return run


STATUS_TEXT = {MODE_ALL: "⚡ auto-accept", MODE_PERMISSIONS: "🔐 permissions"}


def armed_mode_here() -> Optional[str]:
    """This terminal's auto-accept mode, from files and labels only (a status line runs
    every few seconds): herdr-core label, herdr TUI armed.json, Rex rex_armed.json."""
    terminal = self_terminal()
    if terminal:
        try:
            return mode_of(hc("get", terminal, timeout=0.3))
        except HerdrError:
            return None
    pane = os.environ.get("HERDR_PANE_ID")
    if pane:
        entry = accept_state.load_state().get(pane)
        return entry.mode if entry else None
    block = os.environ.get("REX_BLOCK")
    return rex_api.mode_of(block) if block else None


def cmd_statusline(args: Sequence[str]) -> int:
    """Claude Code runs this with its status JSON on stdin. Never fails: a status line
    with an error would hide the wrapped one."""
    wrapped = args[1] if len(args) >= 2 and args[0] == "--wrap" else None
    data = sys.stdin.read()
    marker = STATUS_TEXT.get(armed_mode_here() or "", "")
    output = ""
    if wrapped:
        try:
            result = subprocess.run(["sh", "-c", wrapped], input=data, capture_output=True, text=True, timeout=10)
            output = result.stdout if result.returncode == 0 else ""
        except (OSError, subprocess.TimeoutExpired):
            output = ""
    if not marker:
        sys.stdout.write(output)
    elif output:
        sys.stdout.write("%s  %s" % (marker, output))
    else:
        sys.stdout.write(marker + "\n")
    return 0


def statusline_command(program: str, current: Optional[str]) -> Optional[str]:
    """The statusLine command that shows the marker: ours alone, or wrapping the one set
    now. None when it already runs ours."""
    if current and "statusline" in current and program in current:
        return None
    if not current:
        return "%s statusline" % program
    return "%s statusline --wrap %s" % (program, shlex.quote(current))


SETTINGS_BACKUP_SUFFIX = ".terminal-max-backup"
# Seconds between status line runs. Arming happens outside Claude Code, so without an
# interval the marker would wait for Claude's next event.
STATUSLINE_REFRESH = 5


def install_statusline(path: Path, program: str, wrap: bool) -> Tuple[bool, str]:
    """Point Claude Code's statusLine at `program statusline`. An existing status line is
    only wrapped with `wrap`, by editing its command string in place (the rest of the
    file keeps its formatting); the file is copied once to settings.json.terminal-max-backup
    before the first change. Returns (changed, message)."""
    text = path.read_text() if path.exists() else ""
    try:
        data = json.loads(text) if text.strip() else {}
    except ValueError:
        return False, "%s is not valid JSON; not changed" % path
    line = data.get("statusLine") if isinstance(data, dict) else None
    current = line.get("command") if isinstance(line, dict) else None
    command = statusline_command(program, current)
    has_interval = isinstance(line, dict) and "refreshInterval" in line
    if command is None and has_interval:
        return False, "Claude Code's status line already shows the auto-accept marker"
    if command is not None and current and not wrap:
        return False, "Claude Code already has a status line; run `terminal-max statusline-install --wrap` to add the marker in front of it"
    if current:
        new_command = json.dumps(command or current)
        block = re.search(r'"statusLine"\s*:\s*\{[^{}]*?("command"\s*:\s*)(%s)' % re.escape(json.dumps(current)), text)
        if not block:
            return False, "could not find the statusLine command in %s; not changed. Set it to: %s" % (path, command or current)
        tail = ""
        if not has_interval:
            line_start = text.rfind("\n", 0, block.start(1)) + 1
            indent = text[line_start:block.start(1)]
            tail = ",%s\"refreshInterval\": %d" % ("\n" + indent if not indent.strip() else " ", STATUSLINE_REFRESH)
        updated = text[:block.start(2)] + new_command + tail + text[block.end(2):]
        command = command or current
    else:
        data = data if isinstance(data, dict) else {}
        data["statusLine"] = {"type": "command", "command": command, "padding": 0, "refreshInterval": STATUSLINE_REFRESH}
        updated = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    backup = path.with_name(path.name + SETTINGS_BACKUP_SUFFIX)
    if path.exists() and not backup.exists():
        shutil.copy2(path, backup)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(updated)
    return True, "Claude Code's status line now runs: %s" % command


def cmd_free_name(args: Sequence[str]) -> int:
    if not args or not args[0].strip():
        raise HerdrError("usage: terminal-max free-name NAME [TAKEN...]")
    print(free_name(args[0].strip(), live_claude_names(Path.home()) | set(args[1:])))
    return 0


def cmd_statusline_install(args: Sequence[str]) -> int:
    program = str(Path.home() / ".local" / "bin" / "terminal-max")
    changed, message = install_statusline(Path.home() / ".claude" / "settings.json", program, "--wrap" in args)
    print(message)
    return 0


def _require_self() -> str:
    me = self_terminal()
    if not me:
        hint = "; in Rex, use the ctrl+a keys (c, y, u and Y work here)" if os.environ.get("REX_BLOCK") else ""
        raise HerdrError("not inside a Herdr terminal ($HC_TERMINAL_ID is unset): pass a TERMINAL" + hint)
    return me


COMMANDS: Dict[str, Callable[[Sequence[str]], int]] = {
    "claude": cmd_claude,
    "restore": cmd_restore,
    "ids": cmd_ids,
    "accept": accept_command("toggle"),
    "permissions": accept_command("toggle-permissions"),
    "off": accept_command("off"),
    "off-all": cmd_off_all,
    "ls": cmd_ls,
    "split-right": split_command("right"),
    "split-down": split_command("down"),
    "statusline": cmd_statusline,
    "statusline-install": cmd_statusline_install,
    "free-name": cmd_free_name,
}
KEYS = {
    "c": "claude",
    "r": "restore",
    "i": "ids",
    "y": "accept",
    "u": "permissions",
    "Y": "off-all",
    "v": "split-right",
    "h": "split-down",
}
MENU = [
    ("c", "new Claude tab (account + name)"),
    ("r", "restore Claude sessions"),
    ("v", "split right (side by side)"),
    ("h", "split down (stacked)"),
    ("i", "ids of this terminal"),
    ("y", "auto-accept: toggle, every dialog ⚡"),
    ("u", "auto-accept: toggle, permissions only 🔐"),
    ("Y", "auto-accept: off everywhere"),
    ("l", "agents in this space"),
]


def menu() -> int:
    for key, title in MENU:
        print("  %s  %s" % (key, title))
    print("press a key (Esc: cancel)")
    key = read_key()
    if key == "l":
        return cmd_ls([])
    command = KEYS.get(key)
    if not command:
        return 1
    print("> %s" % command)
    return COMMANDS[command]([])


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] in ("-h", "--help", "help"):
        sys.stdout.write(HELP)
        return 0
    try:
        if not args:
            if not interactive():
                sys.stdout.write(HELP)
                return 0
            return menu()
        name = KEYS.get(args[0], args[0])
        command = COMMANDS.get(name)
        if command is None:
            sys.stderr.write("terminal-max: unknown command %r\n\n%s" % (args[0], HELP))
            return 2
        return command(args[1:])
    except HerdrError as error:
        print("terminal-max: %s" % error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
