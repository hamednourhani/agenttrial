"""Acceptance: a tampered snapshot is refused, and a failed fork leaves nothing behind.

Documented in docs/architecture.md section 5 (Snapshot-First & Atomic Creation, Forking an Arm).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from agenttrial.core import (
    AdapterRegistry,
    ForkError,
    LockHeldError,
    RunLock,
    SnapshotIncompleteError,
    SnapshotIntegrityError,
)
from fakekit import (
    ScriptedAgent,
    copy_suite,
    default_treatment,
    make_registry,
    read_events,
    run_engine,
    solution_files,
)


@dataclass
class _Source:
    agent: ScriptedAgent
    registry: AdapterRegistry
    runs_root: Path
    experiment_dir: Path

    def event_count(self) -> int:
        return len(read_events(self.runs_root, "src"))


def _source(tmp_path: Path, *, tasks_spec: str | None = None) -> _Source:
    """An experiment ``src`` whose ``baseline`` arm has run (all tasks, or just ``tasks_spec``)."""
    agent = ScriptedAgent(solution_files())
    registry = make_registry(agent)
    run_engine(
        tmp_path,
        agent,
        registry=registry,
        experiment_id="src",
        arm="baseline",
        treatment_input=default_treatment(),
        tasks_spec=tasks_spec,
    )
    return _Source(agent, registry, tmp_path / "runs", tmp_path / "runs" / "src")


# --- Snapshot tamper -----------------------------------------------------------------------


def test_a_modified_snapshot_is_refused_before_the_agent_runs(tmp_path: Path) -> None:
    src = _source(tmp_path, tasks_spec="task_01")
    turns, events = len(src.agent.requests), src.event_count()
    task_file = src.experiment_dir / "snapshot" / "tasks" / "task_02.md"
    task_file.write_text(task_file.read_text(encoding="utf-8") + "\nsneaky extra\n", "utf-8")

    with pytest.raises(SnapshotIntegrityError):
        run_engine(tmp_path, src.agent, registry=src.registry, experiment_id="src", resume=True)

    assert len(src.agent.requests) == turns, "the agent must not run on a tampered snapshot"
    assert src.event_count() == events, "nothing may be logged against a tampered snapshot"


def test_a_snapshot_without_provenance_is_treated_as_incomplete(tmp_path: Path) -> None:
    src = _source(tmp_path, tasks_spec="task_01")
    turns = len(src.agent.requests)
    (src.experiment_dir / "snapshot" / "provenance.json").unlink()

    with pytest.raises(SnapshotIncompleteError):
        run_engine(tmp_path, src.agent, registry=src.registry, experiment_id="src", resume=True)

    assert len(src.agent.requests) == turns


def test_a_tampered_snapshot_also_blocks_forking_a_new_arm(tmp_path: Path) -> None:
    src = _source(tmp_path, tasks_spec="task_01")
    turns = len(src.agent.requests)
    task_file = src.experiment_dir / "snapshot" / "tasks" / "task_02.md"
    task_file.write_text("replaced\n", encoding="utf-8")

    with pytest.raises(SnapshotIntegrityError):
        run_engine(
            tmp_path,
            src.agent,
            registry=src.registry,
            experiment_id="src",
            arm="forked",
            resume=True,
            treatment_input=default_treatment(),
            fork_from="baseline@task_01",
        )

    assert len(src.agent.requests) == turns
    assert not (src.experiment_dir / "treatments" / "forked").exists()


# --- Failed cross-experiment forks roll back -------------------------------------------------


def _fork_into_new_experiment(
    tmp_path: Path, src: _Source, fork_from: str, *, suite_dir: Path | None = None
) -> None:
    run_engine(
        tmp_path,
        src.agent,
        registry=src.registry,
        experiment_id="child",
        arm="forked",
        resume=suite_dir is None,
        suite_dir=suite_dir,
        treatment_input=default_treatment(),
        fork_from=fork_from,
    )


def _assert_rolled_back(src: _Source, tmp_path: Path, turns: int) -> None:
    assert not (tmp_path / "runs" / "child").exists(), "a failed fork left an experiment behind"
    assert len(src.agent.requests) == turns, "the agent must not run when the fork fails"


def test_fork_from_an_unknown_experiment_fails_without_creating_anything(tmp_path: Path) -> None:
    src = _source(tmp_path)
    turns = len(src.agent.requests)
    with pytest.raises(ForkError, match="does not exist"):
        _fork_into_new_experiment(tmp_path, src, "ghost/baseline")
    _assert_rolled_back(src, tmp_path, turns)


def test_fork_across_different_suites_is_refused_and_rolled_back(tmp_path: Path) -> None:
    src = _source(tmp_path)
    turns = len(src.agent.requests)
    other = copy_suite(tmp_path / "other-suite")
    task_file = other / "tasks" / "task_02.md"
    task_file.write_text(task_file.read_text(encoding="utf-8") + "\nA different task.\n", "utf-8")

    with pytest.raises(ForkError, match="incompatible suite"):
        _fork_into_new_experiment(tmp_path, src, "src/baseline", suite_dir=other)
    _assert_rolled_back(src, tmp_path, turns)


def test_fork_while_the_source_run_is_locked_is_refused_and_rolled_back(tmp_path: Path) -> None:
    src = _source(tmp_path)
    turns = len(src.agent.requests)
    with RunLock(src.experiment_dir, "baseline", "run-01"), pytest.raises(LockHeldError):
        _fork_into_new_experiment(tmp_path, src, "src/baseline")
    _assert_rolled_back(src, tmp_path, turns)


def test_fork_at_a_task_the_source_never_passed_is_refused_and_rolled_back(
    tmp_path: Path,
) -> None:
    src = _source(tmp_path, tasks_spec="task_01")
    turns, events = len(src.agent.requests), src.event_count()
    with pytest.raises(ForkError):
        _fork_into_new_experiment(tmp_path, src, "src/baseline@task_02")
    _assert_rolled_back(src, tmp_path, turns)
    assert src.event_count() == events, "a failed fork must not touch the source experiment"
