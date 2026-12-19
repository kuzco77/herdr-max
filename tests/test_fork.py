"""fork-question / fork-done scripts and their ./setup install, against stub rex / hc / herdr-app / claude."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SETUP = REPO / "setup"
SKILLS = REPO / "fork" / "skills"
OPEN = SKILLS / "fork-question" / "scripts" / "fork-open.sh"
CLOSE = SKILLS / "fork-done" / "scripts" / "fork-close.sh"
BASH = os.environ.get("TEST_BASH", "bash")
SID = "11111111-2222-3333-4444-555555555555"

STUB = """#!/usr/bin/env python3
import json, os, sys
name = os.path.basename(sys.argv[0])
with open(os.environ["STUB_LOG"], "a") as f:
    f.write(json.dumps([name, *sys.argv[1:]]) + "\\n")
if name == "rex" and sys.argv[1:2] == ["split"]:
    print(json.dumps({"block_ids": ["block:new"]}))
if name == "rex" and sys.argv[1:3] == ["block", "inspect"] and os.environ.get("STUB_PARENT_GONE"):
    sys.exit(1)
"""


class ForkTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        for name in ("rex", "hc", "herdr-app", "claude"):
            path = self.bin / name
            path.write_text(STUB)
            path.chmod(0o755)
        self.log = self.tmp / "calls.log"
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.env = {"HOME": str(self.home), "PATH": f"{self.bin}:{os.environ['PATH']}", "STUB_LOG": str(self.log)}

    def calls(self, name: str) -> list[list[str]]:
        if not self.log.exists():
            return []
        rows = [json.loads(line) for line in self.log.read_text().splitlines()]
        return [row[1:] for row in rows if row[0] == name]

    def run_script(self, script: Path, *args: str, **env: str) -> subprocess.CompletedProcess:
        return subprocess.run([BASH, str(script), *args], env={**self.env, **env},
                              capture_output=True, text=True, timeout=30)


class ForkOpenTest(ForkTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.work = self.tmp / "work"
        self.work.mkdir()
        self.config = self.home / ".claude-acct"
        self.config.mkdir()
        shared = self.tmp / "shared-projects" / "-work"
        shared.mkdir(parents=True)
        (self.config / "projects").symlink_to(shared.parent)
        (shared / f"{SID}.jsonl").write_text(
            "not json\n" + json.dumps({"type": "summary"}) + "\n" + json.dumps({"cwd": str(self.work)}) + "\n"
        )
        self.env.update(CLAUDE_CODE_SESSION_ID=SID, CLAUDE_CONFIG_DIR=str(self.config))

    def test_rex_split_resumes_a_fork_of_this_session(self) -> None:
        question = 'what is "X" in $HOME?'
        result = self.run_script(OPEN, question, REX_BLOCK="block:parent")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("pane=block:new", result.stdout)
        (split,) = self.calls("rex")
        rex_args, claude_args = split[: split.index("--")], split[split.index("--") + 1:]
        self.assertEqual(rex_args[:3], ["split", "-b", "block:parent"])
        self.assertIn("--split=right", rex_args)
        self.assertEqual(rex_args[rex_args.index("-c") + 1], str(self.work))
        envs = [rex_args[i + 1] for i, arg in enumerate(rex_args) if arg == "--env"]
        self.assertIn(f"CLAUDE_CONFIG_DIR={self.config}", envs)
        self.assertIn("FORK_MUX=rex", envs)
        self.assertIn("FORK_PARENT=block:parent", envs)
        self.assertIn("FORK_DEPTH=1", envs)
        self.assertTrue(any(e.startswith(f"FORK_SUMMARY={self.config}/forks/") for e in envs))
        self.assertEqual(claude_args[0], str(self.bin / "claude"))
        self.assertEqual(claude_args[1:4], ["--resume", SID, "--fork-session"])
        branch = claude_args[claude_args.index("--session-id") + 1]
        self.assertRegex(branch, r"^[0-9a-f-]{36}$")
        self.assertNotEqual(branch, SID)
        self.assertEqual(claude_args[-2:], ["--", question])
        self.assertTrue((self.config / "forks").is_dir())

    def test_a_branch_of_a_branch_splits_below(self) -> None:
        result = self.run_script(OPEN, REX_BLOCK="block:parent", FORK_DEPTH="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        (split,) = self.calls("rex")
        self.assertIn("--split=below", split)
        self.assertIn("FORK_DEPTH=2", split)
        self.assertEqual(split[-2:], ["--name", "fork"], "no question: no prompt argument")

    def test_split_flag_overrides_the_default_direction(self) -> None:
        result = self.run_script(OPEN, "--below", "why?", REX_BLOCK="block:parent")
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.run_script(OPEN, "--right", REX_BLOCK="block:parent", FORK_DEPTH="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.run_script(OPEN, "--below", "why?", HC_TERMINAL_ID="t4")
        self.assertEqual(result.returncode, 0, result.stderr)
        first, nested = self.calls("rex")
        self.assertIn("--split=below", first)
        self.assertEqual(first[-2:], ["--", "why?"], "the flag is not part of the question")
        self.assertIn("--split=right", nested)
        self.assertEqual(nested[-2:], ["--name", "fork"])
        _, opened = self.calls("herdr-app")
        self.assertEqual(opened[opened.index("--place") + 1], "down")

    def test_long_dashed_question_keeps_a_short_label_and_the_full_prompt(self) -> None:
        question = "-p flag vs --print:\nwhich one should I use for scripts in CI?"
        result = self.run_script(OPEN, question, REX_BLOCK="block:parent")
        self.assertEqual(result.returncode, 0, result.stderr)
        (split,) = self.calls("rex")
        label = split[split.index("--label") + 1]
        self.assertEqual(label, "fork: " + "-p flag vs --print: which one should I use"[:40])
        self.assertEqual(split[split.index("--name") + 1], label)
        self.assertEqual(split[-2:], ["--", question])

    def test_default_account_gets_no_config_dir(self) -> None:
        default = self.home / ".claude"
        default.mkdir()
        (default / "projects").symlink_to(self.config / "projects")
        env = {k: v for k, v in self.env.items() if k != "CLAUDE_CONFIG_DIR"}
        result = subprocess.run([BASH, str(OPEN)], env={**env, "REX_BLOCK": "block:parent"},
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        (split,) = self.calls("rex")
        self.assertFalse(any(arg.startswith("CLAUDE_CONFIG_DIR=") for arg in split))
        self.assertTrue(any(arg.startswith(f"FORK_SUMMARY={default}/forks/") for arg in split))

    def test_herdr_opens_a_terminal_beside_the_callers_pane(self) -> None:
        result = self.run_script(OPEN, "why?", HC_TERMINAL_ID="t4")
        self.assertEqual(result.returncode, 0, result.stderr)
        focus, opened = self.calls("herdr-app")
        self.assertEqual(focus, ["do", "pane.focus", "--terminal", "t4"])
        self.assertEqual(opened[:2], ["do", "terminal.open"])
        self.assertEqual(opened[opened.index("--place") + 1], "right")
        self.assertEqual(opened[opened.index("--folder") + 1], str(self.work))
        argv = json.loads(opened[opened.index("--argv") + 1])
        self.assertEqual(argv[:3], ["env", "FORK_MUX=herdr", "FORK_PARENT=t4"])
        self.assertIn(f"CLAUDE_CONFIG_DIR={self.config}", argv)
        self.assertEqual(argv[-2:], ["--", "why?"])
        self.assertIn("label=fork: why?", result.stdout)
        self.assertEqual(self.calls("rex"), [])

    def test_herdr_wins_when_both_are_set(self) -> None:
        result = self.run_script(OPEN, HC_TERMINAL_ID="t4", REX_BLOCK="block:parent")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.calls("herdr-app")), 2)
        self.assertEqual(self.calls("rex"), [])

    def test_transcript_without_cwd_fails(self) -> None:
        (self.config / "projects" / "-work" / f"{SID}.jsonl").write_text('[1]\n{"type": "x"}\n')
        result = self.run_script(OPEN, REX_BLOCK="block:parent")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("cannot resolve", result.stderr)
        self.assertEqual(self.calls("rex"), [])

    def test_outside_claude_code_fails(self) -> None:
        env = {k: v for k, v in self.env.items() if k != "CLAUDE_CODE_SESSION_ID"}
        result = subprocess.run([BASH, str(OPEN)], env={**env, "REX_BLOCK": "block:parent"},
                                capture_output=True, text=True, timeout=30)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("CLAUDE_CODE_SESSION_ID", result.stderr)

    def test_unknown_session_fails(self) -> None:
        result = self.run_script(OPEN, REX_BLOCK="block:parent", CLAUDE_CODE_SESSION_ID="nope")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no transcript", result.stderr)
        self.assertEqual(self.calls("rex"), [])

    def test_outside_a_multiplexer_fails(self) -> None:
        result = self.run_script(OPEN)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not inside Herdr", result.stderr)


class ForkCloseTest(ForkTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.summary = self.tmp / "summary.md"
        self.env.update(FORK_SUMMARY=str(self.summary), FORK_PARENT="block:parent", FORK_MUX="rex",
                        REX_BLOCK="block:branch", FORK_CLOSE_DELAY="0")

    def test_not_a_branch_fails(self) -> None:
        env = {k: v for k, v in self.env.items() if not k.startswith("FORK_")}
        result = subprocess.run([BASH, str(CLOSE)], env=env, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not a fork branch", result.stderr)

    def test_missing_summary_fails_before_sending(self) -> None:
        result = self.run_script(CLOSE)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("summary not written", result.stderr)
        self.assertEqual(self.calls("rex"), [])

    def test_rex_reports_to_the_parent_and_closes_the_branch(self) -> None:
        self.summary.write_text("# Branch\n")
        result = self.run_script(CLOSE)
        self.assertEqual(result.returncode, 0, result.stderr)
        deadline = time.monotonic() + 5
        while ["block", "close", "block:branch"] not in self.calls("rex") and time.monotonic() < deadline:
            time.sleep(0.1)
        calls = self.calls("rex")
        send = next(c for c in calls if c[0] == "send")
        self.assertEqual(send[:3], ["send", "-b", "block:parent"])
        self.assertIn(str(self.summary), send[3])
        self.assertIn(["send-key", "-b", "block:parent", "enter"], calls)
        self.assertIn(["block", "close", "block:branch"], calls)

    def test_keep_leaves_the_branch_open(self) -> None:
        self.summary.write_text("# Branch\n")
        result = self.run_script(CLOSE, "--keep")
        self.assertEqual(result.returncode, 0, result.stderr)
        time.sleep(0.5)
        self.assertNotIn(["block", "close", "block:branch"], self.calls("rex"))

    def test_gone_parent_keeps_the_summary(self) -> None:
        self.summary.write_text("# Branch\n")
        result = self.run_script(CLOSE, STUB_PARENT_GONE="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("summary kept", result.stderr)
        self.assertFalse(any(c[0] == "send" for c in self.calls("rex")))

    def test_herdr_reports_with_hc_send_and_ends_the_branch(self) -> None:
        self.summary.write_text("# Branch\n")
        result = self.run_script(CLOSE, FORK_MUX="herdr", FORK_PARENT="t4", HC_TERMINAL_ID="t9")
        self.assertEqual(result.returncode, 0, result.stderr)
        deadline = time.monotonic() + 5
        while ["kill", "t9"] not in self.calls("hc") and time.monotonic() < deadline:
            time.sleep(0.1)
        send, kill = self.calls("hc")
        self.assertEqual(send[:2], ["send", "t4"])
        self.assertIn("[fork-return]", send[2])
        self.assertEqual(kill, ["kill", "t9"])

    def test_unknown_own_pane_fails_before_sending(self) -> None:
        self.summary.write_text("# Branch\n")
        env = {k: v for k, v in self.env.items() if k != "REX_BLOCK"}
        result = subprocess.run([BASH, str(CLOSE)], env=env, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--keep", result.stderr)
        self.assertEqual(self.calls("rex"), [])


class SetupSkillsTest(ForkTestCase):
    def setup_skills(self, action: str) -> subprocess.CompletedProcess:
        return subprocess.run([BASH, str(SETUP), "_skills", action], env=self.env,
                              capture_output=True, text=True, timeout=30)

    def test_links_into_every_config_folder_and_leaves_others_alone(self) -> None:
        for name in (".claude", ".claude-acct"):
            (self.home / name).mkdir()
            (self.home / name / "settings.json").write_text("{}")
        (self.home / ".claude-router").mkdir()
        own = self.home / ".claude-acct" / "skills" / "fork-done"
        own.mkdir(parents=True)

        result = self.setup_skills("install")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("in 2 Claude config folder(s)", result.stdout)
        self.assertIn("not a terminal-max link", result.stderr)
        for name in ("fork-question", "fork-done"):
            self.assertEqual(os.readlink(self.home / ".claude" / "skills" / name), str(SKILLS / name))
        self.assertEqual(os.readlink(self.home / ".claude-acct" / "skills" / "fork-question"),
                         str(SKILLS / "fork-question"))
        self.assertFalse(own.is_symlink())
        self.assertFalse((self.home / ".claude-router" / "skills").exists())
        self.assertEqual(self.setup_skills("status").stdout, ".claude\n")

        again = self.setup_skills("install")
        self.assertEqual(again.returncode, 0, again.stderr)

        removed = self.setup_skills("uninstall")
        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.assertFalse((self.home / ".claude" / "skills" / "fork-question").exists())
        self.assertFalse((self.home / ".claude-acct" / "skills" / "fork-question").exists())
        self.assertTrue(own.is_dir())
        self.assertEqual(self.setup_skills("status").stdout.strip(), "not installed")

    def test_foreign_links_are_kept_and_old_checkout_links_are_replaced(self) -> None:
        config = self.home / ".claude"
        (config / "skills").mkdir(parents=True)
        (config / "settings.json").write_text("{}")
        foreign = self.tmp / "dotfiles" / "fork-done"
        foreign.mkdir(parents=True)
        (config / "skills" / "fork-done").symlink_to(foreign)
        moved = self.tmp / "old-checkout" / "fork" / "skills" / "fork-question"
        (config / "skills" / "fork-question").symlink_to(moved)

        result = self.setup_skills("install")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("fork-done", result.stderr)
        self.assertEqual(os.readlink(config / "skills" / "fork-done"), str(foreign))
        self.assertEqual(os.readlink(config / "skills" / "fork-question"), str(SKILLS / "fork-question"))
        self.assertEqual(self.setup_skills("status").stdout, "not installed\n")

        (config / "skills" / "fork-question").unlink()
        (config / "skills" / "fork-question").symlink_to(moved)
        removed = self.setup_skills("uninstall")
        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.assertFalse(os.path.lexists(config / "skills" / "fork-question"))
        self.assertEqual(os.readlink(config / "skills" / "fork-done"), str(foreign))

    def test_no_config_folder_is_a_skip(self) -> None:
        result = self.setup_skills("install")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("skipped", result.stdout)


if __name__ == "__main__":
    unittest.main()
