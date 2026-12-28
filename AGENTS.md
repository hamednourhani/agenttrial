# Agent and Contributor Instructions (`agenttrial`)

This file is for **developing `agenttrial`**. If you are **using `agenttrial`** (running experiments, authoring suites, analyzing runs), read [docs/agents/using-agenttrial.md](docs/agents/using-agenttrial.md) instead. `CLAUDE.md` is a symlink to this file. Folders with their own rules (`src/agenttrial/core/`, `contracts/`, `adapters/`, `tests/`) carry a short `AGENTS.md` (+ `CLAUDE.md` symlink) that adds to this one.

## Toolchain

Python `>= 3.11`, managed with `uv`: `uv sync` · `scripts/check.sh` (single DoD gate) · `uv run agenttrial validate examples/minimal-v1`.
**Freeze policy:** released schemas and `contracts/*.py` are frozen (snapshots: `tests/schemas/schema_hashes.json`, `tests/contracts/contract_surface.json`). Breaking changes need an ADR and a new schema version with an in-memory upcaster.

## Invariants

Governance model: [ADR-0010](docs/adr/0010-invariant-governance-and-gatekeeper.md). Each invariant names its reason, what enforces it, and where the thing belongs instead. "Gatekeeper" means the pre-PR review in [.claude/skills/gatekeep/SKILL.md](.claude/skills/gatekeep/SKILL.md); it covers what no test can check yet.

- **INV-01 Black-box gating only.** Experiments gate on cumulative external behavior, never on internal structure ([ADR-0001](docs/adr/0001-pure-runner-and-separate-suites.md)). *Enforced by:* gatekeeper. *Instead:* structural signals go to non-gating `Metrics`.
- **INV-02 Dependency direction.** `contracts/` is a stdlib-only leaf; `core/` imports only `contracts/`; adapters import only `contracts/` and never each other; `report/` never imports adapters or `cli`. *Enforced by:* `import-linter` contracts in `pyproject.toml`, `test_contracts_imports_are_stdlib_or_internal`. *Instead:* wire adapters only in the composition root (`cli.py`).
- **INV-03 Core is vendor-, adapter-, and language-agnostic.** No adapter names, provider or transport details, or language-specific parsing in `core/` or `contracts/` ([ADR-0004](docs/adr/0004-pluggable-contracts-and-event-stream-telemetry.md)). *Enforced by:* `test_src_has_no_forbidden_terms` (domain terms), `test_adapter_and_vendor_terms_in_core_and_contracts_do_not_grow` and `test_core_and_contracts_modules_do_not_grow` (ratchets in `tests/architecture/baseline.json`), `test_a_new_language_runs_a_whole_experiment_through_public_contracts` (an out-of-tree adapter set for a non-Python language runs end to end with no core change), gatekeeper (the rest; known leaks are listed in [RFC-0003](docs/design/0003-agent-context-and-governance.md) section 2 and must not grow). *Instead:* adapter-owned config, adapter capabilities, or namespaced `extensions` (as #35 did).
- **INV-04 Contracts change only deliberately.** Frozen dataclasses; the public surface is snapshotted. *Enforced by:* `test_contract_surface_matches_snapshot`, `test_contract_dataclasses_are_frozen_with_expected_defaults`, `CODEOWNERS`. *Instead:* an ADR first, then the change and the snapshot in the same PR.
- **INV-05 Schema-first and versioned.** Validate every external input/output against `schemas/<kind>/vN.schema.json`; never edit a released schema ([ADR-0002](docs/adr/0002-versioned-schemas-and-in-memory-upcaster.md)). *Enforced by:* `test_schema_hashes_match_snapshot`, `test_registry_completeness_matches_disk`, upcast tests in `tests/schemas/test_schema_forward_backward.py`, `test_status_reads_the_published_run` and `test_a_new_experiment_can_fork_from_the_published_run` (frozen runs from every release, `tests/compat/`). *Instead:* new version file + upcaster + ADR, with `schema_hashes.json`, the registry, and `docs/reference/schemas.md` updated in the same PR; every published run log and treatment must stay readable. (No folder-level file in `schemas/`: that folder ships inside the wheel.)
- **INV-06 Snapshot-first, treatment-neutral suites.** Treatments never live in `suite.json`; every arm runs only from the frozen `snapshot/` ([ADR-0003](docs/adr/0003-snapshot-first-experiments-and-treatment-neutral-suites.md)). *Enforced by:* `test_snapshotter_atomic_create_excludes_non_runtime_and_verifies_sha`, `test_delete_source_suite_and_context_then_resume_with_notes_and_frozen_guard`, `test_a_modified_snapshot_is_refused_before_the_agent_runs`, `test_resume_discards_the_partial_edits_and_starts_a_fresh_attempt`.
- **INV-07 Blind delivery.** The agent never sees scenarios, hooks, or future tasks. *Enforced by:* `test_agent_never_sees_scenarios_hooks_or_other_task_files`, `test_prompt_contains_only_the_current_task` (engine, any adapter), `test_feedback_is_capped_and_failures_beyond_the_cap_are_not_revealed` and `test_feedback_turn_does_not_contain_a_later_task_or_its_files` (gate-feedback turns), `test_direct_api_full_run_over_loopback_http` (direct_api wire).
- **INV-08 Zero local paths or secrets in outputs.** Every written file passes through `PathScrubber`. *Enforced by:* `test_path_scrubber_*`, `test_event_logger_scrubs_validates_and_round_trips`, `test_engine_log_http_writes_context_for_every_task_and_scrubs_secrets`, `test_secrets_and_paths_injected_through_every_channel_never_reach_artifacts`.
- **INV-09 Honest, unjudged reporting.** Nulls, negatives, stalls, and infra errors are recorded verbatim, with no averaging or labels ([ADR-0004](docs/adr/0004-pluggable-contracts-and-event-stream-telemetry.md)). *Enforced by:* gatekeeper.
- **INV-10 No silent degradation.** Every caught error maps to a typed outcome plus a logged warning or error ([ADR-0006](docs/adr/0006-operator-observability-and-no-silent-degradation.md)). *Enforced by:* `test_no_silent_degradation_*`, `ruff` `BLE001`/`S110`/`S112`/`TRY`.
- **INV-11 Nothing private in the repo.** No secrets, local paths, personal info, or private terms in any tracked file. *Enforced by:* `tests/contracts/test_hygiene_and_denylist.py` (with the local, gitignored `.private-denylist`).
- **INV-12 Minimal runtime dependencies.** *Enforced by:* `test_runtime_dependencies_match_allowlist` (`tests/allowed_deps.txt`).
- **INV-13 Docs, skills, and changelog move with the code.** User-visible changes update `docs/`, `README.md`, `.claude/skills/`, and `CHANGELOG.md` in the same PR. *Enforced by:* `tests/schemas/test_docs_integrity.py` (links, anchors, examples, CLI commands), `tests/architecture/test_doc_facts.py` (ADR index and ranges, adapter and skill lists, schema kinds), gatekeeper (the rest).

## Working Agreement

- Keep PRs small and focused; cover every change with unit, contract, or integration tests in the same PR. The offline end-to-end runs (real `agenttrial` executable, loopback `direct_api` endpoint) live in `tests/wiring/` and run in `scripts/check.sh`; extend them when you change what they cover, and run an offline end-to-end check by hand for any runtime path they do not cover.
- **Before opening a PR, run the gatekeeper** ([.claude/skills/gatekeep/SKILL.md](.claude/skills/gatekeep/SKILL.md)). In Claude Code a hook blocks `gh pr create` until it has passed on the current commit.
- **Stop and ask** before: adding adapters, CLI commands, or skills; changing a `Protocol`, a schema, or an invariant; editing snapshots or check baselines; adding `noqa`, `type: ignore`, `skip`, or `xfail`. Current adapters: `local_git`, `direct_api`, `python_callable`, `python_subprocess`, `command`, `baseline_git`, `python_ast`, `stub`. Current skills: `suite-design`, `run-experiment` (for users), `gatekeep` (for contributors).
- When a check fails, fix the code, not the check.
- **Precedence on conflict:** accepted ADR -> `docs/reference/` -> `docs/adapters/` -> `docs/guides/`.
- **Design proposals are not rules:** `docs/design/` holds draft RFCs. Read them for direction, but follow only accepted ADRs and `docs/reference/`. Propose architecture changes as a new RFC PR.
- Stdlib `logging` only; no `print` outside CLI output (`ruff` `T20`); no swallowed exceptions.
- PR descriptions end after the verification section; no tool-promotion lines.

## Enforcement & Definition of Done

Run **`scripts/check.sh`** (must exit `0`): `ruff`, `pyright`, `import-linter`, `validate minimal-v1`, `pytest` (contracts, schemas, docs integrity, hygiene, skills, integration). Then run the gatekeeper. CI runs `scripts/check.sh` plus `pip-audit` and CodeQL.

## Doc Routing Table

| Task Trigger | Read First |
| --- | --- |
| Editing `src/agenttrial/contracts/` or factories | [docs/reference/contracts.md](docs/reference/contracts.md) |
| Adding or editing JSON Schemas or `PathScrubber` | [docs/reference/schemas.md](docs/reference/schemas.md) |
| Adding or changing CLI commands, flags, `--json`, or exit codes | [docs/reference/cli.md](docs/reference/cli.md) |
| Changing logging, console output, `.logs/`, or `status` states | [docs/reference/observability.md](docs/reference/observability.md) |
| Implementing or changing an adapter | `docs/adapters/<name>.md` |
| Changing loop, resume, fork, locking, threat model, or layout | [docs/architecture.md](docs/architecture.md) |
| Checking terminology | [docs/GLOSSARY.md](docs/GLOSSARY.md) |
| Changing the user skills (`.claude/skills/`) | [.claude/skills/suite-design/SKILL.md](.claude/skills/suite-design/SKILL.md) · [.claude/skills/run-experiment/SKILL.md](.claude/skills/run-experiment/SKILL.md) |
| Opening a PR or cutting a release | [.claude/skills/gatekeep/SKILL.md](.claude/skills/gatekeep/SKILL.md) |
| Changing a `Protocol`, schema major version, or invariant | [docs/adr/README.md](docs/adr/README.md) (append-only ADR first) |
| Planning a cross-cutting architecture change | [docs/design/README.md](docs/design/README.md) (draft RFCs, not binding) |
