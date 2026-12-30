"""Scrubbing with findings (ADR-0016): local paths, canaries and secrets, recorded without values.

Secrets are found without knowing any variable name: by their shape (key prefixes, bearer
tokens, `NAME=long-value` assignments, long random-looking strings) and by value, for the long
values in the runner's own shell. It is best effort and says so; it is not a proof.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

# Built from pieces so this file never contains a literal local path.
_LOCAL_PATH = re.compile("/(?:" + "ho" + "me|Us" + "ers)/[A-Za-z0-9._-]+(?:/[^\\s\"'`<>]*)?")
_MIN_SECRET = 4
_MIN_SHELL_VALUE = 16  # shorter shell values (names, modes, locales) are too common to hide
_MIN_NAMED_VALUE = 6  # a variable whose NAME says it is a secret is hidden from this length on
_SECRET_NAME = re.compile(r"(?i)key|token|secret|passw")

# Shapes of secrets that need no variable name. Each is (label, pattern).
_SHAPES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "key-prefix",
        # a prefix with its separator (`sk-`, `ghp_`), or a fixed-shape key: not any word that
        # starts with `sk` (`skipWhitespace`, `skuOrderRulesResult`)
        re.compile(
            r"\b(?:(?:sk|pk|rk)[-_]|ghp_|gho_|ghs_|glpat-|xox[abprs]-)[A-Za-z0-9_-]{12,}"
            r"|\bAKIA[0-9A-Z]{16}\b|\bAIza[0-9A-Za-z_-]{35}\b"
        ),
    ),
    ("bearer", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{12,}")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")),
    (
        "assignment",
        re.compile(
            r"(?i)\b[A-Za-z0-9_]*(?:key|token|secret|passw(?:or)?d)[A-Za-z0-9_]*"
            r"(?P<sep>\s*[:=]\s*[\"']?)(?P<value>[^\s\"',;]{8,})"
        ),
    ),
    (
        "long-token",
        # a digit and a letter outside a-f, so the runner's own hex hashes are left alone
        re.compile(r"\b(?=[A-Za-z0-9+/_-]*\d)(?=[A-Za-z0-9+/_-]*[g-zG-Z])[A-Za-z0-9+/_-]{40,}\b"),
    ),
)


def _looks_like_a_secret_value(m: re.Match[str]) -> bool:
    """`name = value` is hidden when the value is quoted, has a digit, or the name is an
    environment-style one (`API_KEY`). A bare word after a `key` field in code is not."""
    name = m.group(0)[: m.start("sep") - m.start(0)]
    quoted = any(c in m.group("sep") for c in "\"'")
    return quoted or any(c.isdigit() for c in m.group("value")) or name == name.upper()


@dataclass(frozen=True)
class Finding:
    """What the scrubber found. Never the value (not even a hash of it)."""

    kind: str  # known_secret | canary | local_path
    label: str
    where: str
    count: int

    def as_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "label": self.label, "where": self.where, "count": self.count}


class Scrubber:
    def __init__(
        self,
        secrets: Mapping[str, str] | None = None,
        canaries: Mapping[str, str] | None = None,
        paths: tuple[str, ...] = (),
        shell_values: tuple[str, ...] = (),
        guess: bool = False,
        shell_env: Mapping[str, str] | None = None,
    ) -> None:
        self._guess = guess
        named = {
            v
            for k, v in (shell_env or {}).items()
            if _SECRET_NAME.search(k) and _plausible_shell_secret(v, _MIN_NAMED_VALUE)
        }
        long_values = {v for v in shell_values if _plausible_shell_secret(v)}
        self._shell = tuple(sorted(named | long_values, key=len, reverse=True))
        self._secrets = {k: v for k, v in (secrets or {}).items() if len(v) >= _MIN_SECRET}
        self._canaries = {k: v for k, v in (canaries or {}).items() if len(v) >= _MIN_SECRET}
        self._paths = tuple(sorted((p for p in paths if p), key=len, reverse=True))

    def text(self, text: str, where: str) -> tuple[str, list[Finding]]:
        found: list[Finding] = []
        for kind, table in (("known_secret", self._secrets), ("canary", self._canaries)):
            for label, value in table.items():
                n = text.count(value)
                if n:
                    text = text.replace(value, f"[{kind}:{label}]")
                    found.append(Finding(kind, label, where, n))
        for path in self._paths:
            n = text.count(path)
            if n:
                text = text.replace(path, "[path]")
                found.append(Finding("local_path", "known-folder", where, n))
        n = len(_LOCAL_PATH.findall(text))
        if n:
            text = _LOCAL_PATH.sub("[path]", text)
            found.append(Finding("local_path", "pattern", where, n))
        if self._guess:
            text, more = self._guess_secrets(text, where)
            found += more
        return text, found

    def _guess_secrets(self, text: str, where: str) -> tuple[str, list[Finding]]:
        found: list[Finding] = []
        for value in self._shell:
            n = text.count(value)
            if n:
                text = text.replace(value, "[secret]")
                found.append(Finding("secret", "shell-value", where, n))
        for label, shape in _SHAPES:
            hits = [0]

            def hide(m: re.Match[str], label: str = label, hits: list[int] = hits) -> str:
                if label == "assignment":
                    if not _looks_like_a_secret_value(m):
                        return m.group(0)  # code such as `IdempotencyKey: idempotencyKey`
                    hits[0] += 1
                    return m.group(0).replace(m.group("value"), "[secret]")
                hits[0] += 1
                return "[secret]"

            text = shape.sub(hide, text)
            if hits[0]:
                found.append(Finding("secret", label, where, hits[0]))
        return text, found

    def data(self, value: Any, where: str) -> tuple[Any, list[Finding]]:
        """Scrub every string inside parsed JSON-like data."""
        found: list[Finding] = []

        def walk(v: Any) -> Any:
            if isinstance(v, str):
                clean, f = self.text(v, where)
                found.extend(f)
                return clean
            if isinstance(v, list):
                return [walk(x) for x in v]
            if isinstance(v, dict):
                return {walk(k): walk(x) for k, x in v.items()}
            return v

        return walk(value), found

    def scan(self, text: str, where: str) -> list[Finding]:
        """Look only (for files the stage owns): same findings, text untouched."""
        return self.text(text, where)[1]


def _plausible_shell_secret(value: str, minimum: int = _MIN_SHELL_VALUE) -> bool:
    """A long value that is not a path: short settings and folders are not worth hiding."""
    return len(value) >= minimum and "/" not in value and "\\" not in value
