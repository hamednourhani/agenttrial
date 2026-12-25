# ADR-0005: Session Default, Limits vs Identity, Resume & Fork Semantics

- **Status:** Accepted
- **Date:** 2026-12-24

## Context
Running longitudinal experiments surfaced four coupled lifecycle needs:
1. Unbounded in-memory conversation history across 37+ tasks risks context overflow and breaks resume parity whenever a process stops between tasks.
2. Safety caps (like token budgets) sometimes need raising after a stall without invalidating the arm's treatment identity.
3. Resuming an arm should never require re-typing treatment flags or re-reading live `--context` files from disk.
4. Mid-stream treatment swaps and reusing paid task prefixes require branching a new arm from an existing passed-task commit without complex cost-blending engines.

## Decision
1. **`session_mode` defaults to `cold_per_task`:** Fresh session per `(task_id, attempt)`, continuous across iterations within it. `direct_api` supports `cold_per_task` in Phase 1 and rejects unsupported modes with exit `2`. Cross-task memory remains an explicit opt-in capability for future agents that manage compaction.
2. **Separate treatment identity from operational limits:** Treatment identity is frozen in `treatments/<arm>/treatment.json`. Operational limits (`max_iters`, `max_task_tokens`, `auto_smoke_retries`, `step_cap`) are logged on every `task_started.limits` and may change on resume, emitting `experiment_note(note_kind="limits_changed")`.
3. **Attempt/resume state machine:** Stop on the first non-passed task (`context_overflow` added as a stall reason; `infra_error` stays distinct, exit `7`). Resume loads treatment identity from disk (never re-reads live `--context`), resets workspace to `base_commit`, and increments `attempt`. Report token/cost totals sum all `iteration_finished` events.
4. **Simple `--fork-from`:** History-preserving clone (`git clone --no-hardlinks` equivalent) requiring the source lock to be free. Stores `forked_from` (including `inherited_task_ids`) in `treatments/<new_arm>/treatment.json` and emits `arm_forked`. Reports simply print `Forked from <arm> at <task>` and list the new arm's own tasks honestly.

## Consequences & Trade-Offs
- **Pros:** Safe, reproducible default matching cold-start task evolution; transparent cap adjustments; frictionless resume without drift; practical arm branching with minimal complexity.
- **Cons:** Forked arms do not attempt to blend or prorate prefix cost into their own totals (readers see the fork marker clearly instead).

## Revisit When
When Phase 2 external CLI agents introduce native persistent memory or compaction strategies, add an ADR defining treatment-level cross-task session semantics.

## Amendments
- **2026-12-24 (pre-`v0.1`, review 4 B1/B2):** Added optional `"base_url": string | null` to `treatment/v1` (normalized with query strings, fragments, and userinfo stripped) so resuming a `direct_api` arm preserves non-default schemes, ports, and paths verbatim instead of reconstructing from `base_url_label`. For `stub` arms, the script file is snapshotted at `treatments/<arm>/stub_script.json` at create time so resume/extend works without passing `--stub-script`.
- **2026-12-25 (`v0.1.0` / `v0.2.0`):** Made `--max-response-tokens`, `--request-timeout`, and `--provider-retries` overridable on resume with unified `limits_changed` logging (`v0.1.0`, zero `v1` schema changes), and raised the default operational safety caps centralized in `contracts/defaults.py` (`v0.2.0`).
