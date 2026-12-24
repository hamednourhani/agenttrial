"""Frozen v1 drift guard for src/agenttrial/contracts/ public surface.

Frozen after Phase 1 Step 8 real-suite conformance.
Breaking changes require an ADR and a new v2 schema/contract with an in-memory upcaster.
"""

from __future__ import annotations

import dataclasses
import inspect
import json
from pathlib import Path
from typing import Any, get_args, get_origin

import agenttrial.contracts as contracts

SNAPSHOT_PATH = Path(__file__).resolve().parent / "contract_surface.json"


def compute_contract_surface() -> dict[str, Any]:
    """Build a deterministic JSON-serializable summary of ``agenttrial.contracts.__all__``."""
    surface: dict[str, Any] = {}
    for name in sorted(contracts.__all__):
        obj = getattr(contracts, name)
        if dataclasses.is_dataclass(obj) and isinstance(obj, type):
            fields = [
                {
                    "name": f.name,
                    "type": str(f.type),
                    "has_default": (
                        f.default is not dataclasses.MISSING
                        or f.default_factory is not dataclasses.MISSING
                    ),
                }
                for f in dataclasses.fields(obj)
            ]
            surface[name] = {"kind": "dataclass", "fields": fields}
        elif isinstance(obj, type) and getattr(obj, "_is_protocol", False):
            methods: dict[str, str] = {}
            for attr_name, member in sorted(vars(obj).items()):
                if attr_name.startswith("_"):
                    continue
                if inspect.isfunction(member):
                    methods[attr_name] = str(inspect.signature(member))
            surface[name] = {"kind": "protocol", "methods": methods}
        elif get_origin(obj) is not None:
            surface[name] = {
                "kind": "alias",
                "origin": getattr(get_origin(obj), "__name__", str(get_origin(obj))),
                "args": [repr(a) for a in get_args(obj)],
            }
        else:
            surface[name] = {"kind": "other", "repr": repr(obj)}
    return surface


def test_contract_surface_matches_snapshot() -> None:
    expected = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    actual = compute_contract_surface()
    assert actual == expected, (
        "agenttrial.contracts public surface drifted from frozen v1 contract_surface.json. "
        "Breaking changes require an ADR and a new v2 contract/upcaster."
    )
