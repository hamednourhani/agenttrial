"""Tests for SchemaRegistry parsing, natural sorting, containment, and validate_suite."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from agenttrial.contracts import TreatmentSpec
from agenttrial.core import (
    ExperimentNoteEvent,
    IterationFinishedEvent,
    ProvenanceSpec,
    ScenarioFileSpec,
    SchemaRegistry,
    SchemaValidationError,
    SuiteSpec,
    TaskFinishedEvent,
    TaskStartedEvent,
    natural_sort_key,
    resolve_contained_path,
    validate_suite,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE_DIR = REPO_ROOT / "examples" / "minimal-v1"
SCHEMAS_DOC = REPO_ROOT / "docs" / "reference" / "schemas.md"
_TAGGED_BLOCK_RE = re.compile(r"```json schema=([a-z-]+)/v1\n(.*?)\n```", re.DOTALL)


def _doc_examples() -> list[tuple[str, dict[str, Any]]]:
    text = SCHEMAS_DOC.read_text(encoding="utf-8")
    return [(m.group(1), json.loads(m.group(2))) for m in _TAGGED_BLOCK_RE.finditer(text)]


def _write_minimal_suite(root: Path, *, hook_spec: str | None = None) -> Path:
    (root / "tasks").mkdir(parents=True)
    (root / "scenarios").mkdir(parents=True)
    (root / "tasks" / "task_01.md").write_text("# Task 1\n", encoding="utf-8")
    (root / "tasks" / "task_02.md").write_text("# Task 2\n", encoding="utf-8")
    (root / "scenarios" / "task_01.json").write_text(
        json.dumps(
            {
                "schema_version": "1",
                "task_id": "task_01",
                "scenarios": [
                    {
                        "name": "sc_a",
                        "steps": [{"request": {"op": "ping"}, "expect_ok": True}],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    (root / "scenarios" / "task_02.json").write_text(
        json.dumps(
            {
                "schema_version": "1",
                "task_id": "task_02",
                "scenarios": [
                    {
                        "name": "sc_b",
                        "supersedes": ["task_01:sc_a"],
                        "steps": [{"request": {"op": "ping"}, "expect_ok": True}],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    manifest = {
        "schema_version": "1",
        "suite_id": "tmp-suite",
        "title": "Temporary test suite",
        "tasks": {"dir": "tasks", "order": "natural"},
        "smoke_check": {"type": "python_callable", "package_name": "app"},
        "gate": {
            "type": "python_subprocess",
            "package_name": "app",
            "scenarios_dir": "scenarios",
            "invariant_hook": hook_spec,
        },
        "metrics": [{"type": "baseline_git"}],
    }
    (root / "suite.json").write_text(json.dumps(manifest), encoding="utf-8")
    return root


def test_registry_loads_all_doc_examples_to_typed_dataclasses() -> None:
    registry = SchemaRegistry()
    examples = _doc_examples()
    assert len(examples) == 8

    parsed = [registry.load(kind, payload) for kind, payload in examples]
    assert isinstance(parsed[0], SuiteSpec)
    assert isinstance(parsed[1], ScenarioFileSpec)
    assert isinstance(parsed[2], ProvenanceSpec)
    assert isinstance(parsed[3], TreatmentSpec)
    assert isinstance(parsed[4], TaskStartedEvent)
    assert isinstance(parsed[5], IterationFinishedEvent)
    assert isinstance(parsed[6], TaskFinishedEvent)
    assert isinstance(parsed[7], ExperimentNoteEvent)


def test_registry_rejects_unknown_version_and_missing_upcaster() -> None:
    registry = SchemaRegistry()
    with pytest.raises(SchemaValidationError, match="unsupported schema_version"):
        registry.load("suite", {"schema_version": "99"})

    with pytest.raises(SchemaValidationError, match="missing upcaster"):
        registry.register_version(
            "suite",
            "2",
            {
                "$schema": "https://json-schema.org/draft/2020-12/schema",
                "type": "object",
                "required": ["schema_version"],
                "properties": {"schema_version": {"const": "2"}},
            },
            is_latest=True,
        )
        registry.load_file("suite", EXAMPLE_DIR / "suite.json")


def test_natural_sort_orders_numeric_suffixes() -> None:
    names = ["task_10", "task_2", "task_1", "task_20", "task_3"]
    assert sorted(names, key=natural_sort_key) == [
        "task_1",
        "task_2",
        "task_3",
        "task_10",
        "task_20",
    ]


def test_resolve_contained_path_blocks_traversal_and_symlink_escape(tmp_path: Path) -> None:
    root = tmp_path / "suite"
    outside = tmp_path / "secret.txt"
    root.mkdir()
    outside.write_text("secret", encoding="utf-8")
    link = root / "escape.txt"
    link.symlink_to(outside)

    with pytest.raises(ValueError, match="escapes"):
        resolve_contained_path(root, "../secret.txt")
    with pytest.raises(ValueError, match="escapes"):
        resolve_contained_path(root, "escape.txt")
    with pytest.raises(ValueError, match="absolute"):
        resolve_contained_path(root, str(outside))


def test_validate_minimal_v1_passes() -> None:
    result = validate_suite(EXAMPLE_DIR)
    assert result.valid, result.issues
    assert result.suite_id == "minimal-v1"
    assert result.task_ids == ("task_01", "task_02")


def test_validate_suite_missing_manifest(tmp_path: Path) -> None:
    result = validate_suite(tmp_path)
    assert not result.valid
    assert any(issue.code == "E_MISSING_MANIFEST" for issue in result.issues)


def test_validate_suite_pairing_mismatch_and_task_id_mismatch(tmp_path: Path) -> None:
    suite_dir = _write_minimal_suite(tmp_path / "suite")
    (suite_dir / "tasks" / "task_03.md").write_text("# Task 3\n", encoding="utf-8")
    (suite_dir / "scenarios" / "extra.json").write_text("{}", encoding="utf-8")
    sc1 = json.loads((suite_dir / "scenarios" / "task_01.json").read_text(encoding="utf-8"))
    sc1["task_id"] = "wrong_id"
    (suite_dir / "scenarios" / "task_01.json").write_text(json.dumps(sc1), encoding="utf-8")

    result = validate_suite(suite_dir)
    codes = {issue.code for issue in result.issues}
    assert not result.valid
    assert "E_PAIRING_MISMATCH" in codes
    assert "E_TASK_ID_MISMATCH" in codes


def test_validate_suite_duplicate_ids_and_invalid_supersedes(tmp_path: Path) -> None:
    suite_dir = _write_minimal_suite(tmp_path / "suite")
    sc1 = {
        "schema_version": "1",
        "task_id": "task_01",
        "scenarios": [
            {"name": "dup", "steps": [{"request": {"op": "ping"}, "expect_ok": True}]},
            {
                "name": "dup",
                "supersedes": ["task_02:sc_b", "task_01:dup"],
                "steps": [{"request": {"op": "ping"}, "expect_ok": True}],
            },
        ],
    }
    (suite_dir / "scenarios" / "task_01.json").write_text(json.dumps(sc1), encoding="utf-8")

    result = validate_suite(suite_dir)
    codes = {issue.code for issue in result.issues}
    assert not result.valid
    assert "E_DUPLICATE_SCENARIO_ID" in codes
    assert "E_INVALID_SUPERSEDES" in codes


def test_validate_suite_hook_syntax_checked_without_executing(tmp_path: Path) -> None:
    suite_dir = _write_minimal_suite(tmp_path / "ok", hook_spec="hooks.py:audit_invariants")
    (suite_dir / "hooks.py").write_text(
        'raise RuntimeError("must never execute")\n\n'
        "def audit_invariants(system, ctx):\n"
        "    return []\n",
        encoding="utf-8",
    )
    ok_result = validate_suite(suite_dir)
    assert ok_result.valid, ok_result.issues

    bad_syntax_dir = _write_minimal_suite(tmp_path / "bad_syn", hook_spec="hooks.py:audit")
    (bad_syntax_dir / "hooks.py").write_text("def broken(:\n", encoding="utf-8")
    bad_syntax = validate_suite(bad_syntax_dir)
    assert any(issue.code == "E_HOOK_SYNTAX" for issue in bad_syntax.issues)

    missing_fn_dir = _write_minimal_suite(tmp_path / "no_fn", hook_spec="hooks.py:missing_fn")
    (missing_fn_dir / "hooks.py").write_text("def other():\n    return []\n", encoding="utf-8")
    missing_fn = validate_suite(missing_fn_dir)
    assert any(issue.code == "E_HOOK_FUNC_MISSING" for issue in missing_fn.issues)


def test_validate_suite_blocks_symlink_escape_in_standing_brief(tmp_path: Path) -> None:
    outside = tmp_path / "outside.md"
    outside.write_text("secret\n", encoding="utf-8")
    suite_dir = _write_minimal_suite(tmp_path / "suite")
    (suite_dir / "brief.md").symlink_to(outside)
    manifest = json.loads((suite_dir / "suite.json").read_text(encoding="utf-8"))
    manifest["standing_brief"] = "brief.md"
    (suite_dir / "suite.json").write_text(json.dumps(manifest), encoding="utf-8")

    result = validate_suite(suite_dir)
    assert not result.valid
    assert any(issue.code == "E_PATH_ESCAPE" for issue in result.issues)
