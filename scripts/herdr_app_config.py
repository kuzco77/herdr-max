#!/usr/bin/env python3
"""Edit herdr-app config files for the terminal-max mods.

usage:
  herdr_app_config.py check-keys <keys.json>    exit 1 when keys.json is unreadable or a key is taken
  herdr_app_config.py add-keys <keys.json>      bind ctrl-a (prefix popup) and ctrl-a y / u / shift-y / i / c / r
                                                (refuses conflicts; a legacy binding is not one)
  herdr_app_config.py remove-keys <keys.json>   unbind them (only if still ours)
  herdr_app_config.py remove-legacy-keys <keys.json>   unbind keys of herdr-accept-tool / herdr-ids /
                                                claude-launcher / the tmux-prefix mod / herdr-max-*
  herdr_app_config.py set-header <layout.json> <mod>   frame panes with <mod> as header
  herdr_app_config.py add-link-handler <layout.json> <mod>   let <mod> take Ctrl/Cmd-clicked links (kept in place if listed)
  herdr_app_config.py remove-link-handler <layout.json> <mod>   drop <mod> from link_handlers (a renamed mod)
  herdr_app_config.py set-file-links-option <layout.json>   declare Settings > Look "Open file links in" (Neovim / System default / Ask)
  herdr_app_config.py refresh-layout <layout.json> <main.json> <app-version> <backup-dir>
                                                replace a clone of an older main with the shipped main (old copy kept in backup-dir)
  herdr_app_config.py status-layout             print "layout" from `herdr-app status` JSON on stdin
  herdr_app_config.py status-errors             print "errors" from that JSON; exit 1 when any
  herdr_app_config.py terminal-addresses        print each "address" from `hc ls --json` on stdin

keys.json is copied once to keys.json.terminal-max-backup before the first write.
Missing files are an error: nothing is created.
"""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Dict, List, Tuple

PREFIX_MOD = "terminal-max-prefix"
OPEN_PREFIX = "mod.open:" + PREFIX_MOD
# keys.json section -> {key: command}. "mod:<name>" applies while that mod has focus.
KEYS: Dict[str, Dict[str, str]] = {
    "global": {
        "ctrl-a": OPEN_PREFIX,
        "ctrl-a y": "terminal-max-accept.toggle",
        "ctrl-a u": "terminal-max-accept.toggle-permissions",
        "ctrl-a shift-y": "terminal-max-accept.disarm-all",
        "ctrl-a i": "mod.open:terminal-max-ids",
        "ctrl-a c": "mod.open:terminal-max-claude",
        "ctrl-a r": "mod.open:terminal-max-claude-restore",
    },
    "terminal": {"ctrl-a": OPEN_PREFIX},
    "mod:" + PREFIX_MOD: {"ctrl-a": PREFIX_MOD + ".send-prefix"},
}
LEGACY_COMMANDS = {
    "accept-header.toggle",
    "accept-header.toggle-permissions",
    "accept-header.disarm-all",
    "mod.open:ids",
    "mod.open:claude-launcher",
    "mod.open:tmux-prefix",
    "tmux-prefix.send-prefix",
    # Before the rename to terminal-max, the mods were called herdr-max-*.
    *(command.replace("terminal-max-", "herdr-max-") for bound in KEYS.values() for command in bound.values()),
}
LEGACY_SECTIONS = {"mod:tmux-prefix", "mod:herdr-max-prefix"}
FILE_LINKS_KEY = "file_links"
FILE_LINKS_OPTION = {
    "kind": "choice",
    "label": "Open file links in",
    "description": "Where Ctrl/Cmd-clicked file paths in terminals open: the space's Neovim, "
    "the system's usual opener (Finder or the default app on macOS), or a popup asking each time.",
    "default": "nvim",
    "choices": [
        {"value": "nvim", "label": "Neovim"},
        {"value": "system", "label": "System default"},
        {"value": "ask", "label": "Ask each time"},
    ],
}
DEFAULT_HEADER = {"height": 30, "position": "top", "reveal": "always"}
SOURCE_LAYOUT = "main"


def _section(keys: dict, name: str) -> dict:
    bound = keys.get(name, {})
    if not isinstance(bound, dict):
        raise ValueError('"%s" must be an object' % name)
    return bound


def _label(section: str, key: str) -> str:
    return key if section == "global" else "%s: %s" % (section, key)


def add_keys(keys: dict) -> List[str]:
    """Bind KEYS, replacing legacy commands. Returns the conflicts; nothing is changed when there are any."""
    conflicts = [
        _label(section, key)
        for section, wanted in KEYS.items()
        for key, command in wanted.items()
        if _section(keys, section).get(key, command) not in (command, *LEGACY_COMMANDS)
    ]
    if not conflicts:
        for section, wanted in KEYS.items():
            keys.setdefault(section, {}).update(wanted)
    return conflicts


def remove_keys(keys: dict) -> None:
    for section, wanted in KEYS.items():
        bound = _section(keys, section)
        ours = [key for key, command in wanted.items() if bound.get(key) == command]
        for key in ours:
            del bound[key]
        if ours and not bound:
            del keys[section]


def remove_legacy_keys(keys: dict) -> List[str]:
    removed = []
    for section in list(keys):
        bound = keys[section]
        if not isinstance(bound, dict):
            continue
        for key in [key for key, command in bound.items() if command in LEGACY_COMMANDS]:
            del bound[key]
            removed.append(_label(section, key))
        if section in LEGACY_SECTIONS and not bound:
            del keys[section]
    return removed


def set_header(node, mod: str) -> bool:
    """Point every `"tab": "active"` block's pane header at `mod`. True when one was found."""
    found = False
    if isinstance(node, dict):
        if node.get("tab") == "active":
            pane = node.setdefault("pane", {})
            header = pane.setdefault("header", dict(DEFAULT_HEADER))
            header["content"] = {"mod": mod}
            found = True
        for value in node.values():
            found = set_header(value, mod) or found
    elif isinstance(node, list):
        for value in node:
            found = set_header(value, mod) or found
    return found


def add_link_handler(layout: dict, mod: str) -> bool:
    """Append `mod` to the layout's root `link_handlers`. False when it is already listed."""
    handlers = layout.setdefault("link_handlers", [])
    if not isinstance(handlers, list):
        raise ValueError('"link_handlers" must be a list')
    if mod in handlers:
        return False
    handlers.append(mod)
    return True


def remove_link_handler(layout: dict, mod: str) -> bool:
    """Drop `mod` from the layout's root `link_handlers`. False when it is not listed."""
    handlers = layout.get("link_handlers")
    if not isinstance(handlers, list) or mod not in handlers:
        return False
    handlers.remove(mod)
    return True


def set_option(layout: dict, key: str, option: dict) -> bool:
    """Declare `option` under the layout's root `options` (last if new). False when already identical."""
    options = layout.setdefault("options", {})
    if not isinstance(options, dict):
        raise ValueError('"options" must be an object')
    if options.get(key) == option:
        return False
    options[key] = option
    return True


def version_tuple(text: str) -> Tuple[int, ...]:
    """(0, 1, 21) from "0.1.21" or `herdr-app --version` output ("herdr-app 0.1.21")."""
    match = re.search(r"\d+(?:\.\d+)+", text)
    if not match:
        raise ValueError("no version in %r" % text.strip())
    return tuple(int(part) for part in match.group(0).split("."))


def is_stale_clone(layout: dict, app_version: Tuple[int, ...]) -> bool:
    """True for a clone of main made by an older Herdr. Clones are never updated by Herdr,
    so they miss later changes to main. A layout that is not a clone of main is never stale."""
    cloned = layout.get("cloned_from")
    if not isinstance(cloned, dict) or cloned.get("name") != SOURCE_LAYOUT:
        return False
    try:
        return version_tuple(str(cloned.get("version", ""))) < app_version
    except ValueError:
        return True


def refreshed_layout(shipped: dict, app_version: str) -> dict:
    """The shipped main as a fresh clone, recorded the way layout.clone records it."""
    fresh = copy.deepcopy(shipped)
    fresh["cloned_from"] = {"name": SOURCE_LAYOUT, "version": app_version}
    return fresh


class ConfigError(Exception):
    """A file problem worth a one-line message, not a traceback."""


def _load(path: Path) -> dict:
    if not path.is_file():
        raise ConfigError("%s: no such file" % path)
    try:
        data = json.loads(path.read_text())
    except ValueError as exc:
        raise ConfigError("%s: not valid JSON (%s)" % (path, exc))
    if not isinstance(data, dict):
        raise ConfigError("%s: top level must be a JSON object" % path)
    return data


def _save(path: Path, data: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def _save_keys(path: Path, before: dict, after: dict) -> None:
    if after == before:
        return
    backup = path.with_name(path.name + ".terminal-max-backup")
    if not backup.exists():
        shutil.copy2(path, backup)
    _save(path, after)


def _stdin_json() -> dict:
    try:
        data = json.load(sys.stdin)
    except ValueError as exc:
        raise ConfigError("stdin: not valid JSON (%s)" % exc)
    if not isinstance(data, dict):
        raise ConfigError("stdin: expected a JSON object")
    return data


def _check_keys(path: Path) -> int:
    conflicts = add_keys(_load(path))
    if conflicts:
        sys.stderr.write("%s: already bound to something else: %s\n" % (path, ", ".join(conflicts)))
        return 1
    return 0


def _edit_keys(command: str, path: Path) -> int:
    before = _load(path)
    keys = json.loads(json.dumps(before))
    if command == "remove-keys":
        remove_keys(keys)
    else:
        conflicts = add_keys(keys)
        if conflicts:
            sys.stderr.write("%s: already bound to something else: %s\n" % (path, ", ".join(conflicts)))
            return 1
    _save_keys(path, before, keys)
    return 0


def _remove_legacy_keys(path: Path) -> int:
    before = _load(path)
    keys = json.loads(json.dumps(before))
    for key in remove_legacy_keys(keys):
        print("unbound legacy %s" % key)
    _save_keys(path, before, keys)
    return 0


def _set_header(path: Path, mod: str) -> int:
    layout = _load(path)
    if not set_header(layout, mod):
        sys.stderr.write("no tab block in %s\n" % path)
        return 1
    _save(path, layout)
    return 0


def _add_link_handler(path: Path, mod: str) -> int:
    layout = _load(path)
    if add_link_handler(layout, mod):
        _save(path, layout)
    return 0


def _remove_link_handler(path: Path, mod: str) -> int:
    layout = _load(path)
    if remove_link_handler(layout, mod):
        _save(path, layout)
    return 0


def _set_file_links_option(path: Path) -> int:
    layout = _load(path)
    if set_option(layout, FILE_LINKS_KEY, FILE_LINKS_OPTION):
        _save(path, layout)
    return 0


def _refresh_layout(path: Path, shipped_path: Path, app_version_text: str, backup_dir: Path) -> int:
    try:
        app_version = version_tuple(app_version_text)
    except ValueError as exc:
        raise ConfigError("app version: %s" % exc)
    layout = _load(path)
    if not is_stale_clone(layout, app_version):
        return 0
    shipped = _load(shipped_path)
    old_version = str(layout["cloned_from"].get("version", "unknown"))
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup = backup_dir / ("%s.%s.json" % (path.stem, re.sub(r"[^\w.-]", "_", old_version)))
    shutil.copy2(path, backup)
    new_version = ".".join(str(part) for part in app_version)
    _save(path, refreshed_layout(shipped, new_version))
    print("refreshed %s from main %s -> %s; previous copy: %s" % (path.stem, old_version, new_version, backup))
    return 0


def _status_layout() -> int:
    layout = _stdin_json().get("layout")
    if not isinstance(layout, str) or not layout:
        raise ConfigError("status has no layout name")
    print(layout)
    return 0


def _status_errors() -> int:
    errors = _stdin_json().get("errors") or []
    if not isinstance(errors, list):
        errors = [errors]
    for error in errors:
        print(error if isinstance(error, str) else json.dumps(error, ensure_ascii=False))
    return 1 if errors else 0


def _terminal_addresses() -> int:
    terminals = _stdin_json().get("terminals") or []
    if not isinstance(terminals, list):
        raise ConfigError("stdin: terminals is not a list")
    addresses = []
    for terminal in terminals:
        address = terminal.get("address") if isinstance(terminal, dict) else None
        if not isinstance(address, str) or not address:
            raise ConfigError("stdin: terminal without an address: %s" % json.dumps(terminal)[:80])
        addresses.append(address)
    for address in addresses:
        print(address)
    return 0


def main(argv: List[str]) -> int:
    try:
        if len(argv) == 2 and argv[0] == "check-keys":
            return _check_keys(Path(argv[1]))
        if len(argv) == 2 and argv[0] in ("add-keys", "remove-keys"):
            return _edit_keys(argv[0], Path(argv[1]))
        if len(argv) == 2 and argv[0] == "remove-legacy-keys":
            return _remove_legacy_keys(Path(argv[1]))
        if len(argv) == 3 and argv[0] == "set-header":
            return _set_header(Path(argv[1]), argv[2])
        if len(argv) == 3 and argv[0] == "add-link-handler":
            return _add_link_handler(Path(argv[1]), argv[2])
        if len(argv) == 3 and argv[0] == "remove-link-handler":
            return _remove_link_handler(Path(argv[1]), argv[2])
        if len(argv) == 2 and argv[0] == "set-file-links-option":
            return _set_file_links_option(Path(argv[1]))
        if len(argv) == 5 and argv[0] == "refresh-layout":
            return _refresh_layout(Path(argv[1]), Path(argv[2]), argv[3], Path(argv[4]))
        if argv == ["status-layout"]:
            return _status_layout()
        if argv == ["status-errors"]:
            return _status_errors()
        if argv == ["terminal-addresses"]:
            return _terminal_addresses()
    except (ConfigError, ValueError) as exc:
        sys.stderr.write("%s\n" % exc)
        return 1
    sys.stderr.write(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
