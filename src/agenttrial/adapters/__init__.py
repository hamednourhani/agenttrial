"""Concrete Phase 1 adapter implementations and scripted stub agent."""

from agenttrial.adapters.baseline_git import BASELINE_GIT_CONFIG_SCHEMA, BaselineGitMetrics
from agenttrial.adapters.command_gate import COMMAND_GATE_CONFIG_SCHEMA, CommandGate
from agenttrial.adapters.command_smoke import COMMAND_SMOKE_CONFIG_SCHEMA, CommandSmokeCheck
from agenttrial.adapters.direct_api import AGENT_CONFIG_SCHEMA as DIRECT_API_CONFIG_SCHEMA
from agenttrial.adapters.direct_api import AGENT_CONFIG_VERSION as DIRECT_API_CONFIG_VERSION
from agenttrial.adapters.direct_api import (
    DEFAULT_TIMEOUT_SECONDS,
    MAX_RETRIES,
    PROMPT_TEMPLATE_VERSION,
    TOOL_SET_VERSION,
    DirectApiAgent,
    PricingSnapshot,
    assemble_system_prompt,
    compute_cost_usd,
    execute_workspace_tool,
    load_prompt_asset,
    load_tool_schemas_asset,
    lookup_pricing,
    normalize_base_url,
    pricing_to_config,
)
from agenttrial.adapters.local_git import LocalGitWorkspace
from agenttrial.adapters.python_ast import PYTHON_AST_CONFIG_SCHEMA, PythonAstMetrics
from agenttrial.adapters.python_callable import (
    PYTHON_CALLABLE_CONFIG_SCHEMA,
    PythonCallableSmokeCheck,
)
from agenttrial.adapters.python_subprocess import (
    PYTHON_SUBPROCESS_CONFIG_SCHEMA,
    PythonSubprocessGate,
)
from agenttrial.adapters.stub_agent import AGENT_CONFIG_SCHEMA as STUB_AGENT_CONFIG_SCHEMA
from agenttrial.adapters.stub_agent import AGENT_CONFIG_VERSION as STUB_AGENT_CONFIG_VERSION
from agenttrial.adapters.stub_agent import (
    StubAgent,
    StubTaskScript,
    compute_stub_script_sha256,
    load_stub_script,
)

__all__ = [
    "COMMAND_GATE_CONFIG_SCHEMA",
    "COMMAND_SMOKE_CONFIG_SCHEMA",
    "CommandGate",
    "CommandSmokeCheck",
    "DIRECT_API_CONFIG_SCHEMA",
    "DIRECT_API_CONFIG_VERSION",
    "STUB_AGENT_CONFIG_SCHEMA",
    "STUB_AGENT_CONFIG_VERSION",
    "pricing_to_config",
    "BASELINE_GIT_CONFIG_SCHEMA",
    "DEFAULT_TIMEOUT_SECONDS",
    "MAX_RETRIES",
    "PROMPT_TEMPLATE_VERSION",
    "PYTHON_AST_CONFIG_SCHEMA",
    "PYTHON_CALLABLE_CONFIG_SCHEMA",
    "PYTHON_SUBPROCESS_CONFIG_SCHEMA",
    "TOOL_SET_VERSION",
    "BaselineGitMetrics",
    "DirectApiAgent",
    "LocalGitWorkspace",
    "PricingSnapshot",
    "PythonAstMetrics",
    "PythonCallableSmokeCheck",
    "PythonSubprocessGate",
    "StubAgent",
    "StubTaskScript",
    "assemble_system_prompt",
    "compute_cost_usd",
    "compute_stub_script_sha256",
    "execute_workspace_tool",
    "load_prompt_asset",
    "load_stub_script",
    "load_tool_schemas_asset",
    "lookup_pricing",
    "normalize_base_url",
]
