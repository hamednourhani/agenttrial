# Architecture Decision Records (ADRs)

Short, permanent records of key architectural decisions made for `agenttrial` — capturing **context, decision, and trade-offs** so future contributors and AI agents understand *why* boundaries exist before proposing changes.

## Index

| ADR | Title | Status |
| --- | --- | --- |
| [0001](0001-pure-runner-and-separate-suites.md) | Pure Runner Repository & Separate Suites Repository | Accepted |
| [0002](0002-versioned-schemas-and-in-memory-upcaster.md) | Versioned JSON Schemas & In-Memory Upcaster | Accepted |
| [0003](0003-snapshot-first-experiments-and-treatment-neutral-suites.md) | Snapshot-First Experiments & Treatment-Neutral Suites | Accepted |
| [0004](0004-pluggable-contracts-and-event-stream-telemetry.md) | Pluggable Contracts & Event-Stream Telemetry | Accepted |

## Rules for Adding a New ADR
1. Number sequentially (`0005-...md`).
2. Keep each ADR under ~1 page: **Context**, **Decision**, **Consequences / Trade-Offs**, and **Revisit When**.
3. Never rewrite an accepted ADR's core decision — add a new ADR that supersedes it and update the index status.
