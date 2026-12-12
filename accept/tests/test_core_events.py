"""The herdr-core event stream that wakes the supervisor, and when it reads screens."""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("HERDR_ACCEPT_STATE_DIR", tempfile.mkdtemp(prefix="herdr-accept-test-"))

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import core_api  # noqa: E402
from core_events import CoreEvents, wakes  # noqa: E402
from supervisor import should_read  # noqa: E402


def event(kind: str, terminal: str, data: dict) -> str:
    return json.dumps({"jsonrpc": "2.0", "method": "event", "params": {"type": kind, "terminal": terminal, "seq": 7, "data": data}})


class WakesTest(unittest.TestCase):
    def test_snapshot_wakes(self) -> None:
        self.assertTrue(wakes('{"channel": null, "seq": 1, "terminals": []}', frozenset()))

    def test_status_of_a_watched_terminal_wakes(self) -> None:
        line = event("status", "t17", {"status": {"app": "claude-code", "state": "blocked"}})
        self.assertTrue(wakes(line, frozenset({"t17"})))
        self.assertFalse(wakes(line, frozenset({"t18"})))

    def test_lifecycle_of_a_watched_terminal_wakes(self) -> None:
        for kind in ("created", "restarted", "lost", "finished", "removed"):
            self.assertTrue(wakes(event(kind, "t17", {}), frozenset({"t17"})), kind)

    def test_arming_an_unwatched_terminal_wakes(self) -> None:
        self.assertTrue(wakes(event("labels", "t9", {"labels": {"accept": "all", "accept.at": "1"}}), frozenset()))

    def test_disarming_a_watched_terminal_wakes(self) -> None:
        self.assertTrue(wakes(event("labels", "t9", {"labels": {"where": "x"}}), frozenset({"t9"})))

    def test_other_labels_on_unwatched_terminals_do_not_wake(self) -> None:
        self.assertFalse(wakes(event("labels", "t9", {"labels": {"herdr.seen": "3"}}), frozenset()))

    def test_noisy_events_do_not_wake(self) -> None:
        for kind in ("title", "size", "turn", "doc"):
            self.assertFalse(wakes(event(kind, "t17", {}), frozenset({"t17"})), kind)

    def test_heartbeat_and_garbage_do_not_wake(self) -> None:
        for line in ('{"jsonrpc": "2.0", "method": "heartbeat"}', "", "nope", "[]", '{"method": "event", "params": 3}'):
            self.assertFalse(wakes(line, frozenset({"t17"})), line)


class FakeProcess:
    def __init__(self, lines: str) -> None:
        self.stdout = io.StringIO(lines)

    def poll(self):
        return None

    def wait(self, timeout=None):
        return 0

    def terminate(self) -> None:
        pass


class CoreEventsTest(unittest.TestCase):
    def test_not_live_before_any_line(self) -> None:
        self.assertFalse(CoreEvents(clock=lambda: 100.0).live())

    def test_reading_a_stream_wakes_and_stays_live_until_lines_stop(self) -> None:
        now = [100.0]
        lines = '{"seq": 1, "terminals": []}\n' + event("status", "t17", {}) + "\n"
        events = CoreEvents(spawn=lambda: FakeProcess(lines), clock=lambda: now[0])
        events.watch(["t17"])
        events.read_stream(FakeProcess(lines))
        self.assertTrue(events.wake.is_set())
        events.process = FakeProcess("")
        self.assertTrue(events.live())
        now[0] += 46.0
        self.assertFalse(events.live())

    def test_ended_stream_is_not_live(self) -> None:
        events = CoreEvents(clock=lambda: 100.0)
        events.last_line = 100.0
        self.assertFalse(events.live())

    def test_a_stream_that_cannot_start_is_not_live_and_does_not_raise(self) -> None:
        def broken():
            raise OSError("no hc")

        slept = []
        events = CoreEvents(spawn=broken, clock=lambda: 100.0, sleep=slept.append)
        events.run_once()
        events.run_once()
        self.assertFalse(events.live())
        self.assertEqual(slept, [5.0, 10.0])

    def test_a_stalled_stream_is_ended_so_it_restarts(self) -> None:
        now = [100.0]
        ended = []
        process = FakeProcess("")
        process.terminate = lambda: ended.append(True)
        events = CoreEvents(clock=lambda: now[0])
        events.process, events.last_line = process, 100.0
        events.end_if_stalled()
        self.assertEqual(ended, [])
        now[0] += 46.0
        events.end_if_stalled()
        self.assertEqual(ended, [True])


class AgentStateTest(unittest.TestCase):
    def test_reads_the_reported_state(self) -> None:
        self.assertEqual(core_api.agent_state({"status": {"app": "claude-code", "state": "blocked"}}), "blocked")
        self.assertEqual(core_api.agent_state({"status": "working"}), "working")

    def test_no_report_is_none(self) -> None:
        for record in (None, {}, {"status": None}, {"status": {"app": "x"}}, {"status": 3}):
            self.assertIsNone(core_api.agent_state(record), record)


class ShouldReadTest(unittest.TestCase):
    def test_without_a_live_stream_every_cycle_reads(self) -> None:
        self.assertTrue(should_read("working", "working", last_read=99.0, now=100.0, events_live=False, safety=10.0))

    def test_unreported_status_reads_every_cycle(self) -> None:
        self.assertTrue(should_read(None, None, last_read=99.0, now=100.0, events_live=True, safety=10.0))

    def test_blocked_reads_every_cycle(self) -> None:
        self.assertTrue(should_read("blocked", "blocked", last_read=99.0, now=100.0, events_live=True, safety=10.0))

    def test_a_status_change_reads(self) -> None:
        self.assertTrue(should_read("idle", "working", last_read=99.0, now=100.0, events_live=True, safety=10.0))

    def test_a_steady_status_waits_for_the_safety_read(self) -> None:
        self.assertFalse(should_read("working", "working", last_read=95.0, now=100.0, events_live=True, safety=10.0))
        self.assertTrue(should_read("working", "working", last_read=90.0, now=100.0, events_live=True, safety=10.0))


if __name__ == "__main__":
    unittest.main()
