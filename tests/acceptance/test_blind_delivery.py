"""Acceptance: what the engine hands to an agent (INV-07 blind delivery).

Uses only the fake kit plus the public engine, so it holds for any adapter.
"""

from __future__ import annotations

from pathlib import Path

from agenttrial.core import RunOutcome
from fakekit import (
    EXAMPLE_DIR,
    ScriptedAgent,
    default_treatment,
    run_engine,
    solution_files,
)

_HIDDEN_NAMES = ("scenarios", "hooks.py", "tasks", "reference", "tests")


def _task_text(task: str) -> str:
    return (EXAMPLE_DIR / "tasks" / f"{task}.md").read_text(encoding="utf-8")


def _solved_run(tmp_path: Path) -> ScriptedAgent:
    agent = ScriptedAgent(solution_files())
    run = run_engine(tmp_path, agent, treatment_input=default_treatment())
    assert run.summary.outcome == RunOutcome.PASSED
    return agent


def test_agent_never_sees_scenarios_hooks_or_other_task_files(tmp_path: Path) -> None:
    agent = _solved_run(tmp_path)
    assert agent.listings, "the agent was never called"
    for listing in agent.listings:
        for path in listing:
            parts = Path(path).parts
            assert not set(parts) & set(_HIDDEN_NAMES), f"agent could see {path}"


def test_prompt_contains_only_the_current_task(tmp_path: Path) -> None:
    agent = _solved_run(tmp_path)
    first_turns = {r.task_id: r for r in agent.requests if r.kind == "task"}
    assert set(first_turns) == {"task_01", "task_02"}
    assert _task_text("task_01").strip() in first_turns["task_01"].prompt
    assert _task_text("task_02").strip() not in first_turns["task_01"].prompt
    assert "# Task 02" not in first_turns["task_01"].prompt
    assert _task_text("task_02").strip() in first_turns["task_02"].prompt


def test_standing_brief_is_the_suites_neutral_brief(tmp_path: Path) -> None:
    agent = _solved_run(tmp_path)
    brief = (EXAMPLE_DIR / "standing_brief.md").read_text(encoding="utf-8").strip()
    assert all(r.standing_brief is not None for r in agent.requests)
    assert all(brief in (r.standing_brief or "") for r in agent.requests)


def test_no_scenario_or_hook_text_in_any_request_field(tmp_path: Path) -> None:
    agent = _solved_run(tmp_path)
    scenario_names = [p.stem for p in (EXAMPLE_DIR / "scenarios").glob("*.json")]
    assert scenario_names, "fixture suite has no scenarios to check against"
    for request in agent.requests:
        visible = "\n".join(
            [request.prompt, request.standing_brief or "", *(c for _, c in request.context_blocks)]
        )
        assert "hooks.py" not in visible
        for name in scenario_names:
            assert name not in visible, f"scenario id {name!r} reached the agent"
