"""Tab name -> Claude session lookup for the restore dialog."""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "claude" / "herdr-app" / "terminal-max-claude-restore"))

import sessions  # noqa: E402

JAKE = "uuid-jake"
JAMES = "uuid-james"


def record(**fields) -> str:
    return json.dumps(fields)


class SessionsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.projects = self.home / ".claude" / "projects"
        self.projects.mkdir(parents=True)
        for config_dir in (".claude-jake", ".claude-james", ".claude-daniel"):
            (self.home / config_dir).mkdir()
            (self.home / config_dir / "projects").symlink_to(self.projects)
        self.account(".claude.json", JAKE)
        self.account(".claude-jake/.claude.json", JAKE)
        self.account(".claude-james/.claude.json", JAMES)

    def tearDown(self):
        self.tmp.cleanup()

    def account(self, relative: str, uuid: str) -> None:
        (self.home / relative).write_text(json.dumps({"oauthAccount": {"accountUuid": uuid, "emailAddress": "x"}}))

    def transcript(self, session: str, lines, mtime: float = 1000.0, project: str = "-repo") -> Path:
        folder = self.projects / project
        folder.mkdir(exist_ok=True)
        path = folder / ("%s.jsonl" % session)
        path.write_text("\n".join(lines) + "\n")
        os.utime(path, (mtime, mtime))
        return path

    def named(self, session: str, name: str, owner=None, cwd="/repo", mtime=1000.0) -> Path:
        lines = [record(type="user", cwd=cwd, sessionId=session)]
        if owner:
            lines.append(record(type="session-owner", accountUuid=owner, sessionId=session))
        lines.append(record(type="custom-title", customTitle=name, sessionId=session))
        return self.transcript(session, lines, mtime)

    def test_matches_name_to_session_alias_and_folder(self):
        self.named("s1", "fix login", owner=JAMES, cwd="/work/app")
        self.assertEqual(
            sessions.find_sessions(self.home, ["fix login"]),
            {"fix login": {"alias": "cls", "session": "s1", "cwd": "/work/app"}},
        )

    def test_names_without_a_session_are_left_out(self):
        self.named("s1", "fix login", owner=JAMES)
        self.assertEqual(sessions.find_sessions(self.home, ["editor", "1"]), {})

    def test_named_account_beats_plain_claude_on_a_shared_login(self):
        self.named("s1", "x", owner=JAKE)
        self.assertEqual(sessions.find_sessions(self.home, ["x"])["x"]["alias"], "clj")

    def test_unknown_or_missing_owner_resumes_with_plain_claude(self):
        self.named("s1", "a", owner="someone-else")
        self.named("s2", "b")
        found = sessions.find_sessions(self.home, ["a", "b"])
        self.assertEqual(found["a"]["alias"], "claude")
        self.assertEqual(found["b"]["alias"], "claude")

    def test_last_rename_is_the_name(self):
        self.transcript("s1", [
            record(type="user", cwd="/repo"),
            record(type="custom-title", customTitle="old", sessionId="s1"),
            record(type="custom-title", customTitle="new", sessionId="s1"),
        ])
        self.assertEqual(list(sessions.find_sessions(self.home, ["old", "new"])), ["new"])

    def test_newest_session_wins_a_shared_name(self):
        self.named("old", "x", mtime=1000.0)
        self.named("new", "x", mtime=2000.0)
        self.named("older", "x", mtime=500.0)
        self.assertEqual(sessions.find_sessions(self.home, ["x"])["x"]["session"], "new")

    def test_first_cwd_is_the_session_folder(self):
        self.transcript("s1", [
            record(type="user", cwd="/first"),
            record(type="user", cwd="/later"),
            record(type="custom-title", customTitle="x", sessionId="s1"),
        ])
        self.assertEqual(sessions.find_sessions(self.home, ["x"])["x"]["cwd"], "/first")

    def test_linked_projects_are_read_once_and_broken_files_skipped(self):
        self.named("s1", "x")
        (self.projects / "-repo" / "gone.jsonl").symlink_to(self.home / "missing.jsonl")
        self.transcript("bad", ["not json", "{", record(type="custom-title", customTitle="y", sessionId="bad")])
        self.assertEqual(set(sessions.find_sessions(self.home, ["x", "y"])), {"x"})

    def test_tab_names_are_trimmed(self):
        self.named("s1", "x")
        self.assertEqual(list(sessions.find_sessions(self.home, ["  x "])), ["x"])

    def test_main_prints_json(self):
        self.named("s1", "fix login", owner=JAMES)
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(sessions.main(["--home", str(self.home), "fix login", "nope"]), 0)
        self.assertEqual(json.loads(out.getvalue()), {"fix login": {"alias": "cls", "session": "s1", "cwd": "/repo"}})


if __name__ == "__main__":
    unittest.main()
