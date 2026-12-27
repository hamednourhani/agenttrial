"""Data from ``examples/minimal-v1`` (the repo's own toy suite) for tests."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE_DIR = REPO_ROOT / "examples" / "minimal-v1"


def solution_files() -> dict[str, dict[str, str]]:
    """Per task, the files that make the toy suite's scenarios pass (from its stub script)."""
    script = json.loads((EXAMPLE_DIR / "stub_script.json").read_text(encoding="utf-8"))
    return {t["task_id"]: dict(t["files"]) for t in script["tasks"]}


def copy_suite(dest: Path) -> Path:
    shutil.copytree(EXAMPLE_DIR, dest)
    return dest
