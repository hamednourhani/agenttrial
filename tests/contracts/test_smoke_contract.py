"""SmokeCheck contract tests for PythonCallableSmokeCheck and a stub adapter."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from agenttrial.adapters import PythonCallableSmokeCheck
from agenttrial.contracts import SmokeCheck, SmokeResult
from agenttrial.core import PathScrubber

_GENERIC_LOCAL_PATH_RE = re.compile(r"/(?:home|Users)/[A-Za-z0-9._-]+")


class _StubSmoke:
    def check(self, workspace_path: Path, config: Any) -> SmokeResult:
        _ = config
        ok = (workspace_path / "app" / "__init__.py").is_file()
        return SmokeResult(
            passed=ok,
            kind="ok" if ok else "boot_runtime",
            summary="" if ok else "missing app",
            wall_time_ms=1,
        )


def _write_pkg(ws: Path, body: str) -> None:
    pkg = ws / "app"
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "__init__.py").write_text(body, encoding="utf-8")


@pytest.mark.parametrize("smoke", [PythonCallableSmokeCheck(), _StubSmoke()])
def test_smoke_contract_passing_workspace(smoke: SmokeCheck, tmp_path: Path) -> None:
    _write_pkg(
        tmp_path,
        "class S:\n    def handle(self, req):\n        return {'ok': True, 'data': {}}\n"
        "def create_system():\n    return S()\n",
    )
    cfg = {
        "package_name": "app",
        "target": "app:create_system",
        "expect_method": "handle",
        "timeout_seconds": 10,
    }
    res = smoke.check(tmp_path, cfg)
    assert res.passed is True
    assert res.kind == "ok"


def test_python_callable_error_kinds_stray_print_and_env_scrub(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    smoke = PythonCallableSmokeCheck()
    base_cfg = {
        "package_name": "app",
        "target": "app:create_system",
        "expect_method": "handle",
        "timeout_seconds": 10,
    }

    # Stray print() must not break verdict parsing.
    print_ws = tmp_path / "print_ws"
    _write_pkg(
        print_ws,
        "print('NOISE ON STDOUT')\n"
        "class S:\n    def handle(self, req):\n        return {'ok': True}\n"
        "def create_system():\n    print('MORE NOISE')\n    return S()\n",
    )
    assert smoke.check(print_ws, base_cfg).passed is True

    # API-key env isolation.
    monkeypatch.setenv("TEST_SECRET_API_KEY", "should-never-leak")
    env_ws = tmp_path / "env_ws"
    _write_pkg(
        env_ws,
        "import os\n"
        "def create_system():\n"
        "    assert 'TEST_SECRET_API_KEY' not in os.environ, 'secret env leaked!'\n"
        "    class S:\n"
        "        def handle(self, req):\n"
        "            return {'ok': True}\n"
        "    return S()\n",
    )
    assert smoke.check(env_ws, base_cfg).passed is True

    # Syntax failure.
    syn_ws = tmp_path / "syn_ws"
    _write_pkg(syn_ws, "def broken(:\n")
    syn_res = smoke.check(syn_ws, base_cfg)
    assert not syn_res.passed
    assert syn_res.kind == "boot_syntax"

    # Missing method.
    mm_ws = tmp_path / "mm_ws"
    _write_pkg(mm_ws, "def create_system():\n    return object()\n")
    mm_res = smoke.check(mm_ws, base_cfg)
    assert not mm_res.passed
    assert mm_res.kind == "missing_method"

    # Timeout.
    to_ws = tmp_path / "to_ws"
    _write_pkg(to_ws, "import time\ndef create_system():\n    time.sleep(5)\n")
    to_res = smoke.check(to_ws, {**base_cfg, "timeout_seconds": 1})
    assert not to_res.passed
    assert to_res.kind == "timeout"

    # Forced traceback scrubbed cleanly by PathScrubber.
    tb_ws = tmp_path / "tb_ws"
    _write_pkg(tb_ws, "def create_system():\n    raise RuntimeError('boom')\n")
    tb_res = smoke.check(tb_ws, base_cfg)
    assert not tb_res.passed
    assert tb_res.kind == "boot_runtime"
    scrubbed = PathScrubber(workspace_root=tb_ws, runs_root=tmp_path).scrub(tb_res.summary)
    assert str(tb_ws) not in scrubbed
    assert _GENERIC_LOCAL_PATH_RE.search(scrubbed) is None


def test_smoke_isolated_from_workspace_stdlib_shadowing(tmp_path: Path) -> None:
    smoke = PythonCallableSmokeCheck()
    ws = tmp_path / "shadow_ws"
    _write_pkg(
        ws,
        "class App:\n    def handle(self, req):\n        return {'ok': True, 'data': {}}\n"
        "def create_system():\n    return App()\n",
    )
    (ws / "json.py").write_text("raise RuntimeError('stdlib json shadowed')\n", encoding="utf-8")
    res = smoke.check(
        ws,
        {
            "type": "python_callable",
            "package_name": "app",
            "target": "app:create_system",
            "expect_method": "handle",
            "timeout_seconds": 10,
        },
    )
    assert res.passed is True, res
