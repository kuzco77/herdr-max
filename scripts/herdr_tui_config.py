#!/usr/bin/env python3
"""Bind terminal-max actions in the herdr TUI config (~/.config/herdr/config.toml).

usage:
  herdr_tui_config.py bind <config.toml>   rewrite legacy plugin commands to terminal-max,
                                           then add the default keys that are still free

A key already bound to something else is left alone and reported. The file is copied
once to config.toml.terminal-max-backup before the first write. Stdlib only, Python 3.9+
(no tomllib): [[keys.command]] blocks are read line by line.
"""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path
from typing import Dict, List, Tuple

ACCEPT_ACTIONS = ("toggle", "toggle-permissions", "arm", "arm-permissions", "disarm", "disarm-all", "status")
# Every action id in herdr-plugin.toml; the plugin was called herdr-max before the rename.
ACTIONS = ("claude", "ids", "ids-labels-on", "ids-labels-off", *("accept-%s" % action for action in ACCEPT_ACTIONS))

LEGACY_COMMANDS: Dict[str, str] = {
    "herdr-claude-launcher.open": "terminal-max.claude",
    "herdr-ids.show": "terminal-max.ids",
    "herdr-ids.labels-on": "terminal-max.ids-labels-on",
    "herdr-ids.labels-off": "terminal-max.ids-labels-off",
    **{"herdr-accept-tool.%s" % action: "terminal-max.accept-%s" % action for action in ACCEPT_ACTIONS},
    **{"herdr-max.%s" % action: "terminal-max.%s" % action for action in ACTIONS},
}

DEFAULT_KEYS: List[Tuple[str, str, str]] = [
    ("prefix+c", "terminal-max.claude", "new claude tab (account + name)"),
    ("prefix+i", "terminal-max.ids", "pane/tab/agent ids"),
    ("prefix+y", "terminal-max.accept-toggle", "auto-accept: toggle this pane (all dialogs)"),
    ("prefix+u", "terminal-max.accept-toggle-permissions", "auto-accept: toggle this pane (permissions only)"),
    ("prefix+shift+y", "terminal-max.accept-disarm-all", "auto-accept: off everywhere"),
]

_VALUE = re.compile(r'^\s*(key|command)\s*=\s*"([^"]*)"')
_COMMAND_LINE = re.compile(r'^(\s*command\s*=\s*")([^"]*)(".*)$')


def normalize_key(key: str) -> str:
    return re.sub(r"\s+", "", key).lower()


def key_commands(text: str) -> Dict[str, str]:
    """{normalized key: command} for every [[keys.command]] block."""
    bound: Dict[str, str] = {}
    in_block = False
    current: Dict[str, str] = {}

    def flush() -> None:
        if in_block and "key" in current:
            bound[normalize_key(current["key"])] = current.get("command", "")

    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("["):
            flush()
            in_block = stripped.split("#", 1)[0].strip() == "[[keys.command]]"
            current = {}
            continue
        match = _VALUE.match(line)
        if in_block and match:
            current[match.group(1)] = match.group(2)
    flush()
    return bound


def rewrite_legacy(text: str) -> Tuple[str, List[str]]:
    changed: List[str] = []
    lines = []
    for line in text.splitlines(keepends=True):
        match = _COMMAND_LINE.match(line.rstrip("\n"))
        if match and match.group(2) in LEGACY_COMMANDS:
            new = LEGACY_COMMANDS[match.group(2)]
            changed.append("%s -> %s" % (match.group(2), new))
            line = match.group(1) + new + match.group(3) + ("\n" if line.endswith("\n") else "")
        lines.append(line)
    return "".join(lines), changed


def add_defaults(text: str) -> Tuple[str, List[str], List[str]]:
    bound = key_commands(text)
    bound_commands = set(bound.values())
    added: List[str] = []
    skipped: List[str] = []
    blocks: List[str] = []
    for key, command, description in DEFAULT_KEYS:
        if command in bound_commands:
            continue
        taken = bound.get(normalize_key(key))
        if taken is not None:
            skipped.append("%s (bound to %s)" % (key, taken))
            continue
        blocks.append(
            '[[keys.command]]\nkey = "%s"\ntype = "plugin_action"\ncommand = "%s"\ndescription = "%s"\n'
            % (key, command, description)
        )
        added.append("%s -> %s" % (key, command))
    if blocks:
        text = text.rstrip("\n") + "\n\n# --- terminal-max ---\n" + "\n".join(blocks)
    return text, added, skipped


def bind(path: Path) -> int:
    if not path.is_file():
        sys.stderr.write("%s: no such file\n" % path)
        return 1
    before = path.read_text()
    text, changed = rewrite_legacy(before)
    text, added, skipped = add_defaults(text)
    if text != before:
        backup = path.with_name(path.name + ".terminal-max-backup")
        if not backup.exists():
            shutil.copy2(path, backup)
        path.write_text(text)
    for line in changed:
        print("rewrote %s" % line)
    for line in added:
        print("bound %s" % line)
    for line in skipped:
        print("skipped %s" % line)
    return 0


def main(argv: List[str]) -> int:
    if len(argv) == 2 and argv[0] == "bind":
        return bind(Path(argv[1]).expanduser())
    sys.stderr.write(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
