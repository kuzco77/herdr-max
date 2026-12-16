#!/usr/bin/env python3
"""Find the Claude session named like each tab.

usage: sessions.py [--home DIR] NAME...

Prints JSON {name: {"alias", "session", "cwd"}} for every NAME that is a Claude
session name (`claude -n`, /rename). Names without a session are left out.

A session's name is the last "custom-title" record in its transcript; when several
sessions share a name, the most recently written one wins. Its folder is the first
"cwd" it recorded, where `claude --resume` must run.

The accounts share one projects folder (~/.claude-<owner>/projects links to
~/.claude/projects), so the alias comes from the session's "session-owner"
accountUuid matched against each config dir's .claude.json. Named accounts are
checked before plain `claude`, which shares its login with one of them. A session
with no known owner resumes with plain `claude`.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

# alias, config dir relative to home, account file relative to home. Matches main.js
# of terminal-max-claude and the clj / cls / cld functions in ~/.zshrc.local.
ACCOUNTS: List[Tuple[str, str, str]] = [
    ("clj", ".claude-jake", ".claude-jake/.claude.json"),
    ("cls", ".claude-james", ".claude-james/.claude.json"),
    ("cld", ".claude-daniel", ".claude-daniel/.claude.json"),
    ("claude", ".claude", ".claude.json"),
]
DEFAULT_ALIAS = "claude"
MARKERS = (b'"custom-title"', b'"session-owner"')


def account_aliases(home: Path) -> Dict[str, str]:
    """accountUuid -> alias, first account in ACCOUNTS wins."""
    aliases: Dict[str, str] = {}
    for alias, _, account_file in ACCOUNTS:
        try:
            data = json.loads((home / account_file).read_text())
        except (OSError, ValueError):
            continue
        uuid = (data.get("oauthAccount") or {}).get("accountUuid") if isinstance(data, dict) else None
        if uuid and uuid not in aliases:
            aliases[uuid] = alias
    return aliases


def transcripts(home: Path) -> Iterable[Path]:
    """Every session transcript once, though the projects folders are links to one place."""
    seen = set()
    for _, config_dir, _ in ACCOUNTS:
        projects = home / config_dir / "projects"
        try:
            real = projects.resolve(strict=True)
        except OSError:
            continue
        if real in seen:
            continue
        seen.add(real)
        yield from real.glob("*/*.jsonl")


def read_transcript(path: Path) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[str]]:
    """(session id, name, owner accountUuid, first cwd) of one transcript."""
    session = name = owner = cwd = None
    with path.open("rb") as lines:
        for line in lines:
            wanted = any(marker in line for marker in MARKERS) or (cwd is None and b'"cwd"' in line)
            if not wanted:
                continue
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if not isinstance(record, dict):
                continue
            kind = record.get("type")
            if kind == "custom-title" and record.get("customTitle"):
                name = record["customTitle"]
                session = record.get("sessionId") or session
            elif kind == "session-owner":
                owner = record.get("accountUuid") or owner
            if cwd is None and isinstance(record.get("cwd"), str):
                cwd = record["cwd"]
    return session, name, owner, cwd


def find_sessions(home: Path, names: Iterable[str]) -> Dict[str, dict]:
    wanted = {name.strip() for name in names if name.strip()}
    aliases = account_aliases(home)
    found: Dict[str, Tuple[float, dict]] = {}
    for path in transcripts(home):
        try:
            mtime = path.stat().st_mtime
            session, name, owner, cwd = read_transcript(path)
        except OSError:
            continue
        name = name.strip() if name else None
        if not session or not cwd or name not in wanted:
            continue
        if name in found and found[name][0] >= mtime:
            continue
        found[name] = (mtime, {"alias": aliases.get(owner, DEFAULT_ALIAS), "session": session, "cwd": cwd})
    return {name: match for name, (_, match) in found.items()}


def main(argv: List[str]) -> int:
    home = Path.home()
    if argv[:1] == ["--home"]:
        if len(argv) < 2:
            sys.stderr.write("--home needs a folder\n")
            return 2
        home, argv = Path(argv[1]), argv[2:]
    json.dump(find_sessions(home, argv), sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
