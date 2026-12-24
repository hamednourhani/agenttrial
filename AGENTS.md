# Agent and Contributor Instructions (`agenttrial`)

`CLAUDE.md` is a symlink to this file. Keep every change aligned with these rules and the routing table below.

## Toolchain & Commands

Python `>= 3.11`, managed with `uv`:
- `uv sync` - install dependencies
- `uv run pytest` - run unit, contract, schema, and integration tests
- `uv run ruff check` - lint and style check
- `uv run pyright` - strict static type check
- `uv run agenttrial validate examples/minimal-v1` - validate bundled toy fixture

## Core Principles

1. **Black-box gating only:** Gate experiments strictly on cumulative external behavior ([ADR-0001](docs/adr/0001-pure-runner-and-separate-suites.md)). *(This concerns experiment gating; repository pytest contract, schema, and integration tests are required.)*
2. **Extensibility first:** Keep `src/agenttrial/core/` small and decoupled behind typed `Protocol` contracts, canonical dataclasses, and JSON Schemas ([ADR-0004](docs/adr/0004-pluggable-contracts-and-event-stream-telemetry.md)).
3. **Contract-tested Phase 1:** Ship the exact Phase 1 adapter set below and contract-test every boundary against both real and stub adapters ([ADR-0004](docs/adr/0004-pluggable-contracts-and-event-stream-telemetry.md)).
4. **Pure runner repository:** Keep `agenttrial` free of real experiment suites; hold only the engine, schemas, tests, docs, and `examples/minimal-v1/` ([ADR-0001](docs/adr/0001-pure-runner-and-separate-suites.md)).
5. **Treatment-neutral suites:** Keep all treatments (`--context`, model, agent, caps) outside `suite.json` and snapshot them under `treatments/<arm>/` ([ADR-0003](docs/adr/0003-snapshot-first-experiments-and-treatment-neutral-suites.md)).
6. **Schema-first with upcasting:** Validate every external input and output against `schemas/<kind>/vN.schema.json` and consume typed dataclasses only ([ADR-0002](docs/adr/0002-versioned-schemas-and-in-memory-upcaster.md)).
7. **Snapshot-first execution:** Freeze runtime suite files once into `snapshot/` on experiment creation and execute every arm exclusively from that snapshot ([ADR-0003](docs/adr/0003-snapshot-first-experiments-and-treatment-neutral-suites.md)).
8. **Zero local paths in outputs:** Scrub workstation paths, `$HOME`, and temp roots from every persisted artifact; never write local paths or secrets ([docs/reference/schemas.md](docs/reference/schemas.md)).
9. **Honest, unjudged reporting:** Record nulls, negatives, stalls, infra errors, and limit changes verbatim with zero pre-judged labels or cross-run averaging ([ADR-0004](docs/adr/0004-pluggable-contracts-and-event-stream-telemetry.md)).

## Layer & Dependency Rules

- `src/agenttrial/contracts/` depends on Python stdlib only.
- `src/agenttrial/core/` imports `contracts/` and registry/schema utilities; resolve adapters exclusively via `AdapterRegistry`.
- `src/agenttrial/adapters/` implements `contracts/`; adapters stay independent of one another.
- `src/agenttrial/report/` reads `run-log.jsonl`, `provenance.json`, and `treatments/<arm>/treatment.json`; keep it independent of live workspaces.
- `src/agenttrial/` contains zero domain-specific identifiers or suite names.

## Phase 1 Scope (Stop and Ask Before Expanding)

- **Adapters (6 concrete + scripted `stub` agent):** `local_git`, `direct_api`, `python_callable`, `python_subprocess`, `baseline_git`, `python_ast`, plus `stub` (details: [docs/reference/contracts.md](docs/reference/contracts.md)).
- **CLI commands (7):** `validate`, `inspect`, `adapters`, `schemas`, `run` (incl. `--tasks`, `--fork-from`), `status`, `report`.
- Deferred items live in [docs/roadmap.md](docs/roadmap.md).

## Doc Routing Table

Open only the doc matching the area you are touching:

| Task Trigger | Read First |
| --- | --- |
| Editing `src/agenttrial/contracts/` or dataclasses | [docs/reference/contracts.md](docs/reference/contracts.md) |
| Adding or editing JSON Schemas or upcasters | [docs/reference/schemas.md](docs/reference/schemas.md) |
| Adding or changing CLI commands, flags, or exit codes | [docs/reference/cli.md](docs/reference/cli.md) |
| Implementing or changing a Phase 1 adapter | `docs/adapters/<name>.md` |
| Changing orchestration loop, resume, locking, or layout | [docs/architecture.md](docs/architecture.md) |
| Checking terminology (arm, run, iteration, attempt, etc.) | [docs/GLOSSARY.md](docs/GLOSSARY.md) |
| Planning next Phase 1 step | [docs/phases/phase1-plan.md](docs/phases/phase1-plan.md) |
| Proposing to change a `Protocol`, schema major version, or principle | [docs/adr/README.md](docs/adr/README.md) (write an append-only ADR first) |

## End-of-Iteration Checks (Definition of Done)

Docs-only PRs must pass checks **5-7**; code PRs must pass **all** checks:
1. `uv run pytest` passes (including `tests/contracts/`, `tests/schemas/`, no-local-paths, traceback-scrub, and zero-domain-leak tests).
2. `uv run ruff check` and `uv run pyright` pass cleanly.
3. `uv run agenttrial validate examples/minimal-v1` exits `0`.
4. Tagged JSON examples in `docs/` validate against `schemas/` and doc/code cross-references match.
5. Zero long dashes (Unicode em-dash or en-dash) in any tracked code or documentation file - use ASCII `-` only.
6. Zero developer/agent local machine paths, secrets, API keys, or generated workspace/bytecode artifacts tracked in git.
7. All relative Markdown links and `#anchor` fragments resolve cleanly.
