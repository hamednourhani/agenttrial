# Design Proposals (RFCs)

This folder holds **proposals**, not rules. Read it to understand where the architecture is heading and why. Do not treat anything here as binding while its status is `Draft`.

> **For AI agents:** only accepted ADRs ([../adr/README.md](../adr/README.md)), [AGENTS.md](../../AGENTS.md), and `docs/reference/` are binding. A proposal here becomes binding only when it is turned into an ADR plus the check that enforces it.

## Lifecycle

1. **Draft:** open a PR adding `NNNN-short-title.md`. The PR is the design discussion.
2. **Accepted:** the decision is written as an ADR in `docs/adr/`, the enforcing test or check lands, and this file's status links to them.
3. **Superseded / Withdrawn:** set the status with a one-line reason and a link to what replaced it. Delete the file once nothing links to it, so stale proposals never mislead readers.

Each proposal starts with a status block: `Status`, `Date`, `Baseline` (the `agenttrial` version or commit it was written against), and `Related`.

## Index

| RFC | Title | Status |
| --- | --- | --- |
| [0001](0001-testing-strategy.md) | Contract-Boundary & Acceptance Testing Strategy | Draft |
| [0002](0002-capability-roadmap.md) | Capability Roadmap: Four Pillars & Release Waves | Draft |
| [0003](0003-agent-context-and-governance.md) | Agent Context & Architecture Governance | Draft |
| [0004](0004-flow-runner-and-stage-model.md) | Flow Runner and Stage Model (the road to 1.0.0) | Built in 1.0 (ADRs 0013 to 0022) |

RFCs 0001 to 0003 were written for the 0.x engine and are kept as history; they describe code that no longer exists. RFC-0004 is the design record of the 1.0 flow runner.

Progress notes live in each RFC's "Implementation status" section (RFC-0001 section 7, RFC-0003 section 7). A `Draft` here can be largely implemented; it stays `Draft` until it becomes an ADR.
