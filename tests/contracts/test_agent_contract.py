"""Contract tests for DirectApiAgent (mocked HTTP) and StubAgent invariants."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from agenttrial.adapters import (
    DirectApiAgent,
    PricingSnapshot,
    StubAgent,
    assemble_system_prompt,
    compute_cost_usd,
    execute_workspace_tool,
    load_prompt_asset,
    load_tool_schemas_asset,
    lookup_pricing,
    normalize_base_url,
    pricing_to_config,
)
from agenttrial.contracts import (
    AgentRequest,
    ExecutionTelemetry,
    TreatmentSpec,
)
from agenttrial.core.engine import _merge_telemetry
from agenttrial.core.schemas import canonical_agent_config_sha256
from fakekit import ScriptedAgent

_PINNED_PROMPT_SHA256 = "a95c3eb2016c0791da8be75dd4fdf1d67be2d307f7cd41571ece57a22e84b723"
_PINNED_TOOLS_SHA256 = "8e8a1d9fa331cf3dc6b4a3611072a0888cd769c7151086a55f44fb204266e31a"


def _make_treatment(
    *,
    model: str | None = "example-model",
    temperature: float | None = 0.0,
    reasoning_effort: str | None = None,
    pricing: PricingSnapshot | None = None,
) -> TreatmentSpec:
    agent_config: dict[str, object] = {
        "provider": "openai-compatible",
        "base_url_label": "api.example.com",
        "base_url_sha256": "0" * 64,
        "api_key_env": "TEST_API_KEY",
        "prompt_template_version": "direct_api/v1",
        "prompt_sha256": _PINNED_PROMPT_SHA256,
        "tool_set_version": "direct_api_tools/v1",
        "tool_schema_sha256": _PINNED_TOOLS_SHA256,
    }
    if temperature is not None:
        agent_config["temperature"] = temperature
    if reasoning_effort is not None:
        agent_config["reasoning_effort"] = reasoning_effort
    if pricing is not None:
        agent_config["pricing"] = pricing_to_config(pricing)
    return TreatmentSpec(
        experiment_id="agent-test",
        arm="a",
        agent="direct_api",
        model=model,
        max_response_tokens=1024,
        session_mode="cold_per_task",
        feedback_formatter_version="core_feedback/v1",
        context=(),
        context_skipped=(),
        metrics_collectors=("baseline_git",),
        forked_from=None,
        agent_config=agent_config,
        agent_config_version="1",
        agent_config_sha256=canonical_agent_config_sha256(agent_config),
    )


def _make_request(
    workspace_path: Path,
    *,
    task_id: str = "task_01",
    attempt: int = 1,
    iteration: int = 1,
    prompt: str = "Implement task 1.",
    standing_brief: str | None = "Brief text.",
    context_blocks: tuple[tuple[str, str], ...] = (("AGENTS.md", "Rule 1"),),
    remaining_tokens: int | None = None,
    step_cap: int = 10,
) -> AgentRequest:
    return AgentRequest(
        task_id=task_id,
        attempt=attempt,
        kind="task" if iteration == 1 else "gate_feedback",
        iteration=iteration,
        workspace_path=workspace_path,
        prompt=prompt,
        standing_brief=standing_brief,
        context_blocks=context_blocks,
        max_response_tokens=1024,
        remaining_tokens=remaining_tokens,
        step_cap=step_cap,
    )


def _ok_json(
    content: str | None = "done",
    tool_calls: list[dict[str, Any]] | None = None,
    *,
    model: str = "served-example-model",
    prompt_tokens: int = 100,
    cached_tokens: int = 40,
    completion_tokens: int = 20,
    reasoning_tokens: int | None = 5,
) -> dict[str, Any]:
    msg: dict[str, Any] = {"role": "assistant", "content": content}
    if tool_calls is not None:
        msg["tool_calls"] = tool_calls
    usage: dict[str, Any] = {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "prompt_tokens_details": {"cached_tokens": cached_tokens},
    }
    if reasoning_tokens is not None:
        usage["completion_tokens_details"] = {"reasoning_tokens": reasoning_tokens}
    return {"model": model, "choices": [{"message": msg}], "usage": usage}


def test_committed_assets_match_pinned_sha256() -> None:
    preamble, prompt_sha = load_prompt_asset()
    tools, tools_sha = load_tool_schemas_asset()
    assert "no shell or test runner" in preamble
    assert prompt_sha == _PINNED_PROMPT_SHA256
    assert tools_sha == _PINNED_TOOLS_SHA256
    assert [t["function"]["name"] for t in tools] == [
        "read_file",
        "write_file",
        "edit_file",
        "list_files",
        "delete_file",
        "search_files",
    ]


def test_system_prompt_order_and_url_pricing_helpers(tmp_path: Path) -> None:
    assembled = assemble_system_prompt(
        "PREAMBLE",
        "BRIEF",
        (("AGENTS.md", "FIRST"), ("rules/a.md", "SECOND")),
    )
    assert assembled == (
        "PREAMBLE\n\n---\n\nBRIEF\n\n---\n\n"
        "## Context: AGENTS.md\n\nFIRST\n\n---\n\n"
        "## Context: rules/a.md\n\nSECOND"
    )

    norm_url, host, sha = normalize_base_url("https://api.example.com/v1/")
    assert norm_url == "https://api.example.com/v1"
    assert host == "api.example.com"
    assert len(sha) == 64

    pricing_path = tmp_path / "pricing.json"
    pricing_path.write_text(
        json.dumps(
            {
                "version": "1",
                "hosts": {
                    "api.example.com": {
                        "example-model": {
                            "input_uncached_per_1m": 2.0,
                            "input_cached_per_1m": 0.5,
                            "output_per_1m": 10.0,
                        }
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    snap = lookup_pricing(pricing_path, "api.example.com", "example-model")
    assert snap is not None
    cost = compute_cost_usd(
        snap,
        input_tokens=1_000_000,
        cached_tokens=400_000,
        output_tokens=100_000,
    )
    assert cost == pytest.approx(2.4)
    assert lookup_pricing(pricing_path, "api.example.com", "unknown") is None
    assert compute_cost_usd(None, input_tokens=100, cached_tokens=0, output_tokens=50) is None


def test_workspace_tools_caps_ambiguity_and_path_jail(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()

    # Path jail rejects traversal.
    bad_write = execute_workspace_tool(ws, "write_file", {"path": "../evil.py", "content": "x"})
    assert not bad_write["ok"]

    # write_file + read_file default 250-line window and 32 KB cap.
    many_lines = "".join(f"line-{i}\n" for i in range(1, 400))
    long_write = execute_workspace_tool(
        ws,
        "write_file",
        {"path": "long.txt", "content": many_lines},
    )
    assert long_write["ok"]
    r_win = execute_workspace_tool(ws, "read_file", {"path": "long.txt"})
    assert r_win["ok"] and len(r_win["content"].splitlines()) == 250

    huge = "x" * 40_000
    execute_workspace_tool(ws, "write_file", {"path": "huge.txt", "content": huge})
    r_huge = execute_workspace_tool(ws, "read_file", {"path": "huge.txt"})
    assert r_huge["truncated"] is True
    assert len(r_huge["content"].encode("utf-8")) <= 32_768

    # edit_file ambiguity vs unique match.
    execute_workspace_tool(ws, "write_file", {"path": "a.py", "content": "dup\ndup\n"})
    amb = execute_workspace_tool(
        ws,
        "edit_file",
        {"path": "a.py", "old_text": "dup", "new_text": "one"},
    )
    assert not amb["ok"] and "ambiguous" in amb["error"]
    assert execute_workspace_tool(
        ws,
        "edit_file",
        {"path": "a.py", "old_text": "dup\ndup", "new_text": "fixed"},
    )["ok"]

    # search_files cap (50 matches, 200-char line cap).
    long_match = ("match-" + "y" * 300 + "\n") * 70
    execute_workspace_tool(ws, "write_file", {"path": "search.txt", "content": long_match})
    s_res = execute_workspace_tool(ws, "search_files", {"pattern": "match-"})
    assert s_res["ok"] and s_res["truncated"] is True
    assert len(s_res["matches"]) == 50
    assert len(s_res["matches"][0]["text"]) == 200

    # list_files skips .git and caps at 500 entries.
    (ws / ".git").mkdir()
    (ws / ".git" / "config").write_text("cfg", encoding="utf-8")
    many_dir = ws / "many"
    many_dir.mkdir()
    for i in range(510):
        (many_dir / f"f{i:03d}.txt").write_text("ok", encoding="utf-8")
    l_res = execute_workspace_tool(ws, "list_files", {})
    assert l_res["ok"] and l_res["truncated"] is True
    assert len(l_res["files"]) == 500
    assert not any(f.startswith(".git/") for f in l_res["files"])

    # delete_file removes single file.
    assert execute_workspace_tool(ws, "delete_file", {"path": "a.py"})["ok"]
    assert not (ws / "a.py").exists()


def test_direct_api_tool_loop_temperature_session_reset_and_telemetry(tmp_path: Path) -> None:
    captured_bodies: list[dict[str, Any]] = []
    responses = [
        _ok_json(
            content=None,
            tool_calls=[
                {
                    "id": "call_1",
                    "type": "function",
                    "function": {
                        "name": "write_file",
                        "arguments": json.dumps({"path": "app/__init__.py", "content": "X = 1\n"}),
                    },
                }
            ],
            prompt_tokens=100,
            cached_tokens=150,  # Triggers cached <= input normalization
            completion_tokens=30,
            reasoning_tokens=10,
        ),
        _ok_json(
            content="Implemented.",
            prompt_tokens=120,
            cached_tokens=50,
            completion_tokens=10,
            reasoning_tokens=5,
        ),
        _ok_json(content="Iter 2 done."),
        _ok_json(content="New task done."),
    ]

    def _handler(request: httpx.Request) -> httpx.Response:
        captured_bodies.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(200, json=responses.pop(0))

    client = httpx.Client(transport=httpx.MockTransport(_handler))
    pricing = PricingSnapshot("1", "api.example.com", "example-model", 2.0, 0.5, 10.0)
    agent = DirectApiAgent(
        _make_treatment(temperature=None, pricing=pricing),
        "secret-key",
        base_url="https://api.example.com/v1",
        http_client=client,
        sleep_fn=lambda _: None,
    )

    ws = tmp_path / "ws"
    ws.mkdir()
    res1 = agent.run_turn(_make_request(ws, task_id="task_01", attempt=1, iteration=1))
    assert res1.stop_reason == "completed"
    assert (ws / "app" / "__init__.py").read_text(encoding="utf-8") == "X = 1\n"
    assert "temperature" not in captured_bodies[0]
    assert res1.telemetry.cached_tokens <= res1.telemetry.input_tokens
    assert res1.telemetry.reasoning_tokens == 15
    assert res1.telemetry.served_model == "served-example-model"
    assert res1.telemetry.cost_usd is not None
    assert res1.telemetry.extensions["direct_api"]["tool_calls_by_name"] == {"write_file": 1}

    # Same (task_id, attempt) retains prior messages.
    agent.run_turn(_make_request(ws, task_id="task_01", attempt=1, iteration=2, prompt="Fix bug"))
    assert len(captured_bodies[2]["messages"]) > 2

    # Different task_id resets session history (cold_per_task).
    agent.run_turn(_make_request(ws, task_id="task_02", attempt=1, iteration=1, prompt="Task 2"))
    assert len(captured_bodies[3]["messages"]) == 2
    assert captured_bodies[3]["messages"][0]["role"] == "system"
    client.close()


def test_direct_api_retries_context_overflow_step_cap_and_token_cap(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    sleeps: list[float] = []

    # 429 + 503 then recovery.
    seq_recover = [
        httpx.Response(429, text="rate limited"),
        httpx.Response(503, text="unavailable"),
        httpx.Response(200, json=_ok_json("ok")),
    ]
    c_rec = httpx.Client(transport=httpx.MockTransport(lambda _r: seq_recover.pop(0)))
    a_rec = DirectApiAgent(
        _make_treatment(temperature=0.0),
        "key",
        base_url="https://api.example.com/v1",
        http_client=c_rec,
        sleep_fn=sleeps.append,
        jitter_fn=lambda: 0.0,
    )
    res_rec = a_rec.run_turn(_make_request(ws))
    assert res_rec.stop_reason == "completed"
    assert res_rec.telemetry.provider_retries == 2
    assert res_rec.telemetry.backoff_ms == 3000
    assert sleeps == [1.0, 2.0]
    c_rec.close()

    # Exhausted 503 -> infra_error.
    c_inf = httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(503, text="down")))
    a_inf = DirectApiAgent(
        _make_treatment(),
        "key",
        base_url="https://api.example.com/v1",
        http_client=c_inf,
        sleep_fn=lambda _: None,
        jitter_fn=lambda: 0.0,
    )
    res_inf = a_inf.run_turn(_make_request(ws))
    assert res_inf.stop_reason == "infra_error"
    assert res_inf.error is not None and res_inf.error.http_status == 503
    c_inf.close()

    # HTTP 400 context overflow -> context_overflow (not infra_error).
    c_ovf = httpx.Client(
        transport=httpx.MockTransport(
            lambda _r: httpx.Response(400, text="maximum context length exceeded")
        )
    )
    a_ovf = DirectApiAgent(
        _make_treatment(),
        "key",
        base_url="https://api.example.com/v1",
        http_client=c_ovf,
        sleep_fn=lambda _: None,
    )
    res_ovf = a_ovf.run_turn(_make_request(ws))
    assert res_ovf.stop_reason == "context_overflow"
    assert res_ovf.error is not None and res_ovf.error.kind == "context_overflow"
    c_ovf.close()

    # step_cap and token_cap.
    tool_resp = _ok_json(
        content=None,
        tool_calls=[
            {
                "id": "c",
                "type": "function",
                "function": {"name": "list_files", "arguments": "{}"},
            }
        ],
    )
    c_cap = httpx.Client(
        transport=httpx.MockTransport(lambda _r: httpx.Response(200, json=tool_resp))
    )
    a_cap = DirectApiAgent(
        _make_treatment(),
        "key",
        base_url="https://api.example.com/v1",
        http_client=c_cap,
        sleep_fn=lambda _: None,
    )
    assert a_cap.run_turn(_make_request(ws, step_cap=1)).stop_reason == "step_cap"
    assert a_cap.run_turn(_make_request(ws, remaining_tokens=0)).stop_reason == "token_cap"
    c_cap.close()


@pytest.mark.parametrize("kind", ["direct_api", "stub", "scripted"])
def test_shared_agent_contract_invariants(kind: str, tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    if kind == "direct_api":
        client = httpx.Client(
            transport=httpx.MockTransport(lambda _r: httpx.Response(200, json=_ok_json("hi")))
        )
        agent: Any = DirectApiAgent(
            _make_treatment(),
            "key",
            base_url="https://api.example.com/v1",
            http_client=client,
            sleep_fn=lambda _: None,
        )
    elif kind == "scripted":
        client = None
        agent = ScriptedAgent()
    else:
        script = tmp_path / "stub.json"
        script.write_text(
            json.dumps({"schema_version": "1", "tasks": [{"task_id": "task_01", "files": {}}]}),
            encoding="utf-8",
        )
        client = None
        agent = StubAgent(script)

    try:
        res = agent.run_turn(_make_request(ws))
        assert res.telemetry.cached_tokens <= res.telemetry.input_tokens
        assert res.stop_reason == "completed"
    finally:
        if client is not None:
            client.close()


def test_normalize_base_url_strips_userinfo_query_fragment() -> None:
    from agenttrial.adapters.direct_api import normalize_base_url

    norm, label, sha = normalize_base_url(
        "https://user:pass@openrouter.ai:8443/api/v1/?foo=bar#frag"  # hygiene-allow: fake userinfo
    )
    assert norm == "https://openrouter.ai:8443/api/v1"
    assert label == "openrouter.ai:8443"
    assert len(sha) == 64


def test_direct_api_handles_non_json_200_and_malformed_tool_args(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    sample = ws / "a.txt"
    sample.write_text("line1\nline2\n", encoding="utf-8")

    # Non-JSON 200 HTML response -> infra_error (no crash).
    c_html = httpx.Client(
        transport=httpx.MockTransport(lambda _r: httpx.Response(200, text="<html>oops</html>"))
    )
    a_html = DirectApiAgent(
        _make_treatment(),
        "key",
        base_url="https://api.example.com/v1",
        http_client=c_html,
        sleep_fn=lambda _: None,
    )
    res_html = a_html.run_turn(_make_request(ws))
    assert res_html.stop_reason == "infra_error"
    assert res_html.error is not None
    assert res_html.error.kind == "invalid_json"
    c_html.close()

    # Tool argument validation: reject null/invalid types cleanly without writing "None".
    from agenttrial.adapters.direct_api import execute_workspace_tool

    r_null_start = execute_workspace_tool(ws, "read_file", {"path": "a.txt", "start_line": None})
    assert r_null_start["ok"] is False
    r_zero_start = execute_workspace_tool(ws, "read_file", {"path": "a.txt", "start_line": 0})
    assert r_zero_start["ok"] is False
    r_bool_start = execute_workspace_tool(ws, "read_file", {"path": "a.txt", "start_line": True})
    assert r_bool_start["ok"] is False
    r_null_content = execute_workspace_tool(ws, "write_file", {"path": "b.txt", "content": None})
    assert r_null_content["ok"] is False
    assert not (ws / "b.txt").exists()


def test_direct_api_empty_choices_missing_usage_retry_after_and_symlink_jail(
    tmp_path: Path,
) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    outside = tmp_path / "secret_outside.txt"
    outside.write_text("top-secret-token-data\n", encoding="utf-8")
    (ws / "escape.txt").symlink_to(outside)

    from agenttrial.adapters.direct_api import execute_workspace_tool

    listed = execute_workspace_tool(ws, "list_files", {})
    assert listed["ok"] is True
    assert "escape.txt" not in listed["files"]

    searched = execute_workspace_tool(ws, "search_files", {"pattern": "top-secret"})
    assert searched["ok"] is True
    assert searched["matches"] == []

    # Empty choices -> infra_error.
    c_empty = httpx.Client(
        transport=httpx.MockTransport(lambda _r: httpx.Response(200, json={"choices": []}))
    )
    a_empty = DirectApiAgent(
        _make_treatment(),
        "key",
        base_url="https://api.example.com/v1",
        http_client=c_empty,
        sleep_fn=lambda _: None,
    )
    res_empty = a_empty.run_turn(_make_request(ws))
    assert res_empty.stop_reason == "infra_error"
    assert res_empty.error is not None
    assert res_empty.error.kind == "empty_choices"
    c_empty.close()

    # Missing usage -> cost_usd is None (not $0.00).
    no_usage_resp = {
        "model": "m",
        "choices": [{"message": {"role": "assistant", "content": "done"}, "finish_reason": "stop"}],
    }
    c_nousage = httpx.Client(
        transport=httpx.MockTransport(lambda _r: httpx.Response(200, json=no_usage_resp))
    )
    a_nousage = DirectApiAgent(
        _make_treatment(),
        "key",
        base_url="https://api.example.com/v1",
        http_client=c_nousage,
        sleep_fn=lambda _: None,
    )
    res_nousage = a_nousage.run_turn(_make_request(ws))
    assert res_nousage.stop_reason == "completed"
    assert res_nousage.telemetry.cost_usd is None
    c_nousage.close()

    # HTTP 429 honors Retry-After header.
    sleeps: list[float] = []
    calls = {"n": 0}

    def _ra_handler(_req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"retry-after": "3"}, text="slow down")
        return httpx.Response(200, json=_ok_json("ok"))

    c_ra = httpx.Client(transport=httpx.MockTransport(_ra_handler))
    a_ra = DirectApiAgent(
        _make_treatment(),
        "key",
        base_url="https://api.example.com/v1",
        http_client=c_ra,
        sleep_fn=sleeps.append,
        jitter_fn=lambda: 0.0,
    )
    res_ra = a_ra.run_turn(_make_request(ws))
    assert res_ra.stop_reason == "completed"
    assert sleeps == [3.0]
    c_ra.close()


def test_direct_api_records_truncated_responses_and_merges(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    ws = tmp_path / "ws_trunc"
    ws.mkdir()

    # Normal finish_reason="stop" -> truncated_responses == 0.
    c_ok = httpx.Client(
        transport=httpx.MockTransport(lambda _r: httpx.Response(200, json=_ok_json("done")))
    )
    a_ok = DirectApiAgent(
        _make_treatment(),
        "key",
        base_url="https://api.example.com/v1",
        http_client=c_ok,
        sleep_fn=lambda _: None,
    )
    res_ok = a_ok.run_turn(_make_request(ws))
    assert res_ok.telemetry.extensions["direct_api"]["truncated_responses"] == 0
    c_ok.close()

    # Two truncated responses in one turn (tool call + final reply) -> count == 2 + warnings.
    turn_calls = {"n": 0}

    def _trunc_handler(_req: httpx.Request) -> httpx.Response:
        turn_calls["n"] += 1
        if turn_calls["n"] == 1:
            return httpx.Response(
                200,
                json={
                    "model": "example-model",
                    "usage": {"prompt_tokens": 10, "completion_tokens": 100},
                    "choices": [
                        {
                            "finish_reason": "length",
                            "message": {
                                "role": "assistant",
                                "content": None,
                                "tool_calls": [
                                    {
                                        "id": "call_1",
                                        "type": "function",
                                        "function": {
                                            "name": "list_files",
                                            "arguments": "{}",
                                        },
                                    }
                                ],
                            },
                        }
                    ],
                },
            )
        return httpx.Response(
            200,
            json={
                "model": "example-model",
                "usage": {"prompt_tokens": 20, "completion_tokens": 100},
                "choices": [
                    {
                        "finish_reason": "length",
                        "message": {"role": "assistant", "content": "partial"},
                    }
                ],
            },
        )

    caplog.clear()
    c_trunc = httpx.Client(transport=httpx.MockTransport(_trunc_handler))
    a_trunc = DirectApiAgent(
        _make_treatment(),
        "key",
        base_url="https://api.example.com/v1",
        http_client=c_trunc,
        sleep_fn=lambda _: None,
    )
    with caplog.at_level("WARNING", logger="agenttrial.adapters.direct_api"):
        res_trunc = a_trunc.run_turn(_make_request(ws))
    assert res_trunc.stop_reason == "completed"
    assert res_trunc.telemetry.extensions["direct_api"]["truncated_responses"] == 2
    assert res_trunc.telemetry.extensions["direct_api"]["tool_calls_by_name"] == {"list_files": 1}
    trunc_warnings = [r for r in caplog.records if "finish_reason=length" in r.getMessage()]
    assert len(trunc_warnings) == 2
    c_trunc.close()

    # _merge_telemetry sums both tool_calls_by_name and truncated_responses.
    base = ExecutionTelemetry(
        input_tokens=10,
        cached_tokens=0,
        output_tokens=5,
        reasoning_tokens=None,
        served_model="example-model",
        cost_usd=None,
        tool_calls=1,
        wall_time_ms=10,
        provider_retries=0,
        backoff_ms=0,
        extensions={
            "direct_api": {
                "tool_calls_by_name": {"read_file": 1},
                "truncated_responses": 1,
            }
        },
    )
    extra = ExecutionTelemetry(
        input_tokens=20,
        cached_tokens=0,
        output_tokens=10,
        reasoning_tokens=None,
        served_model="example-model",
        cost_usd=None,
        tool_calls=2,
        wall_time_ms=20,
        provider_retries=0,
        backoff_ms=0,
        extensions={
            "direct_api": {
                "tool_calls_by_name": {"read_file": 1, "edit_file": 1},
                "truncated_responses": 2,
            }
        },
    )
    merged = _merge_telemetry(base, extra)
    assert merged.extensions["direct_api"]["truncated_responses"] == 3
    assert merged.extensions["direct_api"]["tool_calls_by_name"] == {
        "read_file": 2,
        "edit_file": 1,
    }


def test_direct_api_log_http_emits_structured_exchanges_and_retries(tmp_path: Path) -> None:
    import logging

    ws = tmp_path / "ws"
    ws.mkdir()

    records: list[logging.LogRecord] = []

    class _CaptureHandler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record)

    http_logger = logging.getLogger("agenttrial.http")
    old_level = http_logger.level
    old_propagate = http_logger.propagate
    handler = _CaptureHandler()
    http_logger.setLevel(logging.DEBUG)
    http_logger.propagate = False
    http_logger.addHandler(handler)
    try:
        # log_http=False emits nothing.
        c_off = httpx.Client(
            transport=httpx.MockTransport(lambda _req: httpx.Response(200, json=_ok_json()))
        )
        a_off = DirectApiAgent(
            _make_treatment(),
            "secret-key-xyz",
            base_url="https://api.example.com/v1",
            http_client=c_off,
            sleep_fn=lambda _: None,
            log_http=False,
        )
        try:
            a_off.run_turn(_make_request(ws, task_id="task_01", attempt=1, iteration=1))
        finally:
            c_off.close()
        assert records == []

        # log_http=True emits 429 retry + 200 ok with full request context and no auth header.
        calls = 0

        def _retry_then_ok(_req: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            if calls == 1:
                return httpx.Response(
                    429,
                    text="rate limited",
                    headers={"x-request-id": "req-429"},
                )
            return httpx.Response(
                200,
                json=_ok_json(content="all set"),
                headers={"x-request-id": "req-200"},
            )

        c_on = httpx.Client(transport=httpx.MockTransport(_retry_then_ok))
        a_on = DirectApiAgent(
            _make_treatment(),
            "secret-key-xyz",
            base_url="https://api.example.com/v1",
            http_client=c_on,
            sleep_fn=lambda _: None,
            jitter_fn=lambda: 0.0,
            log_http=True,
        )
        try:
            res = a_on.run_turn(
                _make_request(
                    ws,
                    task_id="task_02",
                    attempt=2,
                    iteration=3,
                    context_blocks=(("roadmap.md", "Phase 1"),),
                )
            )
        finally:
            c_on.close()

        assert res.stop_reason == "completed"
        assert len(records) == 2

        p1 = records[0].__dict__["http_payload"]
        assert p1["task_id"] == "task_02"
        assert p1["attempt"] == 2
        assert p1["iteration"] == 3
        assert p1["step"] == 1
        assert p1["retry"] == 0
        assert p1["status"] == 429
        assert p1["request_id"] == "req-429"
        assert p1["response"] == "rate limited"
        assert "authorization" not in {k.lower() for k in p1}
        assert "secret-key-xyz" not in json.dumps(p1)

        p2 = records[1].__dict__["http_payload"]
        assert p2["task_id"] == "task_02"
        assert p2["retry"] == 1
        assert p2["status"] == 200
        assert p2["request_id"] == "req-200"
        assert "## Context: roadmap.md" in p2["request"]["messages"][0]["content"]
        assert p2["response"]["choices"][0]["message"]["content"] == "all set"
        assert p2["error"] is None

        # Non-retryable 500 after exhausting retries records error status too.
        records.clear()
        c_err = httpx.Client(
            transport=httpx.MockTransport(
                lambda _req: httpx.Response(500, text="server boom", headers={"x-request-id": "r5"})
            )
        )
        a_err = DirectApiAgent(
            _make_treatment(),
            "secret-key-xyz",
            base_url="https://api.example.com/v1",
            max_retries=0,
            http_client=c_err,
            sleep_fn=lambda _: None,
            log_http=True,
        )
        try:
            res_err = a_err.run_turn(_make_request(ws, task_id="task_03"))
        finally:
            c_err.close()

        assert res_err.stop_reason == "infra_error"
        assert len(records) == 1
        pe = records[0].__dict__["http_payload"]
        assert pe["status"] == 500
        assert pe["request_id"] == "r5"
        assert pe["response"] == "server boom"
        assert pe["error"] == "server boom"
    finally:
        http_logger.removeHandler(handler)
        http_logger.setLevel(old_level)
        http_logger.propagate = old_propagate


@pytest.mark.parametrize("effort", [None, "low"])
def test_direct_api_reasoning_effort_payload(tmp_path: Path, effort: str | None) -> None:
    captured_bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_bodies.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(200, json=_ok_json())

    client = httpx.Client(transport=httpx.MockTransport(handler))
    agent = DirectApiAgent(
        _make_treatment(reasoning_effort=effort),
        "secret-key",
        base_url="https://api.example.com/v1",
        http_client=client,
        sleep_fn=lambda _: None,
    )
    try:
        res = agent.run_turn(_make_request(tmp_path))
    finally:
        client.close()

    assert res.stop_reason == "completed"
    assert len(captured_bodies) == 1
    if effort is None:
        assert "reasoning_effort" not in captured_bodies[0]
    else:
        assert captured_bodies[0]["reasoning_effort"] == effort


def _tool_call(call_id: str, name: str, args: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(args)},
    }


def test_direct_api_records_per_path_file_stats_including_missing_files(
    tmp_path: Path,
) -> None:
    ws = tmp_path / "ws_files"
    (ws / "pkg").mkdir(parents=True)
    (ws / "pkg" / "core.py").write_text("A = 1\n", encoding="utf-8")
    (ws / "ARCHITECTURE.md").write_text("# map\n", encoding="utf-8")

    calls = [
        _tool_call("c1", "read_file", {"path": "pkg/core.py"}),
        _tool_call("c2", "read_file", {"path": "./pkg/core.py"}),
        _tool_call("c3", "read_file", {"path": "ARCHITECTURE.md"}),
        # Unhappy paths: stale/missing file and directory, escape, absolute.
        _tool_call("c4", "read_file", {"path": "pkg/removed_module.py"}),
        _tool_call("c5", "edit_file", {"path": "pkg/gone.py", "old_text": "a", "new_text": "b"}),
        _tool_call("c6", "list_files", {"path": "no_such_dir"}),
        _tool_call("c7", "read_file", {"path": "../outside.py"}),
        _tool_call("c8", "read_file", {"path": "/etc/hosts"}),
        # Existing file but failing edit: failed call, not a missing path.
        _tool_call("c9", "edit_file", {"path": "pkg/core.py", "old_text": "ZZZ", "new_text": "Y"}),
        _tool_call(
            "c10", "edit_file", {"path": "pkg/core.py", "old_text": "A = 1", "new_text": "A = 2"}
        ),
        _tool_call("c11", "write_file", {"path": "pkg/new.py", "content": "B = 1\n"}),
        # search_files pointed at an existing file: failed call, not a missing path.
        _tool_call("c12", "search_files", {"pattern": "A", "path": "pkg/core.py"}),
    ]
    responses = [_ok_json(None, tool_calls=calls), _ok_json("done")]
    client = httpx.Client(
        transport=httpx.MockTransport(lambda _r: httpx.Response(200, json=responses.pop(0)))
    )
    agent = DirectApiAgent(
        _make_treatment(),
        "key",
        base_url="https://api.example.com/v1",
        http_client=client,
        sleep_fn=lambda _: None,
    )
    res = agent.run_turn(_make_request(ws))
    client.close()

    ext = res.telemetry.extensions["direct_api"]
    assert res.stop_reason == "completed"
    assert res.telemetry.tool_calls == 12
    assert ext["files_read"] == {"pkg/core.py": 2, "ARCHITECTURE.md": 1}
    assert ext["files_edited"] == {"pkg/core.py": 1, "pkg/new.py": 1}
    assert ext["missing_paths"] == {
        "pkg/removed_module.py": 1,
        "pkg/gone.py": 1,
        "no_such_dir": 1,
    }
    assert ext["failed_tool_calls_by_name"] == {
        "read_file": 3,
        "edit_file": 2,
        "list_files": 1,
        "search_files": 1,
    }
    # No workstation path ever reaches telemetry.
    assert str(tmp_path) not in json.dumps(ext)
    assert "/etc/hosts" not in json.dumps(ext)


def test_normalize_tool_path_and_counter_cap(tmp_path: Path) -> None:
    from agenttrial.adapters.direct_api import (
        FILE_STATS_MAX_PATHS,
        OTHER_PATH_KEY,
        OUTSIDE_PATH_KEY,
        normalize_tool_path,
        record_tool_file_stats,
    )

    assert normalize_tool_path("./a/../b/c.py") == "b/c.py"
    assert normalize_tool_path("a\\b.py") == "a/b.py"
    assert normalize_tool_path("/abs/x.py") == OUTSIDE_PATH_KEY
    assert normalize_tool_path("C:/x.py") == OUTSIDE_PATH_KEY
    assert normalize_tool_path("C:x.py") == OUTSIDE_PATH_KEY
    assert normalize_tool_path("../x.py") == OUTSIDE_PATH_KEY
    assert normalize_tool_path("a\x00b") == OUTSIDE_PATH_KEY
    assert normalize_tool_path("") is None
    assert normalize_tool_path(None) is None

    stats: dict[str, dict[str, int]] = {
        "files_read": {},
        "files_edited": {},
        "missing_paths": {},
        "failed_tool_calls_by_name": {},
    }
    for i in range(FILE_STATS_MAX_PATHS + 5):
        record_tool_file_stats(stats, "read_file", {"path": f"f{i}.py"}, {"ok": True}, tmp_path)
    assert len(stats["files_read"]) == FILE_STATS_MAX_PATHS + 1
    assert stats["files_read"][OTHER_PATH_KEY] == 5
    # Non-dict arguments only count as a failed call.
    record_tool_file_stats(stats, "read_file", None, {"ok": False, "error": "bad"}, tmp_path)
    assert stats["failed_tool_calls_by_name"] == {"read_file": 1}
    # Outside-workspace paths never enter missing_paths even with a missing prefix.
    record_tool_file_stats(
        stats,
        "read_file",
        {"path": "../outside.py"},
        {"ok": False, "error": "file not found: ../outside.py"},
        tmp_path,
    )
    assert stats["failed_tool_calls_by_name"] == {"read_file": 2}
    assert OUTSIDE_PATH_KEY not in stats["missing_paths"]
    # Overlong path triggering OSError (ENAMETOOLONG) in exists() is handled safely.
    long_stats: dict[str, dict[str, int]] = {
        "files_read": {},
        "files_edited": {},
        "missing_paths": {},
        "failed_tool_calls_by_name": {},
    }
    long_path = "a" * 500 + ".py"
    record_tool_file_stats(
        long_stats,
        "read_file",
        {"path": long_path},
        {"ok": False, "error": "file not found: long"},
        tmp_path,
    )
    assert long_stats["missing_paths"] == {long_path: 1}
    assert long_stats["failed_tool_calls_by_name"] == {"read_file": 1}


def test_merge_telemetry_sums_file_stat_maps() -> None:
    def _tel(ext: dict[str, Any]) -> ExecutionTelemetry:
        return ExecutionTelemetry(
            input_tokens=1,
            cached_tokens=0,
            output_tokens=1,
            reasoning_tokens=None,
            served_model="m",
            cost_usd=None,
            tool_calls=1,
            wall_time_ms=1,
            provider_retries=0,
            backoff_ms=0,
            extensions={"direct_api": ext},
        )

    base = _tel(
        {
            "files_read": {"a.py": 2},
            "missing_paths": {"old.py": 1},
            "truncated_responses": 0,
            "label": "first",
            "meta": {"a": "x"},
            "int_keys": {1: 2},
        }
    )
    extra = _tel(
        {
            "files_read": {"a.py": 1, "b.py": 1},
            "missing_paths": {"old.py": 2},
            "files_edited": {"b.py": 1},
            "truncated_responses": 1,
            "label": "second",
            "meta": {"b": "y"},
            "int_keys": {1: 3},
        }
    )
    merged = _merge_telemetry(base, extra).extensions["direct_api"]
    assert merged["files_read"] == {"a.py": 3, "b.py": 1}
    assert merged["missing_paths"] == {"old.py": 3}
    assert merged["files_edited"] == {"b.py": 1}
    assert merged["truncated_responses"] == 1
    assert merged["label"] == "first"
    assert merged["meta"] == {"a": "x"}
    assert merged["int_keys"] == {1: 2}


def test_merge_telemetry_enforces_map_key_cap() -> None:
    from agenttrial.adapters.direct_api import FILE_STATS_MAX_PATHS, OTHER_PATH_KEY

    def _tel(files_read: dict[str, int]) -> ExecutionTelemetry:
        return ExecutionTelemetry(
            input_tokens=1,
            cached_tokens=0,
            output_tokens=1,
            reasoning_tokens=None,
            served_model="m",
            cost_usd=None,
            tool_calls=1,
            wall_time_ms=1,
            provider_retries=0,
            backoff_ms=0,
            extensions={"direct_api": {"files_read": files_read}},
        )

    base = _tel({f"f{i}.py": 1 for i in range(600)})
    extra = _tel({f"g{i}.py": 1 for i in range(600)})
    merged = _merge_telemetry(base, extra)
    merged_reads = merged.extensions["direct_api"]["files_read"]
    assert len(merged_reads) == FILE_STATS_MAX_PATHS + 1
    assert merged_reads[OTHER_PATH_KEY] == 200
    extra2 = _tel({"g599.py": 2, "h0.py": 3, OTHER_PATH_KEY: 4})
    merged2_reads = _merge_telemetry(merged, extra2).extensions["direct_api"]["files_read"]
    assert len(merged2_reads) == FILE_STATS_MAX_PATHS + 1
    assert merged2_reads[OTHER_PATH_KEY] == 209


def test_direct_api_warns_when_pricing_is_unknown(caplog: pytest.LogCaptureFixture) -> None:
    import logging

    with caplog.at_level(logging.WARNING, logger="agenttrial.adapters.direct_api"):
        DirectApiAgent(_make_treatment(pricing=None), "key", base_url="https://api.example.com/v1")
    assert "pricing unknown for (api.example.com, example-model)" in caplog.text
    caplog.clear()
    priced = PricingSnapshot(
        version="1",
        host="api.example.com",
        model="example-model",
        input_uncached_per_1m=1.0,
        input_cached_per_1m=0.5,
        output_per_1m=2.0,
    )
    with caplog.at_level(logging.WARNING, logger="agenttrial.adapters.direct_api"):
        DirectApiAgent(
            _make_treatment(pricing=priced), "key", base_url="https://api.example.com/v1"
        )
    assert "pricing unknown" not in caplog.text
