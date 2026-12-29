"""Workspace path rules (ADR-0015): relative, no '..', no dot-folders."""

from __future__ import annotations

import posixpath
import re
from collections.abc import Iterable

_SEG = r"[A-Za-z0-9_][A-Za-z0-9._-]*"
_PATH_RE = re.compile(rf"^{_SEG}(/{_SEG})*/?$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,62}$")
ENV_NAME_RE = re.compile(r"^[A-Z_][A-Z0-9_]*$")


def is_valid_path(path: object) -> bool:
    return isinstance(path, str) and _PATH_RE.match(path) is not None


def is_slug(value: object) -> bool:
    return isinstance(value, str) and SLUG_RE.match(value) is not None


def norm(path: str) -> str:
    """A listed path without its trailing slash."""
    return path.rstrip("/")


def clean_request(path: str) -> str | None:
    """Normalise a path a running stage asks for. None if it escapes the workspace."""
    if not path or path.startswith("/") or "\\" in path:
        return None
    cleaned = posixpath.normpath(path)
    if cleaned == "." or cleaned == ".." or cleaned.startswith("../"):
        return None
    return cleaned


def covers(folder: str, path: str) -> bool:
    """True when `path` is `folder` or lies inside it."""
    folder, path = norm(folder), norm(path)
    return path == folder or path.startswith(folder + "/")


def overlaps(a: str, b: str) -> bool:
    return covers(a, b) or covers(b, a)


def covered_by_any(path: str, folders: Iterable[str]) -> bool:
    return any(covers(f, path) for f in folders)


def top_level(paths: Iterable[str]) -> list[str]:
    """Drop every path that lies inside another path of the same set; sorted, unique."""
    uniq = sorted({norm(p) for p in paths})
    return [p for p in uniq if not any(q != p and covers(q, p) for q in uniq)]
