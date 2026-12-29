"""Helpers for the command-line tests: a tiny suite, the blueprint it runs on, build and run."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from agenttrial.flowio.cli import main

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


def doc(kind: str, version: str, name: str, spec: dict[str, Any]) -> str:
    return json.dumps({"kind": kind, "version": version, "name": name, "spec": spec})


def stage(name: str, script: str, env: dict[str, str] | None = None) -> str:
    run = {"command": [sys.executable, f"scripts/{script}"], "env": env or {}}
    spec = {"run": run, "environment": "here", "unenforced": ["read", "write"]}
    return doc("Stage", "v1", name, spec)


def make_suite(root: Path, tasks: int = 3) -> tuple[Path, Path]:
    """A suite folder (content only) and the blueprint folder it runs on. Host stages, no Docker."""
    suite, blueprint = root / "suite", root / "blueprint"
    for folder in ("tasks", "files/scripts", "flows", "stages", "environments"):
        (suite if folder in ("tasks", "files/scripts") else blueprint).joinpath(folder).mkdir(
            parents=True
        )
    ids = [f"task_{i:02d}" for i in range(1, tasks + 1)]
    for task in ids:
        (suite / "tasks" / f"{task}.md").write_text(f"do {task}", encoding="utf-8")
    spec = {
        "blueprint": "tiny-blueprint",
        "tasks": [{"id": t, "file": f"tasks/{t}.md"} for t in ids],
        "files": [{"from": "files/scripts", "to": "scripts"}],
    }
    (suite / "suite.yaml").write_text(doc("Suite", "v2", "tiny", spec), encoding="utf-8")
    needs = {"scripts": "the programs the stages run"}
    bp = {"flow": "default", "task_file": "task.md", "needs": needs}
    (blueprint / "blueprint.yaml").write_text(
        doc("Blueprint", "v1", "tiny-blueprint", bp), encoding="utf-8"
    )
    loop = {
        "max_rounds": 3,
        "decides": "gate",
        "stages": [
            {"stage": "agent", "read": ["task.md", "feedback", "scripts"], "write": ["code"]},
            {"stage": "gate", "read": ["code", "scripts"], "write": ["feedback/gate"]},
        ],
    }
    flow = {"task": [{"loop": loop}], "limits": {"task_timeout_seconds": 60}}
    (blueprint / "flows" / "default.yaml").write_text(
        doc("Flow", "v1", "default", flow), encoding="utf-8"
    )
    (blueprint / "stages" / "agent.yaml").write_text(stage("agent", "agent.py"), encoding="utf-8")
    (blueprint / "stages" / "gate.yaml").write_text(stage("gate", "gate.py"), encoding="utf-8")
    env = doc("Environment", "v1", "here", {"type": "host"})
    (blueprint / "environments" / "here.yaml").write_text(env, encoding="utf-8")
    (suite / "files/scripts/agent.py").write_text(AGENT, encoding="utf-8")
    (suite / "files/scripts/gate.py").write_text(GATE, encoding="utf-8")
    return suite, blueprint


def treatment_folder(folder: Path, arm: str, note: str = "") -> Path:
    """A treatment folder of its own: the arm is data that lives outside the suite."""
    folder.mkdir(parents=True, exist_ok=True)
    spec = {"description": note or arm}
    (folder / "treatment.yaml").write_text(doc("Treatment", "v6", arm, spec), encoding="utf-8")
    return folder


def build(runs: Path, suite: Path, blueprint: Path, *extra: str, exp: str = "e") -> int:
    """Build the experiment once (suite + blueprint). Arms are made by `run`."""
    argv = ["build", "--runs-root", str(runs), "--experiment", exp]
    argv += ["--suite", str(suite), "--blueprint", str(blueprint)]
    return main([*argv, *extra])


def run(
    runs: Path,
    *extra: str,
    arm: str = "a",
    exp: str = "e",
    treatment: Path | str | None = "default",
) -> int:
    """Run an arm. Its folder is given the first time (a default one is made when asked)."""
    argv = ["run", "--runs-root", str(runs), "--experiment", exp, "--arm", arm, "--yes"]
    if treatment == "default":
        folder = runs.parent / f"treat-{arm}"
        treatment = folder if folder.is_dir() else treatment_folder(folder, arm)
    if treatment is not None:
        argv += ["--treatment", str(treatment)]
    return main([*argv, *extra])


def built(tmp_path: Path, tasks: int = 3) -> tuple[Path, Path, Path]:
    """Build experiment `e`; return (runs, suite, blueprint). No arm exists yet."""
    suite, blueprint = make_suite(tmp_path, tasks)
    runs = tmp_path / "runs"
    assert build(runs, suite, blueprint) == 0
    return runs, suite, blueprint
