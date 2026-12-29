"""Turn a 0.7.0 suite folder into a flow suite folder for this blueprint.

Usage: python tools/migrate_0x_suite.py <old-suite> --out <new-suite> --name <name>

This is a blueprint tool, not part of the runner: it knows this blueprint's stage files and
settings. Needs PyYAML (installed with agenttrial). The new folder appears all at once.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

import yaml

BLUEPRINT = Path(__file__).resolve().parents[1]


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


def _write(path: Path, doc: dict[str, Any]) -> None:
    """JSON is valid YAML, so the files stay plain data and no YAML writer is needed."""
    path.write_text(json.dumps(doc, indent=2), encoding="utf-8")


def _set_env(stage_file: Path, env: dict[str, str]) -> None:
    doc = yaml.safe_load(stage_file.read_text(encoding="utf-8"))
    doc["spec"]["run"].setdefault("env", {}).update(env)
    _write(stage_file, doc)


def _need(section: dict[str, Any], key: str, where: str) -> str:
    value = section.get(key)
    if not value:
        why = f"suite.json has no '{key}' in {where}"
        raise MigrateError(why)
    return str(value)


def _configure_stages(out: Path, cfg: dict[str, Any]) -> None:
    """Carry the old smoke check and gate settings into the blueprint's stage files."""
    gate, smoke = cfg.get("gate", {}), cfg.get("smoke_check", {})
    smoke_env = {
        "PACKAGE": str(smoke.get("package_name") or _need(gate, "package_name", "gate")),
        "TARGET": _need(smoke, "target", "smoke_check"),
        "EXPECT_METHOD": str(smoke.get("expect_method") or ""),
        "TIMEOUT_SECONDS": str(smoke.get("timeout_seconds", 30)),
    }
    gate_env = {
        "PACKAGE": _need(gate, "package_name", "gate"),
        "TARGET": _need(gate, "target", "gate"),
        "TIMEOUT_SECONDS": str(gate.get("timeout_seconds", 30)),
        "INVARIANT_HOOK": str(gate.get("invariant_hook") or ""),
    }
    _set_env(out / "stages" / "smoke.yaml", smoke_env)
    _set_env(out / "stages" / "gate.yaml", gate_env)


def _copy_brief(suite: Path, out: Path, cfg: dict[str, Any], notes: list[str]) -> None:
    (out / "prompts").mkdir()
    brief = cfg.get("standing_brief")
    target = out / "prompts" / "standing_brief.md"
    if brief and (suite / brief).is_file():
        shutil.copyfile(suite / brief, target)
        return
    target.write_text("", encoding="utf-8")  # an empty brief: the agent runs without one
    notes.append("no standing brief found; an empty prompts/standing_brief.md was written")


def _copy_checks(suite: Path, out: Path, gate: dict[str, Any]) -> None:
    """Scenarios (and the optional invariant hook) go to files/checks, the gate's read folder."""
    checks = out / "files" / "checks"
    shutil.copytree(suite / gate.get("scenarios_dir", "scenarios"), checks / "scenarios")
    hook = gate.get("invariant_hook")
    if hook:
        rel = str(hook).rsplit(":", 1)[0]
        (checks / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(suite / rel, checks / rel)


def _copy_tasks(suite: Path, out: Path, cfg: dict[str, Any]) -> list[Path]:
    tasks_dir = suite / cfg.get("tasks", {}).get("dir", "tasks")
    names = sorted(tasks_dir.glob("*.md"), key=lambda p: _natural(p.stem))
    (out / "tasks").mkdir()
    for path in names:
        shutil.copyfile(path, out / "tasks" / path.name)
    return names


def _write_suite_file(out: Path, cfg: dict[str, Any], names: list[Path], new_name: str) -> None:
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
    _write(out / "suite.yaml", {"kind": "Suite", "version": "v2", "name": new_name, "spec": spec})


def migrate_suite(old: Path, out: Path, new_name: str) -> list[str]:
    """Write the new suite folder at `out`. Returns notes for the user (what was not carried).

    The folder appears all at once: it is built next to `out` and renamed when complete.
    """
    if out.exists():
        why = f"'{out}' already exists"
        raise MigrateError(why)
    suite = _old_suite_dir(old)
    staging = out.parent / f".{out.name}.tmp"
    shutil.rmtree(staging, ignore_errors=True)
    notes: list[str] = []
    try:
        cfg = json.loads((suite / "suite.json").read_text(encoding="utf-8"))
        for kind in ("flows", "stages", "environments"):
            shutil.copytree(BLUEPRINT / kind, staging / kind)
        names = _copy_tasks(suite, staging, cfg)
        _configure_stages(staging, cfg)
        _copy_checks(suite, staging, cfg.get("gate", {}))
        _copy_brief(suite, staging, cfg, notes)
        _write_suite_file(staging, cfg, names, new_name)
        extra = {m.get("type") for m in cfg.get("metrics", [])} - {"baseline_git", "python_ast"}
        if extra:
            notes.append(f"metrics not carried over: {sorted(extra)}")
        staging.rename(out)
    except (OSError, ValueError, yaml.YAMLError, MigrateError) as exc:
        shutil.rmtree(staging, ignore_errors=True)
        if isinstance(exc, MigrateError):
            raise
        why = f"cannot convert '{old.name}': {type(exc).__name__}: {exc}"
        raise MigrateError(why) from exc
    return notes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("old")
    parser.add_argument("--out", required=True)
    parser.add_argument("--name", required=True)
    args = parser.parse_args(argv)
    try:
        notes = migrate_suite(Path(args.old), Path(args.out), args.name)
    except MigrateError as exc:
        sys.stderr.write(f"{exc}\n")
        return 2
    sys.stdout.write("\n".join(["migrated", *notes]) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
