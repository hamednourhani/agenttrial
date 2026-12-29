# ADR-0021: Release 1.0.0 and Deprecating the Old Line

- **Status:** Proposed
- **Date:** 2026-12-28
- **Enforced by:** planned: a test that a run from the old line is recognized and refused with a clear message, a suite upgrade test, a docs check for the deprecation notice. Needs a decision on the frozen compatibility corpus (see below).
- **Design record:** [RFC-0004](../../design/0004-flow-runner-and-stage-model.md), sections 8 (decision 20) and 9.

## Context
The new model breaks the suite format, the treatment format, the run log and the Python contracts. [ADR-0002](../../adr/0002-versioned-schemas-and-in-memory-upcaster.md) and INV-05 require every published run to stay readable through upcasters. Keeping that for old runs would leave a permanent mess for little value.

## Decision
1. **The release is `1.0.0`**, developed on a long-lived integration branch, merged to `main` only when complete and tested, with `main` merged into the branch regularly. Small PRs for review target the branch, never `main`.
2. **Old runs are not kept readable by the new version.** No upcasters are kept for them. The new version recognizes an old run, says which version created it, says it can be opened with that version (for example `0.7.x`), and says it cannot be resumed or forked with the new version. Anyone mid-work keeps using `0.7.0`.
3. **Suites can be upgraded.** An upgrade path turns an old `suite.json` pack into the new folder format. A new CLI command for it needs separate approval.
4. **Deprecation notice** in the README and docs, a final `0.7.x` patch line if needed, and the package-index step by the maintainer.
5. **INV-05 is restated:** schema-first and versioned stays; "every published run log stays readable" is replaced by "runs from an older major line are recognized, named and refused, never misread". The frozen compatibility corpus under `tests/compat/` is replaced by corpus entries for the new line; the old entries move out of the active tests. Editing that corpus needs the maintainer.

## Consequences & Trade-Offs
- **Pros:** no legacy code paths for old runs; a clean 1.0.0 contract.
- **Cons:** old experiments cannot be continued with the new version; the corpus change is a deliberate edit of a frozen area.
- **Docs:** README, guides and skills are rewritten in the integration branch and become the 1.0.0 docs; the old docs stay as the reference until the merge.

## Revisit When
A real need to read old runs with the new version appears (then a one-way converter tool, not upcasters in the core).
