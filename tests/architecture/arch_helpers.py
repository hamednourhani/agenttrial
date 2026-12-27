"""Shared helpers for the architecture fitness checks (stdlib only)."""

from __future__ import annotations

import ast
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src" / "agenttrial"
TESTS_DIR = REPO_ROOT / "tests"
BASELINE_PATH = Path(__file__).resolve().parent / "baseline.json"

# Adapter names and vendor or transport terms that must not spread in core/ and contracts/.
RATCHET_TERMS = (
    "direct_api",
    "stub",
    "local_git",
    "baseline_git",
    "python_ast",
    "python_callable",
    "python_subprocess",
    "base_url",
    "api_key",
    "temperature",
    "reasoning",
    "http",
    "provider",
)
RATCHET_LAYERS = ("core", "contracts")

_TOOL_CONFIG_MARKERS = {
    "import-linter": "[tool.importlinter]",
    "ruff": "[tool.ruff]",
    "pyright": "[tool.pyright]",
}
_UNTRACKED_FILES = {".private-denylist"}
_RULE_CODE_RE = re.compile(r"^[A-Z]{1,4}\d{0,3}$")
_BACKTICK_RE = re.compile(r"`([^`]+)`")


def backticked(text: str) -> list[str]:
    return _BACKTICK_RE.findall(text)


def test_function_names() -> set[str]:
    names: set[str] = set()
    for path in TESTS_DIR.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names.update(
            node.name
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        )
    return names


def unresolved_checks(tokens: list[str], *, strict: bool = True) -> list[str]:
    """Return the backticked tokens that do not name an existing check.

    Recognised: test function names (a trailing ``*`` means prefix), repo paths, tool names
    configured in ``pyproject.toml``, ``CODEOWNERS``, and ruff rule codes selected there.
    With ``strict=False`` a token that is none of these is treated as plain prose and skipped;
    test names and paths are still verified.
    """
    pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    tests = test_function_names()
    bad: list[str] = []
    for token in tokens:
        if token.startswith("test_"):
            prefix = token.rstrip("*")
            ok = any(n.startswith(prefix) for n in tests) if token.endswith("*") else token in tests
        elif token in _TOOL_CONFIG_MARKERS:
            ok = _TOOL_CONFIG_MARKERS[token] in pyproject
        elif token == "CODEOWNERS":
            ok = (REPO_ROOT / ".github" / "CODEOWNERS").is_file()
        elif token in _UNTRACKED_FILES:
            ok = True
        elif "/" in token or token.endswith((".toml", ".txt", ".json", ".md")):
            ok = (REPO_ROOT / token).exists()
        elif _RULE_CODE_RE.match(token):
            ok = f'"{token}"' in pyproject
        else:
            ok = not strict
        if not ok:
            bad.append(token)
    return bad


_BRANCH_NODES = (
    ast.If,
    ast.For,
    ast.While,
    ast.ExceptHandler,
    ast.With,
    ast.IfExp,
    ast.comprehension,
    ast.Assert,
)


def _complexity(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    score = 1
    for node in ast.walk(fn):
        if isinstance(node, _BRANCH_NODES):
            score += 1
        elif isinstance(node, ast.BoolOp):
            score += len(node.values) - 1
    return score


def module_metrics(path: Path) -> dict[str, int]:
    """Lines, longest function (lines), and highest approximate cyclomatic complexity."""
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    functions = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
    ]
    return {
        "loc": len(text.splitlines()),
        "longest_function": max(
            ((f.end_lineno or f.lineno) - f.lineno + 1 for f in functions), default=0
        ),
        "max_complexity": max((_complexity(f) for f in functions), default=0),
    }


def layer_files(layer: str) -> list[Path]:
    return sorted((SRC_DIR / layer).rglob("*.py"))


def term_counts(layer: str) -> dict[str, int]:
    counts: dict[str, int] = dict.fromkeys(RATCHET_TERMS, 0)
    for path in layer_files(layer):
        lower = path.read_text(encoding="utf-8").lower()
        for term in RATCHET_TERMS:
            counts[term] += lower.count(term)
    return counts


def current_module_metrics() -> dict[str, dict[str, int]]:
    result: dict[str, dict[str, int]] = {}
    for layer in RATCHET_LAYERS:
        for path in layer_files(layer):
            result[path.relative_to(SRC_DIR).as_posix()] = module_metrics(path)
    return result
