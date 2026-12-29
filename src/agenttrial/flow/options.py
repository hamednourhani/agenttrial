"""What may differ between invocations of one frozen run (operational, never the treatment)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ForkSpec:
    """Start from another run's snapshot history at a commit, with its finished units inherited."""

    source_git: Path
    commit: str
    tasks_done: tuple[str, ...]


@dataclass(frozen=True)
class RunOptions:
    """What may change between invocations of the same frozen run (operational limits)."""

    max_rounds: int | None = None
    task_tokens: int | None = None
    env: Mapping[str, Mapping[str, str]] | None = None  # stage -> extra variables
    until: str | None = None  # stop after this task
    fork: ForkSpec | None = None
