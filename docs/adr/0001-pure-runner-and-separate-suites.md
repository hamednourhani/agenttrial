# ADR-0001: Pure Runner Repository & Separate Suites Repository

- **Status:** Accepted
- **Date:** 2026-12-24

## Context
Bundling runner engine code, domain-specific grading logic, real experiment suites, and suite-specific tests inside a single repository couples runner releases to domain suites. That makes it harder to test new domains without modifying the runner, pollutes engine tests with domain fixtures, and forces users to clone unrelated benchmarks just to use the CLI.

## Decision
1. **`agenttrial` is a pure runner repository.** It contains **zero real experiment suites** — only the engine, schemas, contract/integration tests, documentation, and **one minimal toy fixture** (`examples/minimal-v1/`) serving as a living CI schema fixture and copy-paste reference.
2. **Real suites live in separate repositories** (e.g., `agenttrial-suites`) or any user-owned local git directory.

## Consequences & Trade-Offs
- **Pros:** Zero domain leakage in runner code; clean separation of runner versioning vs. suite versioning; users can adopt `agenttrial` without cloning unrelated benchmarks.
- **Cons:** Running a real experiment requires pointing `--suite` at a second local directory or cloned suites repo (mitigated cleanly by `agenttrial validate` and snapshot-first execution).

## Revisit When
Never expected to change for core runner identity; optional future remote git resolution (`git+https://...@sha`) will sit cleanly behind `SuiteResolver`.
