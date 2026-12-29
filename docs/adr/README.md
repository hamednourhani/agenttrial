# Architecture Decision Records (ADRs)

Short, permanent records of key architectural decisions for `agenttrial` - capturing **context, decision, and trade-offs** so contributors and AI agents understand why boundaries exist before proposing changes.

## Index

| ADR | Title | Status |
| --- | --- | --- |
| [0001](0001-pure-runner-and-separate-suites.md) | Pure Runner Repository & Separate Suites Repository | Accepted |
| [0002](0002-versioned-schemas-and-in-memory-upcaster.md) | Versioned JSON Schemas & In-Memory Upcaster | Accepted |
| [0003](0003-snapshot-first-experiments-and-treatment-neutral-suites.md) | Snapshot-First Experiments & Treatment-Neutral Suites | Accepted |
| [0004](0004-pluggable-contracts-and-event-stream-telemetry.md) | Pluggable Contracts & Event-Stream Telemetry | Accepted (0.x engine; superseded by 0013 and 0017) |
| [0005](0005-session-limits-resume-and-fork-semantics.md) | Session Default, Limits vs Identity, Resume & Fork Semantics | Accepted (0.x engine; superseded by 0019 and 0022) |
| [0006](0006-operator-observability-and-no-silent-degradation.md) | Operator Observability & No Silent Degradation | Accepted |
| [0007](0007-run-log-v2-treatment-v2-and-forward-schema-guard.md) | `run-log/v2`, `treatment/v2`, and Forward-Schema Startup Guard | Accepted (0.x run log; superseded by 0021) |
| [0008](0008-treatment-v3-reasoning-effort.md) | `treatment/v3` and `--reasoning-effort` | Accepted (0.x treatment; superseded by 0018) |
| [0009](0009-treatment-v4-cross-experiment-fork.md) | `treatment/v4` and Cross-Experiment `--fork-from` | Accepted (0.x fork; restated in the 1.0 CLI) |
| [0010](0010-invariant-governance-and-gatekeeper.md) | Invariant-Based Contributor Governance & Pre-PR Gatekeeper | Accepted |
| [0011](0011-adapter-owned-agent-config-and-treatment-v5.md) | Adapter-Owned `agent_config` and `treatment/v5` | Accepted (0.x adapters; superseded by 0014) |
| [0012](0012-language-neutral-command-adapters.md) | Language-Neutral `command` Smoke Check and Gate | Accepted (0.x adapters; superseded by 0014 and the blueprint) |

| [0013](0013-flow-runner-and-stage-model.md) | Flow Runner and Stage Model | Proposed |
| [0014](0014-stage-interface-and-configuration.md) | Stage Interface and Configuration | Proposed |
| [0015](0015-access-enforcement.md) | Access Is Listed in the Flow, Enforced by the Runner, and Shown Before the Run | Proposed |
| [0016](0016-recording-rules.md) | Scrubbing With Findings and Verbatim Recording | Proposed |
| [0017](0017-environments-containers-and-requirements.md) | Environments, Containers and Mandatory Requirements | Proposed |
| [0018](0018-arms-and-freeze.md) | Arms Change Stages; Freezing Covers the Whole Arm | Proposed |
| [0019](0019-runner-state-retries-and-brakes.md) | Explicit Runner State, Retries and Blind Brakes | Proposed |
| [0020](0020-yaml-schemas-and-multi-file-suites.md) | YAML Schemas, Multi-File Suites and the Parser Dependency | Proposed |
| [0021](0021-release-1-0-0-and-deprecation.md) | Release 1.0.0 and Deprecating the Old Line | Proposed |
| [0022](0022-loops-deciding-stage-and-stalls.md) | Loops, the Deciding Stage and Stalls | Proposed |
| [0023](0023-the-runner-is-blind-to-stages.md) | The Runner Is Blind to Stages and Their Settings | Proposed |
| [0024](0024-suites-name-a-blueprint-and-build-comes-before-run.md) | Suites Name a Blueprint, and Build Comes Before Run | Proposed |

**Proposed** means written during the 1.0 work and accepted when the branch that carries it is merged. ADRs 0001 to 0012 are kept as history; where the 1.0 design replaces one, the Status column says so.

## When to Write a New ADR
Write an append-only ADR **before** changing:
- Any environment or stage-interface rule
- Any schema major version
- Any invariant in [AGENTS.md](../../AGENTS.md) (adding, removing, or weakening one)

## Rules
1. Number sequentially (`0005-...md`).
2. Keep each ADR under ~1 page: **Context**, **Decision**, **Consequences & Trade-Offs**, and **Revisit When**. From ADR-0010 on, the header also states **Enforced by:** (the tests or checks behind the decision, or "review-only" with a reason).
3. ADRs are append-only: never rewrite an accepted decision; add a new ADR that supersedes it and update the index status.
