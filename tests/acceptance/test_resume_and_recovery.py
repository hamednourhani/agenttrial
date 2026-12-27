"""Acceptance: a run killed mid-task resumes cleanly and its paid work is still counted.

Documented in docs/architecture.md section 5 (Resume & Attempt State Machine, including the
reporting rule that totals sum every ``iteration_finished`` event).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path

import pytest

from agenttrial.contracts import AgentRequest, AgentResult
from agenttrial.contracts.defaults import DEFAULT_TASK_LIMITS
from agenttrial.core import (
    ExperimentNoteEvent,
    IterationFinishedEvent,
    RunOutcome,
    TaskFinishedEvent,
)
from agenttrial.report import build_report_data
from fakekit import (
    ScriptedAgent,
    completed,
    default_treatment,
    make_registry,
    read_events,
    run_engine,
    shared_schemas,
    solution_files,
)

_EXPERIMENT = "recovery"
_JUNK_FILE = "partial_edit.txt"
_NO_SMOKE = replace(DEFAULT_TASK_LIMITS, auto_smoke_retries=0)


class Killed(BaseException):
    """Not an ``Exception``: the engine cannot record it as a handled error, like a SIGKILL."""


@dataclass
class _CrashyModel:
    """Solves task_01. On task_02 it leaves a failing edit, then dies on the feedback turn."""

    armed: bool = True
    killed_requests: list[AgentRequest] = field(default_factory=list)

    def __call__(self, request: AgentRequest) -> AgentResult:
        root = request.workspace_path
        if request.task_id == "task_01" or not self.armed:
            for rel, content in solution_files()[request.task_id].items():
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text(content, encoding="utf-8")
        elif request.kind == "task":
            (root / _JUNK_FILE).write_text("half-finished\n", encoding="utf-8")
            (root / "app").mkdir(exist_ok=True)
            (root / "app" / "__init__.py").write_text("# not yet\n", encoding="utf-8")
        else:
            self.killed_requests.append(request)
            raise Killed
        return completed()


@dataclass
class _Scenario:
    agent: ScriptedAgent
    runs_root: Path
    requests_before_resume: int


def _crash_then_resume(tmp_path: Path) -> _Scenario:
    model = _CrashyModel()
    agent = ScriptedAgent(respond=model)
    registry = make_registry(agent)
    with pytest.raises(Killed):
        run_engine(
            tmp_path,
            agent,
            registry=registry,
            experiment_id=_EXPERIMENT,
            treatment_input=default_treatment(),
            limits=_NO_SMOKE,
        )
    before = len(agent.requests)
    model.armed = False
    resumed = run_engine(
        tmp_path, agent, registry=registry, experiment_id=_EXPERIMENT, resume=True, limits=_NO_SMOKE
    )
    assert resumed.summary.outcome == RunOutcome.PASSED
    assert resumed.summary.tasks_passed == 2
    return _Scenario(agent, tmp_path / "runs", before)


def test_a_kill_leaves_a_partial_attempt_with_no_task_finished(tmp_path: Path) -> None:
    scenario = _crash_then_resume(tmp_path)
    events = read_events(scenario.runs_root, _EXPERIMENT)
    first_attempt = [
        e
        for e in events
        if isinstance(e, IterationFinishedEvent) and e.task_id == "task_02" and e.attempt == 1
    ]
    assert [e.iteration for e in first_attempt] == [1], (
        "only the in-flight iteration is lost; the completed one stays in the log"
    )
    finished = [e for e in events if isinstance(e, TaskFinishedEvent) and e.task_id == "task_02"]
    assert [(e.attempt, e.passed) for e in finished] == [(2, True)]


def test_resume_discards_the_partial_edits_and_starts_a_fresh_attempt(tmp_path: Path) -> None:
    scenario = _crash_then_resume(tmp_path)
    resumed_turns = scenario.agent.requests[scenario.requests_before_resume :]
    listings = scenario.agent.listings[scenario.requests_before_resume :]

    assert [r.task_id for r in resumed_turns] == ["task_02"], "task_01 must not be run again"
    assert resumed_turns[0].kind == "task", "a resumed task starts over with the task prompt"
    assert {r.attempt for r in resumed_turns} == {2}
    assert resumed_turns[0].iteration == 1
    assert _JUNK_FILE not in listings[0], "workspace was not reset to the task's base commit"
    assert "app/__init__.py" in listings[0], "the already-passed task_01 work must be kept"


def test_resume_records_a_task_resumed_note(tmp_path: Path) -> None:
    scenario = _crash_then_resume(tmp_path)
    notes = [
        e
        for e in read_events(scenario.runs_root, _EXPERIMENT)
        if isinstance(e, ExperimentNoteEvent) and e.note_kind == "task_resumed"
    ]
    assert [n.task_id for n in notes] == ["task_02"]


def test_report_counts_the_crashed_attempts_completed_iterations(tmp_path: Path) -> None:
    scenario = _crash_then_resume(tmp_path)
    data = build_report_data(scenario.runs_root / _EXPERIMENT, shared_schemas())
    # Paid turns that reached iteration_finished: task_01, task_02 attempt 1, task_02 attempt 2.
    # Each reports 10 input and 5 output tokens. The killed turn never finished and is lost.
    (arm,) = data["arms"]
    assert (arm["input_tokens"], arm["output_tokens"]) == (30, 15)
    (task_two,) = [t for t in data["tasks"] if t["task_id"] == "task_02"]
    assert (task_two["input_tokens"], task_two["output_tokens"]) == (20, 10)
