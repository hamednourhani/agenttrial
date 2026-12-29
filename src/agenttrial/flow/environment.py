"""The Environment contract: where a stage runs (ADR-0017). Components register by type name."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol

from agenttrial.flow.model import EnvDef, StageDef

SCOPES = ("read", "write")


@dataclass(frozen=True)
class Capabilities:
    """Which scopes this environment can enforce mechanically."""

    enforces: frozenset[str] = frozenset()


@dataclass(frozen=True)
class StageCall:
    """Everything an environment needs to run one attempt of one stage.

    `run` is the stage's own block, which the runner never reads: the environment does.
    """

    stage: str
    unit: str
    attempt: int
    workspace: Path
    read: tuple[str, ...]
    write: tuple[str, ...]
    result_dir: Path
    results: Mapping[str, Path]
    timeout_seconds: float | None
    run: Mapping[str, Any]
    settings: Mapping[str, object] = field(default_factory=dict)  # the environment file's own
    facts: Mapping[str, str] = field(default_factory=dict)  # set by the runner for any stage
    host: Mapping[str, str] = field(default_factory=dict)  # the host's variables; it picks its own


@dataclass(frozen=True)
class Outcome:
    """How the attempt ended, before the result file is looked at."""

    kind: Literal["exited", "timeout", "crashed"]
    exit_code: int | None = None
    log: str = ""


class Environment(Protocol):
    def check_run(self, run: Mapping[str, Any]) -> list[str]:
        """Problems with a stage's `run` block (empty when fine)."""
        ...

    def requirements(
        self, uses: Sequence[tuple[StageDef, EnvDef]], host: Mapping[str, str]
    ) -> list[str]:
        """Problems that would stop these stages from running here (empty when fine)."""
        ...

    def secrets(self, run: Mapping[str, Any], host: Mapping[str, str]) -> dict[str, str]:
        """name -> value of every secret this stage will receive, so the scrubber hides them."""
        ...

    def describe(self, run: Mapping[str, Any]) -> tuple[str, list[str]]:
        """A short line for the access plan, and any warnings to show with it."""
        ...

    def capabilities(self) -> Capabilities: ...

    def run(self, call: StageCall) -> Outcome: ...


Registry = Mapping[str, Environment]
