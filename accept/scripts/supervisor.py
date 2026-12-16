#!/usr/bin/env python3
"""Long-running supervisor: answers prompts on every armed pane and terminal.

Runs outside herdr (launchd on macOS, systemd on Linux, see install-supervisor.sh) so it survives
herdr restarts and reboots. Three sources are polled each cycle: herdr TUI panes
armed in armed.json, herdr-core terminals armed with the `accept` label, and Rex
blocks armed in rex_armed.json (rex_api.py).
For each, it drops entries that closed or whose TTL expired, skips targets
whose foreground process is not a known agent (a pane restored as a plain
shell gets no key presses), and answers whatever dialog the rest show.

When a source is unreachable it backs off on its own and retries; the other
source keeps running, and state is never touched for the unreachable one.

herdr-core terminals are also followed through `hc events` (core_events.py).
While that stream is live, an agent that reports its status has its screen read
only when it is blocked, its status changed, or --safety-read seconds passed,
and the loop wakes on each change instead of polling every --interval. Agents
that report no status, TUI panes, and everything while the stream is down are
polled every --interval as before.

usage: supervisor.py [--interval S] [--idle-interval S] [--safety-read S] [--no-events] [--dry-run] [--once]
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

import accept_state as state  # noqa: E402
import core_api  # noqa: E402
from core_events import CoreEvents  # noqa: E402
import herdr_api as herdr  # noqa: E402
import rex_api  # noqa: E402
from herdr_accept_tool import (  # noqa: E402
    DEFAULT_PREFER,
    Answerer,
    Backend,
    CoreBackend,
    HerdrError,
    RexBackend,
    TuiBackend,
    log,
)

AGENT_PROCESSES = tuple(
    name.strip()
    for name in (os.environ.get("HERDR_ACCEPT_AGENTS") or "claude,agy,antigravity").split(",")
    if name.strip()
)
SCREEN_LINES = 80
BACKOFF_MIN = 5.0
BACKOFF_MAX = 60.0


@dataclass
class CyclePlan:
    active: List[str] = field(default_factory=list)
    idle: Dict[str, str] = field(default_factory=dict)
    dropped: Dict[str, str] = field(default_factory=dict)


def plan_cycle(
    armed: Dict[str, state.Armed],
    live_panes: Dict[str, dict],
    now: float,
    process_of: Callable[[str], Optional[str]],
    agents: tuple = AGENT_PROCESSES,
) -> CyclePlan:
    """Decide what to do with each armed pane this cycle. Pure, for tests."""
    plan = CyclePlan()
    for pane_id, entry in armed.items():
        if pane_id not in live_panes:
            plan.dropped[pane_id] = "pane closed"
        elif entry.expired(now):
            plan.dropped[pane_id] = "ttl expired"
        else:
            process = process_of(pane_id)
            if process in agents:
                plan.active.append(pane_id)
            else:
                plan.idle[pane_id] = process or "no process"
    return plan


def should_read(
    agent_state: Optional[str],
    previous_state: Optional[str],
    last_read: float,
    now: float,
    events_live: bool,
    safety: float,
) -> bool:
    """Whether to read an active target's screen this cycle. Pure, for tests.

    An agent reports `blocked` while it waits on the person, and each change
    arrives as an event, so with a live stream a target whose reported status
    is steady is read only every `safety` seconds, in case a dialog came
    without a status change.
    """
    if not events_live or agent_state is None:
        return True
    if agent_state == "blocked" or agent_state != previous_state:
        return True
    return now - last_read >= safety


Snapshot = Tuple[Dict[str, state.Armed], Dict[str, dict], Callable[[str], Optional[str]]]


class TuiSource:
    """herdr TUI panes armed through the plugin actions (armed.json)."""

    name = "tui"
    evented = False

    def __init__(self) -> None:
        self.backend: Backend = TuiBackend()

    def agent_state(self, _record: Optional[dict]) -> Optional[str]:
        return None

    def snapshot(self) -> Snapshot:
        armed = state.load_state()
        if not armed:
            return {}, {}, lambda _pane: None
        return armed, herdr.list_panes(), herdr.pane_process_name

    def disarm(self, target: str, reason: str, live: bool) -> None:
        entry = state.remove_panes([target]).get(target)
        if live and entry is not None:
            try:
                herdr.rename_pane(target, state.unmarked_label(entry.label_before))
            except HerdrError:
                pass
            herdr.notify("auto-accept OFF", "pane %s · %s" % (target, reason))


class CoreSource:
    """herdr-core terminals armed with the `accept` label (herdr-app header mod)."""

    name = "core"
    evented = True

    def __init__(self) -> None:
        self.backend: Backend = CoreBackend()

    def agent_state(self, record: Optional[dict]) -> Optional[str]:
        return core_api.agent_state(record)

    def snapshot(self) -> Snapshot:
        records = core_api.armed_terminals()
        state.touch_core_ok()
        armed = {address: core_api.armed_entry(address, record) for address, record in records.items()}
        return armed, records, lambda address: core_api.process_name(records.get(address))

    def disarm(self, target: str, reason: str, live: bool) -> None:
        if not live:
            return
        try:
            core_api.disarm(target)
        except HerdrError as error:
            log("%s disarm failed: %s" % (target, error))


class RexSource:
    """Rex blocks armed from Rex (ctrl+a y / u, or terminal-max inside Rex).

    Polled: each armed block is asked for its foreground process, which also tells
    whether it still exists. Rex being unreachable raises, so the source backs off and
    rex_armed.json is left as it is. A block with Rex's default label shows its title
    in the header; its marked label follows the title (renamed only when it changed).
    """

    name = "rex"
    evented = False

    def __init__(self) -> None:
        self.backend: Backend = RexBackend()
        self.labels: Dict[str, str] = {}

    def agent_state(self, record: Optional[dict]) -> Optional[str]:
        return rex_api.agent_state(record)

    def follow_title(self, block: str, entry: state.Armed) -> None:
        if not rex_api.is_default_label(entry.label_before):
            return
        try:
            wanted = rex_api.marked(entry.label_before, entry.mode, rex_api.title(block))
            if self.labels.get(block) != wanted:
                rex_api.rename(block, wanted)
                self.labels[block] = wanted
        except HerdrError as error:
            log("%s label not updated: %s" % (block, error))

    def snapshot(self) -> Snapshot:
        armed = rex_api.armed()
        live: Dict[str, dict] = {}
        for block in armed:
            try:
                live[block] = rex_api.process(block)
            except HerdrError as error:
                if not rex_api.is_missing(error):
                    raise
                continue
            self.follow_title(block, armed[block])
        return armed, live, lambda block: rex_api.process_name(live.get(block))

    def disarm(self, target: str, reason: str, live: bool) -> None:
        self.labels.pop(target, None)
        if live:
            rex_api.disarm(target)
        else:
            state.remove_panes([target], rex_api.STATE)


class Supervisor:
    def __init__(
        self, args: argparse.Namespace, sources: Optional[list] = None, events: Optional[CoreEvents] = None
    ) -> None:
        self.args = args
        self.prefer = re.compile(args.prefer)
        self.answerers: Dict[str, Answerer] = {}
        self.idle_reported: Dict[str, str] = {}
        self.sources = sources if sources is not None else [TuiSource(), CoreSource(), RexSource()]
        self.retry: Dict[str, Tuple[float, float]] = {}
        self.events = events
        self.last_read: Dict[str, float] = {}
        self.last_state: Dict[str, Optional[str]] = {}

    def answerer_for(self, pane_id: str, mode: str, backend: Optional[Backend] = None) -> Answerer:
        """One Answerer per target; replaced when it is re-armed in another mode."""
        answerer = self.answerers.get(pane_id)
        if answerer is None or answerer.mode != mode:
            answerer = Answerer(
                pane_id=pane_id,
                prefer=self.prefer,
                cooldown=self.args.cooldown,
                dry_run=self.args.dry_run,
                mode=mode,
                backend=backend or TuiBackend(),
            )
            self.answerers[pane_id] = answerer
        return answerer

    def drop(self, source, pane_id: str, reason: str, live: bool) -> None:
        if self.args.dry_run:
            log("%s would disarm: %s [dry-run]" % (pane_id, reason))
            return
        source.disarm(pane_id, reason, live)
        self.answerers.pop(pane_id, None)
        self.idle_reported.pop(pane_id, None)
        self.last_read.pop(pane_id, None)
        self.last_state.pop(pane_id, None)
        log("%s disarmed: %s" % (pane_id, reason))

    def back_off(self, source, now: float, problem: str) -> None:
        _retry_at, backoff = self.retry.get(source.name, (0.0, BACKOFF_MIN))
        log("%s %s, retry in %.0fs" % (source.name, problem, backoff))
        self.retry[source.name] = (now + backoff, min(backoff * 2, BACKOFF_MAX))

    def run_source(self, source, now: float) -> bool:
        """One pass over one source. Returns True when any active target needs polling every --interval."""
        armed, live, process_of = source.snapshot()
        events_live = source.evented and self.events is not None and self.events.live()
        if source.evented and self.events is not None:
            self.events.watch(armed)
        if not armed:
            return False
        plan = plan_cycle(armed, live, now, process_of)
        for pane_id, reason in plan.dropped.items():
            self.drop(source, pane_id, reason, live=pane_id in live)
        for pane_id, process in plan.idle.items():
            if self.idle_reported.get(pane_id) != process:
                log("%s idle: foreground is %s, waiting for an agent" % (pane_id, process))
                self.idle_reported[pane_id] = process
        polled = False
        for pane_id in plan.active:
            self.idle_reported.pop(pane_id, None)
            agent_state = source.agent_state(live.get(pane_id))
            polled = polled or not events_live or agent_state is None
            previous = self.last_state.get(pane_id)
            self.last_state[pane_id] = agent_state
            if not should_read(
                agent_state, previous, self.last_read.get(pane_id, 0.0), now, events_live, self.args.safety_read
            ):
                continue
            self.last_read[pane_id] = now
            try:
                screen = source.backend.read_screen(pane_id, SCREEN_LINES)
                answerer = self.answerer_for(pane_id, armed[pane_id].mode, source.backend)
                if answerer.answer(screen):
                    time.sleep(self.args.settle)
            except HerdrError as error:
                log("%s read or answer failed: %s" % (pane_id, error))
            except Exception as error:
                log("%s read or answer failed (%s): %s" % (pane_id, type(error).__name__, error))
        return polled

    def cycle(self) -> bool:
        """One pass over every source. Returns True when any active target needs polling every --interval.

        A source that raises is put into backoff; the others still run.
        """
        state.touch_heartbeat()
        now = time.time()
        any_active = False
        for source in self.sources:
            retry_at, _backoff = self.retry.get(source.name, (0.0, BACKOFF_MIN))
            if now < retry_at:
                continue
            try:
                any_active = self.run_source(source, now) or any_active
            except HerdrError as error:
                self.back_off(source, now, "unavailable (%s)" % error)
            except Exception as error:
                self.back_off(source, now, "failed (%s: %s)" % (type(error).__name__, error))
            else:
                self.retry.pop(source.name, None)
        return any_active

    def run(self) -> int:
        if self.events is None and not self.args.no_events and not self.args.once:
            self.events = CoreEvents()
            self.events.start()
        log("supervisor started, sources %s, state %s, core events %s" % (
            ", ".join(source.name for source in self.sources), state.STATE_FILE,
            "on" if self.events is not None else "off"))
        while True:
            if self.events is not None:
                self.events.wake.clear()
                self.events.end_if_stalled()
            polled = self.cycle()
            if self.args.once:
                return 0
            delay = self.args.interval if polled else self.args.idle_interval
            if self.events is not None:
                self.events.wake.wait(delay)
            else:
                time.sleep(delay)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Answer prompts on every armed herdr pane and herdr-core terminal.")
    parser.add_argument("--interval", type=float, default=1.0, help="poll seconds while a pane is active (1.0)")
    parser.add_argument("--idle-interval", type=float, default=3.0, help="poll seconds while nothing is armed (3.0)")
    parser.add_argument("--settle", type=float, default=1.5, help="pause after answering (1.5)")
    parser.add_argument("--cooldown", type=float, default=10.0, help="seconds before re-answering an identical prompt (10)")
    parser.add_argument("--prefer", default=DEFAULT_PREFER, help="regex for preferred option label")
    parser.add_argument(
        "--safety-read", type=float, default=10.0,
        help="with core events live, seconds between reads of an agent whose reported status is steady (10)")
    parser.add_argument("--no-events", action="store_true", help="poll every --interval; do not follow hc events")
    parser.add_argument("--once", action="store_true", help="run one cycle and exit")
    parser.add_argument("--dry-run", action="store_true", help="detect and log, send nothing")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return Supervisor(args).run()
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
