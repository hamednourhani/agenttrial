"""Run the real ``ExperimentEngine`` against the fakes and hand back its public outputs."""

from __future__ import annotations

import io
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from agenttrial.contracts import Agent
from agenttrial.core import (
    AdapterRegistry,
    EventLogger,
    ExperimentEngine,
    PathScrubber,
    RunConfig,
    RunSummary,
    SchemaRegistry,
    TreatmentInput,
)
from fakekit.minimal_v1 import copy_suite
from fakekit.registry import AGENT_NAME, make_registry


@lru_cache(maxsize=1)
def _shared_schemas() -> SchemaRegistry:
    """Load and validate the bundled schemas once per process (read-only afterwards).

    Building a registry validates every released schema and dominates the cost of an engine
    run; sharing one keeps a run well under a tenth of a second.
    """
    return SchemaRegistry()


@dataclass(frozen=True)
class EngineRun:
    summary: RunSummary
    runs_root: Path
    experiment_id: str
    arm: str

    @property
    def experiment_dir(self) -> Path:
        return self.runs_root / self.experiment_id

    def events(self) -> list[Any]:
        return read_events(self.runs_root, self.experiment_id)


def read_events(runs_root: Path, experiment_id: str) -> list[Any]:
    log_path = runs_root / experiment_id / "run-log.jsonl"
    return EventLogger(log_path, PathScrubber(), _shared_schemas()).read_events()


def default_treatment(**overrides: Any) -> TreatmentInput:
    fields: dict[str, Any] = {"agent": AGENT_NAME, "model": "fake-model"}
    fields.update(overrides)
    return TreatmentInput(**fields)


def run_engine(
    tmp_path: Path,
    agent: Agent,
    *,
    registry: AdapterRegistry | None = None,
    suite_dir: Path | None = None,
    experiment_id: str = "acc",
    arm: str = "baseline",
    treatment_input: TreatmentInput | None = None,
    resume: bool = False,
    **config: Any,
) -> EngineRun:
    """Create and run one arm, or with ``resume=True`` continue an existing one.

    Creating needs ``treatment_input=default_treatment(...)``. The suite is copied into
    ``tmp_path`` first so the repo tree is never touched. A resume passes neither a suite nor
    a treatment: everything comes from the frozen snapshot. The fake workspace keeps its commit
    history in memory, so pass the same ``registry`` to every call that belongs to one experiment.
    """
    if resume:
        suite = None
    elif suite_dir is not None:
        suite = suite_dir
    else:
        suite = copy_suite(tmp_path / f"suite-{experiment_id}")
    runs_root = tmp_path / "runs"
    adapters = registry if registry is not None else make_registry(agent)
    engine = ExperimentEngine(adapters, _shared_schemas())
    summary = engine.run(
        RunConfig(
            runs_root=runs_root,
            experiment_id=experiment_id,
            arm=arm,
            suite_dir=suite,
            treatment_input=treatment_input,
            console_stream=io.StringIO(),
            **config,
        )
    )
    return EngineRun(summary, runs_root, experiment_id, arm)
