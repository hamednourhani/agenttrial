"""Acceptance: ``--context`` blocks are frozen, ordered, and identical on every turn."""

from __future__ import annotations

from pathlib import Path

from agenttrial.core import RunOutcome
from fakekit import ScriptedAgent, default_treatment, make_registry, run_engine, solution_files


def _write_context(tmp_path: Path) -> tuple[Path, Path]:
    first = tmp_path / "ctx_a.md"
    second = tmp_path / "ctx_b.md"
    first.write_text("alpha guide\n", encoding="utf-8")
    second.write_text("beta guide\n", encoding="utf-8")
    return first, second


def _contents(blocks: tuple[tuple[str, str], ...]) -> list[str]:
    return [content.strip() for _, content in blocks]


def test_context_blocks_arrive_in_the_order_given_on_every_task(tmp_path: Path) -> None:
    first, second = _write_context(tmp_path)
    agent = ScriptedAgent(solution_files())
    run = run_engine(
        tmp_path,
        agent,
        treatment_input=default_treatment(context_paths=(second, first)),
    )
    assert run.summary.outcome == RunOutcome.PASSED
    assert {r.task_id for r in agent.requests} == {"task_01", "task_02"}
    for request in agent.requests:
        assert _contents(request.context_blocks) == ["beta guide", "alpha guide"]


def test_resumed_run_uses_the_frozen_blocks_even_if_the_files_change(tmp_path: Path) -> None:
    first, second = _write_context(tmp_path)
    agent = ScriptedAgent(solution_files())
    registry = make_registry(agent)
    created = run_engine(
        tmp_path,
        agent,
        registry=registry,
        treatment_input=default_treatment(context_paths=(first, second)),
        tasks_spec="task_01",
    )
    assert created.summary.tasks_passed == 1

    first.write_text("CHANGED after freezing\n", encoding="utf-8")
    second.unlink()

    resumed = run_engine(
        tmp_path, agent, registry=registry, experiment_id=created.experiment_id, resume=True
    )
    assert resumed.summary.outcome == RunOutcome.PASSED
    by_task = {r.task_id: r for r in agent.requests}
    assert _contents(by_task["task_01"].context_blocks) == ["alpha guide", "beta guide"]
    assert by_task["task_02"].context_blocks == by_task["task_01"].context_blocks
