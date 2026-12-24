"""Always-on language-agnostic ``baseline_git`` Metrics collector."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from agenttrial.contracts.types import MetricsResult

BASELINE_GIT_CONFIG_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "additionalProperties": False,
    "required": ["type"],
    "properties": {
        "type": {"const": "baseline_git"},
    },
}

_EXCLUDED_DIR_NAMES = frozenset({".git", "__pycache__", ".pytest_cache"})
_EXCLUDED_SUFFIXES = frozenset({".pyc", ".pyo"})


def _count_lines(file_path: Path) -> int:
    try:
        data = file_path.read_bytes()
    except OSError:
        return 0
    if not data:
        return 0
    return data.count(b"\n") + (0 if data.endswith(b"\n") else 1)


def _run_git(cwd: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(cwd), *args],
        check=False,
        capture_output=True,
        text=True,
    )


class BaselineGitMetrics:
    """Collect workspace file count, total LOC, commit count, and task churn."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self._defaults = dict(config) if config is not None else {}

    def collect(
        self,
        workspace_path: Path,
        base_commit: str | None,
        config: Any,
    ) -> MetricsResult:
        """Return ``MetricsResult`` for ``workspace_path`` (never raises)."""
        _ = config
        if not workspace_path.is_dir():
            return MetricsResult(
                collector="baseline_git",
                available=False,
                error=f"workspace directory not found: {workspace_path.name}",
            )

        inside = _run_git(workspace_path, ["rev-parse", "--is-inside-work-tree"])
        if inside.returncode != 0 or inside.stdout.strip() != "true":
            return MetricsResult(
                collector="baseline_git",
                available=False,
                error="workspace is not a git repository",
            )

        try:
            files = 0
            loc = 0
            for item in sorted(workspace_path.rglob("*")):
                if not item.is_file():
                    continue
                rel = item.relative_to(workspace_path)
                if any(part in _EXCLUDED_DIR_NAMES for part in rel.parts):
                    continue
                if item.suffix in _EXCLUDED_SUFFIXES:
                    continue
                files += 1
                loc += _count_lines(item)

            count_proc = _run_git(workspace_path, ["rev-list", "--count", "HEAD"])
            commits = int(count_proc.stdout.strip()) if count_proc.returncode == 0 else 0

            files_changed = 0
            lines_added = 0
            lines_deleted = 0
            if base_commit:
                diff_proc = _run_git(workspace_path, ["diff", "--numstat", base_commit])
                if diff_proc.returncode == 0:
                    for line in diff_proc.stdout.splitlines():
                        parts = line.split("\t")
                        if len(parts) < 3:
                            continue
                        files_changed += 1
                        if parts[0].isdigit():
                            lines_added += int(parts[0])
                        if parts[1].isdigit():
                            lines_deleted += int(parts[1])
                untracked = _run_git(
                    workspace_path,
                    ["ls-files", "--others", "--exclude-standard"],
                )
                if untracked.returncode == 0:
                    for rel_str in untracked.stdout.splitlines():
                        rel_str = rel_str.strip()
                        if not rel_str:
                            continue
                        files_changed += 1
                        lines_added += _count_lines(workspace_path / rel_str)

            return MetricsResult(
                collector="baseline_git",
                available=True,
                values={
                    "files": files,
                    "loc": loc,
                    "commits": commits,
                    "files_changed": files_changed,
                    "lines_added": lines_added,
                    "lines_deleted": lines_deleted,
                },
                error=None,
            )
        except (OSError, ValueError) as exc:
            return MetricsResult(
                collector="baseline_git",
                available=False,
                error=str(exc),
            )
