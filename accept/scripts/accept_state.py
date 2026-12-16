"""Armed-pane state shared by the plugin actions and the supervisor.

State lives in one JSON file under ~/.local/state/terminal-max/accept (override
with HERDR_ACCEPT_STATE_DIR). Both writers use atomic replace and re-read the
file before a partial update, so an action arming a pane cannot be lost by a
supervisor cycle dropping another one at the same time.
"""

from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, Iterable, Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from herdr_accept_tool import MODE_ALL, MODE_PERMISSIONS  # noqa: E402

STATE_DIR = Path(
    os.environ.get("HERDR_ACCEPT_STATE_DIR") or "~/.local/state/terminal-max/accept"
).expanduser()
STATE_FILE = STATE_DIR / "armed.json"
# Rex blocks armed from Rex (rex_api.py). Its own file, so TuiSource never sees them.
REX_STATE_FILE = STATE_DIR / "rex_armed.json"
HEARTBEAT_FILE = STATE_DIR / "supervisor.heartbeat"
CORE_OK_FILE = STATE_DIR / "core.ok"
LOG_FILE = STATE_DIR / "supervisor.log"
DEFAULT_TTL_SECONDS = float(os.environ.get("HERDR_ACCEPT_TTL") or 12 * 3600)
# Pane label prefix per mode: ⚡ answers everything, 🔐 answers permissions only.
LABEL_MARKERS = {MODE_ALL: "⚡ ", MODE_PERMISSIONS: "🔐 "}
LABEL_MARKER = LABEL_MARKERS[MODE_ALL]
MODE_TITLES = {MODE_ALL: "all", MODE_PERMISSIONS: "permissions only"}


@dataclass
class Armed:
    pane_id: str
    cwd: str
    armed_at: float
    ttl: float
    label_before: Optional[str]
    mode: str = MODE_ALL  # default so an armed.json written before modes existed still loads

    @property
    def expires_at(self) -> float:
        return self.armed_at + self.ttl

    def expired(self, now: Optional[float] = None) -> bool:
        return self.ttl > 0 and (now if now is not None else time.time()) >= self.expires_at


def load_state(path: Optional[Path] = None) -> Dict[str, Armed]:
    try:
        raw = json.loads((path or STATE_FILE).read_text())
    except (OSError, ValueError):
        return {}
    state: Dict[str, Armed] = {}
    for pane_id, entry in raw.items():
        try:
            state[pane_id] = Armed(**entry)
        except TypeError:
            continue
    return state


def save_state(state: Dict[str, Armed], path: Optional[Path] = None) -> None:
    path = path or STATE_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    # A temporary file per process: the CLI and the supervisor may save at the same time.
    tmp = path.with_name("%s.%d.tmp" % (path.name, os.getpid()))
    tmp.write_text(json.dumps({k: asdict(v) for k, v in state.items()}, indent=1))
    os.replace(tmp, path)


def arm_pane(entry: Armed, path: Optional[Path] = None) -> None:
    state = load_state(path)
    state[entry.pane_id] = entry
    save_state(state, path)


def remove_panes(pane_ids: Iterable[str], path: Optional[Path] = None) -> Dict[str, Armed]:
    """Remove the given panes, re-reading the file first. Returns what was removed."""
    state = load_state(path)
    removed = {pane_id: state.pop(pane_id) for pane_id in pane_ids if pane_id in state}
    if removed:
        save_state(state, path)
    return removed


def touch_heartbeat() -> None:
    """Epoch seconds as content: the herdr-app mod reads it (mods cannot stat)."""
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    HEARTBEAT_FILE.write_text("%d" % time.time())


def touch_core_ok() -> None:
    """Epoch seconds of the last successful herdr-core snapshot. Replaced atomically so the mod never reads half a number."""
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CORE_OK_FILE.with_suffix(".ok.tmp")
    tmp.write_text("%d" % time.time())
    os.replace(tmp, CORE_OK_FILE)


def supervisor_alive(max_age: float = 15.0) -> bool:
    try:
        return time.time() - HEARTBEAT_FILE.stat().st_mtime < max_age
    except OSError:
        return False


def marked_label(label: Optional[str], fallback: str, mode: str = MODE_ALL) -> str:
    base = unmarked_label(label) or fallback
    return LABEL_MARKERS[mode] + base


def unmarked_label(label: Optional[str]) -> Optional[str]:
    if not label:
        return label
    for marker in LABEL_MARKERS.values():
        if label.startswith(marker):
            return label[len(marker):]
    return label
