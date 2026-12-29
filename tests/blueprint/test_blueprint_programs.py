"""The stage programs of the longitudinal-python blueprint, run the way an image runs them.

Each program is started as a separate process with the environment variables the stage files set,
on a temporary workspace. No Docker is needed; tests/flowio/test_flowio_container.py covers that.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from fake_endpoint import completion, serve, tool_call_message

ROOT = Path(__file__).resolve().parents[2]
PROGRAMS = ROOT / "blueprints/longitudinal-python/programs"
EXAMPLE = ROOT / "examples/minimal"
SCRIPT = json.loads((EXAMPLE / "treatments/stub/stub/script.json").read_text(encoding="utf-8"))
FILES = {t["task_id"]: t["files"] for t in SCRIPT["tasks"]}
CHECK_ENV = {"PACKAGE": "app", "TARGET": "app:create_system", "TIMEOUT_SECONDS": "30"}
KEY_VALUE = "loopback-key-value-0001"


def _workspace(tmp_path: Path, task: str = "task_01") -> Path:
    ws = tmp_path / "ws"
    ws.mkdir()
    shutil.copytree(EXAMPLE / "files/checks", ws / "checks")
    shutil.copytree(EXAMPLE / "prompts", ws / "prompts")
    shutil.copy(EXAMPLE / f"tasks/{task}.md", ws / "task.md")
    shutil.copy(EXAMPLE / "treatments/stub/stub/script.json", ws / "stub_script.json")
    (ws / "code").mkdir()
    return ws


def _run(program: str, ws: Path, **env: str) -> dict[str, Any]:
    full = {
        **{k: v for k, v in os.environ.items() if k in ("PATH", "SYSTEMROOT")},
        "AGENTTRIAL_WORKSPACE": str(ws),
        "AGENTTRIAL_RESULT_DIR": str(ws.parent / "result"),
        "AGENTTRIAL_UNIT": "task_01",
        "AGENTTRIAL_ROUND": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        **env,
    }
    proc = subprocess.run(
        [sys.executable, str(PROGRAMS / program)],
        env=full,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads((ws.parent / "result" / "result.json").read_text(encoding="utf-8"))


def _write_solution(ws: Path, task: str = "task_01") -> None:
    for rel, text in FILES[task].items():
        target = ws / "code" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")


def test_the_stub_agent_writes_the_scripted_files(tmp_path: Path) -> None:
    ws = _workspace(tmp_path)
    result = _run("agent.py", ws, AGENT="stub", STUB_SCRIPT="stub_script.json", AGENT_API_KEY="x")
    assert result["status"] == "pass"
    assert (ws / "code" / "app" / "__init__.py").is_file()
    assert (ws / "agent-state" / "messages.json").is_file()


def test_smoke_gate_and_metrics_pass_on_a_correct_solution(tmp_path: Path) -> None:
    ws = _workspace(tmp_path)
    _write_solution(ws)
    assert _run("smoke.py", ws, **CHECK_ENV)["status"] == "pass"
    gate = _run("gate.py", ws, **CHECK_ENV)
    assert gate["status"] == "pass"
    assert gate["details"]["active_total"] > 0
    assert (ws / "feedback" / "gate" / "feedback.md").read_text(encoding="utf-8") == ""
    metrics = _run("metrics.py", ws)
    assert metrics["details"]["baseline"]["total_files"] > 0


def test_gate_fails_with_feedback_and_never_shows_scenario_files(tmp_path: Path) -> None:
    ws = _workspace(tmp_path)
    _write_solution(ws)
    init = ws / "code" / "app" / "__init__.py"
    init.write_text(init.read_text(encoding="utf-8").replace("ok", "no"), encoding="utf-8")
    gate = _run("gate.py", ws, **CHECK_ENV)
    assert gate["status"] == "fail"
    feedback = (ws / "feedback" / "gate" / "feedback.md").read_text(encoding="utf-8")
    assert feedback.strip()
    assert "scenarios/" not in feedback


def test_smoke_fails_when_the_package_does_not_import(tmp_path: Path) -> None:
    ws = _workspace(tmp_path)
    (ws / "code" / "app").mkdir()
    (ws / "code" / "app" / "__init__.py").write_text("def broken(:\n", encoding="utf-8")
    smoke = _run("smoke.py", ws, **CHECK_ENV)
    assert smoke["status"] == "fail"
    assert (ws / "feedback" / "smoke" / "feedback.md").read_text(encoding="utf-8").strip()


def _solving_model(body: dict[str, Any], _headers: dict[str, str]) -> tuple[int, dict[str, Any]]:
    if body["messages"][-1]["role"] == "tool":
        return 200, completion({"role": "assistant", "content": "done"})
    calls: list[tuple[str, dict[str, Any]]] = [("read_file", {"path": "docs/missing.md"})]
    calls += [("write_file", {"path": p, "content": c}) for p, c in FILES["task_01"].items()]
    return 200, completion(tool_call_message(calls))


def test_the_direct_api_agent_works_over_loopback_http(tmp_path: Path) -> None:
    ws = _workspace(tmp_path)
    with serve(_solving_model) as endpoint:
        result = _run(
            "agent.py",
            ws,
            MODEL="fake-model",
            BASE_URL=endpoint.base_url,
            AGENT_API_KEY=KEY_VALUE,
            PRICE_INPUT_UNCACHED="1.0",
            PRICE_INPUT_CACHED="0.5",
            PRICE_OUTPUT="2.0",
        )
        sent = json.dumps(endpoint.requests)
        key_header = endpoint.headers[0].get("authorization", "")
    assert result["status"] == "pass"
    assert result["usage"]["tokens_in"] > 0 and result["usage"]["cost"] > 0
    assert (ws / "code" / "app" / "__init__.py").is_file()
    assert KEY_VALUE in key_header and KEY_VALUE not in sent
    assert "Scenario" not in sent and "scenarios/" not in sent


def test_a_provider_error_is_an_error_not_a_failure(tmp_path: Path) -> None:
    ws = _workspace(tmp_path)

    def _always_500(_b: dict[str, Any], _h: dict[str, str]) -> tuple[int, dict[str, Any]]:
        return 500, {"error": {"message": "boom"}}

    with serve(_always_500) as endpoint:
        result = _run(
            "agent.py",
            ws,
            MODEL="fake-model",
            BASE_URL=endpoint.base_url,
            AGENT_API_KEY=KEY_VALUE,
            PROVIDER_RETRIES="0",
        )
    assert result["status"] == "error"


def test_round_two_without_the_saved_conversation_fails_loudly(tmp_path: Path) -> None:
    ws = _workspace(tmp_path)
    with serve(_solving_model) as endpoint:
        proc_env = {"MODEL": "m", "BASE_URL": endpoint.base_url, "AGENT_API_KEY": KEY_VALUE}
        with pytest.raises(AssertionError, match="cannot restore the conversation"):
            _run("agent.py", ws, AGENTTRIAL_ROUND="2", **proc_env)


def test_round_two_continues_the_saved_conversation(tmp_path: Path) -> None:
    ws = _workspace(tmp_path)

    def _says_done(_b: dict[str, Any], _h: dict[str, str]) -> tuple[int, dict[str, Any]]:
        return 200, completion({"role": "assistant", "content": "done"})

    with serve(_says_done) as endpoint:
        env = {"MODEL": "m", "BASE_URL": endpoint.base_url, "AGENT_API_KEY": KEY_VALUE}
        _run("agent.py", ws, **env)
        feedback = ws / "feedback" / "gate"
        feedback.mkdir(parents=True)
        (feedback / "feedback.md").write_text("1. [step_mismatch] task_01:x", encoding="utf-8")
        _run("agent.py", ws, AGENTTRIAL_ROUND="2", **env)
        second = endpoint.requests[-1]["messages"]
    roles = [m["role"] for m in second]
    assert roles == ["system", "user", "assistant", "user"]
    assert "step_mismatch" in second[-1]["content"]
    assert "Task" in second[1]["content"] or "task" in second[1]["content"].lower()


def test_the_agent_keeps_its_own_token_budget_across_rounds(tmp_path: Path) -> None:
    ws = _workspace(tmp_path)

    def _says_done(_b: dict[str, Any], _h: dict[str, str]) -> tuple[int, dict[str, Any]]:
        return 200, completion({"role": "assistant", "content": "done"})

    with serve(_says_done) as endpoint:
        env = {
            "MODEL": "m",
            "BASE_URL": endpoint.base_url,
            "AGENT_API_KEY": KEY_VALUE,
            "MAX_TASK_TOKENS": "100",
        }
        first = _run("agent.py", ws, **env)
        spent = json.loads((ws / "agent-state" / "spent.json").read_text(encoding="utf-8"))
        calls_after_first = len(endpoint.requests)
        second = _run("agent.py", ws, AGENTTRIAL_ROUND="2", **env)
        calls_after_second = len(endpoint.requests)
    assert first["status"] == "pass" and spent == {"unit": "task_01", "tokens": 120}
    assert second["status"] == "fail" and "MAX_TASK_TOKENS" in second["summary"]
    assert calls_after_second == calls_after_first  # a used-up budget makes no model call


def test_an_agent_with_no_budget_set_has_no_limit(tmp_path: Path) -> None:
    ws = _workspace(tmp_path)
    result = _run("agent.py", ws, AGENT="stub", STUB_SCRIPT="stub_script.json", AGENT_API_KEY="x")
    assert result["status"] == "pass"
