"""Local git Workspace adapter with pinned neutral identity and clean exports."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from agenttrial.contracts.types import DiffStats

_GIT_USER_NAME = "agenttrial"
_GIT_USER_EMAIL = "agenttrial@local"
_EXCLUDED_DIR_NAMES = frozenset({".git", "__pycache__", ".pytest_cache"})
_EXCLUDED_SUFFIXES = frozenset({".pyc", ".pyo"})


def _run_git(args: list[str], *, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    cmd = ["git"]
    if cwd is not None:
        cmd.extend(["-C", str(cwd)])
    cmd.extend(args)
    return subprocess.run(cmd, check=True, capture_output=True, text=True)


def _set_pinned_identity(path: Path) -> None:
    _run_git(["config", "user.name", _GIT_USER_NAME], cwd=path)
    _run_git(["config", "user.email", _GIT_USER_EMAIL], cwd=path)


def _count_file_lines(file_path: Path) -> int:
    try:
        data = file_path.read_bytes()
    except OSError:
        return 0
    if not data:
        return 0
    return data.count(b"\n") + (0 if data.endswith(b"\n") else 1)


class LocalGitWorkspace:
    """Manage an isolated local git repository per ``(arm, run_id)``."""

    def prepare(self, path: Path, base_commit: str | None = None) -> None:
        """Initialize the git repo with pinned identity and an empty commit, or reset cleanly."""
        if (path / ".git").is_dir():
            _set_pinned_identity(path)
            if base_commit is not None:
                self.reset_to_commit(path, base_commit)
            return

        path.mkdir(parents=True, exist_ok=True)
        _run_git(["init"], cwd=path)
        _set_pinned_identity(path)
        _run_git(["commit", "--allow-empty", "-m", "initial"], cwd=path)
        if base_commit is not None:
            self.reset_to_commit(path, base_commit)

    def init_from_commit(self, source_path: Path, commit: str, dest_path: Path) -> None:
        """Clone ``source_path`` preserving full git history and check out ``commit``."""
        if dest_path.exists():
            shutil.rmtree(dest_path)
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        _run_git(["clone", "--no-hardlinks", str(source_path), str(dest_path)])
        _set_pinned_identity(dest_path)
        self.reset_to_commit(dest_path, commit)

    def current_commit(self, path: Path) -> str:
        """Return the full 40-character HEAD commit SHA."""
        return _run_git(["rev-parse", "HEAD"], cwd=path).stdout.strip()

    def commit_task(self, path: Path, task_id: str) -> str:
        """Stage all workspace changes and commit with ``task_id``; return HEAD SHA."""
        _set_pinned_identity(path)
        _run_git(["add", "-A"], cwd=path)
        _run_git(["commit", "--allow-empty", "-m", task_id], cwd=path)
        return self.current_commit(path)

    def reset_to_commit(self, path: Path, commit: str) -> None:
        """Hard-reset to ``commit`` and delete untracked files and directories."""
        _run_git(["reset", "--hard", commit], cwd=path)
        _run_git(["clean", "-fdx"], cwd=path)

    def diff_stats(self, path: Path, base_commit: str) -> DiffStats:
        """Compute ``DiffStats`` against ``base_commit`` without mutating the git index."""
        diff_proc = _run_git(["diff", "--numstat", base_commit], cwd=path)
        files_changed = 0
        lines_added = 0
        lines_deleted = 0
        for line in diff_proc.stdout.splitlines():
            parts = line.split("\t")
            if len(parts) < 3:
                continue
            files_changed += 1
            if parts[0].isdigit():
                lines_added += int(parts[0])
            if parts[1].isdigit():
                lines_deleted += int(parts[1])

        untracked_proc = _run_git(["ls-files", "--others", "--exclude-standard"], cwd=path)
        for rel in untracked_proc.stdout.splitlines():
            rel = rel.strip()
            if not rel:
                continue
            files_changed += 1
            lines_added += _count_file_lines(path / rel)

        return DiffStats(
            files_changed=files_changed,
            lines_added=lines_added,
            lines_deleted=lines_deleted,
        )

    def export_clean(self, path: Path, dest_path: Path) -> None:
        """Copy workspace files to ``dest_path`` excluding git metadata and bytecode caches."""
        if dest_path.exists():
            shutil.rmtree(dest_path)
        dest_path.mkdir(parents=True, exist_ok=True)
        for item in sorted(path.rglob("*")):
            if not item.is_file():
                continue
            rel = item.relative_to(path)
            if any(part in _EXCLUDED_DIR_NAMES for part in rel.parts):
                continue
            if item.suffix in _EXCLUDED_SUFFIXES:
                continue
            target = dest_path / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target)
