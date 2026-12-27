"""An out-of-tree adapter set for a made-up, non-Python language ("tally").

This is the canary of RFC-0001 section 5.1: everything here is what a third party would write
to teach agenttrial a new language, using only the public ``agenttrial.contracts`` types and the
``AdapterRegistry``. If adding something like it ever needs a change in ``core/``, the design has
regressed and the canary tests fail.

The language: a program is every ``*.tally`` file in the workspace, one rule per line,
``operation: template``. A request ``{"op": "greet", "name": "Ada"}`` is answered by rendering the
rule for ``greet`` with the request's fields, so ``greet: hello {name}`` gives ``hello Ada``.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from agenttrial.contracts import (
    AgentRequest,
    AgentResult,
    ExecutionTelemetry,
    Failure,
    GateResult,
    MetricsResult,
    SmokeResult,
)
from agenttrial.core import AdapterRegistry
from fakekit import FakeWorkspace

AGENT = "tally_agent"
SMOKE = "tally_smoke"
GATE = "tally_gate"
METRICS = "tally_rules"

_RULE_RE = re.compile(r"^(?P<op>[a-z_]+):\s*(?P<template>.+)$")
_FIELD_RE = re.compile(r"\{([a-z_]+)\}")

# What a gate-config block must look like: adapter-owned, validated by the registry.
GATE_CONFIG_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["type", "scenarios_dir", "source_suffix"],
    "properties": {
        "type": {"const": GATE},
        "scenarios_dir": {"type": "string", "minLength": 1},
        "source_suffix": {"type": "string", "pattern": r"^\.[a-z]+$"},
    },
    "additionalProperties": False,
}
SMOKE_CONFIG_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["type", "source_suffix"],
    "properties": {
        "type": {"const": SMOKE},
        "source_suffix": {"type": "string", "pattern": r"^\.[a-z]+$"},
    },
    "additionalProperties": False,
}


def parse_program(workspace_path: Path, suffix: str) -> tuple[dict[str, str], list[str]]:
    """Return ``(rules, errors)`` for every source file in the workspace."""
    rules: dict[str, str] = {}
    errors: list[str] = []
    for source in sorted(workspace_path.rglob(f"*{suffix}")):
        for number, line in enumerate(source.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            match = _RULE_RE.match(line.strip())
            if match is None:
                errors.append(f"{source.name}:{number}: not a rule")
                continue
            rules[match["op"]] = match["template"]
    return rules, errors


def respond(rules: Mapping[str, str], request: Mapping[str, Any]) -> dict[str, Any]:
    template = rules.get(str(request.get("op")))
    if template is None:
        return {"ok": False, "error_code": "UNKNOWN_OP"}
    text = _FIELD_RE.sub(lambda m: str(request.get(m.group(1), "")), template)
    return {"ok": True, "data": {"text": text}}


class TallySmoke:
    def __init__(self, config: Mapping[str, Any]) -> None:
        self._suffix = str(config["source_suffix"])

    def check(self, workspace_path: Path, config: Any) -> SmokeResult:
        _ = config
        started = time.monotonic()
        rules, errors = parse_program(workspace_path, self._suffix)
        elapsed = int((time.monotonic() - started) * 1000)
        if errors:
            return SmokeResult(False, "boot_syntax", "; ".join(errors[:3]), elapsed)
        if not rules:
            return SmokeResult(False, "boot_runtime", "program has no rules", elapsed)
        return SmokeResult(True, "ok", f"{len(rules)} rules", elapsed)


class TallyGate:
    """Cumulative gate: every scenario of every task up to ``task_id`` must still hold."""

    def __init__(self, config: Mapping[str, Any]) -> None:
        self._scenarios_dir = str(config["scenarios_dir"])
        self._suffix = str(config["source_suffix"])

    def evaluate(
        self,
        snapshot_path: Path,
        workspace_path: Path,
        task_id: str,
        config: Any,
    ) -> GateResult:
        _ = config
        started = time.monotonic()
        rules, _errors = parse_program(workspace_path, self._suffix)
        passed_ids: list[str] = []
        failed_ids: list[str] = []
        failures: list[Failure] = []
        for scenario_file in sorted((snapshot_path / self._scenarios_dir).glob("*.json")):
            if scenario_file.stem > task_id:
                continue
            document = json.loads(scenario_file.read_text(encoding="utf-8"))
            for scenario in document["scenarios"]:
                scenario_id = f"{document['task_id']}:{scenario['name']}"
                failure = self._first_failure(rules, document["task_id"], scenario)
                if failure is None:
                    passed_ids.append(scenario_id)
                else:
                    failed_ids.append(scenario_id)
                    failures.append(failure)
        elapsed = int((time.monotonic() - started) * 1000)
        return GateResult(
            passed=not failures and bool(passed_ids),
            active_total=len(passed_ids) + len(failed_ids),
            active_passed=len(passed_ids),
            failures=tuple(failures),
            passed_ids=tuple(passed_ids),
            failed_ids=tuple(failed_ids),
            superseded_ids=(),
            wall_time_ms=elapsed,
        )

    @staticmethod
    def _first_failure(
        rules: Mapping[str, str], task_id: str, scenario: Mapping[str, Any]
    ) -> Failure | None:
        for index, step in enumerate(scenario["steps"]):
            actual = respond(rules, step["request"])
            expected = {"ok": step["expect_ok"]}
            if "expect_data" in step:
                expected["data"] = step["expect_data"]
            if "expect_error_code" in step:
                expected["error_code"] = step["expect_error_code"]
            if actual != expected:
                return Failure(
                    kind="step_mismatch",
                    task_id=task_id,
                    scenario=str(scenario["name"]),
                    step_index=index,
                    expected=json.dumps(expected, sort_keys=True),
                    actual=json.dumps(actual, sort_keys=True),
                )
        return None


class TallyMetrics:
    def __init__(self, name: str) -> None:
        self._name = name

    def collect(self, workspace_path: Path, base_commit: str | None, config: Any) -> MetricsResult:
        _ = (base_commit, config)
        rules, _errors = parse_program(workspace_path, ".tally")
        return MetricsResult(collector=self._name, available=True, values={"rules": len(rules)})


class TallyAgent:
    """Writes tally source. ``plan`` maps ``(task_id, kind)`` to the files to write."""

    def __init__(self, plan: Callable[[AgentRequest], Mapping[str, str]]) -> None:
        self._plan = plan
        self.requests: list[AgentRequest] = []

    def run_turn(self, request: AgentRequest) -> AgentResult:
        self.requests.append(request)
        for name, content in self._plan(request).items():
            (request.workspace_path / name).write_text(content, encoding="utf-8")
        telemetry = ExecutionTelemetry(
            input_tokens=10,
            cached_tokens=0,
            output_tokens=5,
            reasoning_tokens=None,
            served_model="tally-model",
            cost_usd=0.0,
            tool_calls=1,
            wall_time_ms=1,
        )
        return AgentResult(telemetry=telemetry, stop_reason="completed")


def make_registry(agent: TallyAgent) -> AdapterRegistry:
    """Register the canary adapters. Only the workspace is borrowed from the shared test kit."""
    workspace = FakeWorkspace()
    registry = AdapterRegistry()
    registry.register_workspace("local_git", lambda: workspace)
    registry.register_agent(AGENT, lambda _treatment, _key: agent)
    registry.register_smoke_check(SMOKE, TallySmoke, SMOKE_CONFIG_SCHEMA)
    registry.register_gate(GATE, TallyGate, GATE_CONFIG_SCHEMA)
    registry.register_metrics(METRICS, lambda _cfg: TallyMetrics(METRICS))
    # The engine always runs a collector named ``baseline_git`` (docs/reference/contracts.md, the
    # "always-on" collector), so an out-of-tree adapter set must supply one under that name.
    registry.register_metrics("baseline_git", lambda _cfg: TallyMetrics("baseline_git"))
    return registry


def write_suite(
    suite_dir: Path,
    *,
    gate_overrides: Mapping[str, Any] | None = None,
) -> Path:
    """Write a two-task tally suite pack and return its directory."""
    (suite_dir / "tasks").mkdir(parents=True)
    (suite_dir / "scenarios").mkdir()
    gate: dict[str, Any] = {"type": GATE, "scenarios_dir": "scenarios", "source_suffix": ".tally"}
    gate.update(gate_overrides or {})
    suite = {
        "schema_version": "1",
        "suite_id": "tally-canary",
        "title": "Out-of-tree canary suite",
        "standing_brief": "standing_brief.md",
        "tasks": {"dir": "tasks", "order": "natural"},
        "smoke_check": {"type": SMOKE, "source_suffix": ".tally"},
        "gate": gate,
        "metrics": [{"type": METRICS}],
    }
    (suite_dir / "suite.json").write_text(json.dumps(suite, indent=2) + "\n", encoding="utf-8")
    (suite_dir / "standing_brief.md").write_text(
        "# Standing Brief\n\nWrite a tally program: `*.tally` files, one `op: template` rule per "
        "line. `{field}` in a template is replaced by the request field of that name.\n",
        encoding="utf-8",
    )
    tasks = {
        "task_01": "# Task 01\n\nAnswer `greet` with `hello <name>`.\n",
        "task_02": "# Task 02\n\nAlso answer `bye` with `goodbye <name>`.\n",
    }
    for task_id, text in tasks.items():
        (suite_dir / "tasks" / f"{task_id}.md").write_text(text, encoding="utf-8")
    scenarios = {
        "task_01": [
            _scenario("greets", "greet", "hello Ada"),
            {
                "name": "unknown_op",
                "steps": [
                    {
                        "request": {"op": "nope"},
                        "expect_ok": False,
                        "expect_error_code": "UNKNOWN_OP",
                    }
                ],
            },
        ],
        "task_02": [_scenario("says_goodbye", "bye", "goodbye Ada")],
    }
    for task_id, items in scenarios.items():
        document = {"schema_version": "1", "task_id": task_id, "scenarios": items}
        (suite_dir / "scenarios" / f"{task_id}.json").write_text(
            json.dumps(document, indent=2) + "\n", encoding="utf-8"
        )
    return suite_dir


def _scenario(name: str, op: str, text: str) -> dict[str, Any]:
    step = {
        "request": {"op": op, "name": "Ada"},
        "expect_ok": True,
        "expect_data": {"text": text},
    }
    return {"name": name, "steps": [step]}

