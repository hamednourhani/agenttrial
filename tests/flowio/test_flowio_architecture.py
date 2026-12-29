"""Governance for src/agenttrial/flowio: what it may import and who may import it."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src/agenttrial"
FLOWIO = SRC / "flowio"
OLD = ("core", "adapters", "contracts", "report")
MAX_MODULE_LINES = 430
MAX_FUNCTION_LINES = 60


def _imports(path: Path) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module)
    return found


def test_flowio_uses_only_stdlib_pyyaml_and_the_new_packages() -> None:
    for module in FLOWIO.glob("*.py"):
        for name in _imports(module):
            top = name.split(".")[0]
            ok = top in sys.stdlib_module_names or top == "yaml"
            ok = ok or name.startswith(("agenttrial.flow.", "agenttrial.flowio"))
            ok = ok or name in ("agenttrial.flow",)
            assert ok, f"{module.name} imports {name}"


def test_only_the_loader_touches_yaml() -> None:
    users = [
        m.name for m in FLOWIO.glob("*.py") if "yaml" in {i.split(".")[0] for i in _imports(m)}
    ]
    assert users == ["yamlio.py"]


def test_the_old_engine_and_the_flow_core_never_import_flowio() -> None:
    for folder in (*(SRC / o for o in OLD), SRC / "flow"):
        for module in folder.rglob("*.py"):
            assert not [n for n in _imports(module) if n.startswith("agenttrial.flowio")], module


def test_flowio_does_not_import_the_old_engine() -> None:
    for module in FLOWIO.glob("*.py"):
        old = [n for n in _imports(module) if n.split(".")[:2] in [["agenttrial", o] for o in OLD]]
        assert old == [], f"{module.name}: {old}"


def test_flowio_stays_small_and_quiet() -> None:
    for module in FLOWIO.glob("*.py"):
        text = module.read_text(encoding="utf-8")
        assert len(text.splitlines()) <= MAX_MODULE_LINES, module.name
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.FunctionDef):
                length = (node.end_lineno or node.lineno) - node.lineno + 1
                assert length <= MAX_FUNCTION_LINES, f"{module.name}:{node.name}"
            if isinstance(node, ast.Call) and ast.unparse(node.func) in ("print", "eval", "exec"):
                assert module.name == "cli.py" and ast.unparse(node.func) == "print", module.name
