"""A scripted ``Agent`` fake that records exactly what the engine hands to an agent."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from agenttrial.contracts import AgentRequest, AgentResult, ExecutionTelemetry


def telemetry(**overrides: Any) -> ExecutionTelemetry:
    """Build telemetry with small, valid defaults; override any field by keyword."""
    fields: dict[str, Any] = {
        "input_tokens": 10,
        "cached_tokens": 0,
        "output_tokens": 5,
        "reasoning_tokens": None,
        "served_model": "fake-model",
        "cost_usd": 0.0,
        "tool_calls": 1,
        "wall_time_ms": 1,
    }
    fields.update(overrides)
    return ExecutionTelemetry(**fields)


def completed(**telemetry_overrides: Any) -> AgentResult:
    return AgentResult(telemetry=telemetry(**telemetry_overrides), stop_reason="completed")


def _listing(workspace_path: Path) -> tuple[str, ...]:
    if not workspace_path.is_dir():
        return ()
    return tuple(
        sorted(
            p.relative_to(workspace_path).as_posix()
            for p in workspace_path.rglob("*")
            if p.is_file() and ".git" not in p.relative_to(workspace_path).parts
        )
    )


class ScriptedAgent:
    """Implements the ``Agent`` protocol.

    By default each turn writes ``files_by_task[task_id]`` into the workspace and reports a
    completed turn. Pass ``respond`` to take full control of a turn. Every call is recorded:
    ``requests`` holds the ``AgentRequest`` objects and ``listings`` the files visible in the
    workspace at the moment the agent was called (before it did anything).
    """

    def __init__(
        self,
        files_by_task: Mapping[str, Mapping[str, str]] | None = None,
        *,
        respond: Callable[[AgentRequest], AgentResult] | None = None,
    ) -> None:
        self._files_by_task = files_by_task or {}
        self._respond = respond
        self.requests: list[AgentRequest] = []
        self.listings: list[tuple[str, ...]] = []

    def run_turn(self, request: AgentRequest) -> AgentResult:
        self.requests.append(request)
        self.listings.append(_listing(request.workspace_path))
        if self._respond is not None:
            return self._respond(request)
        for rel, content in self._files_by_task.get(request.task_id, {}).items():
            target = request.workspace_path / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        return completed()
