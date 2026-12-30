"""Ensure runtime dependencies in pyproject.toml match tests/allowed_deps.txt."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PYPROJECT_PATH = REPO_ROOT / "pyproject.toml"
ALLOWLIST_PATH = REPO_ROOT / "tests" / "allowed_deps.txt"

_REQ_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*")


def _normalize_dep_name(spec: str) -> str:
    match = _REQ_NAME_RE.match(spec.strip())
    assert match is not None, f"Could not parse dependency spec: {spec!r}"
    return match.group(0).lower().replace("_", "-")


def test_runtime_dependencies_match_allowlist() -> None:
    pyproject = tomllib.loads(PYPROJECT_PATH.read_text(encoding="utf-8"))
    declared = {_normalize_dep_name(dep) for dep in pyproject["project"]["dependencies"]}
    allowed = {
        _normalize_dep_name(line)
        for line in ALLOWLIST_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    assert declared == allowed, (
        f"Runtime dependency mismatch: declared={sorted(declared)} allowed={sorted(allowed)}"
    )
