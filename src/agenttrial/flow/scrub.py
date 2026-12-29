"""Scrubbing with findings (ADR-0016): local paths and known secrets, recorded without values."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

# Built from pieces so this file never contains a literal local path.
_LOCAL_PATH = re.compile("/(?:" + "ho" + "me|Us" + "ers)/[A-Za-z0-9._-]+(?:/[^\\s\"'`<>]*)?")
_MIN_SECRET = 4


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
    ) -> None:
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
