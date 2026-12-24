"""Per-(arm, run_id) advisory locking and atomic live run-state metadata."""

from __future__ import annotations

import errno
import fcntl
import json
import os
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TextIO


class LockHeldError(RuntimeError):
    """Raised when another active process already holds the ``(arm, run_id)`` lock."""


@dataclass(frozen=True)
class RunState:
    """Atomic live stage metadata stored in ``.locks/<arm>/<run_id>.state.json``."""

    pid: int
    started_at: str
    task_id: str | None
    attempt: int | None
    iteration: int | None
    stage: str
    updated_at: str


def _utc_now_iso() -> str:
    return datetime.now(tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def lock_paths(experiment_dir: Path, arm: str, run_id: str) -> tuple[Path, Path]:
    """Return ``(lock_file, state_file)`` under ``.locks/<arm>/``."""
    base = experiment_dir / ".locks" / arm
    return base / f"{run_id}.lock", base / f"{run_id}.state.json"


def read_run_state(state_path: Path) -> RunState | None:
    """Read ``RunState`` from ``state_path``, or return ``None`` if absent or unreadable."""
    if not state_path.is_file():
        return None
    try:
        raw = json.loads(state_path.read_text(encoding="utf-8"))
        return RunState(
            pid=int(raw["pid"]),
            started_at=str(raw["started_at"]),
            task_id=raw.get("task_id"),
            attempt=raw.get("attempt"),
            iteration=raw.get("iteration"),
            stage=str(raw["stage"]),
            updated_at=str(raw["updated_at"]),
        )
    except (OSError, ValueError, KeyError, TypeError):
        return None


def is_lock_held(lock_path: Path) -> bool:
    """Return ``True`` if another handle currently holds an exclusive ``flock`` on ``lock_path``."""
    if not lock_path.exists():
        return False
    with lock_path.open("a+", encoding="utf-8") as fh:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EAGAIN):
                return True
            raise
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        return False


class RunLock:
    """Exclusive non-blocking lock for one ``(arm, run_id)`` plus atomic ``.state.json`` writer."""

    def __init__(self, experiment_dir: Path, arm: str, run_id: str) -> None:
        self.arm = arm
        self.run_id = run_id
        self.lock_path, self.state_path = lock_paths(experiment_dir, arm, run_id)
        self._fh: TextIO | None = None
        self._started_at: str | None = None

    def acquire(self) -> None:
        """Acquire the advisory lock or raise ``LockHeldError`` naming the current holder."""
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        fh = self.lock_path.open("a+", encoding="utf-8")
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            fh.close()
            if exc.errno in (errno.EACCES, errno.EAGAIN):
                holder = read_run_state(self.state_path)
                holder_info = (
                    f"PID {holder.pid} (stage={holder.stage}, task={holder.task_id or '-'})"
                    if holder is not None
                    else "unknown PID"
                )
                msg = f"Lock already held for {self.arm}/{self.run_id} by {holder_info}"
                raise LockHeldError(msg) from exc
            raise
        self._fh = fh
        self._started_at = _utc_now_iso()

    def write_state(
        self,
        stage: str,
        *,
        task_id: str | None = None,
        attempt: int | None = None,
        iteration: int | None = None,
    ) -> RunState:
        """Atomically overwrite ``.state.json`` with zero local filesystem paths."""
        started_at = self._started_at or _utc_now_iso()
        state = RunState(
            pid=os.getpid(),
            started_at=started_at,
            task_id=task_id,
            attempt=attempt,
            iteration=iteration,
            stage=stage,
            updated_at=_utc_now_iso(),
        )
        payload = json.dumps(
            {
                "pid": state.pid,
                "started_at": state.started_at,
                "task_id": state.task_id,
                "attempt": state.attempt,
                "iteration": state.iteration,
                "stage": state.stage,
                "updated_at": state.updated_at,
            },
            sort_keys=True,
        )
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            dir=self.state_path.parent,
            prefix=f".{self.run_id}.state.",
            suffix=".tmp",
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as tmp_fh:
                tmp_fh.write(payload + "\n")
                tmp_fh.flush()
                os.fsync(tmp_fh.fileno())
            os.replace(tmp_name, self.state_path)
        except OSError:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise
        return state

    def release(self) -> None:
        """Release the advisory lock if currently held."""
        if self._fh is None:
            return
        try:
            fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
        finally:
            self._fh.close()
            self._fh = None

    def __enter__(self) -> RunLock:
        self.acquire()
        return self

    def __exit__(self, *_: object) -> None:
        self.release()
