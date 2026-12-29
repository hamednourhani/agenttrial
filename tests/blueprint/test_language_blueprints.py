"""The TypeScript, Go and Java blueprints: one shared checks program, no Docker needed here.

`check.py` is the same file in every language blueprint (a test keeps them identical). It is run
as an image runs it, on a temporary workspace, with a small Python stand-in for the program under
test, so the build, the JSON-lines conversation and the strict comparison are covered offline.
The toolchains themselves are proven by the container runs in docs/proof-runs.md.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from agenttrial.flowio.cli import main

ROOT = Path(__file__).resolve().parents[2]
LANGS = ("typescript", "go", "java")
EXAMPLE = ROOT / "examples/minimal-go"

GOOD_PROGRAM = """
import json, sys
items = {}
for line in sys.stdin:
    req = json.loads(line)
    op = req.get("op")
    if op == "ping":
        out = {"ok": True, "data": {"status": "ok"}}
    elif op == "legacy_ping":
        out = {"ok": True, "data": {"pong": True}}
    elif op == "create_item":
        items[req["id"]] = 0
        out = {"ok": True, "data": {"id": req["id"], "qty": 0}}
    elif op == "get_item" and req["id"] in items:
        out = {"ok": True, "data": {"id": req["id"], "qty": items[req["id"]]}}
    elif op == "get_item":
        out = {"ok": False, "error": {"code": "NOT_FOUND", "message": "x"}}
    else:
        out = {"ok": False, "error": {"code": "UNKNOWN_OP", "message": "x"}}
    print(json.dumps(out), flush=True)
"""


def _check(tmp: Path, mode: str, program: str, **env: str) -> tuple[dict, str]:
    ws = tmp / "ws"
    (ws / "code").mkdir(parents=True)
    (ws / "code" / "prog.py").write_text(program, encoding="utf-8")
    shutil.copytree(EXAMPLE / "files/checks", ws / "checks")
    result = tmp / "result"
    full = {
        **os.environ,
        "AGENTTRIAL_WORKSPACE": str(ws),
        "AGENTTRIAL_RESULT_DIR": str(result),
        "AGENTTRIAL_UNIT": "task_01",
        "RUN_COMMAND": f"{sys.executable} prog.py",
        "TIMEOUT_SECONDS": "30",
        "STEP_TIMEOUT_SECONDS": "5",
        **env,
    }
    program_path = ROOT / "blueprints/longitudinal-go/programs/check.py"
    proc = subprocess.run(
        [sys.executable, str(program_path), mode], env=full, capture_output=True, check=False
    )
    assert proc.returncode == 0, proc.stderr.decode()
    name = "gate" if mode == "gate" else "smoke"
    feedback = (ws / "feedback" / name / "feedback.md").read_text(encoding="utf-8")
    return json.loads((result / "result.json").read_text(encoding="utf-8")), feedback


def test_the_gate_passes_a_program_that_answers_every_scenario(tmp_path: Path) -> None:
    result, feedback = _check(tmp_path, "gate", GOOD_PROGRAM)
    assert result["status"] == "pass" and result["summary"] == "3/3 active scenarios pass"
    assert feedback == ""


def test_the_gate_fails_a_wrong_answer_with_capped_feedback(tmp_path: Path) -> None:
    wrong = GOOD_PROGRAM.replace('"status": "ok"', '"status": "fine"')
    result, feedback = _check(tmp_path, "gate", wrong)
    assert result["status"] == "fail" and result["details"]["failed_ids"] == [
        "task_01:ping_returns_ok"
    ]
    assert "[step_mismatch] task_01:ping_returns_ok" in feedback


def test_types_are_compared_strictly(tmp_path: Path) -> None:
    floaty = GOOD_PROGRAM.replace('"qty": 0}}', '"qty": 0.0}}')
    result, _ = _check(tmp_path, "gate", floaty)
    assert result["status"] == "fail"
    assert "task_01:create_and_fetch_item" in result["details"]["failed_ids"]


def test_a_failed_build_fails_every_scenario_and_the_smoke_check(tmp_path: Path) -> None:
    result, feedback = _check(
        tmp_path / "g", "gate", GOOD_PROGRAM, BUILD_COMMAND="echo bad >&2; exit 3"
    )
    assert result["status"] == "fail" and result["details"]["failure_kinds"] == ["boot_syntax"]
    assert "build failed (exit 3)" in feedback
    smoke, text = _check(tmp_path / "s", "smoke", GOOD_PROGRAM, BUILD_COMMAND="exit 1")
    assert smoke["status"] == "fail" and "Smoke check failed (boot_syntax)" in text
    ok, _ = _check(tmp_path / "o", "smoke", GOOD_PROGRAM, BUILD_COMMAND="true")
    assert ok["status"] == "pass"


def test_a_program_that_never_answers_times_out(tmp_path: Path) -> None:
    result, _ = _check(tmp_path, "gate", "import time\ntime.sleep(30)\n", STEP_TIMEOUT_SECONDS="1")
    assert result["details"]["failure_kinds"] == ["timeout"]


@pytest.mark.parametrize("name", ["check.py", "metrics.py"])
def test_the_checks_programs_are_identical_in_every_language(name: str) -> None:
    texts = {
        lang: (ROOT / f"blueprints/longitudinal-{lang}/programs/{name}").read_bytes()
        for lang in LANGS
    }
    assert len(set(texts.values())) == 1, f"{name} differs between the language blueprints"


@pytest.mark.parametrize("lang", LANGS)
def test_each_example_suite_is_its_blueprint_plus_data_and_validates(lang: str) -> None:
    blueprint, example = ROOT / f"blueprints/longitudinal-{lang}", ROOT / f"examples/minimal-{lang}"
    for folder in ("flows", "stages", "environments"):
        for path in sorted((blueprint / folder).glob("*.yaml")):
            assert (example / folder / path.name).read_bytes() == path.read_bytes(), path
    assert (blueprint / "images/checks/Dockerfile").is_file()
    tag = (blueprint / "images/checks/tag").read_text(encoding="utf-8").strip()
    assert tag == f"agenttrial-stage-{lang}-checks:dev"
    assert main(["validate", str(example)]) == 0
    assert main(["validate", str(example), "--arm", "stub"]) == 0
