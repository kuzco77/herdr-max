"""Rex blocks armed for auto-accept: rex_armed.json, the block label marker, and the
calls the supervisor's RexSource needs.

A Rex block (`block:01a2…`) is armed by an entry in rex_armed.json (the same Armed
record as armed.json, keyed by the full block id) and a `⚡ ` / `🔐 ` prefix on the
block label, which the Rex app shows in the pane header. The header shows the terminal
title while the label is Rex's default (`shell`), and a set label would hide it, so a
pane with the default label is marked as `⚡ <title>`, kept up to date by the
supervisor. Disarming restores the label from before the first arm. Everything goes
through the rex CLI (run_rex).
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import accept_state as state  # noqa: E402
from herdr_accept_tool import HerdrError, log, run_rex  # noqa: E402

STATE = state.REX_STATE_FILE
# Labels Rex gives a block itself: the shell flavor's, and the one made from its id.
DEFAULT_LABEL = re.compile(r"^(shell|Block [0-9a-f]{8})$")


def is_missing(error: HerdrError) -> bool:
    """The block is gone (rex exits 3: `block target "…" not found`), as opposed to Rex
    being unreachable or still restoring its sessions (`session … not found`)."""
    message = str(error)
    return "block target" in message and "not found" in message


def _json(raw: str) -> dict:
    try:
        data = json.loads(raw)
    except ValueError as error:
        raise HerdrError("unexpected rex output: %s" % raw[:80]) from error
    if not isinstance(data, dict):
        raise HerdrError("unexpected rex output: %s" % raw[:80])
    return data


def label(block: str) -> Optional[str]:
    info = _json(run_rex(["block", "inspect", block, "--json"])).get("block") or {}
    return info.get("label") if isinstance(info, dict) else None


def rename(block: str, text: Optional[str]) -> None:
    run_rex(["block", "rename", block, text or ""])


def is_default_label(text: Optional[str]) -> bool:
    return not text or bool(DEFAULT_LABEL.match(text))


def title(block: str) -> str:
    return str(_json(run_rex(["block", "call", "-b", block, "title", "{}"])).get("title") or "").strip()


def marked(label_before: Optional[str], mode: str, title_text: str = "") -> str:
    """The armed label: the marker in front of the user's own label, or in front of the
    terminal title when the label is Rex's default."""
    base = title_text if is_default_label(label_before) and title_text else label_before
    return state.marked_label(base, "agent", mode)


def process(block: str) -> dict:
    return _json(run_rex(["block", "call", "-b", block, "process", "{}"]))


def process_name(record: Optional[dict]) -> Optional[str]:
    """Basename of the foreground program as it was started (claude, agy, zsh); Rex's
    `name` is the binary's file name, which for Claude Code is its version."""
    foreground = (record or {}).get("foreground") or {}
    name = foreground.get("argv0") or foreground.get("name") or ""
    return os.path.basename(name).lstrip("-") or None


def agent_state(record: Optional[dict]) -> Optional[str]:
    """The state a program last reported through Rex's program status, or None."""
    records = (record or {}).get("records") or []
    latest = None
    for entry in records:
        if isinstance(entry, dict) and (latest is None or str(entry.get("updated_at") or "") >= str(latest.get("updated_at") or "")):
            latest = entry
    value = (latest or {}).get("state")
    return value if isinstance(value, str) and value else None


def armed() -> Dict[str, state.Armed]:
    return state.load_state(STATE)


def mode_of(block: str) -> Optional[str]:
    entry = armed().get(block)
    return entry.mode if entry else None


def arm(block: str, mode: str) -> state.Armed:
    """Arms the block in `mode` and marks its label. Re-arming keeps the label from
    before the first arm."""
    current = label(block)
    previous = armed().get(block)
    label_before = previous.label_before if previous else state.unmarked_label(current)
    entry = state.Armed(
        pane_id=block,
        cwd=(process(block).get("foreground") or {}).get("cwd") or "",
        armed_at=time.time(),
        ttl=state.DEFAULT_TTL_SECONDS,
        label_before=label_before,
        mode=mode,
    )
    # The marker first: a block is never armed without showing it.
    rename(block, marked(label_before, mode, title(block) if is_default_label(label_before) else ""))
    try:
        state.arm_pane(entry, STATE)
    except OSError:
        rename(block, current)
        raise
    return entry


def disarm(block: str) -> Optional[state.Armed]:
    """Drops the entry and restores the label. A closed block only loses its entry; when
    Rex cannot be reached the entry still goes (nothing answers it any more) and the
    failure is logged."""
    entry = state.remove_panes([block], STATE).get(block)
    if entry is not None:
        try:
            rename(block, state.unmarked_label(entry.label_before))
        except HerdrError as error:
            if not is_missing(error):
                log("%s disarmed, label not restored: %s" % (block, error))
    return entry


def disarm_all() -> List[str]:
    blocks = list(armed())
    for block in blocks:
        disarm(block)
    return blocks
