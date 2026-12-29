"""Turn a 0.7.0 suite folder into a flow suite folder, using a blueprint for the stages."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

import yaml


class MigrateError(Exception):
    """The old suite cannot be converted (message says why)."""


def _natural(name: str) -> list[Any]:
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", name)]


def _old_suite_dir(old: Path) -> Path:
    suite = old / "suite" if (old / "suite" / "suite.json").is_file() else old
    if not (suite / "suite.json").is_file():
        why = f"no suite.json found in '{old.name}' or '{old.name}/suite'"
        raise MigrateError(why)
    return suite


def _set_env(stage_file: Path, env: dict[str, str]) -> None:
    doc = yaml.safe_load(stage_file.read_text(encoding="utf-8"))
    doc["spec"]["run"].setdefault("env", {}).update(env)
    stage_file.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")


def migrate_suite(old: Path, blueprint: Path, out: Path, new_name: str) -> list[str]:
    """Write the new suite folder at `out`. Returns the list of notes for the user."""
    if out.exists():
        why = f"'{out}' already exists"
        raise MigrateError(why)
    suite = _old_suite_dir(old)
    cfg = json.loads((suite / "suite.json").read_text(encoding="utf-8"))
    notes: list[str] = []
    for kind in ("flows", "stages", "environments"):
        shutil.copytree(blueprint / kind, out / kind)
    tasks_dir = suite / cfg.get("tasks", {}).get("dir", "tasks")
    names = sorted((p for p in tasks_dir.glob("*.md")), key=lambda p: _natural(p.stem))
    (out / "tasks").mkdir()
    for path in names:
        shutil.copyfile(path, out / "tasks" / path.name)
    gate, smoke = cfg.get("gate", {}), cfg.get("smoke_check", {})
    common = {"PACKAGE": str(gate.get("package_name", "app")), "TARGET": str(gate.get("target"))}
    _set_env(
        out / "stages" / "smoke.yaml",
        {
            **common,
            "EXPECT_METHOD": str(smoke.get("expect_method") or ""),
            "TIMEOUT_SECONDS": str(smoke.get("timeout_seconds", 30)),
        },
    )
    _set_env(
        out / "stages" / "gate.yaml",
        {
            **common,
            "TIMEOUT_SECONDS": str(gate.get("timeout_seconds", 30)),
            "INVARIANT_HOOK": str(gate.get("invariant_hook") or ""),
        },
    )
    (out / "prompts").mkdir()
    brief = cfg.get("standing_brief")
    if brief and (suite / brief).is_file():
        shutil.copyfile(suite / brief, out / "prompts" / "standing_brief.md")
    checks = out / "files" / "checks"
    shutil.copytree(suite / gate.get("scenarios_dir", "scenarios"), checks / "scenarios")
    hook = gate.get("invariant_hook")
    if hook:
        rel = str(hook).rsplit(":", 1)[0]
        (checks / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(suite / rel, checks / rel)
    extra = [
        m for m in cfg.get("metrics", []) if m.get("type") not in ("baseline_git", "python_ast")
    ]
    if extra:
        notes.append(f"metrics not carried over: {sorted({m.get('type') for m in extra})}")
    spec = {
        "description": cfg.get("title", new_name),
        "flow": "default",
        "task_file": "task.md",
        "tasks": [{"id": p.stem, "file": f"tasks/{p.name}"} for p in names],
        "files": [
            {"from": "prompts", "to": "prompts"},
            {"from": "files/checks", "to": "checks"},
        ],
    }
    doc = {"kind": "Suite", "version": "v2", "name": new_name, "spec": spec}
    (out / "suite.yaml").write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    return notes
