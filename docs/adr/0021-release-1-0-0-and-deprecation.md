# ADR-0021: Release 1.0.0 and Deprecating the Old Line

- **Status:** Proposed (accepted when the 1.0 branch is merged)
- **Date:** 2026-12-28
- **Enforced by:** `test_an_experiment_from_the_0x_line_is_recognized_named_and_refused`, `test_schema_hashes_match_snapshot`, `test_a_suite_that_still_carries_its_own_flow_is_refused_and_told_where_it_goes`.
- **Design record:** [RFC-0004](../design/0004-flow-runner-and-stage-model.md), sections 8 (decision 20) and 9.

## Context
The new model breaks the suite format, the treatment format, the run log and the Python contracts. [ADR-0002](0002-versioned-schemas-and-in-memory-upcaster.md) and INV-05 require every published run to stay readable through upcasters. Keeping that for old runs would leave a permanent mess for little value.

## Decision
1. **The release is `1.0.0`**, developed on a long-lived integration branch, merged to `main` only when complete and tested, with `main` merged into the branch regularly. Small PRs for review target the branch, never `main`.
2. **Old runs are not kept readable by the new version.** No upcasters are kept for them. The new version recognizes an old run, says which version created it, says it can be opened with that version (for example `0.7.x`), and says it cannot be resumed or forked with the new version. Anyone mid-work keeps using `0.7.0`.
3. **Suites can be upgraded.** A 0.x suite is not read by version 1 (a suite now names a blueprint, [ADR-0024](0024-suites-name-a-blueprint-and-build-comes-before-run.md)). A migration helper, outside the runner ([ADR-0023](0023-the-runner-is-blind-to-stages.md)), is planned after the release; it would leave the old folder untouched.
4. **Deprecation notice** in the README and docs, a final `0.7.x` patch line if needed, and the package-index step by the maintainer.
5. **INV-05 is restated:** schema-first and versioned stays; "every published run log stays readable" is replaced by "runs from an older major line are recognized, named and refused, never misread". The frozen compatibility corpus of 0.x runs under `tests/compat/` is removed together with the engine that read it (the maintainer confirmed this choice: a clean break, not a converter). From 1.0 on, the schemas are frozen by a hash snapshot, and a corpus of 1.x runs can be added when the first 1.x release is made.

## Consequences & Trade-Offs
- **Pros:** no legacy code paths for old runs; a clean 1.0.0 contract.
- **Cons:** old experiments cannot be continued with the new version; the corpus change is a deliberate edit of a frozen area.
- **Docs:** README, guides and skills are rewritten in the same branch; the 0.x docs are removed with the 0.x engine and stay in the history of 0.7.x.

## Revisit When
A real need to read old runs with the new version appears (then a one-way converter tool, not upcasters in the core).
