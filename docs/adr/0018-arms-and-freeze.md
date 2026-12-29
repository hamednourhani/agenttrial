# ADR-0018: Arms Change Stages; Freezing Covers the Whole Arm

- **Status:** Proposed (accepted when the 1.0 branch is merged)
- **Date:** 2026-12-28
- **Enforced by:** `test_a_treatment_never_changes_after_the_arm_exists`, `test_a_changed_flow_cannot_resume`, `test_an_arm_that_brings_a_file_and_widens_a_read_lets_that_stage_see_it`.
- **Design record:** [RFC-0004](../design/0004-flow-runner-and-stage-model.md), sections 3.5 and 4 (rule 4); builds on [ADR-0003](0003-snapshot-first-experiments-and-treatment-neutral-suites.md) and [ADR-0011](0011-adapter-owned-agent-config-and-treatment-v5.md).

## Context
`treatment/v5` keeps identity in core and agent settings in an opaque `agent_config`. In a generic flow every stage can differ between arms (a model, a prompt, an extra judge), and a model is no longer a special thing.

## Decision
1. **A treatment is the arm's name plus changes to stages.** It has no model, prompt or context fields. Per stage it may change `env` (same name replaces), replace `command`, turn the stage off (`enabled: false`, recorded as `skipped`), and change its `read`, `write` and `results` lists. It never adds a stage or changes the order: every stage an experiment can use is in the blueprint's flow, so the flow is the same for every arm and only turned off, tuned or widened per arm (see [ADR-0024](0024-suites-name-a-blueprint-and-build-comes-before-run.md)). It may bring its own data and plant canaries. Every access change is part of the arm's hash and shown in the plan and the report.
2. **Freezing keeps today's model.** The suite is frozen per experiment, the treatment per arm, new arms can be added at any time, fork and resume work as today. What joins the arm's frozen, hashed form: the flow, every stage as that arm runs it, and the environment definitions (images are rebuilt from the snapshot, not pinned by digest). A resume with a changed hash is refused.
3. **Versions continue:** `Treatment` goes from v5 to v6, `Suite` from v1 to v2; kinds that are new start at v1.
4. **Reports show each arm's differences** from the suite defaults.

## Consequences & Trade-Offs
- **Pros:** one mechanism for every difference between arms, including a judge that one arm turns off; no special model field; one flow and one set of images per experiment, so one `build` covers every arm.
- **Cons:** a stage that only some arms use must be in the blueprint's flow and turned off by the others; testing a different process shape means another blueprint.
- **Dropped on purpose:** copy-an-arm, narrow versus wide "exam" rules, forking into a new experiment.

## Revisit When
A real experiment needs arms with different flows inside one experiment.
