"""Parametrized Workspace contract tests for LocalGitWorkspace and a stub workspace."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from agenttrial.adapters import LocalGitWorkspace
from agenttrial.contracts import DiffStats, Workspace


class _InMemoryWorkspace:
    def __init__(self) -> None:
        self._seq = 0
        self._history: dict[Path, list[tuple[str, dict[str, bytes]]]] = {}
        self._head: dict[Path, str] = {}

    def _snap(self, path: Path) -> dict[str, bytes]:
        return {
            p.relative_to(path).as_posix(): p.read_bytes()
            for p in sorted(path.rglob("*"))
            if p.is_file()
        }

    def _next_sha(self) -> str:
        self._seq += 1
        return f"{self._seq:040x}"

    def prepare(self, path: Path, base_commit: str | None = None) -> None:
        path.mkdir(parents=True, exist_ok=True)
        sha = base_commit or self._next_sha()
        self._history[path] = [(sha, self._snap(path))]
        self._head[path] = sha

    def init_from_commit(self, source_path: Path, commit: str, dest_path: Path) -> None:
        if dest_path.exists():
            shutil.rmtree(dest_path)
        dest_path.mkdir(parents=True, exist_ok=True)
        hist = self._history[source_path]
        snap = next(s for sha, s in hist if sha == commit)
        for rel, data in snap.items():
            target = dest_path / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        self._history[dest_path] = list(hist)
        self._head[dest_path] = commit

    def current_commit(self, path: Path) -> str:
        return self._head[path]

    def commit_task(self, path: Path, task_id: str) -> str:
        _ = task_id
        sha = self._next_sha()
        self._history[path].append((sha, self._snap(path)))
        self._head[path] = sha
        return sha

    def reset_to_commit(self, path: Path, commit: str) -> None:
        for item in list(path.iterdir()):
            if item.is_dir():
                shutil.rmtree(item)
            else:
                item.unlink()
        snap = next(s for sha, s in self._history[path] if sha == commit)
        for rel, data in snap.items():
            target = path / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        self._head[path] = commit

    def diff_stats(self, path: Path, base_commit: str) -> DiffStats:
        base = next(s for sha, s in self._history[path] if sha == base_commit)
        cur = self._snap(path)
        changed = sum(1 for k in set(base) | set(cur) if base.get(k) != cur.get(k))
        return DiffStats(files_changed=changed, lines_added=changed, lines_deleted=0)

    def export_clean(self, path: Path, dest_path: Path) -> None:
        if dest_path.exists():
            shutil.rmtree(dest_path)
        dest_path.mkdir(parents=True, exist_ok=True)
        for rel, data in self._snap(path).items():
            if rel.startswith("__pycache__/") or rel.endswith(".pyc"):
                continue
            target = dest_path / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)


@pytest.mark.parametrize("factory", [LocalGitWorkspace, _InMemoryWorkspace])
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
