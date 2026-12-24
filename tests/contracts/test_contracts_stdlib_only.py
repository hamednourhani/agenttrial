"""Verify src/agenttrial/contracts/ stays stdlib-only and datatypes behave as frozen."""

from __future__ import annotations

import ast
import sys
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from agenttrial.contracts import (
    AgentRequest,
    AgentResult,
    DiffStats,
    ErrorInfo,
    ExecutionTelemetry,
    Failure,
    GateResult,
    MetricsResult,
    SmokeResult,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACTS_DIR = REPO_ROOT / "src" / "agenttrial" / "contracts"


def _top_level_imports(py_file: Path) -> set[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            found.add(node.module)
    return found


def test_contracts_imports_are_stdlib_or_internal() -> None:
    py_files = sorted(CONTRACTS_DIR.glob("*.py"))
    assert py_files, "Expected contract modules under src/agenttrial/contracts/"
    offenders: list[str] = []
    for py_file in py_files:
        for mod in sorted(_top_level_imports(py_file)):
            root = mod.split(".", 1)[0]
            if root in sys.stdlib_module_names:
                continue
            if mod == "agenttrial.contracts" or mod.startswith("agenttrial.contracts."):
                continue
            offenders.append(f"{py_file.name}: {mod}")
    assert not offenders, f"Non-stdlib imports in contracts/: {offenders}"


def test_contract_dataclasses_are_frozen_with_expected_defaults() -> None:
    telemetry = ExecutionTelemetry(
        input_tokens=100,
        cached_tokens=40,
        output_tokens=20,
        reasoning_tokens=None,
        served_model="example-model",
        cost_usd=None,
        tool_calls=2,
        wall_time_ms=1500,
    )
    assert telemetry.provider_retries == 0
    assert telemetry.backoff_ms == 0
    assert telemetry.extensions == {}

    err = ErrorInfo(kind="http_5xx", http_status=503, message="service unavailable")
    result = AgentResult(telemetry=telemetry, stop_reason="infra_error", error=err)
    assert result.error == err

    req = AgentRequest(
        task_id="task_01",
        attempt=1,
        kind="task",
        iteration=1,
        workspace_path=Path("workspace"),
        prompt="do work",
        standing_brief=None,
        context_blocks=(),
        max_response_tokens=1024,
        remaining_tokens=None,
        step_cap=10,
    )
    assert req.session_mode == "cold_per_task"

    failure = Failure(
        kind="timeout",
        task_id="task_01",
        scenario="slow_case",
        step_index=None,
        expected="<= 30000ms",
        actual="timed out",
    )
    assert failure.step_index is None

    gate = GateResult(
        passed=False,
        active_total=1,
        active_passed=0,
        failures=(failure,),
        passed_ids=(),
        failed_ids=("task_01:slow_case",),
        superseded_ids=(),
        wall_time_ms=30000,
    )
    assert not gate.passed

    smoke = SmokeResult(passed=True, kind="ok", summary="", wall_time_ms=100)
    assert smoke.passed

    metrics = MetricsResult(collector="baseline_git", available=False, error="parse failed")
    assert not metrics.available

    stats = DiffStats(files_changed=1, lines_added=10, lines_deleted=2)
    with pytest.raises(FrozenInstanceError):
        stats.files_changed = 99  # type: ignore[misc]
