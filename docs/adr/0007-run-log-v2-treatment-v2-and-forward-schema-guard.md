# ADR-0007: `run-log/v2`, `treatment/v2`, and Forward-Schema Startup Guard

- **Status:** Accepted
- **Date:** 2026-12-25

## Context
Three real-world gaps surfaced during longitudinal multi-arm runs after `v0.1.0` / `v0.2.0`:
1. **Phantom `limits_changed` diffs on resume:** `run-log/v1` `task_started.limits` recorded only `{max_iters, max_task_tokens, auto_smoke_retries, step_cap}` with `additionalProperties: false`. Because initial `--request-timeout` and `--provider-retries` were not persisted, resuming an arm started with non-default HTTP settings compared against hardcoded defaults and emitted false `limits_changed` notes.
2. **Arm-level human descriptions:** Multi-arm experiments benefit from a short, frozen description on each arm (stored in `treatments/<arm>/treatment.json` and surfaced in `REPORT.md`, `report --json`, and `status --json`). `treatment/v1` also uses `additionalProperties: false`.
3. **Forward-schema compatibility:** As schemas advance (`v1 -> v2 -> v3`), an older runner encountering a newer experiment file (including a sibling arm's `treatment.json`) must fail immediately on startup with a clear upgrade prompt instead of emitting a generic error or mutating the log.

## Decision
1. **Add `schemas/run-log/v2.schema.json` (leave `v1` frozen):**
   - Extend `task_started.limits` with `request_timeout: number | null` (`exclusiveMinimum: 0`) and `provider_retries: integer | null` (`minimum: 0`).
   - Register a built-in in-memory `v1 -> v2` upcaster setting both fields to `null` for historical `v1` events so existing logs load without fabricating defaults.
   - Store `request_timeout` and `provider_retries` on `core.models.TaskStartedEvent` (keeping `contracts.types.TaskLimits` untouched). On resume, diff `request_timeout` and `provider_retries` only when a prior non-`null` value was recorded.
   - Mixed `v1` and `v2` JSONL lines inside the same `run-log.jsonl` are natively supported so new `v2` arms can be added to existing `v1` experiments without rewriting history.
2. **Add `schemas/treatment/v2.schema.json` (leave `v1` frozen):**
   - Add `description: string | null` to `treatment/v2`, upcasting `v1` treatments in memory to `description: null`.
   - Add additive optional field `description: str | None = None` to `contracts.types.TreatmentSpec` (updating `tests/contracts/contract_surface.json`; backwards-compatible for existing adapters).
   - Expose `--arm-description` on `agenttrial run` as a frozen treatment flag (rejected with `E_TREATMENT_FROZEN` on resume and scrubbed via `PathScrubber`).
3. **Fail fast on newer schema versions:**
   - Raise `UnsupportedSchemaVersionError` (subclass of `SchemaValidationError`, exit `3` with upgrade hint) whenever any file declares a numeric `schema_version` higher than the runner's latest supported version for that kind.
   - Preflight-check all existing `treatments/*/treatment.json` files on startup in `run`, `status`, and `report`, and never append a `runner_error` note to `run-log.jsonl` when schema validation fails.

## Consequences & Trade-Offs
- **Pros:** Exact, honest resume diffs; first-class arm descriptions; zero mutation of frozen `v1` files or historical logs; mixed `v1`+`v2` experiments work seamlessly; future `v3+` bumps fail immediately with clear upgrade guidance.
- **Cons:** Older `agenttrial` releases (`<= v0.2.0`) cannot read `v2` lines once appended to an existing `run-log.jsonl` (users simply stay on `v0.3.0+`). Adding `TreatmentSpec.description` updates `contract_surface.json`, though with a default value so existing adapters need no changes.

## Revisit When
If a future schema version changes `TaskLimits` or introduces non-additive contract changes, write a new ADR and follow the same versioned schema + upcaster pattern.
