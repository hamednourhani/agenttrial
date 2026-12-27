"""Acceptance: nothing private reaches a persisted artifact, and reports are reproducible.

Documented in docs/reference/schemas.md section 8 (Path Privacy & ``PathScrubber`` Invariant).
Fake secrets are assembled from pieces so this file never trips the repo hygiene scan.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from agenttrial.contracts import (
    AgentRequest,
    AgentResult,
    ErrorInfo,
    GateResult,
    MetricsResult,
    SmokeResult,
)
from agenttrial.core import SchemaRegistry
from agenttrial.report import build_report_data, render_report_markdown
from fakekit import (
    FakeGate,
    FakeSmoke,
    ScriptedAgent,
    completed,
    default_treatment,
    failure,
    gate_result,
    make_registry,
    run_engine,
    shared_schemas,
    solution_files,
)

_EXPERIMENT = "privacy"
_API_KEY = "synthetic" + "-api-key-value-0001"
_BEARER = "Bear" + "er " + "abcd1234" + "efgh5678"
_SK_TOKEN = "s" + "k-" + "abcdefgh" + "12345678"
_HOME_PATH = "/ho" + "me/" + "someone" + "/project/secret_module.py"
_USER_HOME_RE = re.compile(r"/(?:home|Users)/[A-Za-z0-9._-]+")
_SKIPPED_TOP_DIRS = {".workspaces", "code"}  # agent-authored files, not engine output


def _leak(tmp_path: Path) -> str:
    return f"{tmp_path}/work/secret.py {_HOME_PATH} key={_API_KEY} {_BEARER} {_SK_TOKEN}"


def _raw_secrets(tmp_path: Path) -> list[str]:
    return [str(tmp_path), _HOME_PATH, _API_KEY, _BEARER, _SK_TOKEN]


def _artifact_texts(experiment_dir: Path) -> dict[str, str]:
    texts: dict[str, str] = {}
    for path in sorted(experiment_dir.rglob("*")):
        relative = path.relative_to(experiment_dir)
        if path.is_file() and relative.parts[0] not in _SKIPPED_TOP_DIRS:
            texts[relative.as_posix()] = path.read_text(encoding="utf-8", errors="replace")
    return texts


def _assert_clean(tmp_path: Path, texts: dict[str, str]) -> None:
    leaks: list[str] = []
    for name, text in texts.items():
        leaks += [f"{name}: {s[:18]}..." for s in _raw_secrets(tmp_path) if s in text]
        for match in _USER_HOME_RE.finditer(text):
            if "<" not in match.group(0):
                leaks.append(f"{name}: user-home path {match.group(0)!r}")
    assert not leaks, f"private values reached persisted artifacts: {leaks}"


class _LeakyMetrics:
    def __init__(self, text: str) -> None:
        self._text = text

    def collect(self, workspace_path: Path, base_commit: str | None, config: Any) -> MetricsResult:
        _ = (workspace_path, base_commit, config)
        return MetricsResult(collector="leaky", available=False, values={}, error=self._text)


def _solve(request: AgentRequest) -> None:
    for rel, content in solution_files()[request.task_id].items():
        (request.workspace_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (request.workspace_path / rel).write_text(content, encoding="utf-8")


def test_secrets_and_paths_injected_through_every_channel_never_reach_artifacts(
    tmp_path: Path,
) -> None:
    leak = _leak(tmp_path)
    gate_calls: dict[str, int] = {}

    def respond(request: AgentRequest) -> AgentResult:
        _solve(request)
        return completed()

    def smoke(_ws: Path) -> SmokeResult:
        return SmokeResult(passed=False, kind="boot_runtime", summary=leak, wall_time_ms=1)

    def gate(_ws: Path, task_id: str) -> GateResult:
        gate_calls[task_id] = gate_calls.get(task_id, 0) + 1
        if gate_calls[task_id] == 1:
            broken = failure("step_mismatch", task_id, "contract", leak, 0, actual=leak)
            return gate_result(task_id, "contract", (broken,))
        return gate_result(task_id, "contract", ())

    agent = ScriptedAgent(respond=respond)
    registry = make_registry(
        agent,
        smoke=FakeSmoke(smoke),
        gate=FakeGate(gate),
        metrics={"baseline_git": _LeakyMetrics(leak), "python_ast": _LeakyMetrics(leak)},
    )
    run = run_engine(
        tmp_path,
        agent,
        registry=registry,
        experiment_id=_EXPERIMENT,
        treatment_input=default_treatment(description=f"arm described at {leak}"),
        api_key=_API_KEY,
    )

    texts = _artifact_texts(run.experiment_dir)
    report = render_report_markdown(build_report_data(run.experiment_dir, shared_schemas()))
    texts["REPORT.md (generated)"] = report
    _assert_clean(tmp_path, texts)

    log = texts["run-log.jsonl"]
    assert "<SECRET>" in log and "<HOME>" in log, "the leaks never reached the log: test is vacuous"
    feedback = [r.prompt for r in agent.requests if r.kind == "gate_feedback"]
    assert feedback, "no gate feedback was sent, so the feedback channel was not exercised"
    for prompt in feedback:
        assert not [s for s in _raw_secrets(tmp_path) if s in prompt], (
            "private values were sent back to the agent in gate feedback"
        )


def test_an_agent_error_message_is_scrubbed_before_it_is_logged(tmp_path: Path) -> None:
    leak = _leak(tmp_path)

    def respond(_request: AgentRequest) -> AgentResult:
        error = ErrorInfo(kind="provider", http_status=503, message=f"upstream said {leak}")
        return AgentResult(
            telemetry=completed().telemetry, stop_reason="infra_error", error=error
        )

    agent = ScriptedAgent(respond=respond)
    run = run_engine(
        tmp_path,
        agent,
        experiment_id=_EXPERIMENT,
        treatment_input=default_treatment(),
        api_key=_API_KEY,
    )
    texts = _artifact_texts(run.experiment_dir)
    _assert_clean(tmp_path, texts)
    assert "upstream said" in texts["run-log.jsonl"], "the error was never logged"


def test_a_crashing_gate_leaves_no_private_values_in_the_log_or_traceback(tmp_path: Path) -> None:
    leak = _leak(tmp_path)

    def gate(_ws: Path, _task_id: str) -> GateResult:
        msg = f"kaboom at {leak}"
        raise RuntimeError(msg)

    def respond(request: AgentRequest) -> AgentResult:
        _solve(request)
        return completed()

    agent = ScriptedAgent(respond=respond)
    registry = make_registry(agent, gate=FakeGate(gate))
    with pytest.raises(RuntimeError, match="kaboom"):
        run_engine(
            tmp_path,
            agent,
            registry=registry,
            experiment_id=_EXPERIMENT,
            treatment_input=default_treatment(),
            api_key=_API_KEY,
        )
    texts = _artifact_texts(tmp_path / "runs" / _EXPERIMENT)
    _assert_clean(tmp_path, texts)
    assert any("Traceback" in t for n, t in texts.items() if n.startswith(".logs/")), (
        "the crash left no traceback in the operator log, so the scan did not cover it"
    )


def test_report_is_byte_identical_each_time_and_for_any_registry_instance(
    tmp_path: Path,
) -> None:
    agent = ScriptedAgent(solution_files())
    run = run_engine(
        tmp_path,
        agent,
        experiment_id=_EXPERIMENT,
        treatment_input=default_treatment(),
    )
    first = render_report_markdown(build_report_data(run.experiment_dir, shared_schemas()))
    second = render_report_markdown(build_report_data(run.experiment_dir, shared_schemas()))
    fresh = render_report_markdown(build_report_data(run.experiment_dir, SchemaRegistry()))
    assert first == second == fresh
    assert first.strip(), "the report is empty"
