# ADR-0008: `treatment/v3` and `--reasoning-effort`

- **Status:** Accepted
- **Date:** 2026-12-27

## Context
Reasoning models exposed over OpenAI-compatible Chat Completions APIs accept an optional `reasoning_effort` parameter (for example, `minimal`, `low`, `medium`, `high` on OpenAI or `none`, `low`, `high`, `max` on DeepSeek). Previously, `direct_api` omitted this parameter and always inherited the provider default (for example, `high` on DeepSeek-V4-Pro), which prevents comparing effort levels as a controlled treatment variable and can make exploratory runs slow and expensive.

`treatment/v2` sets `additionalProperties: false`, so persisting `reasoning_effort` on the frozen treatment identity requires a new schema version.

## Decision
1. **Add `schemas/treatment/v3.schema.json` (leave `v1` and `v2` frozen):**
   - Add `"reasoning_effort": {"type": ["string", "null"], "minLength": 1}` to `required` and `properties`.
   - Use a provider-neutral non-empty string (not a vendor-specific enum) so any OpenAI-compatible provider's effort values work without changing core schemas.
   - Register an in-memory `v2 -> v3` upcaster setting `reasoning_effort` to `null` (chaining cleanly with `v1 -> v2 -> v3`).
2. **Add additive optional field to `TreatmentSpec`:**
   - Append `reasoning_effort: str | None = None` to `contracts.types.TreatmentSpec` and update `tests/contracts/contract_surface.json`. Existing adapters remain source-compatible.
3. **Wire CLI, `direct_api`, and reporting:**
   - Expose `--reasoning-effort <level>` on `agenttrial run` as a frozen treatment flag (rejected with exit `2` / `E_TREATMENT_FROZEN` on resume; empty or whitespace-only values exit `2`).
   - In `direct_api`, include `"reasoning_effort"` in the Chat Completions JSON body only when non-`null`; omit it when unset so provider defaults remain unchanged.
   - Include `"reasoning_effort"` in `report --json` per-arm records and surface `reasoning_effort=<level>` in `REPORT.md` arm notes only when non-`null` (keeping existing `null` reports byte-identical).

## Consequences & Trade-Offs
- **Pros:** Effort level becomes a first-class, frozen, reproducible treatment variable; zero mutation of `v1`/`v2` schemas or existing run artifacts; no provider-specific enums in core.
- **Cons:** Older `agenttrial` releases (`<= v0.3.1`) fail fast on `treatment/v3` files with an upgrade prompt (as designed by ADR-0007). Unknown or unsupported effort strings are rejected by the provider API rather than client-side.

## Revisit When
If a future provider requires a structured nested reasoning object (beyond the OpenAI-compatible `reasoning_effort` string) or separate treatment metadata for thinking budgets, add a new ADR and `treatment/v4`.
