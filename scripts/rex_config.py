#!/usr/bin/env python3
"""Load terminal-max in the Rex config (~/.config/rex/init.lua).

usage:
  rex_config.py install <init.lua> <module dir>   link <init.lua dir>/terminal_max to the
                                                  module dir and add the marked
                                                  require("terminal_max") block
  rex_config.py uninstall <init.lua>              remove the block and the link
  rex_config.py installed <init.lua>              exit 0 when the block is in the file
  rex_config.py path <init.lua>                   the config file the running Rex server
                                                  loads, else <init.lua>

install asks the running Rex server for its keymap (`rex keymap --json`) first, and
works on the config file the server reports loading (REX_CONFIG / XDG_CONFIG_HOME are
read by the server, not by this shell). On a first install it changes nothing when one
of the keys in <module dir>/bindings.json is bound to something else; once the block is
in, a later run only refreshes it and the link, whatever the user rebound since. init.lua is copied once to init.lua.terminal-max-backup before the
first write. Rex's require only looks next to init.lua, hence the link. Stdlib only.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

MODULE = "terminal_max"
MODULE_DIR = Path(__file__).resolve().parents[1] / "rex" / MODULE
MARK_BEGIN = "-- --- terminal-max ---"
MARK_END = "-- --- end terminal-max ---"
BLOCK = "\n".join(
    [
        MARK_BEGIN,
        "-- ctrl+a keys and the Terminal Max palette entries. ./setup manages this block;",
        "-- terminal_max next to this file is a link into the terminal-max checkout.",
        # pcall: a moved or deleted checkout leaves only these keys out, not the whole file.
        'pcall(require, "terminal_max")',
        MARK_END,
        "",
    ]
)
BACKUP_SUFFIX = ".terminal-max-backup"


def _split(text: str):
    """(before, after) around the marked block, or None when there is none."""
    start = text.find(MARK_BEGIN)
    if start < 0:
        return None
    end = text.find(MARK_END, start)
    if end < 0:
        return None
    end += len(MARK_END)
    if text[end:end + 1] == "\n":
        end += 1
    return text[:start], text[end:]


def add_block(text: str) -> str:
    parts = _split(text)
    if parts:
        return parts[0] + BLOCK + parts[1]
    if not text:
        return BLOCK
    if not text.endswith("\n"):
        text += "\n"
    return text + "\n" + BLOCK


def remove_block(text: str) -> str:
    parts = _split(text)
    if not parts:
        return text
    before, after = parts
    if not after and before.endswith("\n\n"):
        before = before[:-1]
    return before + after


def load_bindings(path: Path) -> List[dict]:
    return json.loads(Path(path).read_text())


def _ours(source: str) -> bool:
    return (MODULE + "/") in (source or "")


def _describe(binding: dict) -> str:
    if not binding.get("action"):
        return "a Lua function"
    args = binding.get("args")
    return binding["action"] + (" " + json.dumps(args, sort_keys=True) if args else "")


def conflicts(keymap: dict, wanted: List[dict]) -> List[str]:
    """Keys of `wanted` that a binding not made by terminal-max already takes: the same
    key with another action or arguments, or a key of the sequence bound on its own."""
    found = []
    for existing in keymap.get("bindings") or []:
        if existing.get("mode") or _ours(existing.get("source", "")):
            continue
        keys = list(existing.get("keys") or [])
        where = existing.get("source") or "?"
        for want in wanted:
            want_keys = want["key"].split(">")
            if keys == want_keys:
                same = existing.get("action") == want["action"] and (existing.get("args") or {}) == (want.get("args") or {})
                if same:
                    continue
                message = "%s is %s (%s)" % (want["key"], _describe(existing), where)
            elif len(keys) < len(want_keys) and want_keys[: len(keys)] == keys:
                message = "%s is %s (%s)" % (">".join(keys), _describe(existing), where)
            else:
                continue
            if message not in found:
                found.append(message)
    return found


def read_keymap() -> dict:
    result = subprocess.run(["rex", "keymap", "--json", "--autostart=false"], capture_output=True, text=True, timeout=30)
    if result.returncode != 0 and not result.stdout.strip():
        raise RuntimeError("rex keymap: " + (result.stderr.strip() or "exit %d" % result.returncode))
    return json.loads(result.stdout)


def server_config(keymap: dict) -> Optional[Path]:
    path = (keymap.get("config") or {}).get("path")
    return Path(path) if path else None


def installed(init: Path) -> bool:
    return init.is_file() and _split(init.read_text()) is not None


KEYMAP_ERRORS = (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired)


def install(init: Path, module_dir: Path) -> int:
    try:
        keymap = read_keymap()
    except KEYMAP_ERRORS as error:
        print("could not read the Rex keymap: %s" % error)
        return 1
    init = server_config(keymap) or init
    link = init.parent / MODULE
    if link.exists() and not link.is_symlink():
        print("%s is not a link; move it away and re-run" % link)
        return 1
    taken = [] if installed(init) else conflicts(keymap, load_bindings(module_dir / "bindings.json"))
    if taken:
        print("keys already bound to something else; nothing changed:")
        for line in taken:
            print("  " + line)
        return 1
    init.parent.mkdir(parents=True, exist_ok=True)
    if not (link.is_symlink() and link.resolve() == module_dir.resolve()):
        if link.is_symlink():
            link.unlink()
        link.symlink_to(module_dir.resolve())
        print("linked %s -> %s" % (link, module_dir.resolve()))
    text = init.read_text() if init.exists() else ""
    updated = add_block(text)
    if updated != text:
        backup = init.with_name(init.name + BACKUP_SUFFIX)
        if init.exists() and not backup.exists():
            shutil.copy2(init, backup)
            print("backed up %s" % backup)
        init.write_text(updated)
        print("added the terminal-max block to %s" % init)
    return 0


def uninstall(init: Path) -> int:
    if init.is_file():
        text = init.read_text()
        updated = remove_block(text)
        if updated != text:
            init.write_text(updated)
            print("removed the terminal-max block from %s" % init)
    link = init.parent / MODULE
    if link.is_symlink():
        link.unlink()
        print("removed %s" % link)
    return 0


def main(argv: List[str]) -> int:
    if len(argv) == 3 and argv[0] == "install":
        return install(Path(argv[1]).expanduser(), Path(argv[2]).expanduser())
    if len(argv) == 2 and argv[0] == "uninstall":
        return uninstall(Path(argv[1]).expanduser())
    if len(argv) == 2 and argv[0] == "installed":
        return 0 if installed(Path(argv[1]).expanduser()) else 1
    if len(argv) == 2 and argv[0] == "path":
        try:
            path = server_config(read_keymap())
        except KEYMAP_ERRORS:
            path = None
        print(path or Path(argv[1]).expanduser())
        return 0
    sys.stderr.write(__doc__ or "")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
