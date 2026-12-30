"""Released schemas never change in place: a new version is a new file (INV-05, ADR-0002)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCHEMAS = ROOT / "schemas"
SNAPSHOT = Path(__file__).resolve().parent / "schema_hashes.json"


def _hashes() -> dict[str, str]:
    return {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(SCHEMAS.glob("*.schema.yaml"))
    }


def test_schema_hashes_match_snapshot() -> None:
    expected = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    assert _hashes() == expected, (
        "A schema changed. A released schema is never edited: add a new version file and an ADR, "
        "then update tests/schemas/schema_hashes.json in the same PR."
    )
