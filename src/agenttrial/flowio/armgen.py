"""Arms: an arm is a folder of data (a Treatment file plus the files it brings), frozen per run.

The runner never builds one from flags. An arm comes from a folder the user wrote: either the
suite's own `treatments/<arm>/`, or any folder given with `--treatment`.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from agenttrial.flowio.experiment import Experiment, ExperimentError, tree_hashes


def _check_source(source: Path) -> None:
    if not (source / "treatment.yaml").is_file():
        why = f"'{source.name}' has no treatment.yaml: a treatment folder holds that file"
        raise ExperimentError(why, 2)


def write_arm(exp: Experiment, arm: str, source: Path) -> None:
    """Create arms/<arm>/ from a treatment folder, all at once. The copy is the frozen arm."""
    _check_source(source)
    folder = exp.arm_dir(arm)
    if folder.exists():
        why = f"arm '{arm}' already exists in this experiment"
        raise ExperimentError(why, 5)
    staging = folder.parent / f".{arm}.tmp"
    shutil.rmtree(staging, ignore_errors=True)
    folder.parent.mkdir(parents=True, exist_ok=True)
    try:
        shutil.copytree(source, staging, ignore=shutil.ignore_patterns(".*", "__pycache__"))
    except OSError as exc:
        shutil.rmtree(staging, ignore_errors=True)
        why = f"cannot copy the treatment folder '{source.name}': {type(exc).__name__}"
        raise ExperimentError(why, 2) from exc
    staging.rename(folder)


def arm_matches(exp: Experiment, arm: str, source: Path) -> bool:
    """True when the folder is exactly the frozen arm (so repeating a command is fine)."""
    _check_source(source)
    return tree_hashes(source) == tree_hashes(exp.arm_dir(arm))


def copy_suite_arm(exp: Experiment, arm: str) -> bool:
    """Use an arm the suite itself ships (snapshot/treatments/<arm>). False if there is none."""
    src = exp.snapshot / "treatments" / arm
    if not src.is_dir():
        return False
    shutil.copytree(src, exp.arm_dir(arm))
    return True
