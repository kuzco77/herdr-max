"""Rex support: the rex backend and targets, rex_armed.json, labels, and the supervisor source."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("HERDR_ACCEPT_STATE_DIR", tempfile.mkdtemp(prefix="herdr-accept-test-"))

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import accept_state as state  # noqa: E402
import herdr_accept_tool as tool  # noqa: E402
import rex_api  # noqa: E402
import supervisor  # noqa: E402
from herdr_accept_tool import MODE_ALL, MODE_PERMISSIONS, HerdrError, RexBackend  # noqa: E402

BLOCK = "block:01a27d15-a26d-7a54-8501-23af4fbe03f5"
NOT_FOUND = HerdrError('Error: block target "%s" not found' % BLOCK)


class FakeRex:
    """Answers the rex CLI calls the code makes, from a table of blocks."""

    def __init__(self, blocks=None, screen="", rows=24, fail=None) -> None:
        self.blocks = blocks if blocks is not None else {BLOCK: {"label": "shell", "argv0": "claude"}}
        self.screen = screen
        self.rows = rows
        self.fail = fail
        self.calls = []

    def __call__(self, args, timeout=5.0):
        self.calls.append(list(args))
        if self.fail is not None:
            raise self.fail
        if args[:2] == ["block", "inspect"]:
            block = self._block(args[2])
            return json.dumps({"block": {"block_id": args[2], "label": block["label"]}})
        if args[:2] == ["block", "rename"]:
            self._block(args[2])["label"] = args[3]
            return ""
        if args[0] == "send-key":
            return ""
        if args[:2] == ["block", "call"]:
            block_id, method, payload = args[3], args[4], json.loads(args[5])
            block = self._block(block_id)
            if method == "process":
                return json.dumps({"foreground": {"pid": 7, "name": "2.1.348", "argv0": block["argv0"], "cwd": "/r"}})
            if method == "title":
                return json.dumps({"title": block.get("title", "")})
            if method == "program_status":
                return json.dumps({"records": block.get("records", [])})
            if method == "size":
                return json.dumps({"rows": self.rows, "columns": 80})
            if method == "format":
                limit = payload.get("max_bytes") or len(self.screen)
                reply = {"content": self.screen[:limit], "total": len(self.screen)}
                if limit < len(self.screen):
                    reply["id"] = 9
                return json.dumps(reply)
            if method == "blob_read":
                start = payload["offset"]
                data = self.screen[start:start + payload["max_bytes"]]
                return json.dumps({"id": 9, "data": data, "total": len(self.screen), "eof": start + len(data) >= len(self.screen)})
        raise AssertionError("unexpected rex call %r" % (args,))

    def _block(self, block_id):
        if block_id not in self.blocks:
            raise NOT_FOUND
        return self.blocks[block_id]


class RexBinaryTest(unittest.TestCase):
    def test_rex_bin_wins(self) -> None:
        with mock.patch.dict(os.environ, {"REX_BIN": "/x/rex"}):
            self.assertEqual(tool.rex_binary(), "/x/rex")

    def test_path_then_mac_app(self) -> None:
        with mock.patch.dict(os.environ, {"REX_BIN": ""}), mock.patch("herdr_accept_tool.shutil.which", return_value="/usr/local/bin/rex"):
            self.assertEqual(tool.rex_binary(), "/usr/local/bin/rex")
        with mock.patch.dict(os.environ, {"REX_BIN": ""}), mock.patch("herdr_accept_tool.shutil.which", return_value=None), \
                mock.patch("herdr_accept_tool.os.path.exists", side_effect=lambda p: p == tool.REX_MAC_APP_BIN):
            self.assertEqual(tool.rex_binary(), tool.REX_MAC_APP_BIN)
        self.assertIn("Rex Server.app", tool.REX_MAC_APP_BIN)


class RexBackendTest(unittest.TestCase):
    def test_read_screen_is_the_last_rows_lines(self) -> None:
        screen = "\n".join("line %d" % i for i in range(1, 101))
        fake = FakeRex(screen=screen, rows=5)
        with mock.patch("herdr_accept_tool.run_rex", side_effect=fake):
            text = RexBackend().read_screen(BLOCK, 80)
        self.assertEqual(text, "line 96\nline 97\nline 98\nline 99\nline 100")

    def test_read_screen_caps_at_lines(self) -> None:
        screen = "\n".join("l%d" % i for i in range(1, 51))
        with mock.patch("herdr_accept_tool.run_rex", side_effect=FakeRex(screen=screen, rows=40)):
            self.assertEqual(RexBackend().read_screen(BLOCK, 3), "l48\nl49\nl50")

    def test_long_scrollback_is_read_from_the_end(self) -> None:
        screen = "\n".join("row %06d" % i for i in range(1, 40001))  # ~440 KB
        fake = FakeRex(screen=screen, rows=3)
        with mock.patch("herdr_accept_tool.run_rex", side_effect=fake):
            text = RexBackend().read_screen(BLOCK, 80)
        self.assertEqual(text, "row 039998\nrow 039999\nrow 040000")
        reads = [json.loads(c[5]) for c in fake.calls if c[:2] == ["block", "call"] and c[4] == "blob_read"]
        self.assertTrue(reads and reads[0]["offset"] >= len(screen) - tool.REX_TAIL_BYTES)

    def test_send_keys_lowercases_names(self) -> None:
        fake = FakeRex()
        with mock.patch("herdr_accept_tool.run_rex", side_effect=fake):
            RexBackend().send_keys(BLOCK, ["Down", "Enter"])
        self.assertEqual(fake.calls, [["send-key", "-b", BLOCK, "down", "enter"]])

    def test_rex_target_checks_the_block(self) -> None:
        fake = FakeRex()
        with mock.patch("herdr_accept_tool.run_rex", side_effect=fake):
            target, backend = tool.resolve_target("rex:" + BLOCK)
        self.assertEqual(target, BLOCK)
        self.assertIsInstance(backend, RexBackend)
        with mock.patch("herdr_accept_tool.run_rex", side_effect=FakeRex(blocks={})):
            with self.assertRaises(HerdrError):
                tool.resolve_target("rex:" + BLOCK)


class RexStateTest(unittest.TestCase):
    def setUp(self) -> None:
        for path in (state.STATE_FILE, state.REX_STATE_FILE):
            if path.exists():
                path.unlink()

    def test_arm_marks_the_label_and_saves_to_its_own_file(self) -> None:
        fake = FakeRex()
        with mock.patch("rex_api.run_rex", side_effect=fake):
            entry = rex_api.arm(BLOCK, MODE_PERMISSIONS)
        self.assertEqual(fake.blocks[BLOCK]["label"], "🔐 shell")
        self.assertEqual(entry.label_before, "shell")
        self.assertEqual(rex_api.mode_of(BLOCK), MODE_PERMISSIONS)
        self.assertEqual(list(state.load_state(state.REX_STATE_FILE)), [BLOCK])
        self.assertFalse(state.STATE_FILE.exists())

    def test_rearm_in_other_mode_keeps_the_first_label(self) -> None:
        fake = FakeRex()
        with mock.patch("rex_api.run_rex", side_effect=fake):
            rex_api.arm(BLOCK, MODE_ALL)
            entry = rex_api.arm(BLOCK, MODE_PERMISSIONS)
        self.assertEqual(entry.label_before, "shell")
        self.assertEqual(fake.blocks[BLOCK]["label"], "🔐 shell")

    def test_disarm_restores_the_label(self) -> None:
        fake = FakeRex()
        with mock.patch("rex_api.run_rex", side_effect=fake):
            rex_api.arm(BLOCK, MODE_ALL)
            removed = rex_api.disarm(BLOCK)
        self.assertEqual(removed.mode, MODE_ALL)
        self.assertEqual(fake.blocks[BLOCK]["label"], "shell")
        self.assertIsNone(rex_api.mode_of(BLOCK))

    def test_disarm_of_a_closed_block_only_drops_the_entry(self) -> None:
        fake = FakeRex()
        with mock.patch("rex_api.run_rex", side_effect=fake):
            rex_api.arm(BLOCK, MODE_ALL)
        with mock.patch("rex_api.run_rex", side_effect=FakeRex(blocks={})):
            self.assertIsNotNone(rex_api.disarm(BLOCK))
        self.assertEqual(state.load_state(state.REX_STATE_FILE), {})

    def test_arm_of_a_missing_block_raises_and_saves_nothing(self) -> None:
        with mock.patch("rex_api.run_rex", side_effect=FakeRex(blocks={})):
            with self.assertRaises(HerdrError):
                rex_api.arm(BLOCK, MODE_ALL)
        self.assertEqual(state.load_state(state.REX_STATE_FILE), {})

    def test_disarm_all(self) -> None:
        other = "block:02"
        fake = FakeRex(blocks={BLOCK: {"label": "a", "argv0": "claude"}, other: {"label": "b", "argv0": "zsh"}})
        with mock.patch("rex_api.run_rex", side_effect=fake):
            rex_api.arm(BLOCK, MODE_ALL)
            rex_api.arm(other, MODE_PERMISSIONS)
            self.assertEqual(sorted(rex_api.disarm_all()), sorted([BLOCK, other]))
        self.assertEqual((fake.blocks[BLOCK]["label"], fake.blocks[other]["label"]), ("a", "b"))


class RexReviewFixTest(unittest.TestCase):
    def setUp(self) -> None:
        if state.REX_STATE_FILE.exists():
            state.REX_STATE_FILE.unlink()

    def test_rex_calls_never_start_a_server(self) -> None:
        done = mock.Mock(returncode=0, stdout="{}", stderr="")
        with mock.patch("herdr_accept_tool.subprocess.run", return_value=done) as run:
            tool.run_rex(["block", "inspect", BLOCK, "--json"])
        self.assertIn("--autostart=false", run.call_args[0][0])

    def test_only_a_missing_block_counts_as_closed(self) -> None:
        self.assertTrue(rex_api.is_missing(NOT_FOUND))
        for message in ('session "s" not found', 'method "process" not found', "block data provider not found"):
            self.assertFalse(rex_api.is_missing(HerdrError(message)), message)

    def test_server_restoring_sessions_does_not_drop_blocks(self) -> None:
        fake = FakeRex()
        with mock.patch("rex_api.run_rex", side_effect=fake):
            rex_api.arm(BLOCK, MODE_ALL)
        with mock.patch("rex_api.run_rex", side_effect=FakeRex(fail=HerdrError('session "s" not found'))):
            with self.assertRaises(HerdrError):
                supervisor.RexSource().snapshot()
        self.assertEqual(list(state.load_state(state.REX_STATE_FILE)), [BLOCK])

    def test_arm_that_cannot_mark_the_label_arms_nothing(self) -> None:
        fake = FakeRex()
        real = fake.__call__
        def failing(args, timeout=5.0):
            if args[:2] == ["block", "rename"]:
                raise HerdrError("rex timed out: block rename")
            return real(args, timeout)
        with mock.patch("rex_api.run_rex", side_effect=failing):
            with self.assertRaises(HerdrError):
                rex_api.arm(BLOCK, MODE_ALL)
        self.assertEqual(state.load_state(state.REX_STATE_FILE), {})

    def test_disarm_with_rex_down_drops_the_entry_without_raising(self) -> None:
        fake = FakeRex()
        with mock.patch("rex_api.run_rex", side_effect=fake):
            rex_api.arm(BLOCK, MODE_ALL)
        with mock.patch("rex_api.run_rex", side_effect=FakeRex(fail=HerdrError("cannot run rex: refused"))):
            self.assertIsNotNone(rex_api.disarm(BLOCK))
            supervisor.RexSource().disarm(BLOCK, "ttl expired", live=True)
        self.assertEqual(state.load_state(state.REX_STATE_FILE), {})

    def test_writers_use_their_own_temporary_file(self) -> None:
        moved = []
        real_replace = os.replace
        with mock.patch("accept_state.os.replace", side_effect=lambda a, b: moved.append(str(a)) or real_replace(a, b)):
            state.save_state({}, state.REX_STATE_FILE)
        self.assertIn(str(os.getpid()), moved[0])


class RexTitleLabelTest(unittest.TestCase):
    """Rex shows a pane's terminal title in its header while the label is the default
    `shell`; a marked label would hide it, so the marker goes in front of the title."""

    def setUp(self) -> None:
        if state.REX_STATE_FILE.exists():
            state.REX_STATE_FILE.unlink()

    def test_default_label_is_marked_with_the_title(self) -> None:
        fake = FakeRex(blocks={BLOCK: {"label": "shell", "argv0": "claude", "title": "fix login"}})
        with mock.patch("rex_api.run_rex", side_effect=fake):
            entry = rex_api.arm(BLOCK, MODE_ALL)
            self.assertEqual(fake.blocks[BLOCK]["label"], "⚡ fix login")
            self.assertEqual(entry.label_before, "shell")
            rex_api.disarm(BLOCK)
        self.assertEqual(fake.blocks[BLOCK]["label"], "shell")

    def test_own_label_wins_over_the_title(self) -> None:
        fake = FakeRex(blocks={BLOCK: {"label": "api", "argv0": "claude", "title": "fix login"}})
        with mock.patch("rex_api.run_rex", side_effect=fake):
            rex_api.arm(BLOCK, MODE_PERMISSIONS)
        self.assertEqual(fake.blocks[BLOCK]["label"], "🔐 api")

    def test_no_title_keeps_the_default_label(self) -> None:
        fake = FakeRex(blocks={BLOCK: {"label": "shell", "argv0": "claude", "title": ""}})
        with mock.patch("rex_api.run_rex", side_effect=fake):
            rex_api.arm(BLOCK, MODE_ALL)
        self.assertEqual(fake.blocks[BLOCK]["label"], "⚡ shell")

    def test_block_id_default_counts_as_default(self) -> None:
        self.assertTrue(rex_api.is_default_label("Block aa4b1364"))
        self.assertTrue(rex_api.is_default_label("shell"))
        self.assertTrue(rex_api.is_default_label(None))
        self.assertFalse(rex_api.is_default_label("my shell"))

    def test_supervisor_follows_title_changes(self) -> None:
        fake = FakeRex(blocks={BLOCK: {"label": "shell", "argv0": "claude", "title": "one"}})
        with mock.patch("rex_api.run_rex", side_effect=fake):
            rex_api.arm(BLOCK, MODE_ALL)
            source = supervisor.RexSource()
            source.snapshot()
            renames = [c for c in fake.calls if c[:2] == ["block", "rename"]]
            fake.blocks[BLOCK]["title"] = "two"
            source.snapshot()
            source.snapshot()
        after = [c for c in fake.calls if c[:2] == ["block", "rename"]]
        self.assertEqual(fake.blocks[BLOCK]["label"], "⚡ two")
        self.assertEqual(len(after) - len(renames), 1, "renamed once for the change, not every cycle")

    def test_supervisor_leaves_own_labels_alone(self) -> None:
        fake = FakeRex(blocks={BLOCK: {"label": "api", "argv0": "claude", "title": "one"}})
        with mock.patch("rex_api.run_rex", side_effect=fake):
            rex_api.arm(BLOCK, MODE_ALL)
            before = len(fake.calls)
            supervisor.RexSource().snapshot()
        self.assertFalse([c for c in fake.calls[before:] if c[:2] in (["block", "rename"], ["block", "call"]) and "title" in c])


class RexSourceTest(unittest.TestCase):
    def setUp(self) -> None:
        if state.REX_STATE_FILE.exists():
            state.REX_STATE_FILE.unlink()

    def arm(self, fake, block=BLOCK, mode=MODE_ALL) -> None:
        with mock.patch("rex_api.run_rex", side_effect=fake):
            rex_api.arm(block, mode)

    def test_nothing_armed_calls_nothing(self) -> None:
        fake = FakeRex()
        with mock.patch("rex_api.run_rex", side_effect=fake):
            armed, live, _ = supervisor.RexSource().snapshot()
        self.assertEqual((armed, live, fake.calls), ({}, {}, []))

    def test_snapshot_reads_process_and_drops_closed_blocks(self) -> None:
        fake = FakeRex(blocks={BLOCK: {"label": "x", "argv0": "-claude"}, "block:gone": {"label": "y", "argv0": "zsh"}})
        self.arm(fake)
        self.arm(fake, "block:gone")
        del fake.blocks["block:gone"]
        with mock.patch("rex_api.run_rex", side_effect=fake):
            armed, live, process_of = supervisor.RexSource().snapshot()
        self.assertEqual(sorted(armed), sorted([BLOCK, "block:gone"]))
        self.assertEqual(list(live), [BLOCK])
        self.assertEqual(process_of(BLOCK), "claude")
        plan = supervisor.plan_cycle(armed, live, time.time(), process_of)
        self.assertEqual((plan.active, plan.dropped), ([BLOCK], {"block:gone": "pane closed"}))

    def test_rex_unreachable_raises_and_keeps_state(self) -> None:
        fake = FakeRex()
        self.arm(fake)
        with mock.patch("rex_api.run_rex", side_effect=FakeRex(fail=HerdrError("cannot run rex: no such file"))):
            with self.assertRaises(HerdrError):
                supervisor.RexSource().snapshot()
        self.assertEqual(list(state.load_state(state.REX_STATE_FILE)), [BLOCK])

    def test_disarm_restores_label_only_when_live(self) -> None:
        fake = FakeRex()
        self.arm(fake)
        with mock.patch("rex_api.run_rex", side_effect=fake):
            supervisor.RexSource().disarm(BLOCK, "ttl expired", live=True)
        self.assertEqual(fake.blocks[BLOCK]["label"], "shell")
        self.assertEqual(state.load_state(state.REX_STATE_FILE), {})

    def test_agent_state_reads_the_latest_record(self) -> None:
        record = {"records": [{"state": "working", "updated_at": "1"}, {"state": "blocked", "updated_at": "2"}]}
        self.assertEqual(supervisor.RexSource().agent_state(record), "blocked")
        self.assertIsNone(supervisor.RexSource().agent_state(None))

    def test_supervisor_has_a_rex_source(self) -> None:
        args = supervisor.build_parser().parse_args(["--once"])
        names = [source.name for source in supervisor.Supervisor(args).sources]
        self.assertEqual(names, ["tui", "core", "rex"])


if __name__ == "__main__":
    unittest.main()
