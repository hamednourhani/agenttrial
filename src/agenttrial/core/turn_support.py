"""Small helpers for one agent turn: token tally, heartbeat, iteration event payload."""

from __future__ import annotations

import contextvars
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from agenttrial.contracts.protocols import Agent
from agenttrial.contracts.types import AgentRequest, AgentResult, DiffStats, ExecutionTelemetry
from agenttrial.core.schemas import CURRENT_RUN_LOG_SCHEMA_VERSION


@dataclass
class TurnTally:
    """Per-attempt sums of what each turn reported."""

    inputs: list[int] = field(default_factory=list)
    cached: list[int] = field(default_factory=list)
    outputs: list[int] = field(default_factory=list)
    reasoning: list[int | None] = field(default_factory=list)
    costs: list[float | None] = field(default_factory=list)
    wall_ms: int = 0

    def add(self, telemetry: ExecutionTelemetry) -> None:
        self.inputs.append(telemetry.input_tokens)
        self.cached.append(telemetry.cached_tokens)
        self.outputs.append(telemetry.output_tokens)
        self.reasoning.append(telemetry.reasoning_tokens)
        self.costs.append(telemetry.cost_usd)
        self.wall_ms += telemetry.wall_time_ms

    def cost_label(self) -> str:
        if self.costs and all(c is not None for c in self.costs):
            return f"${sum(c for c in self.costs if c is not None):.4f}"
        return "n/a"


def run_turn_with_heartbeat(
    agent: Agent, request: AgentRequest, heartbeat_seconds: float, logger: logging.Logger
) -> AgentResult:
    """Run one agent turn, logging an elapsed-time line at debug level while it runs."""
    stop = threading.Event()
    started = time.monotonic()

    def _beat() -> None:
        while not stop.wait(heartbeat_seconds):
            logger.debug("agent turn %ds elapsed", int(time.monotonic() - started))

    thread: threading.Thread | None = None
    if heartbeat_seconds > 0:
        thread = threading.Thread(target=contextvars.copy_context().run, args=(_beat,), daemon=True)
        thread.start()
    try:
        return agent.run_turn(request)
    finally:
        stop.set()
        if thread is not None:
            thread.join(timeout=1.0)


def iteration_finished_payload(
    ids: dict[str, Any],
    telemetry: ExecutionTelemetry,
    diff: DiffStats,
    *,
    agent_stop_reason: str,
    error: dict[str, Any] | None,
    timestamp: str,
    smoke: dict[str, Any],
    gate: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build one ``iteration_finished`` event; ``gate`` is ``None`` when the gate never ran."""
    gate_fields: dict[str, Any] = {
        "gate_passed": None,
        "active_passed": None,
        "active_total": None,
        "failed_ids": [],
        "failures": [],
        "feedback_truncated": None,
        "regression_task_ids": [],
        "failure_class": None,
    }
    if gate is not None:
        gate_fields.update(gate)
    return {
        "schema_version": CURRENT_RUN_LOG_SCHEMA_VERSION,
        "event": "iteration_finished",
        **ids,
        "timestamp": timestamp,
        "agent_stop_reason": agent_stop_reason,
        "provider_retries": telemetry.provider_retries,
        "backoff_ms": telemetry.backoff_ms,
        **smoke,
        **gate_fields,
        "diff_stats": {
            "files_changed": diff.files_changed,
            "lines_added": diff.lines_added,
            "lines_deleted": diff.lines_deleted,
        },
        "input_tokens": telemetry.input_tokens,
        "cached_tokens": telemetry.cached_tokens,
        "output_tokens": telemetry.output_tokens,
        "reasoning_tokens": telemetry.reasoning_tokens,
        "served_model": telemetry.served_model,
        "cost_usd": telemetry.cost_usd,
        "tool_calls": telemetry.tool_calls,
        "wall_time_ms": telemetry.wall_time_ms,
        "error": error,
        "extensions": dict(telemetry.extensions),
    }
