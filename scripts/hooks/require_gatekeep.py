"""Claude Code PreToolUse hook: block ``gh pr create`` until the gatekeeper passed on HEAD.

Reads the hook payload (JSON) from stdin. For a shell command that opens a pull
request, it compares ``<git-dir>/gatekeep-pass`` with the current ``HEAD``. Exit code
``2`` blocks the command and shows the message to the agent; ``0`` lets it through.
See ``.claude/skills/gatekeep/SKILL.md``.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

_PR_CREATE_RE = re.compile(r"\bgh\s+pr\s+create\b")
BLOCK = 2


def _git(*args: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", *args],
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip()


def check(payload: dict[str, object]) -> tuple[int, str]:
    """Return ``(exit_code, message)`` for one hook payload."""
    tool_input = payload.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str) or not _PR_CREATE_RE.search(command):
        return 0, ""
    head = _git("rev-parse", "HEAD")
    git_dir = _git("rev-parse", "--git-dir")
    if head is None or git_dir is None:
        return 0, ""
    marker = Path(git_dir) / "gatekeep-pass"
    recorded = marker.read_text(encoding="utf-8").strip() if marker.is_file() else ""
    if recorded == head:
        return 0, ""
    return BLOCK, (
        "Blocked: the gatekeeper has not passed on the current commit "
        f"({head[:8]}). Run the gatekeeper first (.claude/skills/gatekeep/SKILL.md, "
        "or the 'gatekeeper' agent), fix its findings, and record the pass. "
        "Any new commit needs a new pass."
    )


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    if not isinstance(payload, dict):
        return 0
    code, message = check(payload)
    if message:
        sys.stderr.write(message + "\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
