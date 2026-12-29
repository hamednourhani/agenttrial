# ADR-0018: Arms Change Stages; Freezing Covers the Whole Arm

- **Status:** Proposed (accepted when the 1.0 branch is merged)
- **Date:** 2026-12-28
- **Enforced by:** `test_a_treatment_never_changes_after_the_arm_exists`, `test_a_changed_flow_cannot_resume`, `test_an_arm_that_adds_a_stage_runs_it_in_place`.
- **Design record:** [RFC-0004](../design/0004-flow-runner-and-stage-model.md), sections 3.5 and 4 (rule 4); builds on [ADR-0003](0003-snapshot-first-experiments-and-treatment-neutral-suites.md) and [ADR-0011](0011-adapter-owned-agent-config-and-treatment-v5.md).

## Context
`treatment/v5` keeps identity in core and agent settings in an opaque `agent_config`. In a generic flow every stage can differ between arms (a model, a prompt, an extra judge), and a model is no longer a special thing.

## Decision
1. **A treatment is the arm's name plus changes to stages.** It has no model, prompt or context fields. Per stage it may change `env` (same name replaces), replace `command`, turn the stage off (`enabled: false`, recorded as `skipped`), and change its `read`, `write` and `results` lists. It may add stages (`add_stages`, with an insert point and its own lists; the file lives in the arm's folder), bring its own data, and plant canaries. Every access change is part of the arm's hash and shown in the plan and the report.
2. **Freezing keeps today's model.** The suite is frozen per experiment, the treatment per arm, new arms can be added at any time, fork and resume work as today. What joins the arm's frozen, hashed form: the flow, every stage as that arm runs it, environment definitions, and image digests. A resume with a changed hash is refused.
3. **Versions continue:** `Treatment` goes from v5 to v6, `Suite` from v1 to v2; kinds that are new start at v1.
4. **Reports show each arm's differences** from the suite defaults.

## Consequences & Trade-Offs
- **Pros:** one mechanism for every difference between arms, including a judge that exists in one arm only; no special model field.
- **Cons:** adding a stage means writing both sides of the access in the arm (explicit but verbose); arms can differ structurally, so comparability is the author's call, made visible by the hashes.
- **Dropped on purpose:** copy-an-arm, narrow versus wide "exam" rules, forking into a new experiment.

## Revisit When
Comparing arms with different flows needs help in the report.
