# ADR-0011: Adapter-Owned `agent_config` and `treatment/v5`

- **Status:** Proposed (written by the unattended refactor session; the user accepts it by merging)
- **Date:** 2026-12-28
- **Enforced by:** `tests/compat/test_published_runs_stay_readable.py`, `tests/schemas/test_schema_forward_backward.py`, `tests/architecture/test_core_ratchets.py`, `test_a_new_language_runs_a_whole_experiment_through_public_contracts`. The PR that implements this ADR adds three more tests, named under Decision item 11.

## Context
`TreatmentSpec` (`contracts/types.py`) carries settings that belong to one agent adapter: `provider`, `base_url`, `base_url_label`, `base_url_sha256`, `api_key_env`, `temperature`, `reasoning_effort`, `prompt_template_version`, `prompt_sha256`, `tool_set_version`, `tool_schema_sha256`, `stub_script_sha256` and `pricing` (`PricingSnapshot`). The treatment schema went `v2 -> v3 -> v4` in one day, once for an agent setting (`reasoning_effort`, ADR-0008). The Wave 1 roadmap ([RFC-0002](../design/0002-capability-roadmap.md) Pillar B) adds prompt caching, cache-write pricing and tool profiles, which would bump the core schema again. This breaks INV-03 ([RFC-0003](../design/0003-agent-context-and-governance.md) leak 1).

Cost is already computed inside the agent adapter (`direct_api.compute_cost_usd`); core only sums `ExecutionTelemetry.cost_usd`. What core does with `pricing` is carry it and log a "pricing unknown" warning.

## Decision
1. **Core treatment identity stays:** `experiment_id`, `arm`, `description`, `agent` (adapter name), `model`, `max_response_tokens`, `session_mode`, `feedback_formatter_version`, `context`, `context_skipped`, `metrics_collectors`, `forked_from`. `model` stays because every agent has one, the report groups by it and the engine compares it with the served model; `max_response_tokens` stays because the engine owns the per-task limits and the `--max-response-tokens` resume override.
2. **Everything else moves into `agent_config`:** an opaque JSON object owned by the agent adapter. The treatment also records `agent_config_version` (the adapter's config schema version) and `agent_config_sha256` (SHA-256 of the canonical JSON: sorted keys, compact separators). `core/` and `contracts/` never read keys inside it.
3. **Adapters publish their config schema.** `AdapterRegistry.register_agent(name, factory, config_schema=None, config_version="1")`. A new registry method validates a mapping against the adapter's schema. An adapter registered without a `config_schema` accepts any object (same as `register_smoke_check`). The engine validates `agent_config` when it creates an arm, **before** the agent is built, and fails with `AdapterConfigError` (typed, names the adapter and the field). `direct_api` owns: `provider`, `base_url`, `base_url_label`, `base_url_sha256`, `api_key_env`, `temperature`, `reasoning_effort`, `prompt_template_version`, `prompt_sha256`, `tool_set_version`, `tool_schema_sha256` and `pricing`. `stub` owns `stub_script_sha256` and accepts the other legacy keys.
4. **Cost and pricing belong to the adapter.** `PricingSnapshot` leaves `contracts/`; `direct_api` keeps its own pricing record inside `agent_config.pricing`. Core only sums reported costs and reports `n/a` when an adapter reports none. The "pricing unknown" warning (same text) is logged by the adapter when it is created, not by the engine.
5. **Null handling.** `agent_config` never contains `null` values: the writer and the upcaster both drop them (an adapter reads an absent key as `null`), so the same settings always hash the same.
6. **Agent factory.** `AgentFactory` keeps its signature: the factory reads `treatment.agent_config`. No `Protocol` changes.
7. **`schemas/treatment/v5.schema.json`** (v1 to v4 stay frozen) requires the core fields above plus `agent_config_version`, `agent_config` (object) and `agent_config_sha256`. The `v4 -> v5` upcaster is name-free: every v4 key that is not a core v5 key moves into `agent_config`, keys whose value is `null` are dropped, `agent_config_version` is `"1"`, and the hash is computed from the result. Upcasting chains from v1.
8. **CLI is unchanged for users.** `cli.py` (the composition root) maps `--base-url`, `--api-key-env`, `--temperature`, `--reasoning-effort`, `--price-*` and the stub script into `agent_config`. On resume it reads the frozen `agent_config` for the API key variable and base URL.
9. **Report:** the report reads `model` from the treatment. It also shows `reasoning_effort` from `agent_config` when present. This is a named exception (display only, `report/` is outside `core/` and `contracts/`); an adapter-provided display hook is the alternative and is an open question for the user.
10. **Run log:** unchanged (`run-log/v2`).
11. **New tests with the implementation:** `test_treatment_has_no_vendor_fields`, `test_agent_config_is_validated_before_the_agent_runs`, `test_treatment_v4_upcasts_to_v5_agent_config`.

## Consequences & Trade-Offs
- **Pros:** a new model or agent setting changes only an adapter and its config schema, never a core schema. Wave 1 core schema changes are limited to lifecycle settings. Core and contracts lose the vendor terms counted by the ratchet.
- **Cons:** the public Python types change (`TreatmentSpec`, `TreatmentInput`, `PricingSnapshot` removed). Out-of-tree code that builds a `TreatmentSpec` must adapt. Saved data is not broken: every older treatment is upcast in memory. Older releases (`<= v0.6.1`) refuse `treatment/v5` with the upgrade prompt from ADR-0007. This is a pre-1.0 contract change, so the release that ships it needs a new minor version at least; the user picks the number.
- **Risk:** forks and resumes of old runs must keep working; the compatibility corpus (v0.1.0 to v0.6.0) is the check.

## Revisit When
If two agent adapters need a shared, typed setting (for example a cost field every report must show), promote that one field to core with its own ADR instead of reading keys inside `agent_config`.
