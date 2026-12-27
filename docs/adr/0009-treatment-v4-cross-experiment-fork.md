# ADR-0009: `treatment/v4` and Cross-Experiment `--fork-from`

- **Status:** Accepted
- **Date:** 2026-12-27

## Context
`--fork-from <arm>[:<run_id>][@<task_id>]` previously resolved fork sources strictly inside the same `--experiment-id`. Running a follow-up study from an earlier experiment's checkpoint (for example, testing a larger model on a decayed codebase built by a baseline experiment) forced mixing unrelated arms into the baseline experiment's `run-log.jsonl` and `REPORT.md`.

`treatment/v3` sets `additionalProperties: false` on `$defs.fork_origin`, so recording a cross-experiment `experiment_id` on `forked_from` requires a new schema version.

## Decision
1. **Add `schemas/treatment/v4.schema.json` (leave `v1`, `v2`, and `v3` frozen):**
   - Set `"schema_version": {"const": "4"}`.
   - Add `"experiment_id": {"type": ["string", "null"], "pattern": "^[a-z0-9][a-z0-9._-]{0,63}$"}` to `$defs.fork_origin.required` and `$defs.fork_origin.properties`.
   - Register an in-memory `v3 -> v4` upcaster that sets `schema_version = "4"` and, when `forked_from` is non-`null`, defaults `forked_from.experiment_id` to `null` (chaining cleanly from `v1 -> v2 -> v3 -> v4`).
2. **Add additive optional field to `ForkOrigin`:**
   - Append `experiment_id: str | None = None` to `contracts.types.ForkOrigin` and update `tests/contracts/contract_surface.json`. Existing consumers remain source-compatible.
3. **Extend `--fork-from` syntax and snapshot cloning:**
   - Accept optional `<source_experiment_id>/` prefix: `--fork-from [<source_exp>/]<arm>[:<run_id>][@<task_id>]`.
   - When the target experiment does not yet exist and `--suite` is omitted, clone the verified source `snapshot/` via `Snapshotter.clone_snapshot()` preserving `suite` provenance (including `suite_sha256`).
   - Verify `source_prov.suite.sha256 == target_prov.suite.sha256`, check the source experiment's treatments and lock, require the source `.workspaces/<arm>/<run_id>/.git` directory to exist (hinting to restore from a git bundle when missing), and clone history preserving exact parent SHAs.
   - Normalize `source_experiment_id` to `None` when it matches the target `--experiment-id` so same-experiment forks keep identical semantics and output.
4. **Update reporting:**
   - Include `"experiment_id"` on `forked_from` in `report --json`.
   - Render `Forked from <source_exp>/<arm> at <task>` when `experiment_id` is non-`null`, keeping `Forked from <arm> at <task>` unchanged when `null`.
   - Target experiments remain 100% readable standalone by `report` and `status` even after the source experiment directory is moved or deleted.

## Consequences & Trade-Offs
- **Pros:** Keeps baseline experiments pure (one question per experiment folder), preserves cryptographic suite-SHA and git-commit provenance across experiments, and makes forked follow-ups independently reproducible and readable.
- **Cons:** Older `agenttrial` releases (`<= v0.4.0`) fail fast on `treatment/v4` files with an upgrade prompt (as designed by ADR-0007). Restoring a missing source workspace from an archived `.bundle` remains an explicit user step.

## Revisit When
If cross-runs-root forks or automated bundle restoration become necessary for a real experiment, extend with a new ADR rather than weakening snapshot verification.
