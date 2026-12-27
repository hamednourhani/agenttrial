"""Parametrized Workspace contract tests for LocalGitWorkspace and the fake kit workspace."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from agenttrial.adapters import LocalGitWorkspace
from agenttrial.contracts import Workspace
from fakekit import FakeWorkspace


@pytest.mark.parametrize("factory", [LocalGitWorkspace, FakeWorkspace])
def test_workspace_contract_lifecycle(factory: Callable[[], Workspace], tmp_path: Path) -> None:
    ws = factory()
    repo = tmp_path / "ws"
    ws.prepare(repo)
    base_sha = ws.current_commit(repo)
    assert len(base_sha) == 40

    (repo / "app").mkdir()
    (repo / "app" / "__init__.py").write_text("x = 1\ny = 2\n", encoding="utf-8")
    stats = ws.diff_stats(repo, base_sha)
    assert stats.files_changed == 1
    assert stats.lines_added >= 1

    task_sha = ws.commit_task(repo, "task_01")
    assert task_sha != base_sha

    (repo / "broken.py").write_text("bad\n", encoding="utf-8")
    ws.reset_to_commit(repo, task_sha)
    assert not (repo / "broken.py").exists()
    assert (repo / "app" / "__init__.py").is_file()

    fork = tmp_path / "fork"
    ws.init_from_commit(repo, task_sha, fork)
    assert ws.current_commit(fork) == task_sha
    assert (fork / "app" / "__init__.py").is_file()

    (repo / "__pycache__").mkdir()
    (repo / "__pycache__" / "mod.pyc").write_bytes(b"00")
    export_dir = tmp_path / "export"
    ws.export_clean(repo, export_dir)
    assert (export_dir / "app" / "__init__.py").is_file()
    assert not (export_dir / ".git").exists()
    assert not (export_dir / "__pycache__").exists()


def test_local_git_uses_pinned_identity_and_preserves_history(tmp_path: Path) -> None:
    ws = LocalGitWorkspace()
    src = tmp_path / "src"
    ws.prepare(src)
    (src / "a.txt").write_text("hello\n", encoding="utf-8")
    c1 = ws.commit_task(src, "task_01")

    author = subprocess.run(
        ["git", "-C", str(src), "log", "-1", "--format=%an <%ae>"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    assert author == "agenttrial <agenttrial@local>"

    dest = tmp_path / "dest"
    ws.init_from_commit(src, c1, dest)
    log_count = subprocess.run(
        ["git", "-C", str(dest), "rev-list", "--count", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    assert int(log_count) == 2
