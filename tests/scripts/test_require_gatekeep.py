"""Tests for the pre-PR gatekeeper hook (``scripts/hooks/require_gatekeep.py``)."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HOOK_PATH = REPO_ROOT / "scripts" / "hooks" / "require_gatekeep.py"


def _load_hook() -> ModuleType:
    spec = importlib.util.spec_from_file_location("require_gatekeep", HOOK_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    ).stdout.strip()


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    _git(tmp_path, "init", "-q")
    _git(
        tmp_path,
        "-c",
        "user.name=t",
        "-c",
        "user.email=t@example.com",
        "commit",
        "-q",
        "--allow-empty",
        "-m",
        "init",
    )
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _payload(command: str) -> dict[str, object]:
    return {"tool_name": "Bash", "tool_input": {"command": command}}


def test_other_commands_pass_through(repo: Path) -> None:
    hook = _load_hook()
    assert hook.check(_payload("git status")) == (0, "")
    assert hook.check({"tool_input": "not-a-dict"}) == (0, "")


def test_pr_create_blocked_without_pass_then_allowed_for_head_only(repo: Path) -> None:
    hook = _load_hook()
    code, message = hook.check(_payload("unset X; gh pr create --base main --title t"))
    assert code == hook.BLOCK
    assert "gatekeeper" in message

    git_dir = Path(_git(repo, "rev-parse", "--git-dir"))
    if not git_dir.is_absolute():
        git_dir = repo / git_dir
    (git_dir / "gatekeep-pass").write_text(_git(repo, "rev-parse", "HEAD") + "\n")
    assert hook.check(_payload("gh pr create --fill")) == (0, "")

    _git(
        repo,
        "-c",
        "user.name=t",
        "-c",
        "user.email=t@example.com",
        "commit",
        "-q",
        "--allow-empty",
        "-m",
        "next",
    )
    assert hook.check(_payload("gh pr create --fill"))[0] == hook.BLOCK


def test_hook_script_exit_codes_via_stdin(repo: Path) -> None:
    run = subprocess.run(
        [sys.executable, str(HOOK_PATH)],
        input=json.dumps(_payload("gh pr create")),
        capture_output=True,
        text=True,
        check=False,
    )
    assert run.returncode == 2
    assert "gatekeeper" in run.stderr
    ok = subprocess.run(
        [sys.executable, str(HOOK_PATH)],
        input="not json",
        capture_output=True,
        text=True,
        check=False,
    )
    assert ok.returncode == 0
