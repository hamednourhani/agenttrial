# Architecture Decision Records (ADRs)

Short, permanent records of key architectural decisions for `agenttrial` - capturing **context, decision, and trade-offs** so contributors and AI agents understand why boundaries exist before proposing changes.

## Index

| ADR | Title | Status |
| --- | --- | --- |
| [0001](0001-pure-runner-and-separate-suites.md) | Pure Runner Repository & Separate Suites Repository | Accepted |
| [0002](0002-versioned-schemas-and-in-memory-upcaster.md) | Versioned JSON Schemas & In-Memory Upcaster | Accepted |
| [0003](0003-snapshot-first-experiments-and-treatment-neutral-suites.md) | Snapshot-First Experiments & Treatment-Neutral Suites | Accepted |
| [0004](0004-pluggable-contracts-and-event-stream-telemetry.md) | Pluggable Contracts & Event-Stream Telemetry | Accepted |
| [0005](0005-session-limits-resume-and-fork-semantics.md) | Session Default, Limits vs Identity, Resume & Fork Semantics | Accepted |
| [0006](0006-operator-observability-and-no-silent-degradation.md) | Operator Observability & No Silent Degradation | Accepted |
| [0007](0007-run-log-v2-treatment-v2-and-forward-schema-guard.md) | `run-log/v2`, `treatment/v2`, and Forward-Schema Startup Guard | Accepted |
| [0008](0008-treatment-v3-reasoning-effort.md) | `treatment/v3` and `--reasoning-effort` | Accepted |
| [0009](0009-treatment-v4-cross-experiment-fork.md) | `treatment/v4` and Cross-Experiment `--fork-from` | Accepted |
| [0010](0010-invariant-governance-and-gatekeeper.md) | Invariant-Based Contributor Governance & Pre-PR Gatekeeper | Accepted |
| [0011](0011-adapter-owned-agent-config-and-treatment-v5.md) | Adapter-Owned `agent_config` and `treatment/v5` | Accepted |
| [0012](0012-language-neutral-command-adapters.md) | Language-Neutral `command` Smoke Check and Gate | Accepted |

## When to Write a New ADR
Write an append-only ADR **before** changing:
- Any `Protocol` signature or core contract invariant
- Any schema major version
- Any invariant in [AGENTS.md](../../AGENTS.md) (adding, removing, or weakening one)

## Rules
1. Number sequentially (`0005-...md`).
2. Keep each ADR under ~1 page: **Context**, **Decision**, **Consequences & Trade-Offs**, and **Revisit When**. From ADR-0010 on, the header also states **Enforced by:** (the tests or checks behind the decision, or "review-only" with a reason).
3. ADRs are append-only: never rewrite an accepted decision; add a new ADR that supersedes it and update the index status.
