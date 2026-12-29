"""Workspace snapshots kept by the runner in its own git folder (never inside the workspace).

Only the union of the flow's write folders is tracked; suite data is never in git.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

from agenttrial.flow.errors import FlowError
from agenttrial.flow.paths import norm, top_level

_IDENTITY = (
    "-c",
    "user.name=agenttrial",
    "-c",
    "user.email=agenttrial@localhost",
    "-c",
    "commit.gpgsign=false",
    "-c",
    "core.autocrlf=false",
)


class Snapshots:
    def __init__(self, git_dir: Path, workspace: Path, tracked: Sequence[str]) -> None:
        self.git_dir, self.workspace = git_dir, workspace
        self.tracked = top_level(tracked)

    def _git(self, *args: str) -> str:
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update({"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull})
        cmd = [
            "git",
            f"--git-dir={self.git_dir}",
            f"--work-tree={self.workspace}",
            *_IDENTITY,
            *args,
        ]
        done = subprocess.run(cmd, capture_output=True, text=True, env=env, check=False)
        if done.returncode != 0:
            why = f"git {args[0]} failed: {done.stderr.strip()}"
            raise FlowError(why)
        return done.stdout.strip()

    def init(self) -> str:
        self.git_dir.mkdir(parents=True, exist_ok=True)
        self._git("init", "--quiet")
        self._write_excludes()
        return self.commit("start")

    def _write_excludes(self) -> None:
        lines = ["/*"]
        for path in self.tracked:
            parts = path.split("/")
            for depth in range(1, len(parts)):
                prefix = "/".join(parts[:depth])
                lines += [f"!/{prefix}", f"/{prefix}/*"]
            lines.append(f"!/{path}")
        info = self.git_dir / "info"
        info.mkdir(exist_ok=True)
        (info / "exclude").write_text("\n".join(dict.fromkeys(lines)) + "\n", encoding="utf-8")

    def commit(self, message: str) -> str:
        self._git("add", "-A")
        self._git("commit", "--quiet", "--allow-empty", "-m", message)
        return self._git("rev-parse", "HEAD")

    def restore(self, folders: Sequence[str], commit: str) -> None:
        """Put these folders back exactly as they were in `commit` (new files are removed)."""
        for folder in top_level(folders):
            target = self.workspace / norm(folder)
            if target.is_dir():
                shutil.rmtree(target)
            elif target.exists():
                target.unlink()
            if self._git("ls-tree", "-r", "--name-only", commit, "--", norm(folder)):
                self._git("checkout", commit, "--", norm(folder))
            else:
                target.mkdir(parents=True, exist_ok=True)

    def tracked_files(self, commit: str = "HEAD") -> list[str]:
        out = self._git("ls-tree", "-r", "--name-only", commit)
        return out.splitlines() if out else []
