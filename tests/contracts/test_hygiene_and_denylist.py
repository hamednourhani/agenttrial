"""Repository hygiene checks: ASCII dashes, denylist in src/, local paths, and secrets."""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"

_SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    "dist",
    "build",
    "agenttrial_runs",
    ".workspaces",
}
_TEXT_SUFFIXES = {
    ".py",
    ".md",
    ".json",
    ".toml",
    ".txt",
    ".sh",
    ".yml",
    ".yaml",
}
_LONG_DASHES = ("\u2014", "\u2013")

# Constructed so this test file does not match its own denylist/secret patterns.
_FORBIDDEN_IN_SRC = (
    "agent" + "-decay",
    "b2b" + "_retail",
    "exp" + "01",
    "lang" + "chain",
    "lang" + "graph",
)
_LOCAL_PATH_RE = re.compile(r"/(?:home|Users)/[A-Za-z0-9._-]+")
_SECRET_RES = (
    re.compile(r"\b" + "sk" + r"-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\b" + "ghp" + r"_[A-Za-z0-9]{20,}"),
    re.compile(r"\b" + "gho" + r"_[A-Za-z0-9]{20,}"),
    re.compile(r"\b" + "AI" + r"za[0-9A-Za-z_-]{20,}"),
    re.compile("PRIVATE" + " KEY"),
)


def _iter_repo_text_files() -> list[Path]:
    files: list[Path] = []
    for path in sorted(REPO_ROOT.rglob("*")):
        if not path.is_file():
            continue
        if any(part in _SKIP_DIRS for part in path.relative_to(REPO_ROOT).parts):
            continue
        if path.suffix in _TEXT_SUFFIXES or path.name in {"CODEOWNERS", "LICENSE"}:
            files.append(path)
    return files


def test_no_long_dashes_anywhere() -> None:
    offenders: list[str] = []
    for path in _iter_repo_text_files():
        text = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), start=1):
            if any(dash in line for dash in _LONG_DASHES):
                offenders.append(f"{path.relative_to(REPO_ROOT)}:{lineno}")
    assert not offenders, f"Long dashes found (use ASCII '-'): {offenders}"


def test_src_has_no_forbidden_terms() -> None:
    offenders: list[str] = []
    for path in sorted(SRC_DIR.rglob("*.py")):
        lower = path.read_text(encoding="utf-8").lower()
        for term in _FORBIDDEN_IN_SRC:
            if term in lower:
                offenders.append(f"{path.relative_to(REPO_ROOT)}: {term}")
    assert not offenders, f"Forbidden vendor/legacy/domain terms in src/: {offenders}"


def test_no_real_local_paths_or_secrets() -> None:
    path_hits: list[str] = []
    secret_hits: list[str] = []
    for path in _iter_repo_text_files():
        rel = path.relative_to(REPO_ROOT)
        text = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), start=1):
            for match in _LOCAL_PATH_RE.finditer(line):
                token = match.group(0)
                if "<" in token or ">" in token:
                    continue
                path_hits.append(f"{rel}:{lineno}: {token}")
            for pattern in _SECRET_RES:
                if pattern.search(line):
                    secret_hits.append(f"{rel}:{lineno}: {pattern.pattern}")
    assert not path_hits, f"Real local paths found: {path_hits}"
    assert not secret_hits, f"Secret-like patterns found: {secret_hits}"
