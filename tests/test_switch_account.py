"""/switch-account: resume the current Claude session under another account."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "claude" / "skills" / "switch-account" / "scripts" / "switch.sh"
SESSION = "0f8e5b2a-1111-4222-8333-444455556666"


class SwitchAccountTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.work = self.home / "work dir"
        self.work.mkdir()
        project = self.home / ".claude" / "projects" / "-work-dir"
        project.mkdir(parents=True)
        lines = [
            json.dumps({"type": "custom-title", "customTitle": "fix login"}),
            json.dumps({"type": "user", "cwd": str(self.work)}),
            json.dumps({"type": "user", "cwd": "/somewhere/else"}),
        ]
        (project / f"{SESSION}.jsonl").write_text("\n".join(lines) + "\n")
        self.env = {
            "HOME": str(self.home),
            "PATH": os.environ["PATH"],
            "CLAUDE_CODE_SESSION_ID": SESSION,
            "CLAUDE_PID": "4242",
        }

    def tearDown(self):
        self.tmp.cleanup()

    def run_script(self, *args: str, **env: str) -> subprocess.CompletedProcess:
        merged = {**self.env, **env}
        merged = {k: v for k, v in merged.items() if v is not None}
        return subprocess.run(["bash", str(SCRIPT), *args], env=merged, capture_output=True, text=True)

    def test_dry_run_resumes_in_the_session_folder(self) -> None:
        r = self.run_script("--dry-run", "cld")
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = r.stdout.splitlines()
        self.assertEqual(lines[:3], [f"session={SESSION}", f"cwd={self.work}", "alias=cld"])
        argv = lines[3:]
        self.assertEqual(argv[:2], ["zsh", "-ic"])
        self.assertIn('cld --resume "$1"; exec zsh -i', argv[2])
        self.assertIn('kill -0 "$2"', argv[2])
        self.assertEqual(argv[3:], ["switch-account", SESSION, "4242"])

    def test_session_id_is_an_argument_not_shell(self) -> None:
        r = self.run_script("--dry-run", "clj")
        self.assertNotIn(SESSION, r.stdout.splitlines()[5])

    def test_account_dir_session_found_through_its_config_dir(self) -> None:
        jake = self.home / ".claude-jake"
        jake.mkdir()
        (jake / "projects").symlink_to(self.home / ".claude" / "projects")
        r = self.run_script("--dry-run", "claude", CLAUDE_CONFIG_DIR=str(jake))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("alias=claude", r.stdout)

    def test_same_account_is_refused(self) -> None:
        r = self.run_script("--dry-run", "claude")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("already runs as claude", r.stderr)

    def test_unknown_account_is_refused(self) -> None:
        r = self.run_script("--dry-run", "clx")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("unknown account 'clx'", r.stderr)

    def test_missing_account_shows_usage(self) -> None:
        r = self.run_script("--dry-run")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("usage:", r.stderr)

    def test_outside_claude_is_refused(self) -> None:
        r = self.run_script("--dry-run", "cld", CLAUDE_CODE_SESSION_ID=None)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("CLAUDE_CODE_SESSION_ID is not set", r.stderr)

    def test_unknown_session_is_refused(self) -> None:
        r = self.run_script("--dry-run", "cld", CLAUDE_CODE_SESSION_ID="nope")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no transcript for session nope", r.stderr)

    def test_transcript_without_a_folder_is_refused(self) -> None:
        transcript = next((self.home / ".claude" / "projects").glob(f"*/{SESSION}.jsonl"))
        transcript.write_text(json.dumps({"type": "custom-title"}) + "\n")
        r = self.run_script("--dry-run", "cld")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("cannot resolve the session's folder", r.stderr)

    def test_outside_rex_is_refused(self) -> None:
        r = self.run_script("cld", REX_BLOCK=None)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("not inside a Rex pane", r.stderr)


    def test_setup_links_the_skill_into_every_config_folder(self) -> None:
        for name in (".claude", ".claude-acct"):
            (self.home / name).mkdir(exist_ok=True)
            (self.home / name / "settings.json").write_text("{}")
        setup = SCRIPT.parents[4] / "setup"
        env = {"HOME": str(self.home), "PATH": os.environ["PATH"]}
        r = subprocess.run(["bash", str(setup), "_skills", "install"], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        for name in (".claude", ".claude-acct"):
            self.assertEqual(os.readlink(self.home / name / "skills" / "switch-account"), str(SCRIPT.parents[1]))
        r = subprocess.run(["bash", str(setup), "_skills", "uninstall"], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.lexists(self.home / ".claude" / "skills" / "switch-account"))


if __name__ == "__main__":
    unittest.main()
