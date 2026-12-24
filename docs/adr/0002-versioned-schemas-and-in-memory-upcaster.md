# ADR-0002: Versioned JSON Schemas & In-Memory Upcaster

- **Status:** Accepted
- **Date:** 2026-12-24

## Context
Suites and run logs are tracked in git and revisited months later. If the runner reads raw JSON directly, evolving the manifest or log format either breaks older git-pinned suites/logs or pollutes the engine with scattered backward-compatibility conditionals. Additionally, future LLM agent skills need an unambiguous, machine-readable contract to generate and validate inputs/outputs deterministically.

## Decision
1. Commit formal JSON Schemas under `schemas/<kind>/v<N>.schema.json` for all five boundaries: `suite`, `scenario`, `provenance`, `treatment`, and `run-log`.
2. Keep `suite/v1` strictly language-agnostic: each capability block (`smoke_check`, `gate`, `metrics[]`) carries only `type` in the core schema and is validated against its adapter's registered `config_schema`.
3. Require `"schema_version"` on every manifest, metadata file, scenario file, and log line.
4. Route all reads through a **Schema Registry + In-Memory Upcaster** (`v1 -> v2 -> ... -> latest canonical dataclass`). The core engine, adapters, and report generator never touch raw JSON dicts.
5. Reproduce suites via git commit SHA + runtime-computed directory `sha256` in `snapshot/provenance.json` rather than maintaining a manual freeze hash inside `suite.json`.

## Consequences & Trade-Offs
- **Pros:** Old `v1` suites and logs continue working untouched as schemas evolve; typos (including `supersedes` errors) fail fast before burning LLM tokens; skills can validate deterministically.
- **Cons:** Small upfront effort maintaining schema files, canonical dataclasses, and upcaster tests for each new schema version.

## Revisit When
If a future breaking change cannot be expressed cleanly as an in-memory upcast from `vN` to `vN+1`, document an explicit compatibility cutoff in the CLI error message and migration note.
