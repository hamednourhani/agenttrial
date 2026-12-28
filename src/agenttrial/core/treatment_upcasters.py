"""In-memory ``treatment`` upcasters (``v1 -> ... -> v5``) and the ``agent_config`` hash."""

from __future__ import annotations

import copy
import hashlib
import json
from typing import Any


def canonical_agent_config_sha256(agent_config: Any) -> str:
    """SHA-256 of the canonical JSON form (sorted keys, compact separators) of ``agent_config``."""
    canonical = json.dumps(
        agent_config, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


_TREATMENT_V5_CORE_KEYS = frozenset(
    {
        "schema_version",
        "experiment_id",
        "arm",
        "description",
        "agent",
        "model",
        "max_response_tokens",
        "session_mode",
        "feedback_formatter_version",
        "context",
        "context_skipped",
        "metrics_collectors",
        "forked_from",
    }
)


def upcast_treatment_v4_to_v5(data: dict[str, Any]) -> dict[str, Any]:
    """Move every non-core v4 key into ``agent_config`` (name-free); null values are dropped."""
    upgraded = {k: copy.deepcopy(v) for k, v in data.items() if k in _TREATMENT_V5_CORE_KEYS}
    agent_config = {
        k: copy.deepcopy(v)
        for k, v in data.items()
        if k not in _TREATMENT_V5_CORE_KEYS and v is not None
    }
    upgraded["schema_version"] = "5"
    upgraded["agent_config_version"] = "1"
    upgraded["agent_config"] = agent_config
    upgraded["agent_config_sha256"] = canonical_agent_config_sha256(agent_config)
    return upgraded


def upcast_treatment_v1_to_v2(data: dict[str, Any]) -> dict[str, Any]:
    upgraded = copy.deepcopy(data)
    upgraded["schema_version"] = "2"
    upgraded.setdefault("description", None)
    return upgraded


def upcast_treatment_v2_to_v3(data: dict[str, Any]) -> dict[str, Any]:
    upgraded = copy.deepcopy(data)
    upgraded["schema_version"] = "3"
    upgraded.setdefault("reasoning_effort", None)
    return upgraded


def upcast_treatment_v3_to_v4(data: dict[str, Any]) -> dict[str, Any]:
    upgraded = copy.deepcopy(data)
    upgraded["schema_version"] = "4"
    fork_raw = upgraded.get("forked_from")
    if isinstance(fork_raw, dict):
        fork_copy = dict(fork_raw)
        fork_copy.setdefault("experiment_id", None)
        upgraded["forked_from"] = fork_copy
    return upgraded
