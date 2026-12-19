"""install-supervisor.sh on macOS against a stub launchctl that is slow to drop the job."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "install-supervisor.sh"

LAUNCHCTL = """#!/bin/bash
log="$STUB_DIR/calls"
echo "$*" >> "$log"
case "$1" in
  print)
    [ "$(grep -c '^print' "$log")" -le "${PRINT_BUSY:-0}" ] && exit 0
    exit 113 ;;
  bootstrap)
    if [ "$(grep -c '^bootstrap' "$log")" -le "${BOOTSTRAP_FAILS:-0}" ]; then
      echo "Bootstrap failed: 5: Input/output error" >&2
      exit 5
    fi ;;
esac
exit 0
"""


class InstallLaunchdTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="install-supervisor-test-"))
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        for name, body in (("launchctl", LAUNCHCTL), ("uname", "#!/bin/sh\necho Darwin\n"), ("hc", "#!/bin/sh\n")):
            path = self.bin / name
            path.write_text(body)
            path.chmod(0o755)
        python3 = shutil.which("python3")
        assert python3
        self.path = f"{self.bin}:{Path(python3).parent}:/usr/bin:/bin"

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def install(self, print_busy: int, bootstrap_fails: int) -> subprocess.CompletedProcess:
        env = {
            "HOME": str(self.tmp / "home"),
            "PATH": self.path,
            "STUB_DIR": str(self.tmp),
            "PRINT_BUSY": str(print_busy),
            "BOOTSTRAP_FAILS": str(bootstrap_fails),
        }
        return subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=60)

    def calls(self, verb: str) -> int:
        return sum(1 for line in (self.tmp / "calls").read_text().splitlines() if line.split()[0] == verb)

    def test_waits_for_the_old_job_and_retries_bootstrap(self) -> None:
        result = self.install(print_busy=2, bootstrap_fails=2)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls("print"), 3)
        self.assertEqual(self.calls("bootstrap"), 3)
        self.assertEqual(self.calls("kickstart"), 1)
        self.assertTrue((self.tmp / "home" / "Library" / "LaunchAgents" / "dev.kuzco77.terminal-max-supervisor.plist").is_file())

    def test_gives_up_after_five_bootstraps_with_launchctl_error(self) -> None:
        result = self.install(print_busy=0, bootstrap_fails=99)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("launchctl bootstrap failed 5 times: Bootstrap failed: 5: Input/output error", result.stderr)
        self.assertEqual(self.calls("bootstrap"), 5)
        self.assertEqual(self.calls("kickstart"), 0)


if __name__ == "__main__":
    unittest.main()
