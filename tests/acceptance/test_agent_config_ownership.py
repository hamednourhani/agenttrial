"""The agent adapter owns its settings: core freezes, hashes, and validates an opaque mapping.

ADR-0011: ``treatment/v5`` keeps only identity in core and moves every agent or vendor setting
into ``agent_config``, validated by the adapter's own schema before the agent is built.
"""

from __future__ import annotations

import copy
import dataclasses
import json
from pathlib import Path
from typing import Any

import pytest

from agenttrial.contracts import TreatmentSpec
from agenttrial.core import AdapterConfigError, SchemaRegistry
from agenttrial.core.schemas import canonical_agent_config_sha256
from fakekit import ScriptedAgent, default_treatment, run_engine, shared_schemas
from fakekit.registry import AGENT_NAME, make_registry

_VENDOR_FIELDS = (
    "provider",
    "base_url",
    "base_url_label",
    "base_url_sha256",
    "api_key_env",
    "temperature",
    "reasoning_effort",
    "prompt_template_version",
    "prompt_sha256",
    "tool_set_version",
    "tool_schema_sha256",
    "stub_script_sha256",
    "pricing",
)

_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {"effort": {"type": "string"}, "budget": {"type": "integer"}},
}


def _v4_direct_api_treatment() -> dict[str, Any]:
    return {
        "schema_version": "4",
        "experiment_id": "old-exp",
        "arm": "baseline",
        "description": "an older arm",
        "agent": "direct_api",
        "provider": "openai-compatible",
        "base_url": "https://api.example.com/v1",
        "base_url_label": "api.example.com",
        "base_url_sha256": "a" * 64,
        "api_key_env": "SOME_KEY",
        "model": "some-model",
        "temperature": 0.0,
        "reasoning_effort": None,
        "max_response_tokens": 4096,
        "session_mode": "cold_per_task",
        "prompt_template_version": "direct_api/v1",
        "prompt_sha256": "b" * 64,
        "tool_set_version": "direct_api_tools/v1",
        "tool_schema_sha256": "c" * 64,
        "stub_script_sha256": None,
        "feedback_formatter_version": "core_feedback/v1",
        "context": [],
        "context_skipped": [],
        "pricing": {
            "version": "1",
            "host": "api.example.com",
            "model": "some-model",
            "input_uncached_per_1m": 1.0,
            "input_cached_per_1m": 0.5,
            "output_per_1m": 2.0,
        },
        "metrics_collectors": ["baseline_git"],
        "forked_from": None,
    }


def test_treatment_has_no_vendor_fields() -> None:
    fields = {f.name for f in dataclasses.fields(TreatmentSpec)}
    assert not fields & set(_VENDOR_FIELDS)
    assert {"agent_config", "agent_config_version", "agent_config_sha256"} <= fields
    schema = json.loads(
        (Path(__file__).resolve().parents[2] / "schemas/treatment/v5.schema.json").read_text(
            encoding="utf-8"
        )
    )
    assert not set(schema["properties"]) & set(_VENDOR_FIELDS)


def test_treatment_v4_upcasts_to_v5_agent_config() -> None:
    spec = SchemaRegistry().load("treatment", _v4_direct_api_treatment())
    assert spec.model == "some-model"
    assert spec.max_response_tokens == 4096
    assert spec.agent_config["base_url"] == "https://api.example.com/v1"
    assert spec.agent_config["api_key_env"] == "SOME_KEY"
    assert spec.agent_config["pricing"]["output_per_1m"] == 2.0
    # null values are dropped, so an adapter reads an absent key as null
    assert "reasoning_effort" not in spec.agent_config
    assert "stub_script_sha256" not in spec.agent_config
    assert spec.agent_config_version == "1"
    assert spec.agent_config_sha256 == canonical_agent_config_sha256(dict(spec.agent_config))


def test_the_agent_config_hash_ignores_key_order() -> None:
    one = {"b": 1, "a": {"y": 2, "x": 1}}
    two = {"a": {"x": 1, "y": 2}, "b": 1}
    assert canonical_agent_config_sha256(one) == canonical_agent_config_sha256(two)
    assert canonical_agent_config_sha256(one) != canonical_agent_config_sha256({"a": 1})


def test_agent_config_is_frozen_and_hashed_in_the_saved_treatment(tmp_path: Path) -> None:
    registry = make_registry(ScriptedAgent())
    registry.register_agent(AGENT_NAME, lambda _t, _k: ScriptedAgent(), _SCHEMA, "7")
    run = run_engine(
        tmp_path,
        ScriptedAgent(),
        registry=registry,
        treatment_input=default_treatment(
            agent_config={"effort": "high", "budget": 3, "skip": None}
        ),
    )
    saved = json.loads(
        (run.experiment_dir / "treatments" / "baseline" / "treatment.json").read_text("utf-8")
    )
    assert saved["schema_version"] == "5"
    assert saved["agent_config"] == {"effort": "high", "budget": 3}
    assert saved["agent_config_version"] == "7"
    assert saved["agent_config_sha256"] == canonical_agent_config_sha256(saved["agent_config"])
    assert (
        shared_schemas().load("treatment", copy.deepcopy(saved)).agent_config
        == saved["agent_config"]
    )


def test_agent_config_is_validated_before_the_agent_runs(tmp_path: Path) -> None:
    agent = ScriptedAgent()
    registry = make_registry(agent)
    registry.register_agent(AGENT_NAME, lambda _t, _k: agent, _SCHEMA, "1")
    with pytest.raises(AdapterConfigError, match=r"scripted.*budget"):
        run_engine(
            tmp_path,
            agent,
            registry=registry,
            treatment_input=default_treatment(agent_config={"budget": "not-a-number"}),
        )
    assert agent.requests == []
    assert not (tmp_path / "runs" / "acc").exists()
