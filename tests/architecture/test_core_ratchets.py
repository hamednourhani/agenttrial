"""Ratchets: adapter and vendor terms and module size in core/ and contracts/ may only shrink.

The baseline is ``tests/architecture/baseline.json``. Fix the code first. Raising a value is a
deliberate, reviewed exception that needs an ADR reference in the PR description.
"""

from __future__ import annotations

import json
from typing import Any

from arch_helpers import (
    BASELINE_PATH,
    RATCHET_LAYERS,
    RATCHET_TERMS,
    current_module_metrics,
    term_counts,
)


def _baseline() -> dict[str, Any]:
    return json.loads(BASELINE_PATH.read_text(encoding="utf-8"))


def test_baseline_covers_every_ratchet_term() -> None:
    baseline = _baseline()["terms"]
    for layer in RATCHET_LAYERS:
        assert set(baseline[layer]) == set(RATCHET_TERMS), (
            f"baseline.json terms for {layer}/ must list exactly RATCHET_TERMS"
        )


def test_adapter_and_vendor_terms_in_core_and_contracts_do_not_grow() -> None:
    baseline = _baseline()["terms"]
    worse: list[str] = []
    for layer in RATCHET_LAYERS:
        for term, count in term_counts(layer).items():
            allowed = baseline[layer][term]
            if count > allowed:
                worse.append(f"{layer}/ '{term}': {count} > baseline {allowed}")
    assert not worse, (
        "Core is meant to stay vendor-, adapter-, and language-agnostic (INV-03). New uses: "
        f"{worse}. Move the setting into the adapter's own config, an adapter capability, or "
        "namespaced `extensions`."
    )


def test_core_and_contracts_modules_do_not_grow() -> None:
    baseline = _baseline()
    limits: dict[str, int] = baseline["new_module_limits"]
    worse: list[str] = []
    for module, metrics in current_module_metrics().items():
        allowed = baseline["modules"].get(module, limits)
        for name, value in metrics.items():
            if value > allowed[name]:
                kind = "module" if module in baseline["modules"] else "new module"
                worse.append(f"{kind} {module}: {name} {value} > {allowed[name]}")
    assert not worse, (
        f"Size or complexity grew: {worse}. Split the code (small functions, new module) "
        "instead of raising the baseline."
    )


def test_baseline_has_no_entries_for_deleted_modules() -> None:
    stale = sorted(set(_baseline()["modules"]) - set(current_module_metrics()))
    assert not stale, f"baseline.json lists modules that no longer exist: {stale}"
