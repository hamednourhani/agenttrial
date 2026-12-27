"""In-memory ``Workspace`` fake: commits are file snapshots, no git, no child processes."""

from __future__ import annotations

import shutil
from pathlib import Path

from agenttrial.contracts import DiffStats

_IGNORED_PREFIXES = ("__pycache__/",)
_IGNORED_SUFFIXES = (".pyc",)


def _is_ignored(rel: str) -> bool:
    return rel.startswith(_IGNORED_PREFIXES) or rel.endswith(_IGNORED_SUFFIXES)


class FakeWorkspace:
    """Implements the ``Workspace`` protocol with deterministic 40-hex commit ids."""

    def __init__(self) -> None:
        self._counter = 0
        self._history: dict[Path, list[tuple[str, dict[str, bytes]]]] = {}
        self._head: dict[Path, str] = {}

    def _snapshot(self, path: Path) -> dict[str, bytes]:
        if not path.exists():
            return {}
        return {
            p.relative_to(path).as_posix(): p.read_bytes()
            for p in sorted(path.rglob("*"))
            if p.is_file()
        }

    def _new_sha(self) -> str:
        self._counter += 1
        return f"{self._counter:040x}"

    def _files_at(self, path: Path, commit: str) -> dict[str, bytes]:
        for sha, files in self._history.get(path, []):
            if sha == commit:
                return files
        return {}

    @staticmethod
    def _write(dest: Path, files: dict[str, bytes]) -> None:
        for rel, data in files.items():
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)

    def prepare(self, path: Path, base_commit: str | None = None) -> None:
        path.mkdir(parents=True, exist_ok=True)
        sha = base_commit or self._new_sha()
        self._history[path] = [(sha, self._snapshot(path))]
        self._head[path] = sha

    def init_from_commit(self, source_path: Path, commit: str, dest_path: Path) -> None:
        if dest_path.exists():
            shutil.rmtree(dest_path)
        dest_path.mkdir(parents=True, exist_ok=True)
        self._write(dest_path, self._files_at(source_path, commit))
        self._history[dest_path] = list(self._history.get(source_path, []))
        self._head[dest_path] = commit

    def current_commit(self, path: Path) -> str:
        return self._head[path]

    def commit_task(self, path: Path, task_id: str) -> str:
        _ = task_id
        sha = self._new_sha()
        self._history.setdefault(path, []).append((sha, self._snapshot(path)))
        self._head[path] = sha
        return sha

    def reset_to_commit(self, path: Path, commit: str) -> None:
        for item in list(path.iterdir()):
            if item.is_dir():
                shutil.rmtree(item)
            else:
                item.unlink()
        self._write(path, self._files_at(path, commit))
        self._head[path] = commit

    def diff_stats(self, path: Path, base_commit: str) -> DiffStats:
        current = self._snapshot(path)
        base = self._files_at(path, base_commit)
        changed = sum(1 for k in set(current) | set(base) if current.get(k) != base.get(k))
        return DiffStats(files_changed=changed, lines_added=changed * 2, lines_deleted=0)

    def export_clean(self, path: Path, dest_path: Path) -> None:
        if dest_path.exists():
            shutil.rmtree(dest_path)
        dest_path.mkdir(parents=True, exist_ok=True)
        files = {k: v for k, v in self._snapshot(path).items() if not _is_ignored(k)}
        self._write(dest_path, files)
