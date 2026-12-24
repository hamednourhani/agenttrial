# ADR-0003: Snapshot-First Experiments & Treatment-Neutral Suites

- **Status:** Accepted
- **Date:** 2026-12-24

## Context
Two failure modes undermine longitudinal A/B experiments:
1. **Mid-experiment drift:** Running Arm 1 today and Arm 2 tomorrow against a live external suite directory risks comparing arms against slightly different tasks or scenarios.
2. **Treatment-suite coupling:** Putting guides, skills, or model presets inside `suite.json` forces authors to edit and commit to the suite repo every time they want to test a new treatment.

## Decision
1. **Treatment-neutral Suite Packs:** Keep all treatments (repeatable `--context` files/folders, agent adapter, model, `session_mode`, selected metrics collectors) strictly outside `suite.json` and the Suite Pack directory.
2. **Snapshot-first execution:** On experiment creation, copy the suite's runtime files once into `<runs_root>/<experiment_id>/snapshot/` and record origin metadata (`git_commit`, `git_dirty`, `sha256`, `suite_schema_version`) in `snapshot/provenance.json`. Every arm and run in that experiment reads exclusively from `snapshot/`, re-verifying the directory `sha256` on resume/extend/fork.
3. **Dirty working trees record honestly rather than blocking local iteration:** Uncommitted edits in the external suite repo are frozen as-is in `snapshot/` with `git_dirty: true` (strict enforcement remains available via `--require-clean`).
4. **Mechanically linked `experiment_id`:** Auto-generate `exp_<unique_id>` when `--experiment-id` is omitted; tie every directory, snapshot, treatment file, workspace, code export, and log event to that ID so resuming, extending, or forking requires only `--experiment-id`.
5. **Arbitrary N arms x K runs + separate operational limits:** Snapshot each arm's frozen treatment identity in `treatments/<arm>.json` (and copy ordered repeatable `--context` files preserving relative paths into `treatments/<arm>/context/`). Operational safety limits (`max_iters`, `max_task_tokens`, `auto_smoke_retries`, `step_cap`) are logged on every `task_started.limits` so resuming a stalled arm with raised caps is allowed and recorded visibly via `limits_changed`.

## Consequences & Trade-Offs
- **Pros:** Eliminates mid-experiment drift by construction; supports resuming stalled tasks with adjusted caps transparently; makes every experiment directory self-contained and publishable.
- **Cons:** Slight disk duplication per experiment snapshot (negligible for text tasks and JSON scenarios).

## Revisit When
Only if future suites include multi-gigabyte binary fixtures that require content-addressed deduplication across snapshots.
