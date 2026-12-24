"""Frozen v1 schema hash drift guard, registry completeness, and simulated v2 upcast tests."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

from agenttrial.core import SchemaRegistry, SuiteSpec

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMAS_DIR = REPO_ROOT / "schemas"
EXAMPLE_SUITE = REPO_ROOT / "examples" / "minimal-v1" / "suite.json"
HASHES_PATH = Path(__file__).resolve().parent / "schema_hashes.json"


def compute_schema_hashes() -> dict[str, str]:
    """Compute SHA-256 hex digests for every schema file under ``schemas/``."""
    hashes: dict[str, str] = {}
    for schema_file in sorted(SCHEMAS_DIR.glob("*/*.schema.json")):
        rel = schema_file.relative_to(REPO_ROOT).as_posix()
        hashes[rel] = hashlib.sha256(schema_file.read_bytes()).hexdigest()
    return hashes


def test_schema_hashes_match_snapshot() -> None:
    expected = json.loads(HASHES_PATH.read_text(encoding="utf-8"))
    actual = compute_schema_hashes()
    assert actual == expected, (
        "Schema files drifted from frozen v1 schema_hashes.json. "
        "Breaking changes require an ADR and a new v2 schema with an in-memory upcaster."
    )


def test_registry_completeness_matches_disk() -> None:
    registry = SchemaRegistry()
    disk_kinds: dict[str, list[str]] = {}
    for schema_file in sorted(SCHEMAS_DIR.glob("*/v*.schema.json")):
        kind = schema_file.parent.name
        version = schema_file.stem.removesuffix(".schema").removeprefix("v")
        disk_kinds.setdefault(kind, []).append(version)

    supported = registry.supported_versions()
    assert supported == {k: sorted(v, key=int) for k, v in sorted(disk_kinds.items())}
    assert set(supported.keys()) == registry.registered_parsers()


def test_simulated_v2_upcast_chain() -> None:
    v1_schema = json.loads((SCHEMAS_DIR / "suite" / "v1.schema.json").read_text(encoding="utf-8"))
    v2_schema = copy.deepcopy(v1_schema)
    v2_schema["properties"]["schema_version"] = {"const": "2"}
    v2_schema["properties"]["description"] = {"type": "string"}
    v2_schema["required"] = [*v2_schema["required"], "description"]

    def upcast_suite_v1_to_v2(payload: dict[str, Any]) -> dict[str, Any]:
        upgraded = copy.deepcopy(payload)
        upgraded["schema_version"] = "2"
        upgraded["description"] = upgraded["title"]
        return upgraded

    registry = SchemaRegistry(autoload=False)
    registry.register_version("suite", "1", v1_schema)
    registry.register_version("suite", "2", v2_schema, is_latest=True)
    registry.register_upcaster("suite", "1", "2", upcast_suite_v1_to_v2)

    raw_v1 = json.loads(EXAMPLE_SUITE.read_text(encoding="utf-8"))
    suite: SuiteSpec = registry.load("suite", raw_v1)
    assert isinstance(suite, SuiteSpec)
    assert suite.schema_version == "2"
    assert suite.suite_id == "minimal-v1"
