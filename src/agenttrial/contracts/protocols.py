"""Stdlib-only Protocol interfaces and factory type aliases for agenttrial adapters."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from agenttrial.contracts.types import (
    AgentRequest,
    AgentResult,
    DiffStats,
    GateResult,
    MetricsResult,
    SmokeResult,
    TreatmentSpec,
)


@runtime_checkable
class Workspace(Protocol):
    """Isolated source-control workspace adapter."""

    def prepare(self, path: Path, base_commit: str | None = None) -> None: ...

    def init_from_commit(self, source_path: Path, commit: str, dest_path: Path) -> None: ...

    def current_commit(self, path: Path) -> str: ...

    def commit_task(self, path: Path, task_id: str) -> str: ...

    def reset_to_commit(self, path: Path, commit: str) -> None: ...

    def diff_stats(self, path: Path, base_commit: str) -> DiffStats: ...

    def export_clean(self, path: Path, dest_path: Path) -> None: ...


@runtime_checkable
class Agent(Protocol):
    """Coding agent adapter executed for each task or feedback turn."""

    def run_turn(self, request: AgentRequest) -> AgentResult: ...


@runtime_checkable
class SmokeCheck(Protocol):
    """Neutral post-turn compile/import/boot check adapter."""

    def check(self, workspace_path: Path, config: Any) -> SmokeResult: ...


@runtime_checkable
class Gate(Protocol):
    """Cumulative black-box acceptance gate adapter."""

    def evaluate(
        self,
        snapshot_path: Path,
        workspace_path: Path,
        task_id: str,
        config: Any,
    ) -> GateResult: ...


@runtime_checkable
class Metrics(Protocol):
    """Non-gating per-task metrics collector adapter."""

    def collect(
        self,
        workspace_path: Path,
        base_commit: str | None,
        config: Any,
    ) -> MetricsResult: ...


WorkspaceFactory = Callable[[], Workspace]
AgentFactory = Callable[[TreatmentSpec, str | None], Agent]
SmokeCheckFactory = Callable[[Any], SmokeCheck]
GateFactory = Callable[[Any], Gate]
MetricsFactory = Callable[[Any | None], Metrics]
