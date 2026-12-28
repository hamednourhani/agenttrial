"""Canary: a new language plugs in through the public contracts alone (RFC-0001 section 5.1).

``tests/canary/tally.py`` is an Agent, SmokeCheck, Gate and Metrics for a made-up language, written
the way a third party would write them. If these tests ever need a change in ``src/agenttrial/core``
to pass, the extension design has regressed.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from agenttrial.contracts import AgentRequest
from agenttrial.core import (
    AdapterConfigError,
    IterationFinishedEvent,
    RunOutcome,
    TaskFinishedEvent,
)
from agenttrial.report import build_report_data
from canary.tally import AGENT, TallyAgent, make_registry, write_suite
from fakekit import EngineRun, default_treatment, read_events, run_engine, shared_schemas

_GREET = "greet: hello {name}\n"
_BYE = "bye: goodbye {name}\n"


def _good(request: AgentRequest) -> dict[str, str]:
    return {"greet.tally": _GREET} if request.task_id == "task_01" else {"bye.tally": _BYE}


def _run(
    tmp_path: Path,
    agent: TallyAgent,
    gate_overrides: Mapping[str, Any] | None = None,
) -> EngineRun:
    suite = write_suite(tmp_path / "suite", gate_overrides=gate_overrides)
    return run_engine(
        tmp_path,
        agent,
        registry=make_registry(agent),
        suite_dir=suite,
        treatment_input=default_treatment(agent=AGENT, model="tally-model"),
    )


def test_a_new_language_runs_a_whole_experiment_through_public_contracts(tmp_path: Path) -> None:
    agent = TallyAgent(_good)
    run = _run(tmp_path, agent)

    assert run.summary.outcome == RunOutcome.PASSED
    events = read_events(tmp_path / "runs", "acc")
    finished = [e for e in events if isinstance(e, TaskFinishedEvent)]
    assert [(e.task_id, e.passed) for e in finished] == [("task_01", True), ("task_02", True)]
    # the cumulative gate re-checked task_01's scenarios while gating task_02
    gates = [e for e in events if isinstance(e, IterationFinishedEvent)]
    assert [e.active_total for e in gates] == [2, 3]
    prompts = {r.task_id: r.prompt for r in agent.requests}
    assert "Task 01" in prompts["task_01"] and "Task 02" not in prompts["task_01"]


def test_report_names_the_new_adapter_without_any_python_assumption(tmp_path: Path) -> None:
    run = _run(tmp_path, TallyAgent(_good))
    data = build_report_data(run.experiment_dir, shared_schemas())
    (arm,) = data["arms"]
    assert (arm["agent"], arm["passed"], arm["total_tasks"]) == (AGENT, 2, 2)
    assert arm["served_models"] == ["tally-model"]


def test_a_custom_gate_failure_reaches_the_agent_as_feedback_and_can_be_fixed(
    tmp_path: Path,
) -> None:
    def plan(request: AgentRequest) -> dict[str, str]:
        if request.task_id == "task_01" and request.kind == "task":
            return {"greet.tally": "greet: helo {name}\n"}  # a typo the gate will catch
        return _good(request)

    agent = TallyAgent(plan)
    run = _run(tmp_path, agent)

    assert run.summary.outcome == RunOutcome.PASSED
    (feedback,) = [r for r in agent.requests if r.kind == "gate_feedback"]
    assert "helo Ada" in feedback.prompt and "hello Ada" in feedback.prompt
    assert feedback.task_id == "task_01"


def test_a_custom_smoke_check_gets_a_fix_turn_before_the_gate(tmp_path: Path) -> None:
    def plan(request: AgentRequest) -> dict[str, str]:
        if request.task_id == "task_01" and request.attempt == 1 and request.kind == "task":
            return {"greet.tally": "this is not a rule\n"}
        return _good(request)

    agent = TallyAgent(plan)
    run = _run(tmp_path, agent)

    assert run.summary.outcome == RunOutcome.PASSED
    first = next(
        e for e in read_events(tmp_path / "runs", "acc") if isinstance(e, IterationFinishedEvent)
    )
    assert first.smoke_retries == 1 and first.smoke_passed_final is True


def test_adapter_owned_config_is_validated_before_the_agent_runs(tmp_path: Path) -> None:
    agent = TallyAgent(_good)
    with pytest.raises(AdapterConfigError, match="source_suffix"):
        _run(tmp_path, agent, gate_overrides={"source_suffix": "tally"})
    assert agent.requests == []
