"""One writer per (arm, run): an advisory file lock held while a run is active."""

from __future__ import annotations

import fcntl
import os
from pathlib import Path
from types import TracebackType
from typing import TextIO


class LockHeld(RuntimeError):
    """Another process is already running this arm and run."""


class RunLock:
    def __init__(self, experiment_dir: Path, arm: str, run_id: str) -> None:
        self.path = experiment_dir / ".locks" / arm / f"{run_id}.lock"
        self._fh: TextIO | None = None

    def __enter__(self) -> RunLock:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fh = self.path.open("a+")
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            fh.close()
            why = f"run '{self.path.stem}' of this arm is already running"
            raise LockHeld(why) from exc
        fh.seek(0)
        fh.truncate()
        fh.write(str(os.getpid()))
        fh.flush()
        self._fh = fh
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if self._fh is not None:
            self._fh.truncate(0)
            fcntl.flock(self._fh, fcntl.LOCK_UN)
            self._fh.close()
            self._fh = None

    @staticmethod
    def is_held(experiment_dir: Path, arm: str, run_id: str) -> bool:
        """Read-only: is the process named in the lock file alive? Never takes the lock itself."""
        path = experiment_dir / ".locks" / arm / f"{run_id}.lock"
        try:
            pid = int(path.read_text(encoding="utf-8").strip())
            os.kill(pid, 0)
        except (OSError, ValueError):
            return False
        return True
