"""keys.json merging and layout header edits for the herdr-app install."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import herdr_app_config as config  # noqa: E402

LAYOUT = {
    "type": "row",
    "children": [
        {"type": "block", "content": {"mod": "spaces"}},
        {
            "id": "main",
            "type": "block",
            "content": {
                "tab": "active",
                "pane": {"gap": 8, "header": {"content": {"mod": "pane"}, "height": 30, "position": "top", "reveal": "always"}},
            },
        },
    ],
}


class KeysTest(unittest.TestCase):
    def test_add_keys_merges_into_global(self) -> None:
        keys = {"global": {"ctrl-a t": "tab.new"}, "terminal": {}}
        self.assertEqual(config.add_keys(keys), [])
        self.assertEqual(keys["global"]["ctrl-a"], "mod.open:terminal-max-prefix")
        self.assertEqual(keys["global"]["ctrl-a y"], "terminal-max-accept.toggle")
        self.assertEqual(keys["global"]["ctrl-a u"], "terminal-max-accept.toggle-permissions")
        self.assertEqual(keys["global"]["ctrl-a shift-y"], "terminal-max-accept.disarm-all")
        self.assertEqual(keys["global"]["ctrl-a i"], "mod.open:terminal-max-ids")
        self.assertEqual(keys["global"]["ctrl-a c"], "mod.open:terminal-max-claude")
        self.assertEqual(keys["global"]["ctrl-a r"], "mod.open:terminal-max-claude-restore")
        self.assertEqual(keys["global"]["ctrl-a t"], "tab.new")

    def test_add_keys_binds_the_prefix_in_terminals_and_inside_the_popup(self) -> None:
        keys = {"terminal": {"cmd-c": "terminal.copy"}}
        self.assertEqual(config.add_keys(keys), [])
        self.assertEqual(keys["terminal"], {"cmd-c": "terminal.copy", "ctrl-a": "mod.open:terminal-max-prefix"})
        self.assertEqual(keys["mod:terminal-max-prefix"], {"ctrl-a": "terminal-max-prefix.send-prefix"})

    def test_add_keys_replaces_tmux_prefix_bindings(self) -> None:
        keys = {
            "global": {"ctrl-a": "mod.open:tmux-prefix", "ctrl-a y": "accept-header.toggle"},
            "terminal": {"ctrl-a": "mod.open:tmux-prefix"},
        }
        self.assertEqual(config.add_keys(keys), [])
        self.assertEqual(keys["global"]["ctrl-a"], "mod.open:terminal-max-prefix")
        self.assertEqual(keys["global"]["ctrl-a y"], "terminal-max-accept.toggle")
        self.assertEqual(keys["terminal"]["ctrl-a"], "mod.open:terminal-max-prefix")

    def test_add_keys_reports_conflicts_outside_global_with_their_section(self) -> None:
        keys = {"terminal": {"ctrl-a": "send:\u0001"}}
        self.assertEqual(config.add_keys(keys), ["terminal: ctrl-a"])
        self.assertEqual(keys, {"terminal": {"ctrl-a": "send:\u0001"}})

    def test_add_keys_refuses_conflicts_and_changes_nothing(self) -> None:
        keys = {"global": {"ctrl-a y": "tab.new"}}
        self.assertEqual(config.add_keys(keys), ["ctrl-a y"])
        self.assertEqual(keys, {"global": {"ctrl-a y": "tab.new"}})

    def test_add_keys_is_idempotent(self) -> None:
        keys = {}
        config.add_keys(keys)
        self.assertEqual(config.add_keys(keys), [])

    def test_remove_keys_only_removes_ours(self) -> None:
        keys = {"global": {"ctrl-a t": "tab.new"}}
        config.add_keys(keys)
        keys["global"]["ctrl-a u"] = "something.else"
        config.remove_keys(keys)
        self.assertEqual(keys["global"], {"ctrl-a t": "tab.new", "ctrl-a u": "something.else"})
        self.assertNotIn("terminal", keys)
        self.assertNotIn("mod:terminal-max-prefix", keys)


class HeaderTest(unittest.TestCase):
    def test_set_header_points_tab_block_at_mod(self) -> None:
        layout = {"children": [dict(LAYOUT["children"][0]), {"content": {"tab": "active", "pane": {"gap": 8, "header": {"content": {"mod": "pane"}, "height": 30}}}}]}
        self.assertTrue(config.set_header(layout, "terminal-max-accept"))
        self.assertEqual(layout["children"][1]["content"]["pane"]["header"]["content"]["mod"], "terminal-max-accept")
        self.assertEqual(layout["children"][1]["content"]["pane"]["header"]["height"], 30)

    def test_set_header_adds_header_when_missing(self) -> None:
        layout = {"content": {"tab": "active", "pane": {"gap": 8}}}
        self.assertTrue(config.set_header(layout, "terminal-max-accept"))
        self.assertEqual(
            layout["content"]["pane"]["header"],
            {"content": {"mod": "terminal-max-accept"}, "height": 30, "position": "top", "reveal": "always"},
        )

    def test_set_header_without_tab_block(self) -> None:
        self.assertFalse(config.set_header({"content": {"mod": "spaces"}}, "terminal-max-accept"))


class LinkHandlerTest(unittest.TestCase):
    def test_add_link_handler_creates_the_list(self) -> None:
        layout = dict(LAYOUT)
        self.assertTrue(config.add_link_handler(layout, "terminal-max-nvim"))
        self.assertEqual(layout["link_handlers"], ["terminal-max-nvim"])

    def test_add_link_handler_appends_after_existing_handlers(self) -> None:
        layout = {"link_handlers": ["my-browser"]}
        self.assertTrue(config.add_link_handler(layout, "terminal-max-nvim"))
        self.assertEqual(layout["link_handlers"], ["my-browser", "terminal-max-nvim"])

    def test_add_link_handler_keeps_a_listed_mod_where_it_is(self) -> None:
        layout = {"link_handlers": ["terminal-max-nvim", "my-browser"]}
        self.assertFalse(config.add_link_handler(layout, "terminal-max-nvim"))
        self.assertEqual(layout["link_handlers"], ["terminal-max-nvim", "my-browser"])

    def test_add_link_handler_rejects_a_non_list(self) -> None:
        with self.assertRaises(ValueError):
            config.add_link_handler({"link_handlers": "terminal-max-nvim"}, "terminal-max-nvim")


class OptionTest(unittest.TestCase):
    def test_set_option_appends_after_existing_options(self) -> None:
        layout = {"options": {"compact": {"kind": "switch", "label": "Compact", "default": False}}}
        self.assertTrue(config.set_option(layout, config.FILE_LINKS_KEY, config.FILE_LINKS_OPTION))
        self.assertEqual(list(layout["options"]), ["compact", "file_links"])
        self.assertEqual(layout["options"]["file_links"]["default"], "nvim")

    def test_set_option_replaces_an_outdated_declaration(self) -> None:
        layout = {"options": {"file_links": {"kind": "switch", "label": "Old", "default": True}}}
        self.assertTrue(config.set_option(layout, config.FILE_LINKS_KEY, config.FILE_LINKS_OPTION))
        self.assertEqual(layout["options"]["file_links"], config.FILE_LINKS_OPTION)
        self.assertFalse(config.set_option(layout, config.FILE_LINKS_KEY, config.FILE_LINKS_OPTION))

    def test_file_links_choices_match_the_nvim_mod(self) -> None:
        values = [choice["value"] for choice in config.FILE_LINKS_OPTION["choices"]]
        self.assertEqual(values, ["nvim", "system", "ask"])

    def test_set_option_rejects_a_non_object(self) -> None:
        with self.assertRaises(ValueError):
            config.set_option({"options": []}, config.FILE_LINKS_KEY, config.FILE_LINKS_OPTION)


def run_cli(*argv: str, stdin: str = "") -> "tuple[int, str, str]":
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err), mock.patch("sys.stdin", io.StringIO(stdin)):
        code = config.main(list(argv))
    return code, out.getvalue(), err.getvalue()


SHIPPED_MAIN = {
    "id": "root",
    "type": "row",
    "options": {"pane_gaps": {"kind": "choice", "default": "off", "choices": [{"value": "off", "label": "Off"}]}},
    "children": [
        {
            "id": "main",
            "type": "block",
            "content": {"tab": "active", "pane": {"veil": 0.15, "header": {"content": {"mod": "sheet-pane"}, "program_background": True, "height": 32}}},
        },
    ],
}


def stale_clone(version: str = "0.1.14") -> dict:
    clone = json.loads(json.dumps(LAYOUT))
    clone["cloned_from"] = {"name": "main", "version": version}
    return clone


class RefreshLayoutTest(unittest.TestCase):
    def test_version_tuple_reads_bare_and_cli_versions(self) -> None:
        self.assertEqual(config.version_tuple("0.1.21"), (0, 1, 21))
        self.assertEqual(config.version_tuple("herdr-app 0.1.21\n"), (0, 1, 21))
        with self.assertRaises(ValueError):
            config.version_tuple("herdr-app")

    def test_clone_of_an_older_main_is_stale(self) -> None:
        self.assertTrue(config.is_stale_clone(stale_clone("0.1.14"), (0, 1, 21)))
        self.assertTrue(config.is_stale_clone(stale_clone("0.1.9"), (0, 1, 21)))

    def test_clone_of_the_running_main_is_current(self) -> None:
        self.assertFalse(config.is_stale_clone(stale_clone("0.1.21"), (0, 1, 21)))
        self.assertFalse(config.is_stale_clone(stale_clone("0.1.22"), (0, 1, 21)))

    def test_clone_with_an_unreadable_version_is_stale(self) -> None:
        self.assertTrue(config.is_stale_clone(stale_clone("dev"), (0, 1, 21)))

    def test_layout_not_cloned_from_main_is_left_alone(self) -> None:
        self.assertFalse(config.is_stale_clone(json.loads(json.dumps(LAYOUT)), (0, 1, 21)))
        other = stale_clone()
        other["cloned_from"]["name"] = "terminals"
        self.assertFalse(config.is_stale_clone(other, (0, 1, 21)))

    def test_refreshed_layout_is_the_shipped_main_stamped_with_the_app_version(self) -> None:
        fresh = config.refreshed_layout(SHIPPED_MAIN, "0.1.21")
        self.assertEqual(fresh["cloned_from"], {"name": "main", "version": "0.1.21"})
        self.assertEqual({k: v for k, v in fresh.items() if k != "cloned_from"}, SHIPPED_MAIN)
        self.assertNotIn("cloned_from", SHIPPED_MAIN)

    def test_header_on_a_refreshed_layout_keeps_the_shipped_frame(self) -> None:
        fresh = config.refreshed_layout(SHIPPED_MAIN, "0.1.21")
        self.assertTrue(config.set_header(fresh, "terminal-max-accept"))
        header = fresh["children"][0]["content"]["pane"]["header"]
        self.assertEqual(header, {"content": {"mod": "terminal-max-accept"}, "program_background": True, "height": 32})


class RefreshLayoutCliTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.layout = root / "main-terminal-max.json"
        self.main = root / "main.json"
        self.backups = root / "backups"
        self.main.write_text(json.dumps(SHIPPED_MAIN))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def refresh(self, version: str = "herdr-app 0.1.21"):
        return run_cli("refresh-layout", str(self.layout), str(self.main), version, str(self.backups))

    def test_stale_clone_is_replaced_and_backed_up(self) -> None:
        old = stale_clone("0.1.14")
        self.layout.write_text(json.dumps(old))
        code, out, err = self.refresh()
        self.assertEqual((code, err), (0, ""))
        self.assertIn("0.1.14", out)
        self.assertEqual(json.loads(self.layout.read_text())["cloned_from"]["version"], "0.1.21")
        self.assertEqual(json.loads((self.backups / "main-terminal-max.0.1.14.json").read_text()), old)

    def test_current_clone_is_untouched(self) -> None:
        self.layout.write_text(json.dumps(stale_clone("0.1.21")))
        before = self.layout.read_text()
        self.assertEqual(self.refresh(), (0, "", ""))
        self.assertEqual(self.layout.read_text(), before)
        self.assertFalse(self.backups.exists())

    def test_unreadable_app_version_fails_and_changes_nothing(self) -> None:
        self.layout.write_text(json.dumps(stale_clone("0.1.14")))
        before = self.layout.read_text()
        code, _out, err = self.refresh("herdr-app")
        self.assertEqual(code, 1)
        self.assertTrue(err)
        self.assertEqual(self.layout.read_text(), before)


class CheckKeysTest(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "keys.json"

    def test_passes_without_touching_the_file(self) -> None:
        self.path.write_text('{"global": {"ctrl-a t": "tab.new"}}')
        before = self.path.read_bytes()
        self.assertEqual(run_cli("check-keys", str(self.path))[0], 0)
        self.assertEqual(self.path.read_bytes(), before)

    def test_lists_conflicting_keys(self) -> None:
        self.path.write_text('{"global": {"ctrl-a y": "tab.new", "ctrl-a u": "x"}}')
        code, _, err = run_cli("check-keys", str(self.path))
        self.assertEqual(code, 1)
        self.assertIn("ctrl-a y", err)
        self.assertIn("ctrl-a u", err)

    def test_invalid_json_exits_1_with_message(self) -> None:
        self.path.write_text("{not json")
        code, _, err = run_cli("check-keys", str(self.path))
        self.assertEqual(code, 1)
        self.assertIn("not valid JSON", err)
        self.assertIn(str(self.path), err)

    def test_missing_file_exits_1(self) -> None:
        code, _, err = run_cli("check-keys", str(self.path))
        self.assertEqual(code, 1)
        self.assertIn("no such file", err)

    def test_global_section_must_be_an_object(self) -> None:
        self.path.write_text('{"global": null}')
        code, _, err = run_cli("check-keys", str(self.path))
        self.assertEqual(code, 1)
        self.assertIn('"global"', err)

    def test_top_level_must_be_an_object(self) -> None:
        self.path.write_text("[]")
        self.assertEqual(run_cli("check-keys", str(self.path))[0], 1)


class WriteCommandsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.keys = Path(self.dir.name) / "keys.json"
        self.backup = Path(self.dir.name) / "keys.json.terminal-max-backup"
        self.original = '{"global": {"ctrl-a t": "tab.new"}}'
        self.keys.write_text(self.original)

    def test_add_keys_backs_up_once_before_first_write(self) -> None:
        self.assertEqual(run_cli("add-keys", str(self.keys))[0], 0)
        self.assertEqual(self.backup.read_text(), self.original)
        self.assertIn("terminal-max-accept.toggle", self.keys.read_text())
        self.keys.write_text('{"global": {"ctrl-a t": "changed"}}')
        run_cli("remove-keys", str(self.keys))
        self.assertEqual(self.backup.read_text(), self.original)

    def test_add_keys_conflict_writes_nothing_and_makes_no_backup(self) -> None:
        self.keys.write_text('{"global": {"ctrl-a y": "tab.new"}}')
        before = self.keys.read_bytes()
        self.assertEqual(run_cli("add-keys", str(self.keys))[0], 1)
        self.assertEqual(self.keys.read_bytes(), before)
        self.assertFalse(self.backup.exists())

    def test_add_keys_twice_is_a_noop_the_second_time(self) -> None:
        run_cli("add-keys", str(self.keys))
        after_first = self.keys.read_bytes()
        self.assertEqual(run_cli("add-keys", str(self.keys))[0], 0)
        self.assertEqual(self.keys.read_bytes(), after_first)

    def test_remove_keys_restores_original_bindings(self) -> None:
        run_cli("add-keys", str(self.keys))
        self.assertEqual(run_cli("remove-keys", str(self.keys))[0], 0)
        self.assertEqual(json.loads(self.keys.read_text()), {"global": {"ctrl-a t": "tab.new"}})

    def test_missing_keys_file_fails_and_is_not_created(self) -> None:
        self.keys.unlink()
        for command in ("add-keys", "remove-keys"):
            code, _, err = run_cli(command, str(self.keys))
            self.assertEqual(code, 1)
            self.assertIn("no such file", err)
        self.assertFalse(self.keys.exists())
        self.assertFalse(self.backup.exists())

    def test_invalid_json_fails_and_leaves_file(self) -> None:
        self.keys.write_text("{oops")
        code, _, err = run_cli("add-keys", str(self.keys))
        self.assertEqual(code, 1)
        self.assertIn("not valid JSON", err)
        self.assertEqual(self.keys.read_text(), "{oops")

    def test_set_header_missing_layout_fails_and_is_not_created(self) -> None:
        layout = Path(self.dir.name) / "main-terminal-max.json"
        code, _, err = run_cli("set-header", str(layout), "terminal-max-accept")
        self.assertEqual(code, 1)
        self.assertIn("no such file", err)
        self.assertFalse(layout.exists())

    def test_set_header_rewrites_layout_file(self) -> None:
        layout = Path(self.dir.name) / "main-terminal-max.json"
        layout.write_text('{"content": {"tab": "active", "pane": {}}}')
        self.assertEqual(run_cli("set-header", str(layout), "terminal-max-accept")[0], 0)
        self.assertEqual(json.loads(layout.read_text())["content"]["pane"]["header"]["content"], {"mod": "terminal-max-accept"})

    def test_add_link_handler_rewrites_layout_file_once(self) -> None:
        layout = Path(self.dir.name) / "main-terminal-max.json"
        layout.write_text('{"content": {"tab": "active"}}')
        self.assertEqual(run_cli("add-link-handler", str(layout), "terminal-max-nvim")[0], 0)
        self.assertEqual(json.loads(layout.read_text())["link_handlers"], ["terminal-max-nvim"])
        after_first = layout.read_bytes()
        self.assertEqual(run_cli("add-link-handler", str(layout), "terminal-max-nvim")[0], 0)
        self.assertEqual(layout.read_bytes(), after_first)

    def test_add_link_handler_missing_layout_fails_and_is_not_created(self) -> None:
        layout = Path(self.dir.name) / "main-terminal-max.json"
        code, _, err = run_cli("add-link-handler", str(layout), "terminal-max-nvim")
        self.assertEqual(code, 1)
        self.assertIn("no such file", err)
        self.assertFalse(layout.exists())


    def test_set_file_links_option_rewrites_layout_file_once(self) -> None:
        layout = Path(self.dir.name) / "main-terminal-max.json"
        layout.write_text('{"content": {"tab": "active"}}')
        self.assertEqual(run_cli("set-file-links-option", str(layout))[0], 0)
        self.assertEqual(json.loads(layout.read_text())["options"]["file_links"], config.FILE_LINKS_OPTION)
        after_first = layout.read_bytes()
        self.assertEqual(run_cli("set-file-links-option", str(layout))[0], 0)
        self.assertEqual(layout.read_bytes(), after_first)


class StatusTest(unittest.TestCase):
    def test_status_layout_prints_layout(self) -> None:
        code, out, _ = run_cli("status-layout", stdin='{"layout": "main", "errors": []}')
        self.assertEqual((code, out), (0, "main\n"))

    def test_status_layout_rejects_bad_input(self) -> None:
        for stdin in ("", "not json", "[]", '{"errors": []}', '{"layout": 3}'):
            code, out, err = run_cli("status-layout", stdin=stdin)
            self.assertEqual(code, 1, stdin)
            self.assertEqual(out, "")
            self.assertTrue(err, stdin)

    def test_status_errors_silent_when_empty(self) -> None:
        self.assertEqual(run_cli("status-errors", stdin='{"layout": "main", "errors": []}'), (0, "", ""))

    def test_status_errors_prints_each_error_and_exits_1(self) -> None:
        code, out, _ = run_cli("status-errors", stdin='{"errors": ["keys.json: bad", {"file": "x"}]}')
        self.assertEqual(code, 1)
        self.assertIn("keys.json: bad", out)
        self.assertIn('"file": "x"', out)

    def test_status_errors_rejects_invalid_json(self) -> None:
        self.assertEqual(run_cli("status-errors", stdin="nope")[0], 1)


class TerminalAddressesTest(unittest.TestCase):
    def test_prints_one_address_per_line_including_remote(self) -> None:
        stdin = '{"terminals": [{"address": "t17", "agent": null}, {"address": "mac-mini-tvf/t1"}], "machines": []}'
        self.assertEqual(run_cli("terminal-addresses", stdin=stdin), (0, "t17\nmac-mini-tvf/t1\n", ""))

    def test_empty_listing_prints_nothing(self) -> None:
        self.assertEqual(run_cli("terminal-addresses", stdin='{"terminals": []}'), (0, "", ""))
        self.assertEqual(run_cli("terminal-addresses", stdin="{}"), (0, "", ""))

    def test_rejects_bad_input(self) -> None:
        for stdin in ("", "nope", "[]", '{"terminals": "t17"}', '{"terminals": [{"address": 3}]}', '{"terminals": ["t17"]}'):
            code, out, err = run_cli("terminal-addresses", stdin=stdin)
            self.assertEqual(code, 1, stdin)
            self.assertEqual(out, "", stdin)
            self.assertTrue(err, stdin)


class LegacyTest(unittest.TestCase):
    def test_remove_legacy_keys_keeps_everything_else(self) -> None:
        keys = {"global": {
            "ctrl-a y": "accept-header.toggle",
            "ctrl-a i": "mod.open:ids",
            "ctrl-a c": "mod.open:claude-launcher",
            "ctrl-a t": "tab.new",
        }}
        self.assertEqual(sorted(config.remove_legacy_keys(keys)), ["ctrl-a c", "ctrl-a i", "ctrl-a y"])
        self.assertEqual(keys, {"global": {"ctrl-a t": "tab.new"}})

    def test_remove_legacy_keys_unbinds_tmux_prefix_everywhere(self) -> None:
        keys = {
            "global": {"ctrl-a": "mod.open:tmux-prefix", "cmd-t": "tab.new"},
            "terminal": {"ctrl-a": "mod.open:tmux-prefix", "cmd-c": "terminal.copy"},
            "mod:tmux-prefix": {"ctrl-a": "tmux-prefix.send-prefix"},
        }
        self.assertEqual(
            sorted(config.remove_legacy_keys(keys)),
            ["ctrl-a", "mod:tmux-prefix: ctrl-a", "terminal: ctrl-a"],
        )
        self.assertEqual(keys, {"global": {"cmd-t": "tab.new"}, "terminal": {"cmd-c": "terminal.copy"}})

    def test_add_keys_replaces_herdr_max_bindings(self) -> None:
        keys = {
            "global": {"ctrl-a": "mod.open:herdr-max-prefix", "ctrl-a y": "herdr-max-accept.toggle", "ctrl-a r": "mod.open:herdr-max-claude-restore"},
            "terminal": {"ctrl-a": "mod.open:herdr-max-prefix"},
            "mod:herdr-max-prefix": {"ctrl-a": "herdr-max-prefix.send-prefix"},
        }
        self.assertEqual(config.add_keys(keys), [])
        self.assertEqual(keys["global"]["ctrl-a"], "mod.open:terminal-max-prefix")
        self.assertEqual(keys["global"]["ctrl-a y"], "terminal-max-accept.toggle")
        self.assertEqual(keys["global"]["ctrl-a r"], "mod.open:terminal-max-claude-restore")
        self.assertEqual(keys["terminal"]["ctrl-a"], "mod.open:terminal-max-prefix")

    def test_remove_legacy_keys_drops_herdr_max_section(self) -> None:
        keys = {
            "global": {"ctrl-a i": "mod.open:herdr-max-ids", "ctrl-a shift-y": "herdr-max-accept.disarm-all", "cmd-t": "tab.new"},
            "mod:herdr-max-prefix": {"ctrl-a": "herdr-max-prefix.send-prefix"},
        }
        self.assertEqual(
            sorted(config.remove_legacy_keys(keys)),
            ["ctrl-a i", "ctrl-a shift-y", "mod:herdr-max-prefix: ctrl-a"],
        )
        self.assertEqual(keys, {"global": {"cmd-t": "tab.new"}})

    def test_remove_link_handler(self) -> None:
        layout = {"link_handlers": ["herdr-max-nvim", "my-browser"]}
        self.assertTrue(config.remove_link_handler(layout, "herdr-max-nvim"))
        self.assertEqual(layout["link_handlers"], ["my-browser"])
        self.assertFalse(config.remove_link_handler(layout, "herdr-max-nvim"))
        self.assertFalse(config.remove_link_handler({}, "herdr-max-nvim"))

    def test_cli_remove_link_handler(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            layout = Path(tmp) / "main-terminal-max.json"
            layout.write_text(json.dumps({"link_handlers": ["herdr-max-nvim", "terminal-max-nvim"]}))
            self.assertEqual(run_cli("remove-link-handler", str(layout), "herdr-max-nvim"), (0, "", ""))
            self.assertEqual(json.loads(layout.read_text())["link_handlers"], ["terminal-max-nvim"])
            self.assertEqual(run_cli("remove-link-handler", str(layout), "herdr-max-nvim"), (0, "", ""))

    def test_cli_remove_legacy_keys(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            keys = Path(tmp) / "keys.json"
            keys.write_text(json.dumps({"global": {"ctrl-a u": "accept-header.toggle-permissions"}}))
            self.assertEqual(run_cli("remove-legacy-keys", str(keys))[0], 0)
            self.assertEqual(json.loads(keys.read_text()), {"global": {}})


if __name__ == "__main__":
    unittest.main()
