"""The Environment contract: where a stage runs (ADR-0017). Components register by type name."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

from agenttrial.flow.model import EnvDef, StageDef

SCOPES = ("read", "write", "network")


@dataclass(frozen=True)
class Capabilities:
    """Which scopes this environment can enforce mechanically."""

    enforces: frozenset[str] = frozenset()


@dataclass(frozen=True)
class StageCall:
    """Everything an environment needs to run one attempt of one stage."""

    stage: str
    unit: str
    attempt: int
    command: tuple[str, ...]
    env: Mapping[str, str]
    workspace: Path
    read: tuple[str, ...]
    write: tuple[str, ...]
    result_dir: Path
    results: Mapping[str, Path]
    timeout_seconds: float | None
    network: str
    settings: Mapping[str, object] = field(default_factory=dict)
    secrets: tuple[str, ...] = ()  # names in `env` whose values must not appear in a command line
    limits: Mapping[str, object] = field(
        default_factory=dict
    )  # the stage's own, over the environment's


@dataclass(frozen=True)
class Outcome:
    """How the attempt ended, before the result file is looked at."""

    kind: Literal["exited", "timeout", "crashed"]
    exit_code: int | None = None
    log: str = ""


class Environment(Protocol):
    def requirements(self, uses: Sequence[tuple[StageDef, EnvDef]]) -> list[str]:
        """Problems that would stop these stages from running here (empty when fine)."""
        ...

    def capabilities(self) -> Capabilities: ...

    def run(self, call: StageCall) -> Outcome: ...


Registry = Mapping[str, Environment]
