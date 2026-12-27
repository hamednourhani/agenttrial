"""The acceptance suite, the fake kit and the canary adapter must not depend on any real adapter.

The first two must work for any adapter (RFC-0001 section 3); the canary is written the way an
out-of-tree adapter would be (RFC-0001 section 5.1).

They may import only the public ``contracts``, ``core`` and ``report`` packages of
``agenttrial``, and never a private (underscore) name.
"""

from __future__ import annotations

import ast
from pathlib import Path

from arch_helpers import TESTS_DIR

_ALLOWED_TOP = {"contracts", "core", "report"}
_ISOLATED_DIRS = ("acceptance", "fakekit", "canary")


def _imports(path: Path) -> list[tuple[str, tuple[str, ...]]]:
    """Return ``(module, imported_names)`` for every import of the ``agenttrial`` package."""
    found: list[tuple[str, tuple[str, ...]]] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found += [(a.name, ()) for a in node.names if a.name.split(".")[0] == "agenttrial"]
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module.split(".")[0] == "agenttrial":
                found.append((node.module, tuple(a.name for a in node.names)))
    return found


def _files() -> list[Path]:
    files = [p for d in _ISOLATED_DIRS for p in sorted((TESTS_DIR / d).rglob("*.py"))]
    assert files, "no acceptance or fakekit files found"
    return files


def test_acceptance_and_fakekit_import_only_public_packages() -> None:
    offenders: list[str] = []
    for path in _files():
        for module, _names in _imports(path):
            parts = module.split(".")
            if len(parts) > 1 and parts[1] not in _ALLOWED_TOP:
                offenders.append(f"{path.relative_to(TESTS_DIR)}: {module}")
    assert not offenders, (
        f"Adapter-dependent imports in adapter-independent tests: {offenders}. "
        "These tests must hold for any adapter; use the fakes in tests/fakekit instead."
    )


def test_acceptance_and_fakekit_use_no_private_names_from_agenttrial() -> None:
    offenders: list[str] = []
    for path in _files():
        for module, names in _imports(path):
            private = [n for n in names if n.startswith("_")]
            private += [p for p in module.split(".") if p.startswith("_")]
            offenders += [f"{path.relative_to(TESTS_DIR)}: {module} {n}" for n in private]
    assert not offenders, (
        f"Private engine names used: {offenders}. Assert on public outputs (run-log events, "
        "files, exit codes), not on internals."
    )
