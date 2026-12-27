"""Gate contract tests for PythonSubprocessGate including real minimal-v1 conformance."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from agenttrial.adapters import PythonSubprocessGate, load_stub_script
from agenttrial.core import PathScrubber
from fakekit import FakeGate

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE_DIR = REPO_ROOT / "examples" / "minimal-v1"
_GENERIC_LOCAL_PATH_RE = re.compile(r"/(?:home|Users)/[A-Za-z0-9._-]+")


def _write_pkg(ws: Path, body: str) -> None:
    pkg = ws / "app"
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "__init__.py").write_text(body, encoding="utf-8")


def _make_snapshot(
    root: Path,
    scenario_files: dict[str, dict[str, object]],
    *,
    hook_code: str | None = None,
) -> Path:
    sc_dir = root / "scenarios"
    sc_dir.mkdir(parents=True, exist_ok=True)
    for stem, payload in scenario_files.items():
        (sc_dir / f"{stem}.json").write_text(json.dumps(payload), encoding="utf-8")
    if hook_code is not None:
        (root / "hooks.py").write_text(hook_code, encoding="utf-8")
    return root


def test_python_subprocess_passes_minimal_v1_stub_script(tmp_path: Path) -> None:
    scripts = load_stub_script(EXAMPLE_DIR / "stub_script.json")
    gate = PythonSubprocessGate()
    cfg = {
        "package_name": "app",
        "target": "app:create_system",
        "scenarios_dir": "scenarios",
        "timeout_seconds": 15,
        "invariant_hook": None,
    }

    ws = tmp_path / "ws"
    for task_id in ("task_01", "task_02"):
        for rel, content in scripts[task_id].files.items():
            dest = ws / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")
        res = gate.evaluate(EXAMPLE_DIR, ws, task_id, cfg)
        assert res.passed, res.failures
        assert res.active_total == res.active_passed
        if task_id == "task_02":
            assert "task_01:legacy_ping" in res.superseded_ids


def test_gate_fresh_instance_stray_print_and_strict_types(tmp_path: Path) -> None:
    snap = _make_snapshot(
        tmp_path / "snap",
        {
            "task_01": {
                "schema_version": "1",
                "task_id": "task_01",
                "scenarios": [
                    {
                        "name": "s1",
                        "steps": [
                            {"request": {"op": "inc"}, "expect_ok": True, "expect_data": {"n": 1}}
                        ],
                    },
                    {
                        "name": "s2",
                        "steps": [
                            {"request": {"op": "inc"}, "expect_ok": True, "expect_data": {"n": 1}}
                        ],
                    },
                ],
            }
        },
    )
    ws = tmp_path / "ws"
    _write_pkg(
        ws,
        "class S:\n"
        "    def __init__(self):\n        self.n = 0\n"
        "    def handle(self, req):\n"
        "        print('STRAY STDOUT NOISE')\n"
        "        self.n += 1\n"
        "        return {'ok': True, 'data': {'n': self.n}}\n"
        "def create_system():\n    return S()\n",
    )
    gate = PythonSubprocessGate()
    cfg = {"package_name": "app", "target": "app:create_system", "scenarios_dir": "scenarios"}
    assert gate.evaluate(snap, ws, "task_01", cfg).passed is True

    # Bool True must NOT equal int 1, extra dict key must fail.
    bad_ws = tmp_path / "bad_ws"
    _write_pkg(
        bad_ws,
        "class S:\n"
        "    def handle(self, req):\n"
        "        return {'ok': True, 'data': {'n': True}}\n"
        "def create_system():\n    return S()\n",
    )
    bad_res = gate.evaluate(snap, bad_ws, "task_01", cfg)
    assert not bad_res.passed
    assert all(f.kind == "step_mismatch" and f.step_index == 0 for f in bad_res.failures)


def test_gate_regression_attribution_and_empty_active_set_fails(tmp_path: Path) -> None:
    snap = _make_snapshot(
        tmp_path / "snap",
        {
            "task_01": {
                "schema_version": "1",
                "task_id": "task_01",
                "scenarios": [
                    {
                        "name": "old_ok",
                        "steps": [
                            {"request": {"op": "old"}, "expect_ok": True, "expect_data": {"v": 1}}
                        ],
                    }
                ],
            },
            "task_02": {
                "schema_version": "1",
                "task_id": "task_02",
                "scenarios": [
                    {
                        "name": "new_ok",
                        "steps": [
                            {"request": {"op": "new"}, "expect_ok": True, "expect_data": {"v": 2}}
                        ],
                    }
                ],
            },
        },
    )
    ws = tmp_path / "ws"
    _write_pkg(
        ws,
        "class S:\n"
        "    def handle(self, req):\n"
        "        if req['op'] == 'new':\n            return {'ok': True, 'data': {'v': 2}}\n"
        "        return {'ok': True, 'data': {'v': 999}}\n"
        "def create_system():\n    return S()\n",
    )
    gate = PythonSubprocessGate()
    cfg = {"package_name": "app", "target": "app:create_system", "scenarios_dir": "scenarios"}
    res = gate.evaluate(snap, ws, "task_02", cfg)
    assert not res.passed
    assert res.failures[0].task_id == "task_01"

    empty_snap = _make_snapshot(tmp_path / "empty_snap", {})
    empty_res = gate.evaluate(empty_snap, ws, "task_01", cfg)
    assert not empty_res.passed
    assert empty_res.active_total == 0


def test_gate_opt_in_hook_env_scrub_timeout_crash_and_traceback_scrub(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TEST_SECRET_API_KEY", "top-secret-value")
    hook_code = (
        "def audit(system, ctx):\n"
        "    if ctx.hook_args.get('mode') == 'raise':\n"
        "        raise RuntimeError('hook exploded')\n"
        "    if ctx.hook_args.get('mode') == 'violate':\n"
        "        return [{'msg': 'bad state'}]\n"
        "    return []\n"
    )
    snap = _make_snapshot(
        tmp_path / "snap",
        {
            "task_01": {
                "schema_version": "1",
                "task_id": "task_01",
                "scenarios": [
                    {
                        "name": "hook_skipped",
                        "run_hook": False,
                        "hook_args": {"mode": "raise"},
                        "steps": [{"request": {"op": "ping"}, "expect_ok": True}],
                    },
                    {
                        "name": "hook_raise",
                        "run_hook": True,
                        "hook_args": {"mode": "raise"},
                        "steps": [{"request": {"op": "ping"}, "expect_ok": True}],
                    },
                    {
                        "name": "hook_violate",
                        "run_hook": True,
                        "hook_args": {"mode": "violate"},
                        "steps": [{"request": {"op": "ping"}, "expect_ok": True}],
                    },
                ],
            }
        },
        hook_code=hook_code,
    )
    ws = tmp_path / "ws"
    _write_pkg(
        ws,
        "import os\n"
        "class S:\n"
        "    def handle(self, req):\n"
        "        assert 'TEST_SECRET_API_KEY' not in os.environ\n"
        "        return {'ok': True, 'data': {}}\n"
        "def create_system():\n    return S()\n",
    )
    gate = PythonSubprocessGate()
    cfg = {
        "package_name": "app",
        "target": "app:create_system",
        "scenarios_dir": "scenarios",
        "invariant_hook": "hooks.py:audit",
        "timeout_seconds": 10,
    }
    res = gate.evaluate(snap, ws, "task_01", cfg)
    assert not res.passed
    assert "task_01:hook_skipped" in res.passed_ids
    assert all(f.kind == "invariant" and f.step_index is None for f in res.failures)
    assert {f.scenario for f in res.failures} == {"hook_raise", "hook_violate"}

    # Forced traceback scrub check.
    scrubber = PathScrubber(workspace_root=ws, snapshot_root=snap, runs_root=tmp_path)
    for failure in res.failures:
        scrubbed = scrubber.scrub(failure.actual)
        assert str(tmp_path) not in scrubbed
        assert _GENERIC_LOCAL_PATH_RE.search(scrubbed) is None

    # Crash (sys.exit) and timeout.
    crash_ws = tmp_path / "crash_ws"
    _write_pkg(crash_ws, "import sys\ndef create_system():\n    sys.exit(2)\n")
    crash_res = gate.evaluate(snap, crash_ws, "task_01", cfg)
    assert not crash_res.passed
    assert all(f.kind == "crash" and f.step_index is None for f in crash_res.failures)

    timeout_ws = tmp_path / "timeout_ws"
    _write_pkg(timeout_ws, "import time\ndef create_system():\n    time.sleep(5)\n")
    timeout_res = gate.evaluate(snap, timeout_ws, "task_01", {**cfg, "timeout_seconds": 1})
    assert not timeout_res.passed
    assert all(f.kind == "timeout" and f.step_index is None for f in timeout_res.failures)


def test_gate_isolated_from_workspace_stdlib_shadowing(tmp_path: Path) -> None:
    gate = PythonSubprocessGate()
    snap = _make_snapshot(
        tmp_path,
        {
            "task_01": {
                "schema_version": "1",
                "task_id": "task_01",
                "scenarios": [
                    {
                        "name": "ok",
                        "steps": [{"request": {"op": "ping"}, "expect_ok": True}],
                    }
                ],
            }
        },
    )
    ws = tmp_path / "shadow_gate_ws"
    _write_pkg(
        ws,
        "class App:\n    def handle(self, req):\n        return {'ok': True, 'data': {}}\n"
        "def create_system():\n    return App()\n",
    )
    (ws / "json.py").write_text("raise RuntimeError('stdlib json shadowed')\n", encoding="utf-8")
    res = gate.evaluate(
        snap,
        ws,
        "task_01",
        {
            "type": "python_subprocess",
            "package_name": "app",
            "target": "app:create_system",
            "scenarios_dir": "scenarios",
            "timeout_seconds": 10,
        },
    )
    assert res.passed is True, res.failures


def test_gate_hook_writes_no_bytecode_inside_snapshot(tmp_path: Path) -> None:
    gate = PythonSubprocessGate()
    snap = _make_snapshot(
        tmp_path / "snap",
        {
            "task_01": {
                "schema_version": "1",
                "task_id": "task_01",
                "scenarios": [
                    {
                        "name": "hook_clean",
                        "run_hook": True,
                        "steps": [{"request": {"op": "ping"}, "expect_ok": True}],
                    }
                ],
            }
        },
        hook_code="def audit(system, ctx):\n    return []\n",
    )
    ws = tmp_path / "ws"
    _write_pkg(
        ws,
        "class App:\n    def handle(self, req):\n        return {'ok': True, 'data': {}}\n"
        "def create_system():\n    return App()\n",
    )
    res = gate.evaluate(
        snap,
        ws,
        "task_01",
        {
            "type": "python_subprocess",
            "package_name": "app",
            "target": "app:create_system",
            "scenarios_dir": "scenarios",
            "timeout_seconds": 10,
            "invariant_hook": "hooks.py:audit",
        },
    )
    assert res.passed is True, res.failures
    assert not list(snap.rglob("__pycache__"))
    assert not list(snap.rglob("*.pyc"))
    assert not list(ws.rglob("__pycache__"))
    assert not list(ws.rglob("*.pyc"))


@pytest.mark.parametrize("solved", [True, False])
def test_fake_kit_gate_results_are_internally_consistent(solved: bool, tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    (ws / "app").mkdir(parents=True)
    (ws / "app" / "__init__.py").write_text("legacy_ping" if solved else "", encoding="utf-8")
    res = FakeGate().evaluate(tmp_path, ws, "task_01", {})
    assert res.passed is solved
    assert res.passed == (not res.failures)
    assert res.active_passed == len(res.passed_ids)
    assert res.active_total - res.active_passed == len(res.failed_ids)
    assert set(res.passed_ids).isdisjoint(res.failed_ids)
