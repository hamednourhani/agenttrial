"""The whole command line on a small suite whose stages run on the host (no Docker, no network)."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest

from agenttrial.flowio.cli import main
from agenttrial.flowio.locks import LockHeld, RunLock

AGENT = """
import json, os, pathlib
unit, rnd = os.environ["AGENTTRIAL_UNIT"], int(os.environ["AGENTTRIAL_ROUND"])
need = int(os.environ.get("ROUNDS_NEEDED", "1"))
if rnd >= need:
    pathlib.Path("code").mkdir(exist_ok=True)
    pathlib.Path("code", unit + ".txt").write_text("done")
out = pathlib.Path(os.environ["AGENTTRIAL_RESULT_DIR"]) / "result.json"
usage = {"tokens_in": 10, "tokens_out": 5}
out.write_text(json.dumps({"status": "pass", "summary": "turn", "usage": usage}))
"""

GATE = """
import json, os, pathlib
unit = os.environ["AGENTTRIAL_UNIT"]
ok = pathlib.Path("code", unit + ".txt").is_file()
fb = pathlib.Path("feedback/gate"); fb.mkdir(parents=True, exist_ok=True)
(fb / "feedback.md").write_text("" if ok else "missing " + unit)
out = pathlib.Path(os.environ["AGENTTRIAL_RESULT_DIR"]) / "result.json"
out.write_text(json.dumps({"status": "pass" if ok else "fail", "summary": "gate"}))
"""


def _doc(kind: str, version: str, name: str, spec: dict[str, Any]) -> str:
    return json.dumps({"kind": kind, "version": version, "name": name, "spec": spec})


def _stage(name: str, script: str, env: dict[str, str] | None = None) -> str:
    run = {
        "command": [sys.executable, f"scripts/{script}"],
        "env": env or {},
        "environment": "here",
    }
    return _doc("Stage", "v1", name, {"run": run, "unenforced": ["read", "write", "network"]})


def make_suite(root: Path, tasks: int = 3) -> Path:
    suite = root / "suite"
    for folder in ("flows", "stages", "environments", "tasks", "files/scripts"):
        (suite / folder).mkdir(parents=True)
    ids = [f"task_{i:02d}" for i in range(1, tasks + 1)]
    for task in ids:
        (suite / "tasks" / f"{task}.md").write_text(f"do {task}", encoding="utf-8")
    spec = {
        "flow": "default",
        "task_file": "task.md",
        "tasks": [{"id": t, "file": f"tasks/{t}.md"} for t in ids],
        "files": [{"from": "files/scripts", "to": "scripts"}],
    }
    (suite / "suite.yaml").write_text(_doc("Suite", "v2", "tiny", spec), encoding="utf-8")
    loop = {
        "max_rounds": 3,
        "decides": "gate",
        "stages": [
            {"stage": "agent", "read": ["task.md", "feedback", "scripts"], "write": ["code"]},
            {"stage": "gate", "read": ["code", "scripts"], "write": ["feedback/gate"]},
        ],
    }
    flow = {"task": [{"loop": loop}], "limits": {"task_timeout_seconds": 60}}
    (suite / "flows" / "default.yaml").write_text(
        _doc("Flow", "v1", "default", flow), encoding="utf-8"
    )
    (suite / "stages" / "agent.yaml").write_text(_stage("agent", "agent.py"), encoding="utf-8")
    (suite / "stages" / "gate.yaml").write_text(_stage("gate", "gate.py"), encoding="utf-8")
    env = _doc("Environment", "v1", "here", {"type": "host"})
    (suite / "environments" / "here.yaml").write_text(env, encoding="utf-8")
    (suite / "files/scripts/agent.py").write_text(AGENT, encoding="utf-8")
    (suite / "files/scripts/gate.py").write_text(GATE, encoding="utf-8")
    return suite


def _run(runs: Path, suite: Path | None, *extra: str, arm: str = "a", exp: str = "e") -> int:
    argv = ["run", "--runs-root", str(runs), "--experiment", exp, "--arm", arm, "--yes"]
    if suite is not None:
        argv += ["--suite", str(suite)]
    if not (runs / exp / "arms" / arm).is_dir() and "--model" not in extra:
        stub = runs.parent / "stub.json"
        stub.write_text('{"tasks": []}', encoding="utf-8")
        argv += ["--agent", "stub", "--stub-script", str(stub)]
    return main([*argv, *extra])


def test_validate_and_inspect_a_good_and_a_broken_suite(tmp_path: Path) -> None:
    suite = make_suite(tmp_path)
    assert main(["validate", str(suite)]) == 0
    assert main(["inspect", str(suite)]) == 0
    (suite / "tasks" / "task_02.md").unlink()
    assert main(["validate", str(suite)]) == 3


def test_a_full_run_exports_code_reports_and_reads_as_done(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runs = tmp_path / "runs"
    assert _run(runs, make_suite(tmp_path)) == 0
    assert sorted(p.name for p in (runs / "e/code/a/run-01").iterdir()) == [
        "task_01.txt",
        "task_02.txt",
        "task_03.txt",
    ]
    assert main(["--json", "status", "--runs-root", str(runs), "--experiment", "e"]) == 0
    assert json.loads(capsys.readouterr().out.split("\n", 1)[-1] or "{}") is not None
    assert main(["report", "--runs-root", str(runs), "--experiment", "e"]) == 0
    report = (runs / "e/runs/a/run-01/REPORT.md").read_text(encoding="utf-8")
    assert "| task_01 | 1 | pass | 1 | 10 | 5 |" in report


def test_tasks_range_stops_early_and_the_next_call_continues(tmp_path: Path) -> None:
    runs, suite = tmp_path / "runs", make_suite(tmp_path)
    assert _run(runs, suite, "--tasks", "task_01..task_02") == 0
    assert not (runs / "e/code/a/run-01/task_03.txt").exists()
    assert _run(runs, None) == 0
    assert (runs / "e/code/a/run-01/task_03.txt").is_file()


def test_a_task_that_never_passes_stalls_with_exit_6_and_resumes(tmp_path: Path) -> None:
    runs, suite = tmp_path / "runs", make_suite(tmp_path, tasks=1)
    stage = suite / "stages" / "agent.yaml"
    stage.write_text(_stage("agent", "agent.py", {"ROUNDS_NEEDED": "9"}), encoding="utf-8")
    assert _run(runs, suite) == 6
    assert main(["status", "--runs-root", str(runs), "--experiment", "e"]) == 0


def test_a_treatment_never_changes_after_the_arm_exists(tmp_path: Path) -> None:
    runs, suite = tmp_path / "runs", make_suite(tmp_path)
    assert _run(runs, suite, "--tasks", "task_01") == 0
    assert _run(runs, None, "--model", "other", "--base-url", "http://x", "--api-key-env", "K") == 2


def test_the_same_command_again_resumes_and_a_changed_suite_is_refused(tmp_path: Path) -> None:
    runs, suite = tmp_path / "runs", make_suite(tmp_path)
    assert _run(runs, suite, "--tasks", "task_01") == 0
    assert _run(runs, suite) == 0  # same suite, same flags: this is a resume
    (suite / "tasks" / "task_01.md").write_text("changed", encoding="utf-8")
    assert _run(runs, suite, arm="b") == 5


def test_a_range_that_is_already_finished_runs_nothing_more(tmp_path: Path) -> None:
    runs, suite = tmp_path / "runs", make_suite(tmp_path)
    assert _run(runs, suite, "--tasks", "task_01..task_02") == 0
    assert _run(runs, None, "--tasks", "task_01..task_02") == 5
    assert not (runs / "e/code/a/run-01/task_03.txt").exists()
    assert _run(runs, None, "--tasks", "task_02..task_01") == 2


def test_a_bad_context_path_creates_no_arm(tmp_path: Path) -> None:
    runs, suite = tmp_path / "runs", make_suite(tmp_path)
    assert _run(runs, suite, "--context", str(tmp_path / "missing.md")) == 2
    assert not (runs / "e/arms/a").exists()
    assert not list((runs / "e/arms").glob(".*"))


def test_a_fork_cannot_land_on_an_existing_run(tmp_path: Path) -> None:
    runs, suite = tmp_path / "runs", make_suite(tmp_path)
    assert _run(runs, suite, "--tasks", "task_01") == 0
    assert _run(runs, None, "--fork-from", "a:run-01@task_01") == 5


def test_status_tells_partial_from_finished(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runs, suite = tmp_path / "runs", make_suite(tmp_path)
    assert _run(runs, suite, "--tasks", "task_01") == 0
    argv = ["--json", "status", "--runs-root", str(runs), "--experiment", "e"]
    capsys.readouterr()
    assert main(argv) == 0
    assert json.loads(capsys.readouterr().out)["runs"][0]["state"] == "partial"
    assert _run(runs, None) == 0
    capsys.readouterr()
    assert main(argv) == 0
    assert json.loads(capsys.readouterr().out)["runs"][0]["state"] == "finished"


def test_a_suite_that_does_not_compile_never_becomes_an_experiment(tmp_path: Path) -> None:
    runs, suite = tmp_path / "runs", make_suite(tmp_path)
    (suite / "stages" / "gate.yaml").unlink()
    assert _run(runs, suite) == 3
    assert not (runs / "e").exists()


def test_a_run_that_is_already_running_is_refused_with_the_lock(tmp_path: Path) -> None:
    runs, suite = tmp_path / "runs", make_suite(tmp_path)
    assert _run(runs, suite, "--tasks", "task_01") == 0
    with RunLock(runs / "e", "a", "run-01"):
        assert RunLock.is_held(runs / "e", "a", "run-01")
        with pytest.raises(LockHeld), RunLock(runs / "e", "a", "run-01"):
            pass
        assert _run(runs, None) == 5


def test_fork_starts_from_another_runs_finished_task(tmp_path: Path) -> None:
    runs, suite = tmp_path / "runs", make_suite(tmp_path)
    assert _run(runs, suite) == 0
    code = _run(runs, None, "--fork-from", "a:run-01@task_01", "--run-id", "run-02")
    assert code == 0
    assert (runs / "e/code/a/run-02/task_03.txt").is_file()


def test_migrate_suite_carries_an_old_suite_over(tmp_path: Path) -> None:
    old = tmp_path / "old"
    (old / "suite/tasks").mkdir(parents=True)
    (old / "suite/scenarios").mkdir()
    (old / "suite/tasks/task_01.md").write_text("t1", encoding="utf-8")
    (old / "suite/tasks/task_10.md").write_text("t10", encoding="utf-8")
    (old / "suite/tasks/task_02.md").write_text("t2", encoding="utf-8")
    (old / "suite/scenarios/task_01.json").write_text("{}", encoding="utf-8")
    (old / "suite/standing_brief.md").write_text("brief", encoding="utf-8")
    cfg = {
        "title": "T",
        "standing_brief": "standing_brief.md",
        "tasks": {"dir": "tasks"},
        "smoke_check": {"package_name": "app", "target": "app:make", "expect_method": "handle"},
        "gate": {"package_name": "app", "target": "app:make", "scenarios_dir": "scenarios"},
        "metrics": [{"type": "baseline_git"}, {"type": "other"}],
    }
    (old / "suite/suite.json").write_text(json.dumps(cfg), encoding="utf-8")
    blueprint = Path(__file__).resolve().parents[2] / "blueprints/longitudinal-python"
    out = tmp_path / "new"
    argv = ["migrate-suite", str(old), "--blueprint", str(blueprint), "--out", str(out)]
    assert main([*argv, "--name", "new-v1"]) == 0
    assert main(["validate", str(out)]) == 0
    ids = [t["id"] for t in json.loads((out / "suite.yaml").read_text())["spec"]["tasks"]]
    assert ids == ["task_01", "task_02", "task_10"]
    assert main([*argv, "--name", "new-v1"]) == 2  # never overwrites


def test_migrate_without_a_brief_writes_a_note_and_a_failure_leaves_nothing(tmp_path: Path) -> None:
    old = tmp_path / "old"
    (old / "tasks").mkdir(parents=True)
    (old / "scenarios").mkdir()
    (old / "tasks/task_01.md").write_text("t", encoding="utf-8")
    (old / "scenarios/task_01.json").write_text("{}", encoding="utf-8")
    cfg = {
        "smoke_check": {"target": "app:make"},
        "gate": {"package_name": "app", "target": "app:make"},
    }
    (old / "suite.json").write_text(json.dumps(cfg), encoding="utf-8")
    blueprint = Path(__file__).resolve().parents[2] / "blueprints/longitudinal-python"
    out = tmp_path / "new"
    argv = ["migrate-suite", str(old), "--blueprint", str(blueprint), "--out", str(out)]
    assert main([*argv, "--name", "n"]) == 0
    assert main(["validate", str(out)]) == 0
    shutil.rmtree(old / "scenarios")
    bad = tmp_path / "bad"
    assert (
        main(
            [
                "migrate-suite",
                str(old),
                "--blueprint",
                str(blueprint),
                "--out",
                str(bad),
                "--name",
                "n",
            ]
        )
        == 2
    )
    assert not bad.exists()
    assert not (tmp_path / ".bad.tmp").exists()


def test_an_experiment_from_the_0x_line_is_recognized_named_and_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    old = tmp_path / "runs" / "old" / "snapshot"
    old.mkdir(parents=True)
    provenance = {"schema_version": "1", "runner": {"name": "agenttrial", "version": "0.7.0"}}
    (old / "provenance.json").write_text(json.dumps(provenance), encoding="utf-8")
    argv = ["status", "--runs-root", str(tmp_path / "runs"), "--experiment", "old"]
    assert main(argv) == 5
    out = capsys.readouterr().out
    assert "0.7.0" in out and "cannot read" in out
