"""Rex init.lua block and key conflict check for terminal-max."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import rex_config as rc  # noqa: E402

USER = """-- my config
rex.bind("ctrl+a>t", "client.tab.new")
"""


def keymap(*bindings: dict) -> dict:
    return {"bindings": list(bindings), "diagnostics": [], "actions": []}


def bound(keys, action, args=None, source="init.lua:2", mode=None) -> dict:
    entry = {"keys": list(keys), "action": action, "source": source}
    if args is not None:
        entry["args"] = args
    if mode:
        entry["mode"] = mode
    return entry


class BlockTest(unittest.TestCase):
    def test_add_appends_one_marked_block(self) -> None:
        text = rc.add_block(USER)
        self.assertTrue(text.startswith(USER))
        self.assertEqual(text.count(rc.MARK_BEGIN), 1)
        self.assertEqual(text.count(rc.MARK_END), 1)
        self.assertIn('pcall(require, "terminal_max")', text)
        self.assertTrue(text.endswith(rc.MARK_END + "\n"))

    def test_add_is_idempotent(self) -> None:
        once = rc.add_block(USER)
        self.assertEqual(rc.add_block(once), once)

    def test_add_replaces_an_old_block_in_place(self) -> None:
        old = USER + "\n" + rc.MARK_BEGIN + "\nrequire('old')\n" + rc.MARK_END + "\n-- after\n"
        text = rc.add_block(old)
        self.assertNotIn("require('old')", text)
        self.assertTrue(text.endswith("-- after\n"))
        self.assertEqual(text.count(rc.MARK_BEGIN), 1)

    def test_block_survives_a_missing_module(self) -> None:
        # A moved or deleted checkout must not stop the rest of init.lua from loading.
        self.assertIn('pcall(require, "terminal_max")', rc.BLOCK)
        self.assertNotIn('\nrequire("terminal_max")', rc.BLOCK)

    def test_add_to_empty_file(self) -> None:
        self.assertEqual(rc.add_block(""), rc.BLOCK)

    def test_add_to_file_without_trailing_newline(self) -> None:
        text = rc.add_block("-- x")
        self.assertTrue(text.startswith("-- x\n\n" + rc.MARK_BEGIN))

    def test_remove_restores_the_user_text(self) -> None:
        self.assertEqual(rc.remove_block(rc.add_block(USER)), USER)

    def test_remove_without_block_changes_nothing(self) -> None:
        self.assertEqual(rc.remove_block(USER), USER)


class BindingsTest(unittest.TestCase):
    def test_shipped_bindings_load(self) -> None:
        bindings = rc.load_bindings(rc.MODULE_DIR / "bindings.json")
        keys = [b["key"] for b in bindings]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue(all(k.startswith("ctrl+a>") for k in keys))
        by_key = {b["key"]: b for b in bindings}
        self.assertEqual(by_key["ctrl+a>v"]["action"], "pane.split")
        self.assertEqual(by_key["ctrl+a>v"]["args"], {"direction": "right"})
        self.assertEqual(by_key["ctrl+a>3"]["args"], {"index": 3})
        self.assertEqual(by_key["ctrl+a>c"]["action"], "terminal_max_claude")
        self.assertTrue(all(b["title"] for b in bindings))


class ConflictTest(unittest.TestCase):
    wanted = [
        {"key": "ctrl+a>t", "action": "client.tab.new", "title": "New tab"},
        {"key": "ctrl+a>h", "action": "pane.split", "args": {"direction": "down"}, "title": "Split down"},
        {"key": "ctrl+a>c", "action": "terminal_max_claude", "title": "Claude"},
    ]

    def test_same_binding_is_not_a_conflict(self) -> None:
        km = keymap(bound(["ctrl+a", "t"], "client.tab.new"), bound(["ctrl+a", "h"], "pane.split", {"direction": "down"}))
        self.assertEqual(rc.conflicts(km, self.wanted), [])

    def test_other_action_on_the_key_conflicts(self) -> None:
        km = keymap(bound(["ctrl+a", "h"], "pane.split", {"direction": "right"}, source="init.lua:9"))
        self.assertEqual(rc.conflicts(km, self.wanted), ["ctrl+a>h is pane.split {\"direction\": \"right\"} (init.lua:9)"])

    def test_prefix_key_bound_alone_conflicts(self) -> None:
        km = keymap(bound(["ctrl+a"], "pane.zoom", source="init.lua:4"))
        self.assertEqual(rc.conflicts(km, self.wanted), ["ctrl+a is pane.zoom (init.lua:4)"])

    def test_own_bindings_are_ignored(self) -> None:
        km = keymap(
            bound(["ctrl+a", "c"], "something_else", source="terminal_max/init.lua:7"),
            bound(["ctrl+a", "c"], "x", source="/Users/me/.config/rex/terminal_max/prefix.lua:3"),
        )
        self.assertEqual(rc.conflicts(km, self.wanted), [])

    def test_mode_bindings_are_ignored(self) -> None:
        km = keymap(bound(["ctrl+a", "c"], "pane.zoom", mode="resize"))
        self.assertEqual(rc.conflicts(km, self.wanted), [])

    def test_function_binding_conflicts(self) -> None:
        km = keymap({"keys": ["ctrl+a", "c"], "source": "init.lua:3"})
        self.assertEqual(rc.conflicts(km, self.wanted), ["ctrl+a>c is a Lua function (init.lua:3)"])


class ReadKeymapTest(unittest.TestCase):
    def test_does_not_start_a_rex_server(self) -> None:
        done = mock.Mock(returncode=0, stdout='{"bindings": []}', stderr="")
        with mock.patch.object(rc.subprocess, "run", return_value=done) as run:
            self.assertEqual(rc.read_keymap(), {"bindings": []})
        self.assertIn("--autostart=false", run.call_args[0][0])


class InstallTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.init = self.root / "rex" / "init.lua"
        self.init.parent.mkdir()
        self.init.write_text(USER)
        self.module = self.root / "repo" / "terminal_max"
        self.module.mkdir(parents=True)
        (self.module / "bindings.json").write_text(json.dumps(ConflictTest.wanted))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_cli(self, *argv: str, km=None):
        out = io.StringIO()
        with mock.patch.object(rc, "read_keymap", return_value=km or keymap()), redirect_stdout(out):
            code = rc.main(list(argv))
        return code, out.getvalue()

    def test_install_links_module_backs_up_and_adds_block(self) -> None:
        code, out = self.run_cli("install", str(self.init), str(self.module))
        self.assertEqual(code, 0, out)
        link = self.init.parent / "terminal_max"
        self.assertTrue(link.is_symlink())
        self.assertEqual(link.resolve(), self.module.resolve())
        self.assertEqual((self.init.parent / "init.lua.terminal-max-backup").read_text(), USER)
        self.assertEqual(self.init.read_text(), rc.add_block(USER))

    def test_install_twice_keeps_the_first_backup(self) -> None:
        self.run_cli("install", str(self.init), str(self.module))
        self.run_cli("install", str(self.init), str(self.module))
        self.assertEqual((self.init.parent / "init.lua.terminal-max-backup").read_text(), USER)
        self.assertEqual(self.init.read_text().count(rc.MARK_BEGIN), 1)

    def test_install_without_init_lua_creates_it(self) -> None:
        self.init.unlink()
        code, _ = self.run_cli("install", str(self.init), str(self.module))
        self.assertEqual(code, 0)
        self.assertEqual(self.init.read_text(), rc.BLOCK)
        self.assertFalse((self.init.parent / "init.lua.terminal-max-backup").exists())

    def test_install_refuses_on_conflict_and_changes_nothing(self) -> None:
        km = keymap(bound(["ctrl+a", "c"], "pane.close", source="init.lua:5"))
        code, out = self.run_cli("install", str(self.init), str(self.module), km=km)
        self.assertEqual(code, 1)
        self.assertIn("ctrl+a>c is pane.close (init.lua:5)", out)
        self.assertEqual(self.init.read_text(), USER)
        self.assertFalse((self.init.parent / "terminal_max").exists())

    def test_install_refuses_a_real_folder_in_the_way(self) -> None:
        (self.init.parent / "terminal_max").mkdir()
        code, out = self.run_cli("install", str(self.init), str(self.module))
        self.assertEqual(code, 1)
        self.assertIn("not a link", out)
        self.assertEqual(self.init.read_text(), USER)

    def test_uninstall_removes_block_and_link(self) -> None:
        self.run_cli("install", str(self.init), str(self.module))
        code, _ = self.run_cli("uninstall", str(self.init))
        self.assertEqual(code, 0)
        self.assertEqual(self.init.read_text(), USER)
        self.assertFalse((self.init.parent / "terminal_max").exists())

    def test_uninstall_leaves_a_real_folder(self) -> None:
        (self.init.parent / "terminal_max").mkdir()
        code, _ = self.run_cli("uninstall", str(self.init))
        self.assertEqual(code, 0)
        self.assertTrue((self.init.parent / "terminal_max").is_dir())

    def test_install_uses_the_file_the_server_loads(self) -> None:
        live = self.root / "live" / "init.lua"
        km = keymap()
        km["config"] = {"path": str(live), "exists": False}
        code, out = self.run_cli("install", str(self.init), str(self.module), km=km)
        self.assertEqual(code, 0, out)
        self.assertEqual(live.read_text(), rc.BLOCK)
        self.assertTrue((live.parent / "terminal_max").is_symlink())
        self.assertEqual(self.init.read_text(), USER)
        self.assertIn(str(live), out)

    def test_path_prefers_the_server_config(self) -> None:
        km = keymap()
        km["config"] = {"path": "/srv/rex/init.lua"}
        code, out = self.run_cli("path", str(self.init), km=km)
        self.assertEqual((code, out.strip()), (0, "/srv/rex/init.lua"))

    def test_path_falls_back_without_a_server(self) -> None:
        out = io.StringIO()
        with mock.patch.object(rc, "read_keymap", side_effect=RuntimeError("down")), redirect_stdout(out):
            self.assertEqual(rc.main(["path", str(self.init)]), 0)
        self.assertEqual(out.getvalue().strip(), str(self.init))

    def test_reinstall_ignores_keys_the_user_rebound(self) -> None:
        self.run_cli("install", str(self.init), str(self.module))
        (self.init.parent / "terminal_max").unlink()
        km = keymap(bound(["ctrl+a", "c"], "my_action", source="init.lua:12"))
        code, out = self.run_cli("install", str(self.init), str(self.module), km=km)
        self.assertEqual(code, 0, out)
        self.assertTrue((self.init.parent / "terminal_max").is_symlink())

    def test_installed_reports_state(self) -> None:
        self.assertFalse(rc.installed(self.init))
        self.run_cli("install", str(self.init), str(self.module))
        self.assertTrue(rc.installed(self.init))


if __name__ == "__main__":
    unittest.main()
