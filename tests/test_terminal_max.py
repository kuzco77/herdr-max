"""terminal-max CLI: the ctrl-a menu as shell commands."""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import terminal_max as cli  # noqa: E402


def terminal(address: str, app=None, status=None) -> dict:
    return {"terminal": address, "pane": "p-" + address, "app": app, "status": status}


def tab(tab_id: str, name: str, *terminals: dict) -> dict:
    return {"id": tab_id, "name": name, "terminals": list(terminals)}


def space(name: str, *tabs: dict, machine=None) -> dict:
    return {"id": "sp-" + name, "name": name, "machine": machine, "tabs": list(tabs)}


class AcceptRulesTest(unittest.TestCase):
    def test_toggle_arms_then_disarms(self) -> None:
        self.assertEqual(cli.next_mode(None, "toggle"), "all")
        self.assertIsNone(cli.next_mode("all", "toggle"))

    def test_toggle_switches_mode(self) -> None:
        self.assertEqual(cli.next_mode("all", "toggle-permissions"), "permissions")
        self.assertEqual(cli.next_mode("permissions", "toggle"), "all")
        self.assertIsNone(cli.next_mode("permissions", "toggle-permissions"))

    def test_label_args(self) -> None:
        self.assertEqual(cli.label_args("t1", "all", 1700000000.9), ["label", "t1", "accept=all", "accept.at=1700000000"])
        self.assertEqual(cli.label_args("t1", None, 0), ["label", "t1", "accept=", "accept.at="])

    def test_mode_of_ignores_unknown(self) -> None:
        self.assertEqual(cli.mode_of({"labels": {"accept": "permissions"}}), "permissions")
        self.assertIsNone(cli.mode_of({"labels": {"accept": "yes"}}))
        self.assertIsNone(cli.mode_of({}))


class ClaudeTabTest(unittest.TestCase):
    def test_split_account_and_name(self) -> None:
        self.assertEqual(cli.split_claude_args(["clj", "fix", "login"]), ("clj", "fix login"))
        self.assertEqual(cli.split_claude_args(["fix", "login"]), ("claude", "fix login"))
        self.assertEqual(cli.split_claude_args([]), ("claude", ""))

    def test_launch_argv_passes_name_as_argument(self) -> None:
        argv = cli.launch_argv("cls", "a; rm -rf ~")
        self.assertEqual(argv[:2], ["zsh", "-ic"])
        self.assertEqual(argv[2], 'python3 -c "$2" "$1" 2>/dev/null; cls -n "$1"')
        self.assertEqual(argv[4], "a; rm -rf ~")
        self.assertEqual(argv[5], cli.PREFILL)

    def test_launch_argv_without_name(self) -> None:
        self.assertEqual(cli.launch_argv("claude", ""), ["zsh", "-ic", "claude"])

    def test_prefill_matches_mod(self) -> None:
        command_js = (Path(cli.REPO) / "claude/herdr-app/terminal-max-claude/command.js").read_text()
        self.assertIn(cli.PREFILL, command_js)

    def test_launch_argv_names_process_like_mod(self) -> None:
        command_js = (Path(cli.REPO) / "claude/herdr-app/terminal-max-claude/command.js").read_text()
        name = cli.launch_argv("cls", "x")[3]
        self.assertEqual(name, "terminal-max-claude")
        self.assertIn('"%s"' % name, command_js)

    def test_restore_mod_path(self) -> None:
        self.assertEqual(Path(cli.sessions.__file__).parent.name, "terminal-max-claude-restore")


class RestoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.spaces = [
            space(
                "api",
                tab("tb1", "editor", terminal("t1")),
                tab("tb2", "fix login", terminal("t2")),
                tab("tb3", "3", terminal("t3")),
                tab("tb4", "live", terminal("t4", app="claude-code")),
                tab("tb5", "live", terminal("t5")),
                tab("tb6", "busy", terminal("t6")),
            ),
            space("web", tab("tb7", "fix login", terminal("t7"))),
        ]
        self.programs = {"t1": "nvim", "t2": "zsh", "t3": "zsh", "t4": "claude", "t5": "zsh", "t6": "cargo", "t7": "bash"}

    def test_named_tabs_with_a_shell_and_no_live_claude(self) -> None:
        names = [(c["tab"], c["terminal"]) for c in cli.candidate_tabs(self.spaces, self.programs)]
        self.assertEqual(names, [("tb2", "t2")])

    def test_prefer_tab_wins_a_shared_name(self) -> None:
        names = [(c["tab"], c["terminal"]) for c in cli.candidate_tabs(self.spaces, self.programs, "tb7")]
        self.assertEqual(names, [("tb7", "t7")])

    def test_names_are_per_machine(self) -> None:
        self.spaces[1]["machine"] = "vps"
        found = cli.candidate_tabs(self.spaces, self.programs)
        self.assertEqual([(c["tab"], c["machine"]) for c in found], [("tb2", None), ("tb7", "vps")])

    def test_unnamed_tab_is_its_position(self) -> None:
        self.assertFalse(cli.tab_named({"name": "3"}, 3))
        self.assertTrue(cli.tab_named({"name": "3"}, 1))
        self.assertFalse(cli.tab_named({"name": "  "}, 1))

    def test_restorable_keeps_known_accounts(self) -> None:
        candidates = [{"name": "a"}, {"name": "b"}, {"name": "c"}]
        found = {"a": {"alias": "clj", "session": "s1", "cwd": "/x"}, "b": {"alias": "other", "session": "s2", "cwd": "/y"}}
        self.assertEqual(cli.restorable(candidates, found), [{"name": "a", "alias": "clj", "session": "s1", "cwd": "/x"}])

    def test_resume_command_quotes(self) -> None:
        row = {"cwd": "/tmp/it's here", "alias": "cls", "session": "abc"}
        self.assertEqual(cli.resume_command(row), "cd '/tmp/it'\"'\"'s here' && cls --resume abc")


class IdsTest(unittest.TestCase):
    def test_rows_of_a_shown_terminal(self) -> None:
        spaces = [space("api", tab("tb1", "fix", terminal("t9", app="claude-code", status="idle")))]
        record = {"name": "worker", "cwd": "/launch", "foreground": {"cwd": "/now"}}
        self.assertEqual(
            cli.id_rows(spaces, "t9", record),
            [
                ("space", "sp-api", "api"),
                ("tab", "tb1", "fix"),
                ("pane", "p-t9", ""),
                ("terminal", "t9", "worker"),
                ("agent", "claude-code", ""),
                ("status", "idle", ""),
                ("cwd", "/now", ""),
            ],
        )

    def test_hidden_terminal_keeps_its_own_ids(self) -> None:
        self.assertEqual(cli.id_rows([], "t9", {"cwd": "/launch"}), [("terminal", "t9", ""), ("cwd", "/launch", "")])


class MainTest(unittest.TestCase):
    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_help_lists_every_command(self) -> None:
        code, out, _ = self.run_main(["--help"])
        self.assertEqual(code, 0)
        for name in cli.COMMANDS:
            self.assertIn(name, out)
        for key in cli.KEYS:
            self.assertIn("  %s, " % key, out)

    def test_unknown_command(self) -> None:
        code, _, err = self.run_main(["nope"])
        self.assertEqual(code, 2)
        self.assertIn("unknown command 'nope'", err)

    def test_menu_keys_reach_commands(self) -> None:
        called = []
        fake = {name: (lambda args, name=name: called.append((name, list(args))) or 0) for name in cli.COMMANDS}
        with mock.patch.dict(cli.COMMANDS, fake):
            self.run_main(["y", "t13b"])
            self.run_main(["Y"])
            self.run_main(["claude", "clj", "x"])
        self.assertEqual(called, [("accept", ["t13b"]), ("off-all", []), ("claude", ["clj", "x"])])

    def test_help_and_errors_name_terminal_max(self) -> None:
        code, out, _ = self.run_main(["--help"])
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("terminal-max: "))
        self.assertIn("usage: terminal-max ", out)
        self.assertNotIn("herdr-max", out)
        code, _, err = self.run_main(["nope"])
        self.assertEqual(code, 2)
        self.assertTrue(err.startswith("terminal-max: unknown command"))
        with mock.patch.dict("os.environ", {}, clear=True):
            _, _, err = self.run_main(["ids"])
        self.assertTrue(err.startswith("terminal-max: "))

    def test_no_terminal_outside_herdr(self) -> None:
        with mock.patch.dict("os.environ", {}, clear=True):
            code, _, err = self.run_main(["ids"])
        self.assertEqual(code, 1)
        self.assertIn("HC_TERMINAL_ID", err)

    def test_off_takes_core_prefix(self) -> None:
        calls = []
        with mock.patch.object(cli, "hc", side_effect=lambda *a: calls.append(a) or {}):
            code, out, _ = self.run_main(["off", "core:t13b"])
        self.assertEqual(code, 0)
        self.assertEqual(calls, [("label", "t13b", "accept=", "accept.at=")])
        self.assertIn("auto-accept off: t13b", out)

    def test_off_all_disarms_every_armed_terminal(self) -> None:
        calls = []

        def fake_hc(*args):
            calls.append(args)
            if args[0] == "ls":
                return {"terminals": [{"address": "t1"}] if args[2] == "accept=all" else [{"address": "vps/t2"}]}
            return {}

        with mock.patch.object(cli, "hc", side_effect=fake_hc):
            code, out, _ = self.run_main(["Y"])
        self.assertEqual(code, 0)
        self.assertIn(("label", "t1", "accept=", "accept.at="), calls)
        self.assertIn(("label", "vps/t2", "accept=", "accept.at="), calls)
        self.assertIn("auto-accept off: vps/t2", out)


class RexTest(unittest.TestCase):
    """terminal-max inside a Rex pane: auto-accept acts on rex:$REX_BLOCK."""

    BLOCK = "block:01a2"

    def run_main(self, argv, env=None, mode=None, armed=()):
        out, err = io.StringIO(), io.StringIO()
        calls = []
        env = {"REX_BLOCK": self.BLOCK} if env is None else env
        with mock.patch.dict("os.environ", env, clear=True), \
                mock.patch.object(cli.rex_api, "mode_of", return_value=mode), \
                mock.patch.object(cli.rex_api, "armed", return_value={b: None for b in armed}), \
                mock.patch.object(cli.rex_api, "arm", side_effect=lambda b, m: calls.append(("arm", b, m))), \
                mock.patch.object(cli.rex_api, "disarm", side_effect=lambda b: calls.append(("disarm", b))), \
                mock.patch.object(cli.accept_state, "supervisor_alive", return_value=True), \
                redirect_stdout(out), redirect_stderr(err):
            code = cli.main(argv)
        return code, out.getvalue(), err.getvalue(), calls

    def test_u_arms_this_rex_block_for_permissions(self) -> None:
        code, out, _, calls = self.run_main(["u"])
        self.assertEqual(code, 0)
        self.assertEqual(calls, [("arm", self.BLOCK, "permissions")])
        self.assertIn("auto-accept 🔐 permissions only: rex:" + self.BLOCK, out)

    def test_toggle_disarms_the_same_mode(self) -> None:
        _, out, _, calls = self.run_main(["y"], mode="all")
        self.assertEqual(calls, [("disarm", self.BLOCK)])
        self.assertIn("auto-accept off: rex:" + self.BLOCK, out)

    def test_toggle_switches_the_other_mode(self) -> None:
        _, _, _, calls = self.run_main(["y"], mode="permissions")
        self.assertEqual(calls, [("arm", self.BLOCK, "all")])

    def test_explicit_rex_target(self) -> None:
        _, _, _, calls = self.run_main(["off", "rex:block:other"], env={})
        self.assertEqual(calls, [("disarm", "block:other")])

    def test_herdr_terminal_wins_over_rex(self) -> None:
        labels = []
        with mock.patch.object(cli, "hc", side_effect=lambda *a: labels.append(a) or {}):
            _, _, _, calls = self.run_main(["y"], env={"HC_TERMINAL_ID": "t7", "REX_BLOCK": self.BLOCK})
        self.assertEqual(calls, [])
        self.assertEqual(labels[-1][:2], ("label", "t7"))

    def test_off_all_clears_rex_without_herdr(self) -> None:
        with mock.patch.object(cli, "hc", side_effect=cli.HerdrError("cannot run hc: no such file")):
            code, out, err, calls = self.run_main(["Y"], armed=["block:a", "block:b"])
        self.assertEqual(code, 0, err)
        self.assertEqual(calls, [("disarm", "block:a"), ("disarm", "block:b")])
        self.assertIn("auto-accept off: rex:block:b", out)

    def test_off_all_reports_a_herdr_core_failure(self) -> None:
        with mock.patch.object(cli, "hc", side_effect=cli.HerdrError("server busy")):
            code, _, err, _ = self.run_main(["Y"], armed=["block:a"])
        self.assertEqual(code, 1)
        self.assertIn("server busy", err)

    def test_no_terminal_anywhere_names_both(self) -> None:
        code, _, err, _ = self.run_main(["y"], env={})
        self.assertEqual(code, 1)
        self.assertIn("HC_TERMINAL_ID", err)
        self.assertIn("REX_BLOCK", err)

    def test_herdr_only_commands_point_rex_users_to_the_keys(self) -> None:
        code, _, err, _ = self.run_main(["ids"])
        self.assertEqual(code, 1)
        self.assertIn("ctrl+a", err)

    def run_claude(self, argv, labels=(), live=()):
        with mock.patch.object(cli, "_run", return_value="") as run, \
                mock.patch.object(cli, "rex_window_labels", return_value=list(labels)), \
                mock.patch.object(cli, "live_claude_names", return_value=set(live)):
            code, out, _, _ = self.run_main(argv)
        return code, out, run

    def test_claude_opens_a_rex_window_in_this_folder(self) -> None:
        code, out, run = self.run_claude(["c", "clj", "fix", "login"])
        self.assertEqual(code, 0)
        run.assert_called_once_with(
            ["rex", "window", "new", "fix login", "--cwd", os.getcwd(), "--", *cli.launch_argv("clj", "fix login")])
        self.assertIn("new Claude window 'fix login' (clj)", out)

    def test_claude_takes_a_free_name_for_tab_and_session(self) -> None:
        code, out, run = self.run_claude(["c", "test"], labels=["test-2"], live=["test"])
        self.assertEqual(code, 0)
        run.assert_called_once_with(
            ["rex", "window", "new", "test-3", "--cwd", os.getcwd(), "--", *cli.launch_argv("claude", "test-3")])
        self.assertIn("new Claude window 'test-3' (claude)", out)

    def test_plain_claude_tab_keeps_its_name(self) -> None:
        code, _, run = self.run_claude(["c"], labels=["claude"], live=["claude"])
        self.assertEqual(code, 0)
        self.assertEqual(run.call_args.args[0][3], "claude")


class FreeNameTest(unittest.TestCase):
    """A Claude tab's name is free when no live Claude session and no tab has it."""

    def test_free_name(self) -> None:
        self.assertEqual(cli.free_name("test", set()), "test")
        self.assertEqual(cli.free_name("test", {"test"}), "test-2")
        self.assertEqual(cli.free_name("test", {"test", "test-2", "test-3"}), "test-4")

    def test_live_claude_names_skips_ended_sessions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            for folder, pid, name in ((".claude", os.getpid(), "live"), (".claude-jake", os.getpid(), "jake"),
                                      (".claude", 2 ** 22 + 7, "ended")):
                sessions = home / folder / "sessions"
                sessions.mkdir(parents=True, exist_ok=True)
                (sessions / ("%d-%s.json" % (pid, name))).write_text(json.dumps({"pid": pid, "name": name}))
            (home / ".claude" / "sessions" / "broken.json").write_text("{")
            self.assertEqual(cli.live_claude_names(home), {"live", "jake"})

    def test_free_name_command(self) -> None:
        out = io.StringIO()
        with mock.patch.object(cli, "live_claude_names", return_value={"test"}), redirect_stdout(out):
            code = cli.main(["free-name", "test", "test-2", "other"])
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue(), "test-3\n")


class StatuslineTest(unittest.TestCase):
    """terminal-max statusline: the auto-accept marker for Claude Code's status line."""

    def run_line(self, argv, env, rex_mode=None, tui=None, hc_labels=None, hc_error=None, stdin='{"model":{}}'):
        out = io.StringIO()
        def fake_hc(*args, **kwargs):
            if hc_error:
                raise cli.HerdrError(hc_error)
            return {"labels": hc_labels or {}}
        with mock.patch.dict("os.environ", env, clear=True), \
                mock.patch.object(cli.rex_api, "mode_of", return_value=rex_mode), \
                mock.patch.object(cli.accept_state, "load_state", return_value=tui or {}), \
                mock.patch.object(cli, "hc", side_effect=fake_hc), \
                mock.patch("sys.stdin", io.StringIO(stdin)), redirect_stdout(out):
            code = cli.main(["statusline"] + argv)
        return code, out.getvalue()

    def test_rex_pane_armed_for_permissions(self) -> None:
        self.assertEqual(self.run_line([], {"REX_BLOCK": "block:1"}, rex_mode="permissions"), (0, "🔐 permissions\n"))

    def test_herdr_core_terminal_armed(self) -> None:
        self.assertEqual(self.run_line([], {"HC_TERMINAL_ID": "t7"}, hc_labels={"accept": "all"}), (0, "⚡ auto-accept\n"))

    def test_herdr_tui_pane_armed(self) -> None:
        tui = {"w1:p2": mock.Mock(mode="permissions")}
        self.assertEqual(self.run_line([], {"HERDR_PANE_ID": "w1:p2"}, tui=tui), (0, "🔐 permissions\n"))

    def test_not_armed_prints_nothing(self) -> None:
        self.assertEqual(self.run_line([], {"REX_BLOCK": "block:1"}), (0, ""))
        self.assertEqual(self.run_line([], {}), (0, ""))

    def test_herdr_core_error_prints_nothing(self) -> None:
        self.assertEqual(self.run_line([], {"HC_TERMINAL_ID": "t7"}, hc_error="timed out"), (0, ""))

    def test_wrap_passes_stdin_and_prefixes_the_first_line(self) -> None:
        cmd = "cat >/dev/null; printf 'model line\\nsecond\\n'"
        code, out = self.run_line(["--wrap", cmd], {"REX_BLOCK": "block:1"}, rex_mode="all")
        self.assertEqual((code, out), (0, "⚡ auto-accept  model line\nsecond\n"))
        _, out = self.run_line(["--wrap", "cat"], {"REX_BLOCK": "block:1"}, stdin='{"x": 1}')
        self.assertEqual(out, '{"x": 1}')

    def test_wrap_failure_still_shows_the_marker(self) -> None:
        _, out = self.run_line(["--wrap", "exit 3"], {"REX_BLOCK": "block:1"}, rex_mode="permissions")
        self.assertEqual(out, "🔐 permissions\n")

    def test_settings_command_wraps_an_existing_one(self) -> None:
        self.assertEqual(cli.statusline_command("/bin/tm", None), "/bin/tm statusline")
        self.assertEqual(cli.statusline_command("/bin/tm", "npx -y ccstatusline@latest"),
                         "/bin/tm statusline --wrap 'npx -y ccstatusline@latest'")
        self.assertIsNone(cli.statusline_command("/bin/tm", "/bin/tm statusline --wrap x"))


class StatuslineInstallTest(unittest.TestCase):
    SETTINGS = '{\n  "env": {"A": "1"},\n  "statusLine": {\n    "type": "command",\n    "command": "npx -y ccstatusline@latest",\n    "padding": 0\n  },\n  "theme": "dark"\n}\n'

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "settings.json"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_existing_status_line_is_left_alone_without_wrap(self) -> None:
        self.path.write_text(self.SETTINGS)
        changed, message = cli.install_statusline(self.path, "/bin/tm", wrap=False)
        self.assertFalse(changed)
        self.assertEqual(self.path.read_text(), self.SETTINGS)
        self.assertIn("statusline-install --wrap", message)

    def test_wrap_edits_only_the_command(self) -> None:
        self.path.write_text(self.SETTINGS)
        changed, _ = cli.install_statusline(self.path, "/bin/tm", wrap=True)
        self.assertTrue(changed)
        text = self.path.read_text()
        self.assertEqual(text, self.SETTINGS.replace(
            '"npx -y ccstatusline@latest"',
            json.dumps("/bin/tm statusline --wrap 'npx -y ccstatusline@latest'") + ',\n    "refreshInterval": %d' % cli.STATUSLINE_REFRESH))
        self.assertEqual((self.path.parent / "settings.json.terminal-max-backup").read_text(), self.SETTINGS)
        self.assertEqual(cli.install_statusline(self.path, "/bin/tm", wrap=True)[0], False)

    def test_wrap_adds_a_refresh_interval(self) -> None:
        # Arming happens outside Claude; without an interval the marker waits for Claude's next event.
        self.path.write_text(self.SETTINGS)
        cli.install_statusline(self.path, "/bin/tm", wrap=True)
        line = json.loads(self.path.read_text())["statusLine"]
        self.assertEqual(line["refreshInterval"], cli.STATUSLINE_REFRESH)
        self.assertEqual(line["padding"], 0)

    def test_existing_refresh_interval_is_kept(self) -> None:
        self.path.write_text(self.SETTINGS.replace('"padding": 0', '"padding": 0,\n    "refreshInterval": 10'))
        cli.install_statusline(self.path, "/bin/tm", wrap=True)
        self.assertEqual(json.loads(self.path.read_text())["statusLine"]["refreshInterval"], 10)

    def test_already_wrapped_gets_the_missing_interval(self) -> None:
        self.path.write_text(self.SETTINGS.replace('"npx -y ccstatusline@latest"', '"/bin/tm statusline --wrap x"'))
        changed, _ = cli.install_statusline(self.path, "/bin/tm", wrap=False)
        self.assertTrue(changed)
        line = json.loads(self.path.read_text())["statusLine"]
        self.assertEqual((line["command"], line["refreshInterval"]), ("/bin/tm statusline --wrap x", cli.STATUSLINE_REFRESH))

    def test_no_status_line_gets_ours(self) -> None:
        self.path.write_text('{\n  "theme": "dark"\n}\n')
        changed, _ = cli.install_statusline(self.path, "/bin/tm", wrap=False)
        self.assertTrue(changed)
        data = json.loads(self.path.read_text())
        self.assertEqual(data["theme"], "dark")
        self.assertEqual(data["statusLine"], {"type": "command", "command": "/bin/tm statusline", "padding": 0, "refreshInterval": cli.STATUSLINE_REFRESH})

    def test_missing_file_is_created(self) -> None:
        changed, _ = cli.install_statusline(self.path, "/bin/tm", wrap=False)
        self.assertTrue(changed)
        self.assertEqual(json.loads(self.path.read_text())["statusLine"]["command"], "/bin/tm statusline")

    def test_unreadable_settings_change_nothing(self) -> None:
        self.path.write_text("{ not json")
        changed, message = cli.install_statusline(self.path, "/bin/tm", wrap=True)
        self.assertFalse(changed)
        self.assertEqual(self.path.read_text(), "{ not json")
        self.assertIn("not changed", message)


class SplitTest(unittest.TestCase):
    def test_split_uses_the_terminal_pane(self) -> None:
        spaces = [space("api", tab("tb1", "fix", terminal("t9")))]
        calls = []
        with mock.patch.object(cli, "app_spaces", return_value=spaces), mock.patch.object(
            cli, "app_do", side_effect=lambda command, **args: calls.append((command, args))
        ), redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["v", "t9"]), 0)
            self.assertEqual(cli.main(["split-down", "t9"]), 0)
        self.assertEqual(
            calls,
            [("pane.split", {"direction": "right", "pane": "p-t9"}), ("pane.split", {"direction": "down", "pane": "p-t9"})],
        )

    def test_split_of_a_hidden_terminal(self) -> None:
        with mock.patch.object(cli, "app_spaces", return_value=[]), redirect_stderr(io.StringIO()) as err:
            self.assertEqual(cli.main(["h", "t9"]), 1)
        self.assertIn("not shown in the Herdr window", err.getvalue())


class AgentsTest(unittest.TestCase):
    def test_agents_with_tab_labels(self) -> None:
        s = space("api", tab("tb1", "1", terminal("t1", app="claude-code"), terminal("t2")), tab("tb2", "fix", terminal("t3", app="pi")))
        self.assertEqual([(label, e["terminal"]) for label, e in cli.agents_in(s)], [("tab 1", "t1"), ("tab 2 fix", "t3")])


if __name__ == "__main__":
    unittest.main()
