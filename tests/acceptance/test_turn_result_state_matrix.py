"""Acceptance: the turn-result state table in docs/architecture.md section 3.

Each test sets up one row of the table with fakes, runs the real engine, and asserts only on
public outputs: the run summary, the run-log events, and the requests the agent received.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from agenttrial.contracts import (
    AgentRequest,
    AgentResult,
    AgentStopReason,
    ErrorInfo,
    GateResult,
    SmokeResult,
)
from agenttrial.contracts.defaults import DEFAULT_TASK_LIMITS
from agenttrial.core import (
    IterationFinishedEvent,
    RunOutcome,
    TaskFinishedEvent,
)
from fakekit import (
    EngineRun,
    FakeGate,
    FakeSmoke,
    ScriptedAgent,
    default_treatment,
    failure,
    gate_result,
    make_registry,
    run_engine,
    solution_files,
    telemetry,
)

_CAPS: list[AgentStopReason] = ["step_cap", "token_cap", "context_overflow"]
_TOKENS_PER_TURN = 15  # ScriptedAgent turns report 10 input + 5 output tokens


def _result(stop: AgentStopReason) -> AgentResult:
    error = ErrorInfo(kind=stop, http_status=None, message=f"{stop} for test")
    needs_error = stop in {"infra_error", "context_overflow"}
    return AgentResult(
        telemetry=telemetry(),
        stop_reason=stop,
        error=error if needs_error else None,
    )


def _solve(request: AgentRequest) -> None:
    for rel, content in solution_files()[request.task_id].items():
        target = request.workspace_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")


def _smoke_failing(_ws: Path) -> SmokeResult:
    return SmokeResult(passed=False, kind="boot_runtime", summary="never boots", wall_time_ms=1)


class _Calls:
    """Counts how often the engine invoked the smoke and gate stages."""

    def __init__(self) -> None:
        self.smoke = 0
        self.gate = 0


def _run(
    tmp_path: Path,
    respond: Callable[[AgentRequest], AgentResult],
    *,
    smoke_fn: Callable[[Path], SmokeResult] | None = None,
    gate_fn: Callable[[Path, str], GateResult] | None = None,
    tasks_spec: str | None = "task_01",
    experiment_id: str = "matrix",
    **limits: int,
) -> tuple[ScriptedAgent, EngineRun, _Calls]:
    calls = _Calls()
    smoke_default = FakeSmoke(smoke_fn)
    gate_default = FakeGate(gate_fn)

    def smoke(ws: Path) -> SmokeResult:
        calls.smoke += 1
        return smoke_default.check(ws, {})

    def gate(ws: Path, task_id: str) -> GateResult:
        calls.gate += 1
        return gate_default.evaluate(ws, ws, task_id, {})

    agent = ScriptedAgent(respond=respond)
    registry = make_registry(agent, smoke=FakeSmoke(smoke), gate=FakeGate(gate))
    run = run_engine(
        tmp_path,
        agent,
        registry=registry,
        treatment_input=default_treatment(),
        tasks_spec=tasks_spec,
        experiment_id=experiment_id,
        limits=replace(DEFAULT_TASK_LIMITS, **limits),
    )
    return agent, run, calls


def _iterations(run: EngineRun, task_id: str = "task_01") -> list[IterationFinishedEvent]:
    return [
        e
        for e in run.events()
        if isinstance(e, IterationFinishedEvent) and e.task_id == task_id
    ]


def _finished(run: EngineRun, task_id: str = "task_01") -> TaskFinishedEvent:
    (event,) = [
        e for e in run.events() if isinstance(e, TaskFinishedEvent) and e.task_id == task_id
    ]
    return event


def _kinds(agent: ScriptedAgent) -> list[str]:
    return [r.kind for r in agent.requests]


# --- Row: infra_error -------------------------------------------------------------------


def test_infra_error_skips_smoke_and_gate_and_stops_the_task(tmp_path: Path) -> None:
    agent, run, calls = _run(tmp_path, lambda _r: _result("infra_error"))

    assert run.summary.outcome == RunOutcome.INFRA_ERROR
    assert run.summary.stop_reason == "infra_error"
    assert (calls.smoke, calls.gate) == (0, 0)
    (it,) = _iterations(run)
    assert it.agent_stop_reason == "infra_error"
    assert it.gate_passed is None
    assert it.failure_class is None
    assert (it.smoke_retries, it.smoke_kind) == (0, None)
    assert it.error is not None
    done = _finished(run)
    assert (done.passed, done.stop_reason) == (False, "infra_error")
    assert _kinds(agent) == ["task"]


# --- Row: step_cap / token_cap / context_overflow ----------------------------------------


@pytest.mark.parametrize("cap", _CAPS)
def test_capped_turn_with_passing_gate_counts_as_passed(
    tmp_path: Path, cap: AgentStopReason
) -> None:
    def respond(request: AgentRequest) -> AgentResult:
        _solve(request)
        return _result(cap)

    agent, run, calls = _run(tmp_path, respond)

    assert run.summary.outcome == RunOutcome.PASSED
    (it,) = _iterations(run)
    assert (it.agent_stop_reason, it.gate_passed) == (cap, True)
    assert _finished(run).stop_reason == "passed"
    assert calls.gate == 1
    assert _kinds(agent) == ["task"]


@pytest.mark.parametrize("cap", _CAPS)
def test_capped_turn_gets_no_smoke_retries_and_stops_with_its_own_reason(
    tmp_path: Path, cap: AgentStopReason
) -> None:
    agent, run, calls = _run(tmp_path, lambda _r: _result(cap), smoke_fn=_smoke_failing)

    assert run.summary.outcome == RunOutcome.STALLED
    assert (calls.smoke, calls.gate) == (1, 1), "smoke runs once, gate still runs on partial work"
    (it,) = _iterations(run)
    assert (it.smoke_retries, it.smoke_passed_final, it.gate_passed) == (0, False, False)
    done = _finished(run)
    assert (done.passed, done.stop_reason) == (False, cap)
    assert _kinds(agent) == ["task"], "no smoke fix turn after a capped turn"


# --- Row: completed, smoke stage ----------------------------------------------------------


def test_zero_smoke_retries_skips_the_smoke_stage_but_not_the_gate(tmp_path: Path) -> None:
    agent, run, calls = _run(
        tmp_path, lambda _r: _result("completed"), auto_smoke_retries=0, max_iters=1
    )

    assert calls.smoke == 0
    assert calls.gate == 1
    (it,) = _iterations(run)
    assert (it.smoke_kind, it.smoke_passed_final, it.smoke_retries) == ("skipped", None, 0)
    assert it.gate_passed is False
    assert _kinds(agent) == ["task"]


def test_smoke_fix_turn_runs_inside_the_same_iteration_and_its_tokens_count(
    tmp_path: Path,
) -> None:
    def respond(request: AgentRequest) -> AgentResult:
        if request.kind == "smoke_feedback":
            _solve(request)
        return _result("completed")

    agent, run, calls = _run(tmp_path, respond, max_iters=1)

    assert run.summary.outcome == RunOutcome.PASSED, "a smoke retry must not consume max_iters"
    assert _kinds(agent) == ["task", "smoke_feedback"]
    assert {r.iteration for r in agent.requests} == {1}
    (it,) = _iterations(run)
    assert (it.iteration, it.smoke_retries, it.smoke_passed_final) == (1, 1, True)
    assert (it.input_tokens, it.output_tokens) == (20, 10)
    done = _finished(run)
    assert (done.total_input_tokens, done.total_output_tokens) == (20, 10)
    assert calls.smoke == 2


def test_exhausted_smoke_retries_still_reach_the_gate(tmp_path: Path) -> None:
    def gate_passes(_ws: Path, task_id: str) -> GateResult:
        return gate_result(task_id, "contract", ())

    agent, run, calls = _run(
        tmp_path, lambda _r: _result("completed"), smoke_fn=_smoke_failing, gate_fn=gate_passes
    )

    assert run.summary.outcome == RunOutcome.PASSED
    assert _kinds(agent) == ["task", "smoke_feedback", "smoke_feedback", "smoke_feedback"]
    (it,) = _iterations(run)
    assert (it.smoke_retries, it.smoke_passed_final, it.gate_passed) == (3, False, True)
    assert calls.gate == 1


# --- Row: failures inside a smoke fix turn --------------------------------------------------


def _fails_in_smoke_fix_turn(stop: AgentStopReason) -> Callable[[AgentRequest], AgentResult]:
    def respond(request: AgentRequest) -> AgentResult:
        return _result(stop if request.kind == "smoke_feedback" else "completed")

    return respond


def test_infra_error_in_a_smoke_fix_turn_stops_before_the_gate(tmp_path: Path) -> None:
    agent, run, calls = _run(tmp_path, _fails_in_smoke_fix_turn("infra_error"))

    assert run.summary.outcome == RunOutcome.INFRA_ERROR
    assert calls.gate == 0
    assert _kinds(agent) == ["task", "smoke_feedback"]
    (it,) = _iterations(run)
    assert (it.agent_stop_reason, it.gate_passed, it.smoke_retries) == ("infra_error", None, 1)
    assert _finished(run).stop_reason == "infra_error"


@pytest.mark.parametrize("cap", _CAPS)
def test_cap_in_a_smoke_fix_turn_ends_retries_runs_the_gate_and_stops_with_that_cap(
    tmp_path: Path, cap: AgentStopReason
) -> None:
    agent, run, calls = _run(tmp_path, _fails_in_smoke_fix_turn(cap))

    assert run.summary.outcome == RunOutcome.STALLED
    assert calls.gate == 1
    assert _kinds(agent) == ["task", "smoke_feedback"], "no further retries after a cap"
    (it,) = _iterations(run)
    assert (it.agent_stop_reason, it.smoke_retries, it.gate_passed) == (cap, 1, False)
    assert _finished(run).stop_reason == cap


# --- Row: gate fails, loop continues or ends ------------------------------------------------


def _never_passes(_ws: Path, task_id: str) -> GateResult:
    broken = failure("step_mismatch", task_id, "contract", "x", 0)
    return gate_result(task_id, "contract", (broken,))


def test_max_iters_exhaustion_stops_the_arm_before_the_next_task(tmp_path: Path) -> None:
    agent, run, _calls = _run(
        tmp_path,
        lambda _r: _result("completed"),
        gate_fn=_never_passes,
        tasks_spec=None,
        max_iters=2,
        auto_smoke_retries=0,
    )

    assert run.summary.outcome == RunOutcome.STALLED
    assert (run.summary.stop_reason, run.summary.stopped_task_id) == ("max_iters", "task_01")
    assert _kinds(agent) == ["task", "gate_feedback"]
    assert [i.iteration for i in _iterations(run)] == [1, 2]
    done = _finished(run)
    assert (done.stop_reason, done.iterations_used) == ("max_iters", 2)
    assert not [e for e in run.events() if getattr(e, "task_id", None) == "task_02"], (
        "the arm must stop before starting the next task"
    )


def test_token_budget_reached_after_a_failed_gate_stops_before_the_next_iteration(
    tmp_path: Path,
) -> None:
    agent, run, _calls = _run(
        tmp_path,
        lambda _r: _result("completed"),
        gate_fn=_never_passes,
        auto_smoke_retries=0,
        max_iters=5,
        max_task_tokens=_TOKENS_PER_TURN,
    )

    assert run.summary.outcome == RunOutcome.STALLED
    assert _kinds(agent) == ["task"]
    done = _finished(run)
    assert (done.stop_reason, done.iterations_used) == ("token_cap", 1)


def test_one_token_below_the_budget_still_allows_the_next_iteration(tmp_path: Path) -> None:
    agent, _run_result, _calls = _run(
        tmp_path,
        lambda _r: _result("completed"),
        gate_fn=_never_passes,
        auto_smoke_retries=0,
        max_iters=2,
        max_task_tokens=_TOKENS_PER_TURN + 1,
    )

    assert _kinds(agent) == ["task", "gate_feedback"]


def test_gate_feedback_then_regression_then_pass_records_exact_classes(tmp_path: Path) -> None:
    attempts: dict[str, int] = {}

    def gate(_ws: Path, task_id: str) -> GateResult:
        attempts[task_id] = attempts.get(task_id, 0) + 1
        if task_id == "task_01" or attempts[task_id] >= 3:
            return gate_result(task_id, "contract", ())
        if attempts[task_id] == 1:
            broken = failure("step_mismatch", "task_01", "contract", "ping", 0)
        else:
            broken = failure("step_mismatch", task_id, "contract", "adjust", 0)
        return gate_result(task_id, "contract", (broken,))

    agent, run, _calls = _run(
        tmp_path,
        lambda _r: _result("completed"),
        gate_fn=gate,
        tasks_spec=None,
        auto_smoke_retries=0,
    )

    assert run.summary.outcome == RunOutcome.PASSED
    task_two = [r for r in agent.requests if r.task_id == "task_02"]
    assert [r.kind for r in task_two] == ["task", "gate_feedback", "gate_feedback"]
    assert "task_01" in task_two[1].prompt, "feedback names the broken earlier task"
    rows = [
        (i.iteration, i.gate_passed, i.failure_class, i.regression_task_ids)
        for i in _iterations(run, "task_02")
    ]
    assert rows == [
        (1, False, "regression", ("task_01",)),
        (2, False, "semantic", ()),
        (3, True, None, ()),
    ]
    done = _finished(run, "task_02")
    assert (done.passed, done.iterations_used, done.stop_reason) == (True, 3, "passed")

