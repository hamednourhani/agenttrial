"""Build an ``AdapterRegistry`` from fakes.

The registered names (``local_git``, ``python_callable``, ...) are only the strings a suite
and the engine use to look adapters up. Nothing here imports a real adapter.
"""

from __future__ import annotations

from agenttrial.contracts import Agent, Gate, Metrics, SmokeCheck, Workspace
from agenttrial.core import AdapterRegistry
from fakekit.checks import FakeGate, FakeMetrics, FakeSmoke
from fakekit.workspace import FakeWorkspace

AGENT_NAME = "scripted"


def make_registry(
    agent: Agent,
    *,
    workspace: Workspace | None = None,
    smoke: SmokeCheck | None = None,
    gate: Gate | None = None,
    metrics: dict[str, Metrics] | None = None,
) -> AdapterRegistry:
    ws = workspace if workspace is not None else FakeWorkspace()
    smoke_check = smoke if smoke is not None else FakeSmoke()
    gate_check = gate if gate is not None else FakeGate()
    collectors = metrics or {
        "baseline_git": FakeMetrics("baseline_git"),
        "python_ast": FakeMetrics("python_ast"),
    }
    registry = AdapterRegistry()
    registry.register_workspace("local_git", lambda: ws)
    registry.register_agent(AGENT_NAME, lambda _treatment, _key: agent)
    registry.register_smoke_check("python_callable", lambda _cfg: smoke_check)
    registry.register_gate("python_subprocess", lambda _cfg: gate_check)
    for name, collector in collectors.items():
        registry.register_metrics(name, lambda _cfg, c=collector: c)
    return registry
