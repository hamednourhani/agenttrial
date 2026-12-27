"""Layer 3: CLI -> AdapterRegistry -> ExperimentEngine -> DirectApiAgent over real loopback HTTP."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from fake_endpoint import completion, serve, tool_call_message

from agenttrial.cli import main

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE_DIR = REPO_ROOT / "examples" / "minimal-v1"
_SCRIPT = json.loads((EXAMPLE_DIR / "stub_script.json").read_text(encoding="utf-8"))
_FILES_BY_TASK: dict[str, dict[str, str]] = {t["task_id"]: t["files"] for t in _SCRIPT["tasks"]}
_KEY_ENV = "WIRING_TEST_KEY"
_KEY_VALUE = "loopback-key-value-0001"
_LOCAL_PATH_RE = re.compile(r"/(?:home|Users)/[A-Za-z0-9._-]+")
_PRICE_ARGS = [
    "--price-input-uncached",
    "1.0",
    "--price-input-cached",
    "0.5",
    "--price-output",
    "2.0",
]


def _task_of(body: dict[str, Any]) -> str:
    first_user = next(m for m in body["messages"] if m["role"] == "user")
    text = str(first_user["content"])
    return "task_02" if "# Task 02" in text else "task_01"


def _solving_model(body: dict[str, Any], _headers: dict[str, str]) -> tuple[int, dict[str, Any]]:
    """Read a file that does not exist, then write the solution, then finish."""
    if body["messages"][-1]["role"] == "tool":
        return 200, completion({"role": "assistant", "content": "done"})
    calls: list[tuple[str, dict[str, Any]]] = [("read_file", {"path": "docs/missing.md"})]
    calls += [("write_file", {"path": p, "content": c}) for p, c in _task_files(body).items()]
    return 200, completion(tool_call_message(calls))


def _task_files(body: dict[str, Any]) -> dict[str, str]:
    return _FILES_BY_TASK[_task_of(body)]


def _run(runs_root: Path, base_url: str, experiment_id: str, *extra: str) -> int:
    return main(
        [
            "run",
            "--runs-root",
            str(runs_root),
            "--suite",
            str(EXAMPLE_DIR),
            "--experiment-id",
            experiment_id,
            "--arm",
            "wired",
            "--agent",
            "direct_api",
            "--base-url",
            base_url,
            "--api-key-env",
            _KEY_ENV,
            "--model",
            "fake-model",
            *extra,
        ]
    )


def _events(runs_root: Path, experiment_id: str) -> list[dict[str, Any]]:
    log = runs_root / experiment_id / "run-log.jsonl"
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line]


def _all_output_text(root: Path) -> str:
    parts = [
        p.read_text(encoding="utf-8", errors="replace")
        for p in sorted(root.rglob("*"))
        if p.is_file() and ".workspaces" not in p.parts and p.suffix in {".json", ".jsonl", ".md"}
    ]
    return "\n".join(parts)


def test_direct_api_full_run_over_loopback_http(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv(_KEY_ENV, _KEY_VALUE)
    runs_root = tmp_path / "runs"
    with serve(_solving_model) as endpoint:
        code = _run(runs_root, endpoint.base_url, "wired-ok", *_PRICE_ARGS, "--log-http")
    capsys.readouterr()
    assert code == 0

    # Transport: every call authenticated, nothing but the two tasks' turns was sent.
    assert endpoint.requests, "no HTTP request reached the loopback endpoint"
    assert all(h.get("authorization") == f"Bearer {_KEY_VALUE}" for h in endpoint.headers)
    assert {r["model"] for r in endpoint.requests} == {"fake-model"}

    # Blind delivery: the agent only ever saw its own task, never scenarios or later tasks.
    first_prompts = {
        _task_of(r): next(m["content"] for m in r["messages"] if m["role"] == "user")
        for r in endpoint.requests
    }
    assert "# Task 02" not in first_prompts["task_01"]
    for body in endpoint.requests:
        wire = json.dumps(body)
        assert "scenarios" not in wire and "hooks.py" not in wire

    # Run log: both tasks passed, telemetry from the adapter is recorded verbatim.
    events = _events(runs_root, "wired-ok")
    finished = [e for e in events if e.get("event") == "task_finished"]
    assert [e.get("task_id") for e in finished] == ["task_01", "task_02"]
    iterations = [e for e in events if e.get("event") == "iteration_finished"]
    tel = iterations[0]["extensions"]["direct_api"]
    assert tel["missing_paths"] == {"docs/missing.md": 1}
    assert tel["files_edited"] == {"app/__init__.py": 1}
    assert tel["failed_tool_calls_by_name"] == {"read_file": 1}

    # Tokens and cost: 100 in / 20 out per response, prices are USD per million tokens.
    assert main(["report", "wired-ok", "--runs-root", str(runs_root), "--json"]) == 0
    arm = json.loads(capsys.readouterr().out)["arms"][0]
    n = len(endpoint.requests)
    assert (arm["passed"], arm["total_tasks"]) == (2, 2)
    assert (arm["input_tokens"], arm["output_tokens"]) == (100 * n, 20 * n)
    assert arm["cost_usd"] == pytest.approx((100 * n * 1.0 + 20 * n * 2.0) / 1_000_000)
    assert arm["served_models"] == ["fake-model-1"]

    # Wire log exists, and nothing written to disk leaks the key or a local path.
    wire_logs = list((runs_root / "wired-ok" / ".logs").rglob("*.http.jsonl"))
    assert wire_logs, "--log-http wrote no wire log"
    everything = _all_output_text(runs_root / "wired-ok")
    assert _KEY_VALUE not in everything
    assert not _LOCAL_PATH_RE.search(everything)


def test_direct_api_stall_over_loopback_exits_6_and_is_resumable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv(_KEY_ENV, _KEY_VALUE)

    def _lazy_model(body: dict[str, Any], _h: dict[str, str]) -> tuple[int, dict[str, Any]]:
        return 200, completion({"role": "assistant", "content": "I changed nothing."})

    runs_root = tmp_path / "runs"
    with serve(_lazy_model) as endpoint:
        code = _run(runs_root, endpoint.base_url, "wired-stall", "--max-iters", "1")
    capsys.readouterr()
    assert code == 6
    assert main(["status", "wired-stall", "--runs-root", str(runs_root), "--json"]) == 0
    state = json.loads(capsys.readouterr().out)["arms"][0]["state"]
    assert state == "stalled"


def test_direct_api_provider_5xx_exits_7_infra_not_a_stall(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv(_KEY_ENV, _KEY_VALUE)

    def _broken(body: dict[str, Any], _h: dict[str, str]) -> tuple[int, dict[str, Any]]:
        return 503, {"error": {"message": "overloaded"}}

    runs_root = tmp_path / "runs"
    with serve(_broken) as endpoint:
        code = _run(runs_root, endpoint.base_url, "wired-5xx", "--provider-retries", "0")
    capsys.readouterr()
    assert code == 7
    events = _events(runs_root, "wired-5xx")
    assert not [e for e in events if e.get("event") == "task_finished" and e.get("passed")]
