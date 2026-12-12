"""Wake the supervisor when herdr-core reports a change, instead of reading screens every second.

`hc events --json` prints a snapshot of every terminal, then one JSON-RPC `event`
line per fact change (created, lost, restarted, keep, finished, removed, status,
turn, title, labels, size, doc), a heartbeat every 15 s, and a fresh snapshot
after a subscriber falls behind. A background thread follows it and sets `wake`
when an armed terminal changes status or lifecycle, or any terminal is armed or
disarmed. Title, size, turn and doc changes are too frequent to matter.

The stream is an optimisation only: while it is down or silent past
STALE_AFTER, `live()` is False and the supervisor polls as before.
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable, FrozenSet, Iterable, Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from herdr_accept_tool import HC, log  # noqa: E402

LABEL_MODE = "accept"
WATCHED_TYPES = frozenset({"status", "created", "restarted", "lost", "finished", "removed"})
STALE_AFTER = 45.0  # three missed 15 s heartbeats
BACKOFF_MIN = 5.0
BACKOFF_MAX = 60.0


def wakes(line: str, watched: FrozenSet[str]) -> bool:
    """True when this `hc events` line should start a supervisor cycle now."""
    try:
        data = json.loads(line)
    except ValueError:
        return False
    if not isinstance(data, dict):
        return False
    if "terminals" in data:
        return True
    params = data.get("params")
    if data.get("method") != "event" or not isinstance(params, dict):
        return False
    kind, terminal = params.get("type"), params.get("terminal")
    if kind == "labels":
        labels = (params.get("data") or {}).get("labels")
        return terminal in watched or (isinstance(labels, dict) and LABEL_MODE in labels)
    return kind in WATCHED_TYPES and terminal in watched


def _spawn_hc() -> subprocess.Popen:
    return subprocess.Popen(
        [HC, "events", "--json"],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        bufsize=1,
    )


class CoreEvents:
    def __init__(
        self,
        spawn: Callable[[], subprocess.Popen] = _spawn_hc,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], object] = time.sleep,
    ) -> None:
        self.spawn = spawn
        self.clock = clock
        self.sleep = sleep
        self.wake = threading.Event()
        self.watched: FrozenSet[str] = frozenset()
        self.last_line: Optional[float] = None
        self.process: Optional[subprocess.Popen] = None
        self.backoff = BACKOFF_MIN
        self.reported_down = False
        self.stopped = threading.Event()

    def watch(self, addresses: Iterable[str]) -> None:
        """The armed terminals whose status and lifecycle wake the supervisor."""
        self.watched = frozenset(addresses)

    def live(self) -> bool:
        process, last_line = self.process, self.last_line
        return (
            process is not None
            and process.poll() is None
            and last_line is not None
            and self.clock() - last_line < STALE_AFTER
        )

    def end_if_stalled(self) -> None:
        """Ends a stream that went silent, so the reader thread starts a new one."""
        process, last_line = self.process, self.last_line
        if process is not None and last_line is not None and self.clock() - last_line >= STALE_AFTER:
            process.terminate()

    def start(self) -> None:
        threading.Thread(target=self._run, name="core-events", daemon=True).start()

    def stop(self) -> None:
        self.stopped.set()
        if self.process is not None:
            self.process.terminate()

    def _run(self) -> None:
        while not self.stopped.is_set():
            self.run_once()

    def run_once(self) -> None:
        """Follows one `hc events` process until it ends, then waits before the next."""
        try:
            process = self.spawn()
        except OSError as error:
            self._report_down("core events unavailable (%s), polling instead" % error)
        else:
            self.process = process
            if self.read_stream(process):
                self.backoff = BACKOFF_MIN
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.terminate()
            self._report_down("core events stream ended, polling until it is back")
        self.process = None
        self.last_line = None
        self.wake.set()
        self.sleep(self.backoff)
        self.backoff = min(self.backoff * 2, BACKOFF_MAX)

    def read_stream(self, process: subprocess.Popen) -> bool:
        """Reads lines until the stream ends. True when any line arrived."""
        got_any = False
        for line in process.stdout:
            if not got_any and self.reported_down:
                log("core events stream back, waking on changes")
                self.reported_down = False
            got_any = True
            self.last_line = self.clock()
            if wakes(line, self.watched):
                self.wake.set()
        return got_any

    def _report_down(self, message: str) -> None:
        if not self.reported_down:
            log(message)
            self.reported_down = True
