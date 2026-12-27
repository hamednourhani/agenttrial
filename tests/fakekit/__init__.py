"""Contract-verified fakes for the five adapter protocols, plus a small engine harness.

Stdlib, ``agenttrial.contracts`` and ``agenttrial.core`` only: never ``agenttrial.adapters``.
"""

from fakekit.agent import ScriptedAgent, completed, telemetry
from fakekit.checks import FakeGate, FakeMetrics, FakeSmoke, failure, gate_result
from fakekit.harness import EngineRun, default_treatment, read_events, run_engine, shared_schemas
from fakekit.minimal_v1 import EXAMPLE_DIR, copy_suite, solution_files
from fakekit.registry import AGENT_NAME, make_registry
from fakekit.workspace import FakeWorkspace

__all__ = [
    "AGENT_NAME",
    "EXAMPLE_DIR",
    "EngineRun",
    "FakeGate",
    "FakeMetrics",
    "FakeSmoke",
    "FakeWorkspace",
    "ScriptedAgent",
    "completed",
    "copy_suite",
    "default_treatment",
    "failure",
    "gate_result",
    "make_registry",
    "read_events",
    "run_engine",
    "shared_schemas",
    "solution_files",
    "telemetry",
]
