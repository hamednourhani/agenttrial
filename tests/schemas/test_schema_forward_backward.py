"""Backward (v1 -> v2) and forward (v3+ fail-fast) schema compatibility tests."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from agenttrial.contracts import TreatmentSpec
from agenttrial.core import (
    ExperimentNoteEvent,
    IterationFinishedEvent,
    SchemaRegistry,
    TaskFinishedEvent,
    TaskStartedEvent,
    UnsupportedSchemaVersionError,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE_SUITE = REPO_ROOT / "examples" / "minimal-v1" / "suite.json"


def _sample_v1_treatment() -> dict[str, Any]:
    return {
        "schema_version": "1",
        "experiment_id": "compat-exp",
        "arm": "legacy-v1",
        "agent": "stub",
        "provider": None,
        "base_url": None,
        "base_url_label": None,
        "base_url_sha256": None,
        "api_key_env": None,
        "model": None,
        "temperature": 0.0,
        "max_response_tokens": 16384,
        "session_mode": "cold_per_task",
        "prompt_template_version": None,
        "prompt_sha256": None,
        "tool_set_version": None,
        "tool_schema_sha256": None,
        "stub_script_sha256": "a" * 64,
        "feedback_formatter_version": "core_feedback/v1",
        "context": [],
        "context_skipped": [],
        "pricing": None,
        "metrics_collectors": ["baseline_git"],
        "forked_from": None,
    }


def _sample_v1_run_log_events() -> list[dict[str, Any]]:
    return [
        {
            "schema_version": "1",
            "event": "task_started",
            "experiment_id": "compat-exp",
            "arm": "legacy-v1",
            "run_id": "run-01",
            "task_id": "task_01",
            "attempt": 1,
            "timestamp": "2026-12-25T10:00:00Z",
            "base_commit": "0" * 40,
            "runner_version": "0.2.0",
            "runner_git_commit": "1" * 40,
            "limits": {
                "max_iters": 10,
                "max_task_tokens": 20000000,
                "auto_smoke_retries": 3,
                "step_cap": 150,
            },
        },
        {
            "schema_version": "1",
            "event": "iteration_finished",
            "experiment_id": "compat-exp",
            "arm": "legacy-v1",
            "run_id": "run-01",
            "task_id": "task_01",
            "attempt": 1,
            "iteration": 1,
            "timestamp": "2026-12-25T10:00:05Z",
            "agent_stop_reason": "completed",
            "provider_retries": 0,
            "backoff_ms": 0,
            "smoke_retries": 0,
            "smoke_passed_final": True,
            "smoke_kind": "ok",
            "smoke_summary": "",
            "gate_passed": True,
            "active_passed": 1,
            "active_total": 1,
            "failed_ids": [],
            "failures": [],
            "feedback_truncated": None,
            "regression_task_ids": [],
            "failure_class": None,
            "diff_stats": {"files_changed": 1, "lines_added": 10, "lines_deleted": 0},
            "input_tokens": 100,
            "cached_tokens": 0,
            "output_tokens": 20,
            "reasoning_tokens": None,
            "served_model": None,
            "cost_usd": None,
            "tool_calls": 1,
            "wall_time_ms": 500,
            "error": None,
            "extensions": {},
        },
        {
            "schema_version": "1",
            "event": "task_finished",
            "experiment_id": "compat-exp",
            "arm": "legacy-v1",
            "run_id": "run-01",
            "task_id": "task_01",
            "attempt": 1,
            "timestamp": "2026-12-25T10:00:06Z",
            "passed": True,
            "stop_reason": "passed",
            "error": None,
            "iterations_used": 1,
            "regression_task_ids": [],
            "total_input_tokens": 100,
            "total_cached_tokens": 0,
            "total_output_tokens": 20,
            "total_reasoning_tokens": None,
            "total_cost_usd": None,
            "total_wall_time_ms": 500,
            "metrics": {},
        },
        {
            "schema_version": "1",
            "event": "experiment_note",
            "experiment_id": "compat-exp",
            "arm": "legacy-v1",
            "run_id": "run-01",
            "task_id": "task_01",
            "timestamp": "2026-12-25T10:00:07Z",
            "note_kind": "free",
            "message": "Legacy note",
        },
    ]


def test_treatment_v1_upcasts_cleanly_to_v3() -> None:
    registry = SchemaRegistry()
    spec = registry.load("treatment", _sample_v1_treatment())
    assert isinstance(spec, TreatmentSpec)
    assert spec.arm == "legacy-v1"
    assert spec.description is None
    assert spec.agent_config.get("reasoning_effort") is None


def test_treatment_v2_preserves_description_and_upcasts_to_v3() -> None:
    registry = SchemaRegistry()
    v2_payload = copy.deepcopy(_sample_v1_treatment())
    v2_payload["schema_version"] = "2"
    v2_payload["description"] = "Guided arm with cleaned checklist"
    spec = registry.load("treatment", v2_payload)
    assert isinstance(spec, TreatmentSpec)
    assert spec.description == "Guided arm with cleaned checklist"
    assert spec.agent_config.get("reasoning_effort") is None

    bad = copy.deepcopy(v2_payload)
    bad["unknown_field"] = True
    with pytest.raises(Exception, match="additionalProperties|Additional properties"):
        registry.load("treatment", bad)


def test_treatment_v3_upcasts_fork_origin_experiment_id_to_none() -> None:
    registry = SchemaRegistry()
    v3_payload = copy.deepcopy(_sample_v1_treatment())
    v3_payload["schema_version"] = "3"
    v3_payload["description"] = "Forked v3 arm"
    v3_payload["reasoning_effort"] = "low"
    v3_payload["forked_from"] = {
        "arm": "ctrl",
        "run_id": "run-01",
        "task_id": "task_01",
        "commit": "0" * 40,
        "inherited_task_ids": ["task_01"],
    }
    spec = registry.load("treatment", v3_payload)
    assert isinstance(spec, TreatmentSpec)
    assert spec.forked_from is not None
    assert spec.forked_from.experiment_id is None


def test_treatment_v4_validates_cross_experiment_fork_origin() -> None:
    registry = SchemaRegistry()
    v4_payload = copy.deepcopy(_sample_v1_treatment())
    v4_payload["schema_version"] = "4"
    v4_payload["description"] = "Cross-exp fork"
    v4_payload["reasoning_effort"] = "low"
    v4_payload["forked_from"] = {
        "experiment_id": "base-exp",
        "arm": "ctrl",
        "run_id": "run-01",
        "task_id": "task_01",
        "commit": "a" * 40,
        "inherited_task_ids": ["task_01"],
    }
    spec = registry.load("treatment", v4_payload)
    assert isinstance(spec, TreatmentSpec)
    assert spec.forked_from is not None
    assert spec.forked_from.experiment_id == "base-exp"


@pytest.mark.parametrize("effort", ["low", None])
def test_treatment_v3_validates_reasoning_effort(effort: str | None) -> None:
    registry = SchemaRegistry()
    v3_payload = copy.deepcopy(_sample_v1_treatment())
    v3_payload["schema_version"] = "3"
    v3_payload["description"] = "Reasoning effort arm"
    v3_payload["reasoning_effort"] = effort
    spec = registry.load("treatment", v3_payload)
    assert isinstance(spec, TreatmentSpec)
    assert spec.agent_config.get("reasoning_effort") == effort


def test_treatment_v3_rejects_empty_reasoning_effort() -> None:
    registry = SchemaRegistry()
    bad = copy.deepcopy(_sample_v1_treatment())
    bad["schema_version"] = "3"
    bad["description"] = None
    bad["reasoning_effort"] = ""
    with pytest.raises(Exception, match="minLength|should be non-empty"):
        registry.load("treatment", bad)


def test_run_log_v1_events_upcast_cleanly_to_v2() -> None:
    registry = SchemaRegistry()
    parsed = [registry.load("run-log", raw) for raw in _sample_v1_run_log_events()]
    assert isinstance(parsed[0], TaskStartedEvent)
    assert parsed[0].schema_version == "2"
    assert parsed[0].request_timeout is None
    assert parsed[0].provider_retries is None
    assert isinstance(parsed[1], IterationFinishedEvent)
    assert parsed[1].schema_version == "2"
    assert isinstance(parsed[2], TaskFinishedEvent)
    assert parsed[2].schema_version == "2"
    assert isinstance(parsed[3], ExperimentNoteEvent)
    assert parsed[3].schema_version == "2"


def test_run_log_v2_task_started_validates_http_limits() -> None:
    registry = SchemaRegistry()
    raw = copy.deepcopy(_sample_v1_run_log_events()[0])
    raw["schema_version"] = "2"
    raw["limits"]["request_timeout"] = 300.5
    raw["limits"]["provider_retries"] = 7
    ev = registry.load("run-log", raw)
    assert isinstance(ev, TaskStartedEvent)
    assert ev.request_timeout == 300.5
    assert ev.provider_retries == 7

    # Zero or negative request_timeout is rejected by run-log/v2.
    bad_timeout = copy.deepcopy(raw)
    bad_timeout["limits"]["request_timeout"] = 0
    with pytest.raises(Exception, match="request_timeout"):
        registry.load("run-log", bad_timeout)


@pytest.mark.parametrize(
    ("kind", "future_version", "expected_latest"),
    [
        ("suite", "2", "1"),
        ("scenario", "2", "1"),
        ("provenance", "2", "1"),
        ("treatment", "6", "5"),
        ("run-log", "3", "2"),
    ],
)
def test_newer_schema_version_raises_upgrade_required_error(
    kind: str,
    future_version: str,
    expected_latest: str,
) -> None:
    registry = SchemaRegistry()
    with pytest.raises(UnsupportedSchemaVersionError) as exc_info:
        registry.validate_raw(kind, {"schema_version": future_version})
    err = exc_info.value
    assert err.upgrade_required is True
    assert err.latest_supported == expected_latest
    assert "newer than latest supported" in str(err)
    assert "upgrade agenttrial" in str(err).lower()


@pytest.mark.parametrize("bad_version", ["0", "foo", "v2"])
def test_non_newer_unsupported_version_is_not_upgrade_required(bad_version: str) -> None:
    registry = SchemaRegistry()
    with pytest.raises(UnsupportedSchemaVersionError) as exc_info:
        registry.validate_raw("treatment", {"schema_version": bad_version})
    assert exc_info.value.upgrade_required is False
    assert "unsupported schema_version" in str(exc_info.value)


def test_check_experiment_treatments_detects_future_sibling_arm(tmp_path: Path) -> None:
    registry = SchemaRegistry()
    exp_dir = tmp_path / "exp"
    v1_dir = exp_dir / "treatments" / "arm-a"
    v3_dir = exp_dir / "treatments" / "arm-future"
    v1_dir.mkdir(parents=True)
    v3_dir.mkdir(parents=True)
    (v1_dir / "treatment.json").write_text(
        json.dumps(_sample_v1_treatment(), indent=2),
        encoding="utf-8",
    )
    future_t = copy.deepcopy(_sample_v1_treatment())
    future_t["arm"] = "arm-future"
    future_t["schema_version"] = "6"
    (v3_dir / "treatment.json").write_text(
        json.dumps(future_t, indent=2),
        encoding="utf-8",
    )
    with pytest.raises(UnsupportedSchemaVersionError) as exc_info:
        registry.check_experiment_treatments(exp_dir)
    assert exc_info.value.upgrade_required is True
    assert exc_info.value.latest_supported == "5"


def test_suite_file_with_future_version_rejected_by_registry() -> None:
    registry = SchemaRegistry()
    raw = json.loads(EXAMPLE_SUITE.read_text(encoding="utf-8"))
    raw["schema_version"] = "9"
    with pytest.raises(UnsupportedSchemaVersionError) as exc_info:
        registry.load("suite", raw)
    assert exc_info.value.upgrade_required is True
