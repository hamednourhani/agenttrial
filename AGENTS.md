# Agent and Contributor Instructions (`agenttrial`)

This file is for **developing `agenttrial`**. If you are **using `agenttrial`** (running experiments, authoring suites, analyzing runs), read [docs/agents/using-agenttrial.md](docs/agents/using-agenttrial.md) instead. (`CLAUDE.md` is a symlink to this file.)

## Toolchain & Pre-Release Status

Python `>= 3.11`, managed with `uv`: `uv sync` · `scripts/check.sh` (single DoD gate) · `uv run agenttrial validate examples/minimal-v1`.
**v1 freeze policy:** Following Phase 1 Step 8 real-suite conformance (`b2b-retail-py`), `v1` schemas and `contracts/*.py` are **frozen** (snapshots: `tests/schemas/schema_hashes.json` and `tests/contracts/contract_surface.json`). Breaking changes require an ADR and a new `v2` schema with an in-memory upcaster.

## Core Principles

1. **Black-box gating only:** Gate experiments strictly on cumulative external behavior ([ADR-0001](docs/adr/0001-pure-runner-and-separate-suites.md)). *(Repo pytest contract/schema/integration tests are required.)*
2. **Extensibility first:** Keep `src/agenttrial/core/` small behind typed `Protocol` contracts, dataclasses, and JSON Schemas ([ADR-0004](docs/adr/0004-pluggable-contracts-and-event-stream-telemetry.md)).
3. **Contract-tested Phase 1:** Ship the exact Phase 1 adapter set and contract-test every boundary against real and stub adapters ([ADR-0004](docs/adr/0004-pluggable-contracts-and-event-stream-telemetry.md)).
4. **Pure runner repo:** Hold only the engine, schemas, tests, docs, and `examples/minimal-v1/` ([ADR-0001](docs/adr/0001-pure-runner-and-separate-suites.md)).
5. **Treatment-neutral suites:** Keep all treatments outside `suite.json`; snapshot under `treatments/<arm>/` ([ADR-0003](docs/adr/0003-snapshot-first-experiments-and-treatment-neutral-suites.md)).
6. **Schema-first:** Validate every external input/output against `schemas/<kind>/vN.schema.json`; consume typed dataclasses only ([ADR-0002](docs/adr/0002-versioned-schemas-and-in-memory-upcaster.md)).
7. **Snapshot-first:** Freeze runtime suite files once into `snapshot/`; run every arm exclusively from it ([ADR-0003](docs/adr/0003-snapshot-first-experiments-and-treatment-neutral-suites.md)).
8. **Zero local paths in outputs:** Scrub workstation paths, `$HOME`, and temp roots from every written file via `PathScrubber` ([docs/reference/schemas.md](docs/reference/schemas.md)).
9. **Honest, unjudged reporting:** Record nulls, negatives, stalls, infra errors, and notes verbatim with no averaging ([ADR-0004](docs/adr/0004-pluggable-contracts-and-event-stream-telemetry.md)).
10. **No silent degradation:** Every caught error maps to a typed outcome and a logged warning or error ([ADR-0006](docs/adr/0006-operator-observability-and-no-silent-degradation.md)).

## Working Agreement

- Keep PRs small and focused; cover every implemented component with unit/contract/integration tests in the same PR, and keep `scripts/check.sh` passing on GitHub Actions CI.
- **Stop and ask** before expanding Phase 1 scope (adapters: `local_git`, `direct_api`, `python_callable`, `python_subprocess`, `baseline_git`, `python_ast`, `stub`; CLI: `validate`, `inspect`, `adapters`, `schemas`, `run`, `status`, `report`, `guide`; skills: `suite-design` and `run-experiment` in `.claude/skills/`, plain Markdown, no CLI command or dependency).
- When a check fails, fix the code. Editing checks/snapshots or adding `noqa`, `type: ignore`, `skip`, or `xfail` requires PR justification (and an ADR for snapshot files).
- **Precedence on conflict:** accepted ADR -> `docs/reference/` -> `docs/adapters/` -> `docs/guides/`.
- **Design proposals are not rules:** `docs/design/` holds draft RFCs. Read them for direction, but follow only accepted ADRs and `docs/reference/`. Propose architecture changes as a new RFC PR.
- Stdlib `logging` only; no `print` outside CLI output (`ruff` `T20`); no swallowed exceptions (`BLE001`, `S110`, `S112`, `TRY`).

## Enforcement & Definition of Done

Run **`scripts/check.sh`** (must exit `0`; docs-only PRs run doc/hygiene checks):
- Tests, lint, types: `pytest`, `ruff check`, `pyright`.
- Architecture: `import-linter` (`core` -> `contracts` only; adapters independent; `report` off workspaces), stdlib-only `contracts/` AST check, vendor/domain denylist, dependency allow-list.
- Drift guards: `contract_surface.json` & `schema_hashes.json` snapshots, registry completeness, tagged JSON examples validate, doc `agenttrial` bash commands parse cleanly, relative links & `#anchor` slugs resolve.
- Hygiene: zero long dashes (ASCII `-` only), zero real local paths/secrets, zero generated artifacts tracked, zero personal info (email addresses, credentials in URLs, `file:///` links), and zero terms from the local gitignored `.private-denylist` (or the file named by `AGENTTRIAL_PRIVATE_DENYLIST`). Never write private terms into a tracked file, including tests.

## Doc Routing Table

| Task Trigger | Read First |
| --- | --- |
| Editing `src/agenttrial/contracts/` or factories | [docs/reference/contracts.md](docs/reference/contracts.md) |
| Adding or editing JSON Schemas or `PathScrubber` | [docs/reference/schemas.md](docs/reference/schemas.md) |
| Adding or changing CLI commands, flags, `--json`, or exit codes | [docs/reference/cli.md](docs/reference/cli.md) |
| Changing logging, console output, `.logs/`, or `status` states | [docs/reference/observability.md](docs/reference/observability.md) |
| Implementing or changing a Phase 1 adapter | `docs/adapters/<name>.md` |
| Changing loop, resume, fork, locking, threat model, or layout | [docs/architecture.md](docs/architecture.md) |
| Checking terminology | [docs/GLOSSARY.md](docs/GLOSSARY.md) |
| Verifying or changing the `suite-design` or `run-experiment` skills (`.claude/skills/`) | [.claude/skills/suite-design/SKILL.md](.claude/skills/suite-design/SKILL.md) · [.claude/skills/run-experiment/SKILL.md](.claude/skills/run-experiment/SKILL.md) |
| Changing a `Protocol`, schema major version, or principle | [docs/adr/README.md](docs/adr/README.md) (append-only ADR first) |
| Planning a cross-cutting architecture change | [docs/design/README.md](docs/design/README.md) (draft RFCs, not binding) |
