"""terminal-max CLI: the ctrl-a menu as shell commands."""

from __future__ import annotations

import io
import sys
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
