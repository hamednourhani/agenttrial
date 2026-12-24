"""Concrete Phase 1 adapter implementations and scripted stub agent."""

from agenttrial.adapters.local_git import LocalGitWorkspace
from agenttrial.adapters.python_callable import (
    PYTHON_CALLABLE_CONFIG_SCHEMA,
    PythonCallableSmokeCheck,
)
from agenttrial.adapters.python_subprocess import (
    PYTHON_SUBPROCESS_CONFIG_SCHEMA,
    PythonSubprocessGate,
)
from agenttrial.adapters.stub_agent import (
    StubAgent,
    StubTaskScript,
    compute_stub_script_sha256,
    load_stub_script,
)

__all__ = [
    "PYTHON_CALLABLE_CONFIG_SCHEMA",
    "PYTHON_SUBPROCESS_CONFIG_SCHEMA",
    "LocalGitWorkspace",
    "PythonCallableSmokeCheck",
    "PythonSubprocessGate",
    "StubAgent",
    "StubTaskScript",
    "compute_stub_script_sha256",
    "load_stub_script",
]
