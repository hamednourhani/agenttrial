"""Turn the command-line treatment flags into an arm folder (a Treatment file plus its data)."""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from agenttrial.flowio.blueprint import AGENT_STAGE
from agenttrial.flowio.experiment import Experiment, ExperimentError, tree_hashes


@dataclass
class ArmFlags:
    """Everything that describes the setup being tested. Frozen when the arm is created."""

    description: str | None = None
    agent: str = "direct_api"
    model: str | None = None
    base_url: str | None = None
    api_key_env: str | None = None
    temperature: str | None = None
    reasoning_effort: str | None = None
    contexts: list[Path] = field(default_factory=list)
    stub_script: Path | None = None
    price_input_uncached: float | None = None
    price_input_cached: float | None = None
    price_output: float | None = None

    def any_set(self) -> bool:
        """True when the user gave any treatment flag at all."""
        return self != ArmFlags()


def _agent_env(f: ArmFlags) -> dict[str, str]:
    if f.agent == "stub":
        return {"AGENT": "stub", "STUB_SCRIPT": "stub/script.json"}
    env = {"AGENT": "direct_api", "MODEL": f.model or "", "BASE_URL": f.base_url or ""}
    env["API_KEY_ENV"] = f.api_key_env or ""
    for key, value in (
        ("TEMPERATURE", f.temperature),
        ("REASONING_EFFORT", f.reasoning_effort),
        ("PRICE_INPUT_UNCACHED", f.price_input_uncached),
        ("PRICE_INPUT_CACHED", f.price_input_cached),
        ("PRICE_OUTPUT", f.price_output),
    ):
        if value is not None:
            env[key] = str(value)
    return env


def check_flags(f: ArmFlags) -> None:
    if f.agent == "stub":
        if f.stub_script is None or not f.stub_script.is_file():
            why = "--stub-script must be the path of an existing file with --agent stub"
            raise ExperimentError(why, 2)
        return
    if not f.model:
        why = "--model is required with --agent direct_api"
        raise ExperimentError(why, 2)
    if f.base_url and not f.api_key_env:
        why = "--api-key-env is required whenever --base-url is given"
        raise ExperimentError(why, 2)
    if not f.base_url:
        why = "--base-url is required with --agent direct_api"
        raise ExperimentError(why, 2)


def _copy_context(paths: list[Path], dest: Path) -> int:
    count = 0
    for src in paths:
        if not src.exists():
            why = f"--context path '{src.name}' does not exist"
            raise ExperimentError(why, 2)
        before = count
        files = [src] if src.is_file() else sorted(p for p in src.rglob("*") if p.is_file())
        for path in files:
            rel = path.name if src.is_file() else f"{src.name}/{path.relative_to(src).as_posix()}"
            if any(part.startswith(".") for part in rel.split("/")):
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError as exc:
                why = f"--context file '{path.name}' is binary or not UTF-8"
                raise ExperimentError(why, 2) from exc
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
            count += 1
        if count == before:
            why = f"--context path '{src.name}' brings no files"
            raise ExperimentError(why, 2)
    return count


def _build_arm(folder: Path, arm: str, flags: ArmFlags) -> None:
    folder.mkdir(parents=True)
    spec: dict[str, Any] = {"stages": {AGENT_STAGE: {"env": _agent_env(flags)}}, "files": []}
    if flags.description:
        spec["description"] = flags.description
    if flags.agent == "stub" and flags.stub_script is not None:
        (folder / "stub").mkdir()
        shutil.copyfile(flags.stub_script, folder / "stub" / "script.json")
        spec["files"].append({"from": "stub", "to": "stub"})
        spec["stages"][AGENT_STAGE]["read_add"] = ["stub"]
    if flags.contexts and _copy_context(flags.contexts, folder / "context"):
        spec["files"].append({"from": "context", "to": "prompts/context"})
    doc = {"kind": "Treatment", "version": "v6", "name": arm, "spec": spec}
    (folder / "treatment.yaml").write_text(
        json.dumps(doc, indent=2, sort_keys=True), encoding="utf-8"
    )


def write_arm(exp: Experiment, arm: str, flags: ArmFlags) -> None:
    """Create arms/<arm>/ from flags, all at once. The folder is the arm's frozen treatment."""
    check_flags(flags)
    folder = exp.arm_dir(arm)
    if folder.exists():
        why = f"arm '{arm}' already exists in this experiment"
        raise ExperimentError(why, 5)
    staging = folder.parent / f".{arm}.tmp"
    shutil.rmtree(staging, ignore_errors=True)
    folder.parent.mkdir(parents=True, exist_ok=True)
    try:
        _build_arm(staging, arm, flags)
    except ExperimentError:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    staging.rename(folder)


def arm_matches(exp: Experiment, arm: str, flags: ArmFlags) -> bool:
    """True when the flags describe exactly the frozen arm (so repeating a command is fine)."""
    check_flags(flags)
    probe = exp.root / f".probe-{arm}"
    shutil.rmtree(probe, ignore_errors=True)
    try:
        _build_arm(probe, arm, flags)
        return tree_hashes(probe) == tree_hashes(exp.arm_dir(arm))
    finally:
        shutil.rmtree(probe, ignore_errors=True)


def copy_suite_arm(exp: Experiment, arm: str) -> bool:
    """Use an arm the suite itself ships (snapshot/treatments/<arm>). False if there is none."""
    src = exp.snapshot / "treatments" / arm
    if not src.is_dir():
        return False
    shutil.copytree(src, exp.arm_dir(arm))
    return True
