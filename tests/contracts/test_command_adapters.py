"""The language-neutral ``command`` smoke check and gate (ADR-0012).

A tiny Python script stands in for "a program in any language": the adapters only start a
process, write JSON lines, and read JSON lines.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from agenttrial.adapters import CommandGate, CommandSmokeCheck

_SERVER = """
import json, sys
items = {}
for line in sys.stdin:
    req = json.loads(line)
    op = req.get("op")
    if op == "ping":
        resp = {"ok": True, "data": {"status": "ok"}}
    elif op == "create":
        items[req["id"]] = 0
        resp = {"ok": True, "data": {"id": req["id"], "qty": 0}}
    elif op == "get":
        if req["id"] in items:
            resp = {"ok": True, "data": {"id": req["id"], "qty": items[req["id"]]}}
        else:
            resp = {"ok": False, "error": {"code": "NOT_FOUND", "message": "no"}}
    elif op == "float":
        resp = {"ok": True, "data": {"qty": 1.0}}
    elif op == "die":
        sys.stderr.write("boom")
        sys.exit(3)
    elif op == "hang":
        import time
        time.sleep(30)
    elif op == "junk":
        print("not json", flush=True)
        continue
    else:
        resp = {"ok": False, "error": {"code": "UNKNOWN_OP", "message": "?"}}
    print(json.dumps(resp), flush=True)
"""


def _workspace(tmp_path: Path) -> Path:
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "server.py").write_text(_SERVER, encoding="utf-8")
    return ws


def _scenarios(tmp_path: Path, files: dict[str, list[dict[str, Any]]]) -> Path:
    snap = tmp_path / "snap"
    (snap / "scenarios").mkdir(parents=True)
    for task_id, scenarios in files.items():
        doc = {"schema_version": "1", "task_id": task_id, "scenarios": scenarios}
        (snap / "scenarios" / f"{task_id}.json").write_text(json.dumps(doc), encoding="utf-8")
    return snap


def _gate(**extra: Any) -> CommandGate:
    config: dict[str, Any] = {
        "type": "command",
        "command": [sys.executable, "-I", "server.py"],
        "scenarios_dir": "scenarios",
        "step_timeout_seconds": 2,
        **extra,
    }
    return CommandGate(config)


def _step(request: dict[str, Any], **expect: Any) -> dict[str, Any]:
    return {"request": request, "expect_ok": expect.pop("expect_ok", True), **expect}


def test_a_correct_program_passes_every_scenario_and_state_is_not_shared(tmp_path: Path) -> None:
    ws = _workspace(tmp_path)
    snap = _scenarios(
        tmp_path,
        {
            "task_01": [
                {
                    "name": "create_then_get",
                    "steps": [
                        _step({"op": "create", "id": "A"}, expect_data={"id": "A", "qty": 0}),
                        _step({"op": "get", "id": "A"}, expect_data={"id": "A", "qty": 0}),
                    ],
                },
                {
                    "name": "fresh_process_has_no_items",
                    "steps": [
                        _step(
                            {"op": "get", "id": "A"},
                            expect_ok=False,
                            expect_error_code="NOT_FOUND",
                        )
                    ],
                },
            ]
        },
    )
    res = _gate().evaluate(snap, ws, "task_01", None)
    assert res.passed
    assert (res.active_total, res.active_passed) == (2, 2)
    assert res.failures == ()


def test_scenarios_are_cumulative_and_superseded_ones_are_not_run(tmp_path: Path) -> None:
    ws = _workspace(tmp_path)
    snap = _scenarios(
        tmp_path,
        {
            "task_01": [
                {"name": "ping", "steps": [_step({"op": "ping"}, expect_data={"status": "ok"})]},
                {"name": "old", "steps": [_step({"op": "ping"}, expect_data={"status": "NO"})]},
            ],
            "task_02": [
                {
                    "name": "new",
                    "supersedes": ["task_01:old"],
                    "steps": [_step({"op": "ping"}, expect_data={"status": "ok"})],
                }
            ],
        },
    )
    only_first = _gate().evaluate(snap, ws, "task_01", None)
    assert not only_first.passed and only_first.failed_ids == ("task_01:old",)
    both = _gate().evaluate(snap, ws, "task_02", None)
    assert both.passed
    assert both.superseded_ids == ("task_01:old",)
    assert both.active_total == 2


def test_wrong_data_wrong_error_code_and_non_strict_int_are_step_mismatches(
    tmp_path: Path,
) -> None:
    ws = _workspace(tmp_path)
    snap = _scenarios(
        tmp_path,
        {
            "task_01": [
                {"name": "data", "steps": [_step({"op": "ping"}, expect_data={"status": "no"})]},
                {
                    "name": "code",
                    "steps": [
                        _step({"op": "nope"}, expect_ok=False, expect_error_code="OTHER"),
                    ],
                },
                {
                    "name": "int",
                    "steps": [_step({"op": "float"}, expect_strict_int_fields=["qty"])],
                },
            ]
        },
    )
    res = _gate().evaluate(snap, ws, "task_01", None)
    assert not res.passed
    assert {f.scenario: f.kind for f in res.failures} == {
        "data": "step_mismatch",
        "code": "step_mismatch",
        "int": "step_mismatch",
    }
    assert all(f.step_index == 0 for f in res.failures)


def test_a_program_that_exits_hangs_or_prints_junk_is_reported_not_raised(tmp_path: Path) -> None:
    ws = _workspace(tmp_path)
    snap = _scenarios(
        tmp_path,
        {
            "task_01": [
                {"name": "dies", "steps": [_step({"op": "die"})]},
                {"name": "hangs", "steps": [_step({"op": "hang"})]},
                {"name": "junk", "steps": [_step({"op": "junk"})]},
            ]
        },
    )
    res = _gate(step_timeout_seconds=1).evaluate(snap, ws, "task_01", None)
    kinds = {f.scenario: f.kind for f in res.failures}
    assert kinds == {"dies": "boot_runtime", "hangs": "timeout", "junk": "bad_response"}
    dies = next(f for f in res.failures if f.scenario == "dies")
    assert "code 3" in dies.actual and "boom" in dies.actual


def test_a_failing_build_fails_every_scenario_and_hides_the_workspace_path(tmp_path: Path) -> None:
    ws = _workspace(tmp_path)
    snap = _scenarios(tmp_path, {"task_01": [{"name": "ping", "steps": [_step({"op": "ping"})]}]})
    script = f"import sys; print('{ws}/x.go:1: bad', file=sys.stderr); sys.exit(2)"
    res = _gate(build_command=[sys.executable, "-I", "-c", script]).evaluate(
        snap, ws, "task_01", None
    )
    assert not res.passed
    assert [f.kind for f in res.failures] == ["boot_syntax"]
    assert str(ws) not in res.failures[0].actual and "./x.go:1: bad" in res.failures[0].actual


def test_the_out_placeholder_is_a_directory_outside_the_workspace(tmp_path: Path) -> None:
    ws = _workspace(tmp_path)
    snap = _scenarios(tmp_path, {"task_01": [{"name": "ping", "steps": [_step({"op": "ping"})]}]})
    build = [
        sys.executable, "-I", "-c",
        "import sys, shutil; shutil.copy('server.py', sys.argv[1] + '/built.py')", "{out}",
    ]  # fmt: skip
    gate = _gate(build_command=build, command=[sys.executable, "-I", "{out}/built.py"])
    assert gate.evaluate(snap, ws, "task_01", None).passed
    assert sorted(p.name for p in ws.iterdir()) == ["server.py"]


def test_no_scenarios_means_not_passed(tmp_path: Path) -> None:
    ws = _workspace(tmp_path)
    snap = _scenarios(tmp_path, {})
    res = _gate().evaluate(snap, ws, "task_01", None)
    assert not res.passed and res.active_total == 0


def test_the_environment_is_allow_listed_so_secrets_never_reach_the_program(
    tmp_path: Path, monkeypatch: Any
) -> None:
    secret = "sk-" + "abc" + "123"
    monkeypatch.setenv("DEEPSEEK_API_KEY", secret)
    monkeypatch.setenv("SOME_TOOL_VAR", "visible")
    ws = tmp_path / "ws"
    ws.mkdir()
    probe = "import os, sys; sys.exit(0 if 'DEEPSEEK_API_KEY' not in os.environ else 9)"
    smoke = CommandSmokeCheck({"type": "command", "command": [sys.executable, "-I", "-c", probe]})
    assert smoke.check(ws, None).passed
    needs = "import os, sys; sys.exit(0 if os.environ.get('SOME_TOOL_VAR') == 'visible' else 9)"
    hidden = CommandSmokeCheck({"type": "command", "command": [sys.executable, "-I", "-c", needs]})
    assert not hidden.check(ws, None).passed
    shown = CommandSmokeCheck(
        {
            "type": "command",
            "command": [sys.executable, "-I", "-c", needs],
            "env_passthrough": ["SOME_TOOL_VAR"],
        }
    )
    assert shown.check(ws, None).passed


def test_smoke_reports_build_failure_timeout_and_missing_tool(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    failing = CommandSmokeCheck(
        {
            "type": "command",
            "command": [
                sys.executable,
                "-I",
                "-c",
                f"import sys; print('{ws}/a.go bad'); sys.exit(1)",
            ],
        }
    ).check(ws, None)
    assert not failing.passed and failing.kind == "boot_syntax"
    assert str(ws) not in failing.summary and "./a.go bad" in failing.summary
    slow = CommandSmokeCheck(
        {
            "type": "command",
            "command": [sys.executable, "-I", "-c", "import time; time.sleep(30)"],
            "timeout_seconds": 1,
        }
    ).check(ws, None)
    assert not slow.passed and slow.kind == "timeout"
    missing = CommandSmokeCheck({"type": "command", "command": ["no-such-tool-xyz"]}).check(
        ws, None
    )
    assert not missing.passed and missing.kind == "boot_runtime"
