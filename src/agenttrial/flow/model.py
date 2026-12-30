"""The compiled, frozen form of a suite and arm. Plain data, no behaviour."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

PHASES = ("setup", "task", "finish")


@dataclass(frozen=True)
class Entry:
    """One stage in the flow, with the access the flow gives it."""

    phase: str
    stage: str
    read: tuple[str, ...]
    write: tuple[str, ...]
    results: tuple[str, ...] = ()
    enabled: bool = True
    loop: str | None = None


@dataclass(frozen=True)
class Unit:
    """A stretch of the run: the setup phase, one task, or the finish phase."""

    name: str
    kind: str  # setup | task | finish
    entries: tuple[Entry, ...]


@dataclass(frozen=True)
class LoopDef:
    """A group of stages (or loops) that repeats until all of them pass or its tries run out.

    A stage in the loop that does not pass sends the loop back to its start. A loop inside
    another loop that runs out of tries counts as a failed stage for the loop around it.
    """

    id: str
    max_tries: int
    parent: str | None = None


@dataclass(frozen=True)
class StageDef:
    """A stage as the arm runs it."""

    name: str
    environment: str
    run: dict[str, Any] = field(default_factory=dict)  # opaque here: the environment reads it
    timeout_seconds: int | None = None
    retry_max: int = 1
    retry_when: tuple[str, ...] = ()
    unenforced: tuple[str, ...] = ()
    title: str = ""


@dataclass(frozen=True)
class EnvDef:
    name: str
    type: str
    spec: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Task:
    id: str
    text: str


@dataclass(frozen=True)
class CompiledFlow:
    suite: str
    arm: str | None
    entries: tuple[Entry, ...]
    stages: dict[str, StageDef]
    environments: dict[str, EnvDef]
    files: dict[str, str]
    tasks: tuple[Task, ...]
    task_file: str
    task_timeout_seconds: int | None
    loops: dict[str, LoopDef]
    canaries: tuple[tuple[str, str], ...]
    frozen: dict[str, Any]
    hash: str

    def phase(self, name: str) -> list[Entry]:
        return [e for e in self.entries if e.phase == name]

    def tracked_paths(self) -> list[str]:
        """The union of every write folder: the only folders the snapshots track."""
        return sorted({w.rstrip("/") for e in self.entries for w in e.write})

    def suite_paths(self) -> list[str]:
        return [self.task_file, *self.files.keys(), *(p for _, p in self.canaries)]
