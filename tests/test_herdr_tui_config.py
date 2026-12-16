"""TUI config.toml binding for terminal-max actions."""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import herdr_tui_config as tui  # noqa: E402

LEGACY = """[keys]
prefix = "ctrl + a"

[[keys.command]]              # popup
key = "prefix+c"
type = "plugin_action"
command = "herdr-claude-launcher.open"

[experimental]
kitty_graphics = true

[[keys.command]]
key = "prefix+i"
type = "plugin_action"
command = "herdr-ids.show"

[[keys.command]]
key = "prefix+y"
type = "plugin_action"
command = "herdr-accept-tool.toggle"
"""


class KeyCommandsTest(unittest.TestCase):
    def test_reads_blocks_across_other_tables(self) -> None:
        self.assertEqual(
            tui.key_commands(LEGACY),
            {"prefix+c": "herdr-claude-launcher.open", "prefix+i": "herdr-ids.show", "prefix+y": "herdr-accept-tool.toggle"},
        )

    def test_normalizes_spacing_and_case(self) -> None:
        text = '[[keys.command]]\nkey = "Prefix + Shift + Y"\ncommand = "x.y"\n'
        self.assertEqual(tui.key_commands(text), {"prefix+shift+y": "x.y"})


class RewriteTest(unittest.TestCase):
    def test_rewrites_only_legacy_commands(self) -> None:
        text, changed = tui.rewrite_legacy(LEGACY + 'command = "annotate.capture"\n')
        self.assertIn('command = "terminal-max.claude"', text)
        self.assertIn('command = "terminal-max.ids"', text)
        self.assertIn('command = "terminal-max.accept-toggle"', text)
        self.assertIn('command = "annotate.capture"', text)
        self.assertEqual(len(changed), 3)

    def test_rewrites_herdr_max_commands(self) -> None:
        old = (
            '[[keys.command]]\nkey = "prefix+i"\ncommand = "herdr-max.ids"\n\n'
            '[[keys.command]]\nkey = "prefix+y"\ncommand = "herdr-max.accept-toggle"\n'
        )
        text, changed = tui.rewrite_legacy(old)
        self.assertIn('command = "terminal-max.ids"', text)
        self.assertIn('command = "terminal-max.accept-toggle"', text)
        self.assertNotIn("herdr-max", text)
        self.assertIn("herdr-max.ids -> terminal-max.ids", changed)
        text, added, _ = tui.add_defaults(text)
        self.assertNotIn("prefix+i -> terminal-max.ids", added)
        self.assertNotIn("prefix+y -> terminal-max.accept-toggle", added)


class AddDefaultsTest(unittest.TestCase):
    def test_adds_only_missing_commands(self) -> None:
        text, _ = tui.rewrite_legacy(LEGACY)
        text, added, skipped = tui.add_defaults(text)
        self.assertEqual(added, [
            "prefix+u -> terminal-max.accept-toggle-permissions",
            "prefix+shift+y -> terminal-max.accept-disarm-all",
        ])
        self.assertEqual(skipped, [])
        self.assertEqual(tui.key_commands(text)["prefix+shift+y"], "terminal-max.accept-disarm-all")

    def test_never_steals_a_taken_key(self) -> None:
        text = '[[keys.command]]\nkey = "prefix+c"\ncommand = "other.thing"\n'
        text, added, skipped = tui.add_defaults(text)
        self.assertEqual(skipped, ["prefix+c (bound to other.thing)"])
        self.assertEqual(tui.key_commands(text)["prefix+c"], "other.thing")
        self.assertEqual(len(added), 4)

    def test_is_idempotent(self) -> None:
        text, _, _ = tui.add_defaults("")
        again, added, skipped = tui.add_defaults(text)
        self.assertEqual((again, added, skipped), (text, [], []))


class BindCliTest(unittest.TestCase):
    def test_backs_up_once_and_writes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.toml"
            path.write_text(LEGACY)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(tui.main(["bind", str(path)]), 0)
            backup = path.with_name("config.toml.terminal-max-backup")
            self.assertEqual(backup.read_text(), LEGACY)
            self.assertNotIn("herdr-ids.show", path.read_text())
            path.write_text(path.read_text() + "# edit\n")
            with redirect_stdout(io.StringIO()):
                tui.main(["bind", str(path)])
            self.assertEqual(backup.read_text(), LEGACY)

    def test_missing_file_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with redirect_stdout(io.StringIO()), mock.patch("sys.stderr", io.StringIO()):
                self.assertEqual(tui.main(["bind", str(Path(tmp) / "nope.toml")]), 1)


if __name__ == "__main__":
    unittest.main()
