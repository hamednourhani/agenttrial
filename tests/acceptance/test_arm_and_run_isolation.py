"""Acceptance: arms, runs and ``--tasks`` slices never leak state into one another.

Documented in docs/architecture.md section 5 (experiment layout, resume) and docs/GLOSSARY.md
(arm, run).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from agenttrial.contracts import GateResult
from agenttrial.core import IterationFinishedEvent, RunOutcome, TaskFinishedEvent
from agenttrial.core.engine import TaskRangeError
from agenttrial.report import build_report_data
from fakekit import (
    FakeGate,
    FakeWorkspace,
    ScriptedAgent,
    default_treatment,
    failure,
    gate_result,
    make_registry,
    read_events,
    run_engine,
    shared_schemas,
    solution_files,
)

_EXPERIMENT = "iso"


def _context_file(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text + "\n", encoding="utf-8")
    return path


def _contents(blocks: tuple[tuple[str, str], ...]) -> list[str]:
    return [content.strip() for _, content in blocks]


def _never_passes(_ws: Path, task_id: str) -> GateResult:
    broken = failure("step_mismatch", task_id, "contract", "x", 0)
    return gate_result(task_id, "contract", (broken,))


def test_two_arms_get_only_their_own_context_files_and_workspace(tmp_path: Path) -> None:
    shared_workspace = FakeWorkspace()
    agents = {name: ScriptedAgent(solution_files()) for name in ("alpha", "beta")}
    contexts = {
        "alpha": _context_file(tmp_path, "alpha.md", "alpha-only guidance"),
        "beta": _context_file(tmp_path, "beta.md", "beta-only guidance"),
    }
    for index, (arm, agent) in enumerate(agents.items()):
        run = run_engine(
            tmp_path,
            agent,
            registry=make_registry(agent, workspace=shared_workspace),
            experiment_id=_EXPERIMENT,
            arm=arm,
            resume=index > 0,
            treatment_input=default_treatment(context_paths=(contexts[arm],)),
        )
        assert run.summary.outcome == RunOutcome.PASSED

    for arm, agent in agents.items():
        other = "beta" if arm == "alpha" else "alpha"
        for request in agent.requests:
            assert _contents(request.context_blocks) == [f"{arm}-only guidance"]
            assert other not in "".join(c for _, c in request.context_blocks)
    assert agents["beta"].listings[0] == (), "arm beta must start from an empty workspace"

    code = tmp_path / "runs" / _EXPERIMENT / "code"
    assert (code / "alpha" / "run-01" / "app" / "__init__.py").is_file()
    assert (code / "beta" / "run-01" / "app" / "__init__.py").is_file()


def test_a_stalled_arm_does_not_change_the_other_arms_result_or_totals(tmp_path: Path) -> None:
    shared_workspace = FakeWorkspace()
    stuck = ScriptedAgent(solution_files())
    good = ScriptedAgent(solution_files())
    first = run_engine(
        tmp_path,
        stuck,
        registry=make_registry(stuck, workspace=shared_workspace, gate=FakeGate(_never_passes)),
        experiment_id=_EXPERIMENT,
        arm="stuck",
        treatment_input=default_treatment(),
    )
    assert first.summary.outcome == RunOutcome.STALLED
    second = run_engine(
        tmp_path,
        good,
        registry=make_registry(good, workspace=shared_workspace),
        experiment_id=_EXPERIMENT,
        arm="good",
        resume=True,
        treatment_input=default_treatment(),
    )
    assert second.summary.outcome == RunOutcome.PASSED

    data = build_report_data(tmp_path / "runs" / _EXPERIMENT, shared_schemas())
    arms = {a["arm"]: a for a in data["arms"]}
    assert (arms["stuck"]["passed"], arms["good"]["passed"]) == (0, 2)
    for name, agent in (("stuck", stuck), ("good", good)):
        assert arms[name]["input_tokens"] == 10 * len(agent.requests), (
            f"arm {name} totals include another arm's turns"
        )
    events = read_events(tmp_path / "runs", _EXPERIMENT)
    for event in events:
        if isinstance(event, IterationFinishedEvent | TaskFinishedEvent):
            assert event.arm in {"stuck", "good"}


def test_a_second_run_of_the_same_arm_starts_from_scratch(tmp_path: Path) -> None:
    shared_workspace = FakeWorkspace()
    agent = ScriptedAgent(solution_files())
    registry = make_registry(agent, workspace=shared_workspace)
    run_engine(
        tmp_path,
        agent,
        registry=registry,
        experiment_id=_EXPERIMENT,
        treatment_input=default_treatment(),
    )
    first_run_turns = len(agent.requests)
    second = run_engine(
        tmp_path,
        agent,
        registry=registry,
        experiment_id=_EXPERIMENT,
        resume=True,
        run_id="run-02",
    )
    assert second.summary.outcome == RunOutcome.PASSED

    new_turns = agent.requests[first_run_turns:]
    assert [r.task_id for r in new_turns] == ["task_01", "task_02"], "run-02 must redo every task"
    assert {r.attempt for r in new_turns} == {1}
    assert agent.listings[first_run_turns] == (), "run-02 must not see run-01's files"
    runs = {
        e.run_id
        for e in read_events(tmp_path / "runs", _EXPERIMENT)
        if isinstance(e, TaskFinishedEvent)
    }
    assert runs == {"run-01", "run-02"}


@pytest.mark.parametrize(
    ("spec", "expected_tasks"),
    [
        ("task_01", ["task_01"]),
        ("task_02", ["task_02"]),
        ("task_01..task_02", ["task_01", "task_02"]),
    ],
)
def test_tasks_option_runs_exactly_the_selected_tasks(
    tmp_path: Path, spec: str, expected_tasks: list[str]
) -> None:
    agent = ScriptedAgent(solution_files())
    run_engine(
        tmp_path,
        agent,
        experiment_id=_EXPERIMENT,
        treatment_input=default_treatment(),
        tasks_spec=spec,
    )
    assert sorted({r.task_id for r in agent.requests}) == expected_tasks


@pytest.mark.parametrize("spec", ["task_99", "task_02..task_01", "task_01..task_99"])
def test_a_bad_tasks_option_fails_before_anything_runs_and_leaves_no_experiment(
    tmp_path: Path, spec: str
) -> None:
    agent = ScriptedAgent(solution_files())
    with pytest.raises(TaskRangeError):
        run_engine(
            tmp_path,
            agent,
            experiment_id=_EXPERIMENT,
            treatment_input=default_treatment(),
            tasks_spec=spec,
        )
    assert agent.requests == []
    assert not (tmp_path / "runs" / _EXPERIMENT).exists()
