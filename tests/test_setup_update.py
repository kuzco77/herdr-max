"""`./setup update` against throwaway git repos: only a clean checkout on main fast-forwards."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SETUP = Path(__file__).resolve().parents[1] / "setup"
APPLY = "  _apply-update) apply_update ;;\n"
STUB = '  _apply-update) echo APPLIED; rmdir "$update_lock" ;;\n'


class SetupUpdateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.env = {
            "HOME": str(self.home),
            "PATH": os.environ["PATH"],
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
            "GIT_CONFIG_GLOBAL": "/dev/null",
        }
        self.origin = self.tmp / "origin.git"
        self.git(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.origin))
        self.author = self.clone("author")
        shutil.copy(SETUP, self.author / "setup")
        self.git(self.author, "add", "setup")
        self.git(self.author, "commit", "-q", "-m", "init")
        self.git(self.author, "push", "-q", "origin", "main")
        self.checkout = self.clone("checkout")

    def git(self, cwd: Path, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=cwd, env=self.env, check=True, capture_output=True, text=True).stdout

    def clone(self, name: str) -> Path:
        self.git(self.tmp, "clone", "-q", str(self.origin), name)
        return self.tmp / name

    def push_new_setup(self) -> str:
        """Publishes a setup whose _apply-update only reports, so nothing gets installed."""
        text = (self.author / "setup").read_text()
        self.assertIn(APPLY, text)
        (self.author / "setup").write_text(text.replace(APPLY, STUB))
        self.git(self.author, "commit", "-q", "-am", "stub apply")
        self.git(self.author, "push", "-q", "origin", "main")
        return self.git(self.author, "rev-parse", "HEAD").strip()

    def update(self, checkout: Path = None) -> subprocess.CompletedProcess:
        return subprocess.run(["bash", str((checkout or self.checkout) / "setup"), "update"],
                              env=self.env, capture_output=True, text=True, timeout=60)

    def head(self) -> str:
        return self.git(self.checkout, "rev-parse", "HEAD").strip()

    def lock(self) -> Path:
        return self.home / ".local/state/terminal-max/update.lock"

    def test_up_to_date(self) -> None:
        result = self.update()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("up to date", result.stdout)
        self.assertFalse(self.lock().exists())

    def test_fast_forwards_and_runs_the_new_setup(self) -> None:
        new = self.push_new_setup()
        result = self.update()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.head(), new)
        self.assertIn("stub apply", result.stdout)
        self.assertIn("APPLIED", result.stdout)
        self.assertFalse(self.lock().exists())

    def test_other_branch_is_left_alone(self) -> None:
        self.push_new_setup()
        self.git(self.checkout, "switch", "-q", "-c", "feature")
        before = self.head()
        result = self.update()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("'feature', not main", result.stdout)
        self.assertEqual(self.head(), before)

    def test_uncommitted_changes_are_left_alone(self) -> None:
        self.push_new_setup()
        before = self.head()
        with open(self.checkout / "setup", "a") as setup:
            setup.write("# local edit\n")
        result = self.update()
        self.assertIn("uncommitted changes", result.stdout)
        self.assertEqual(self.head(), before)

    def test_local_commits_are_left_alone(self) -> None:
        self.push_new_setup()
        (self.checkout / "note").write_text("x\n")
        self.git(self.checkout, "add", "note")
        self.git(self.checkout, "commit", "-q", "-m", "local")
        before = self.head()
        result = self.update()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("commits that origin/main does not", result.stderr)
        self.assertEqual(self.head(), before)

    def test_a_running_update_is_not_doubled(self) -> None:
        self.push_new_setup()
        before = self.head()
        self.lock().mkdir(parents=True)
        result = self.update()
        self.assertIn("another update is running", result.stdout)
        self.assertEqual(self.head(), before)
        self.assertTrue(self.lock().exists())

    def test_a_copy_without_git_is_skipped(self) -> None:
        copy = self.tmp / "copy"
        copy.mkdir()
        shutil.copy(SETUP, copy / "setup")
        result = self.update(copy)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("not a git checkout", result.stdout)

    def test_a_copy_inside_another_repo_is_skipped(self) -> None:
        self.push_new_setup()
        copy = self.checkout / "share" / "terminal-max"
        copy.mkdir(parents=True)
        shutil.copy(SETUP, copy / "setup")
        before = self.head()
        result = self.update(copy)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("not a git checkout", result.stdout)
        self.assertEqual(self.head(), before)


if __name__ == "__main__":
    unittest.main()
