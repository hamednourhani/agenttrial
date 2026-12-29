"""The blueprint's tool that carries a 0.x suite over (it is a script, not part of the runner)."""

from __future__ import annotations

import importlib.util
import json
import shutil
from pathlib import Path

from agenttrial.flowio.cli import main as cli_main

TOOL = (
    Path(__file__).resolve().parents[2]
    / "blueprints/longitudinal-python/tools/migrate_0x_suite.py"
)
_spec = importlib.util.spec_from_file_location("migrate_0x_suite", TOOL)
assert _spec is not None and _spec.loader is not None
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)
migrate = _module.main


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
    out = tmp_path / "new"
    argv = [str(old), "--out", str(out)]
    assert migrate([*argv, "--name", "new-v1"]) == 0
    assert cli_main(["validate", str(out)]) == 0
    ids = [t["id"] for t in json.loads((out / "suite.yaml").read_text())["spec"]["tasks"]]
    assert ids == ["task_01", "task_02", "task_10"]
    assert migrate([*argv, "--name", "new-v1"]) == 2  # never overwrites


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
    out = tmp_path / "new"
    argv = [str(old), "--out", str(out)]
    assert migrate([*argv, "--name", "n"]) == 0
    assert cli_main(["validate", str(out)]) == 0
    shutil.rmtree(old / "scenarios")
    bad = tmp_path / "bad"
    assert migrate([str(old), "--out", str(bad), "--name", "n"]) == 2
    assert not bad.exists()
    assert not (tmp_path / ".bad.tmp").exists()
