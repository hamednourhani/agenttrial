"""Acceptance: gate-feedback turns keep the agent blind (INV-07).

The agent legitimately learns what failed, through the core-owned feedback text. It must not
learn anything else: no scenario or hook content, no future task, no failure the gate did not
report in this iteration. Documented in docs/architecture.md section 4 (feedback channel).
"""

from __future__ import annotations

import json
from pathlib import Path

from agenttrial.contracts import AgentRequest, Failure, GateResult
from agenttrial.core import RunOutcome
from fakekit import (
    EXAMPLE_DIR,
    FakeGate,
    ScriptedAgent,
    default_treatment,
    failure,
    gate_result,
    make_registry,
    run_engine,
    solution_files,
)

_MAX_FAILURES = 15
_FEEDBACK_TOTAL = 20


def _failures(task_id: str) -> tuple[Failure, ...]:
    return tuple(
        failure(
            "step_mismatch",
            task_id,
            f"reported_{n:02d}",
            f"expected-text-{n:02d}",
            0,
            actual=f"actual-text-{n:02d}",
        )
        for n in range(_FEEDBACK_TOTAL)
    )


def _feedback_run(tmp_path: Path) -> ScriptedAgent:
    """Fail task_01's first gate with 20 failures, then let everything pass."""
    calls: dict[str, int] = {}

    def gate(_ws: Path, task_id: str) -> GateResult:
        calls[task_id] = calls.get(task_id, 0) + 1
        if task_id == "task_01" and calls[task_id] == 1:
            return gate_result(task_id, "contract", _failures(task_id))
        return gate_result(task_id, "contract", ())

    agent = ScriptedAgent(solution_files())
    run = run_engine(
        tmp_path,
        agent,
        registry=make_registry(agent, gate=FakeGate(gate)),
        treatment_input=default_treatment(),
    )
    assert run.summary.outcome == RunOutcome.PASSED
    return agent


def _feedback_turns(agent: ScriptedAgent) -> list[AgentRequest]:
    turns = [r for r in agent.requests if r.kind == "gate_feedback"]
    assert turns, "no gate-feedback turn happened, so the feedback channel was not exercised"
    return turns


def test_feedback_turn_carries_the_reported_failures_and_nothing_about_other_scenarios(
    tmp_path: Path,
) -> None:
    agent = _feedback_run(tmp_path)
    scenario_file = json.loads((EXAMPLE_DIR / "scenarios" / "task_01.json").read_text("utf-8"))
    unreported = [s["name"] for s in scenario_file["scenarios"]]
    assert unreported, "fixture suite has no scenarios to check against"
    for turn in _feedback_turns(agent):
        assert "expected-text-00" in turn.prompt and "actual-text-00" in turn.prompt
        for name in unreported:
            assert name not in turn.prompt, f"scenario {name!r} reached the agent via feedback"
        assert "hooks.py" not in turn.prompt


def test_feedback_is_capped_and_failures_beyond_the_cap_are_not_revealed(
    tmp_path: Path,
) -> None:
    agent = _feedback_run(tmp_path)
    for turn in _feedback_turns(agent):
        shown = [n for n in range(_FEEDBACK_TOTAL) if f"expected-text-{n:02d}" in turn.prompt]
        assert shown == list(range(_MAX_FAILURES)), "feedback is not the first 15 failures"
        assert f"showing {_MAX_FAILURES} of {_FEEDBACK_TOTAL} failures" in turn.prompt
        assert f"reported_{_MAX_FAILURES:02d}" not in turn.prompt


def test_feedback_turn_does_not_contain_a_later_task_or_its_files(tmp_path: Path) -> None:
    agent = _feedback_run(tmp_path)
    later_task = (EXAMPLE_DIR / "tasks" / "task_02.md").read_text(encoding="utf-8").strip()
    for turn in _feedback_turns(agent):
        assert turn.task_id == "task_01"
        assert later_task not in turn.prompt
        assert "# Task 02" not in turn.prompt
        assert turn.attempt == 1
    feedback_listings = [
        listing
        for request, listing in zip(agent.requests, agent.listings, strict=True)
        if request.kind == "gate_feedback"
    ]
    for listing in feedback_listings:
        for path in listing:
            assert not {"scenarios", "hooks.py", "tasks", "reference"} & set(Path(path).parts), (
                f"agent could see {path} on a feedback turn"
            )
