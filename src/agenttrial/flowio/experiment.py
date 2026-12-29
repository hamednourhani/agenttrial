"""An experiment on disk: a frozen snapshot of the suite, arms, runs and their workspaces.

<runs_root>/<experiment_id>/
    provenance.yaml          written last; an experiment without it is incomplete
    snapshot/                frozen copy of the suite folder
    arms/<arm>/              the arm's treatment (frozen) and the files it brings
    runs/<arm>/<run_id>/     the runner's folder (state, results, git)
    workspaces/<arm>/<run_id>/   the shared workspace the stages work in
    code/<arm>/<run_id>/     clean export of the code the stages wrote
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agenttrial.flow import compile_flow
from agenttrial.flowio.bundle import read_arm, read_bundle

ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
GITIGNORE = "workspaces/\n.locks/\n"


class ExperimentError(Exception):
    """A problem with the experiment folder; carries the CLI exit code."""

    def __init__(self, message: str, exit_code: int = 4) -> None:
        super().__init__(message)
        self.exit_code = exit_code


def check_id(kind: str, value: str) -> None:
    if not ID_RE.match(value):
        why = f"invalid {kind} '{value}': use {ID_RE.pattern}"
        raise ExperimentError(why, 2)


@dataclass(frozen=True)
class Experiment:
    root: Path

    @property
    def snapshot(self) -> Path:
        return self.root / "snapshot"

    @property
    def provenance_path(self) -> Path:
        return self.root / "provenance.yaml"

    def arm_dir(self, arm: str) -> Path:
        return self.root / "arms" / arm

    def run_dir(self, arm: str, run_id: str) -> Path:
        return self.root / "runs" / arm / run_id

    def workspace(self, arm: str, run_id: str) -> Path:
        return self.root / "workspaces" / arm / run_id

    def code_dir(self, arm: str, run_id: str) -> Path:
        return self.root / "code" / arm / run_id

    def arms(self) -> list[str]:
        base = self.root / "arms"
        return (
            sorted(p.name for p in base.iterdir() if p.is_dir() and not p.name.startswith("."))
            if base.is_dir()
            else []
        )

    def runs(self, arm: str) -> list[str]:
        base = self.root / "runs" / arm
        return (
            sorted(p.name for p in base.iterdir() if p.is_dir() and not p.name.startswith("."))
            if base.is_dir()
            else []
        )


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _skip(rel: Path) -> bool:
    return any(part.startswith(".") or part == "__pycache__" for part in rel.parts)


def tree_hashes(root: Path) -> dict[str, str]:
    """sha256 of every file under root, by relative path (hidden and cache files left out)."""
    return {
        p.relative_to(root).as_posix(): _sha(p.read_bytes())
        for p in sorted(root.rglob("*"))
        if p.is_file() and not _skip(p.relative_to(root))
    }


def _environment_docs(bundle: dict[str, Any]) -> list[dict[str, Any]]:
    """Every environment spec the suite uses: the named files and inline ones in stages."""
    specs = [doc.get("spec", {}) for doc in bundle.get("environments", {}).values()]
    for doc in bundle.get("stages", {}).values():
        inline = doc.get("spec", {}).get("run", {}).get("environment")
        if isinstance(inline, dict):
            specs.append(inline)
    return specs


def resolve_images(bundle: dict[str, Any]) -> dict[str, str]:
    """Container image tags used by the suite -> image ids. An unknown image is an error."""
    found: dict[str, str] = {}
    for spec in _environment_docs(bundle):
        if spec.get("type") != "container" or "image" not in spec:
            continue
        image = str(spec["image"])
        if image in found:
            continue
        engine = str(spec.get("engine", "docker"))
        done = subprocess.run(
            [engine, "image", "inspect", "--format", "{{.Id}}", image],
            capture_output=True,
            text=True,
            check=False,
        )
        if done.returncode != 0:
            why = f"image '{image}' is not available to {engine}; build or pull it first"
            raise ExperimentError(why, 7)
        found[image] = done.stdout.strip()
    return found


def suite_matches(suite_dir: Path, prov: dict[str, Any]) -> bool:
    """True when the suite folder is exactly the one the experiment froze."""
    return tree_hashes(suite_dir) == prov["files"]


def create_experiment(root: Path, suite_dir: Path) -> Experiment:
    """Freeze the suite into <root>, all at once: a partial experiment never appears."""
    if root.exists():
        why = f"experiment folder '{root.name}' already exists"
        raise ExperimentError(why, 5)
    bundle = read_bundle(suite_dir)
    compile_flow(bundle, None)  # a suite that does not compile never becomes an experiment
    images = resolve_images(bundle)
    staging = root.parent / f".{root.name}.tmp"
    if staging.exists():
        shutil.rmtree(staging)
    shutil.copytree(
        suite_dir, staging / "snapshot", ignore=shutil.ignore_patterns(".*", "__pycache__")
    )
    (staging / ".gitignore").write_text(GITIGNORE, encoding="utf-8")
    files = tree_hashes(staging / "snapshot")
    spec = {
        "suite": bundle["suite"]["name"],
        "suite_sha256": _sha(json.dumps(files, sort_keys=True).encode()),
        "files": files,
        "images": images,
        "agenttrial_version": importlib.metadata.version("agenttrial"),
    }
    doc = {"kind": "Provenance", "version": "v1", "name": root.name, "spec": spec}
    (staging / "provenance.yaml").write_text(
        json.dumps(doc, indent=2, sort_keys=True), encoding="utf-8"
    )
    os.rename(staging, root)
    return Experiment(root)


def _refuse_old_line(root: Path) -> None:
    """A 0.x experiment is recognized and named, never misread (ADR-0021)."""
    old = root / "snapshot" / "provenance.json"
    if not old.is_file():
        return
    try:
        version = json.loads(old.read_text(encoding="utf-8"))["runner"]["version"]
    except (OSError, ValueError, KeyError, TypeError):
        version = "an older 0.x release"
    why = (
        f"experiment '{root.name}' was made by agenttrial {version}. Version 1 cannot read, "
        f"resume or fork it. Open it with agenttrial {version} (for example 0.7.x); a suite "
        "can be copied to the new format with 'agenttrial migrate-suite'."
    )
    raise ExperimentError(why, 5)


def open_experiment(root: Path) -> tuple[Experiment, dict[str, Any]]:
    """Open an existing experiment and verify its snapshot against provenance (exit 4 or 5)."""
    exp = Experiment(root)
    if not exp.provenance_path.is_file():
        _refuse_old_line(root)
        why = f"experiment '{root.name}' not found or incomplete (no provenance)"
        raise ExperimentError(why, 4)
    prov = json.loads(exp.provenance_path.read_text(encoding="utf-8"))["spec"]
    if tree_hashes(exp.snapshot) != prov["files"]:
        why = "the snapshot does not match its provenance (changed after creation)"
        raise ExperimentError(why, 5)
    return exp, prov


def assemble_bundle(exp: Experiment, prov: dict[str, Any], arm: str | None) -> dict[str, Any]:
    """The frozen suite plus the arm's folder, with image tags replaced by the frozen ids."""
    bundle = read_bundle(exp.snapshot)
    bundle["arms"] = {}
    if arm is not None and exp.arm_dir(arm).is_dir():
        bundle["arms"][arm] = read_arm(exp.arm_dir(arm), arm)
    for spec in _environment_docs(bundle):
        if spec.get("image") in prov.get("images", {}):
            spec["image"] = prov["images"][spec["image"]]
    return bundle
