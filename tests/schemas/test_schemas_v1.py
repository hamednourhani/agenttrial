"""Validate v1 JSON Schemas, examples/minimal-v1/, doc examples, and negative cases."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator, ValidationError

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMAS_DIR = REPO_ROOT / "schemas"
EXAMPLE_DIR = REPO_ROOT / "examples" / "minimal-v1"
SCHEMAS_DOC = REPO_ROOT / "docs" / "reference" / "schemas.md"

SCHEMA_KINDS = ("suite", "scenario", "provenance", "treatment", "run-log")
_TAGGED_BLOCK_RE = re.compile(
    r"```json schema=([a-z-]+)/v1\n(.*?)\n```",
    re.DOTALL,
)


def _load_schema(kind: str) -> dict[str, Any]:
    path = SCHEMAS_DIR / kind / "v1.schema.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _validator(kind: str) -> Draft202012Validator:
    return Draft202012Validator(_load_schema(kind))


def _extract_doc_examples() -> list[tuple[str, dict[str, Any]]]:
    text = SCHEMAS_DOC.read_text(encoding="utf-8")
    examples: list[tuple[str, dict[str, Any]]] = []
    for match in _TAGGED_BLOCK_RE.finditer(text):
        kind = match.group(1)
        payload = json.loads(match.group(2))
        examples.append((kind, payload))
    return examples


@pytest.mark.parametrize("kind", SCHEMA_KINDS)
def test_schema_is_valid_draft_2020_12(kind: str) -> None:
    Draft202012Validator.check_schema(_load_schema(kind))


def test_minimal_v1_example_validates() -> None:
    suite_validator = _validator("suite")
    suite_data = json.loads((EXAMPLE_DIR / "suite.json").read_text(encoding="utf-8"))
    suite_validator.validate(suite_data)

    scenario_validator = _validator("scenario")
    scenario_files = sorted((EXAMPLE_DIR / "scenarios").glob("*.json"))
    assert len(scenario_files) == 2
    for scenario_file in scenario_files:
        payload = json.loads(scenario_file.read_text(encoding="utf-8"))
        scenario_validator.validate(payload)


def test_all_doc_tagged_json_examples_validate() -> None:
    examples = _extract_doc_examples()
    assert len(examples) == 8, f"Expected 8 tagged examples in schemas.md, got {len(examples)}"
    for kind, payload in examples:
        assert kind in SCHEMA_KINDS, f"Unknown schema kind in doc tag: {kind}"
        _validator(kind).validate(payload)


def test_suite_negative_cases() -> None:
    validator = _validator("suite")
    base = json.loads((EXAMPLE_DIR / "suite.json").read_text(encoding="utf-8"))

    wrong_version = copy.deepcopy(base)
    wrong_version["schema_version"] = "2"
    with pytest.raises(ValidationError):
        validator.validate(wrong_version)

    extra_top = copy.deepcopy(base)
    extra_top["runtime"] = {"language": "python"}
    with pytest.raises(ValidationError):
        validator.validate(extra_top)

    bad_id = copy.deepcopy(base)
    bad_id["suite_id"] = "Invalid Suite ID!"
    with pytest.raises(ValidationError):
        validator.validate(bad_id)


def test_scenario_negative_cases() -> None:
    validator = _validator("scenario")
    base = json.loads((EXAMPLE_DIR / "scenarios" / "task_01.json").read_text(encoding="utf-8"))

    colon_name = copy.deepcopy(base)
    colon_name["scenarios"][0]["name"] = "bad:name"
    with pytest.raises(ValidationError):
        validator.validate(colon_name)

    extra_step_key = copy.deepcopy(base)
    extra_step_key["scenarios"][0]["steps"][0]["unknown_key"] = True
    with pytest.raises(ValidationError):
        validator.validate(extra_step_key)

    zero_repeat = copy.deepcopy(base)
    zero_repeat["scenarios"][0]["steps"][0]["repeat"] = 0
    with pytest.raises(ValidationError):
        validator.validate(zero_repeat)


def test_provenance_treatment_and_run_log_negative_cases() -> None:
    examples = dict(_extract_doc_examples())

    prov = copy.deepcopy(examples["provenance"])
    prov["suite"]["sha256"] = "not-a-sha256"
    with pytest.raises(ValidationError):
        _validator("provenance").validate(prov)

    treatment = copy.deepcopy(examples["treatment"])
    treatment["session_mode"] = "persistent"
    with pytest.raises(ValidationError):
        _validator("treatment").validate(treatment)

    run_log_validator = _validator("run-log")
    bad_event = {
        "schema_version": "1",
        "event": "task_finished",
        "experiment_id": "demo",
        "arm": "guided",
        "run_id": "run-01",
        "task_id": "task_01",
        "attempt": 1,
        "timestamp": "2026-12-24T12:00:26Z",
        "passed": False,
        "stop_reason": "unknown_reason",
        "error": None,
        "iterations_used": 1,
        "regression_task_ids": [],
        "total_input_tokens": 0,
        "total_cached_tokens": 0,
        "total_output_tokens": 0,
        "total_reasoning_tokens": None,
        "total_cost_usd": None,
        "total_wall_time_ms": 0,
        "metrics": {},
    }
    with pytest.raises(ValidationError):
        run_log_validator.validate(bad_event)
