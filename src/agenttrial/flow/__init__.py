"""Flow runner (v1 skeleton): compile a suite into a flow of stages, run it, record it.

Standard library only. Nothing here imports the rest of agenttrial, and nothing else
imports this package yet (it joins the engine at the end of the 1.0.0 work).
"""

from agenttrial.flow.compile import CHECKS, compile_flow
from agenttrial.flow.environment import Capabilities, Environment, Outcome, StageCall
from agenttrial.flow.errors import (
    AccessDenied,
    CompileError,
    FlowError,
    FrozenMismatch,
    NotConfirmed,
    PreflightError,
    Problem,
)
from agenttrial.flow.host import HostEnvironment
from agenttrial.flow.model import CompiledFlow
from agenttrial.flow.options import ForkSpec, RunOptions
from agenttrial.flow.plan import render_plan
from agenttrial.flow.preflight import PREFLIGHT_CHECKS, preflight
from agenttrial.flow.runner import RUNTIME_CHECKS, FlowRunner, RunSummary
from agenttrial.flow.stub import StubEnvironment, StubTimeout, StubView

__all__ = [
    "CHECKS",
    "PREFLIGHT_CHECKS",
    "RUNTIME_CHECKS",
    "AccessDenied",
    "Capabilities",
    "CompileError",
    "CompiledFlow",
    "Environment",
    "FlowError",
    "FlowRunner",
    "ForkSpec",
    "RunOptions",
    "FrozenMismatch",
    "HostEnvironment",
    "NotConfirmed",
    "Outcome",
    "PreflightError",
    "Problem",
    "RunSummary",
    "StageCall",
    "StubEnvironment",
    "StubTimeout",
    "StubView",
    "compile_flow",
    "preflight",
    "render_plan",
]
