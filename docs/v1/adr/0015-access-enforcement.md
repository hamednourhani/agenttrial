# ADR-0015: Access Is Declared by Every Stage and Enforced

- **Status:** Proposed
- **Date:** 2026-12-28
- **Enforced by:** planned: validation tests for missing declarations, a refusal test per rule, an environment-capability test, and a test that an `unenforced` stage is printed and recorded.
- **Design record:** [RFC-0004](../../design/0004-flow-runner-and-stage-model.md), section 4 (rule 1).

## Context
Hidden tests only work if the agent cannot read them. Today this holds for the agent's path-jailed file tools, but code running in a gate subprocess is not OS-sandboxed ([architecture, section 4](../../architecture.md#4-isolation-blind-delivery-feedback-channel--threat-model)). In a generic flow the guarantee cannot depend on "the gate comes after the agent".

## Decision
1. **Every stage must declare `reads` and `exposes`.** There are no defaults. A missing declaration is a validation error; an empty list is allowed but must be written.
2. **Naming convention.** Stage data is addressed as `<stage>.<data>` and mounted at `/in/<stage>/<data>`; suite data by its plain name at `/in/<name>`. The runner passes only the folders a stage names in `reads`. A read needs a producer **earlier** in the flow. Stage names are unique, so an address is unambiguous.
   **Open, not decided (see "Open question" below):** whether the owner of data must also list who may read it.
3. **Mechanical enforcement.** The runner hands over only the declared inputs. Each environment declares what it can enforce (a container: reads, writes, network; the host: nothing). `validate` compares each stage's scope with its environment and refuses a scope that cannot be enforced.
4. **Explicit opt-out.** A stage may list `unenforced: [reads, exposes, network]`. `validate` prints it; the run log and the report record it. This keeps machines without a container engine usable without hiding the weaker guarantee.

## Consequences & Trade-Offs
- **Pros:** blind delivery no longer depends on flow shape; the two judge modes differ only in `exposes`; a forgotten default cannot leak data.
- **Cons:** flow and stage files are longer (blueprints hide the typing).
- **Invariants touched:** INV-07 is re-expressed as this rule.

## Open question: who may read a piece of data?
Example: the hidden `scenarios` must reach `acceptance` and never `write` (the agent).
- **A. Reader only (naming convention).** `acceptance` lists `scenarios` in `reads` and the runner mounts it. Simple, one place to write. But if someone edits the agent stage and adds `scenarios` to its `reads`, the agent gets the hidden tests, and nothing complains.
- **B. Owner also lists readers** (`to` on the data or on the exposure). The runner mounts data only when both the reader and the owner name each other, so that edit is refused at validation. Costs one more line per piece of data, and arms that add stages must also add the owner's side (`reads_add`, `exposes_add`, `data_to`).
- **C. Mixed:** the owner side is required only for suite data (the hidden files), and stage-to-stage data needs the reader side only.
The current draft schemas implement B. Decision pending your review.

## Revisit When
Another environment type can enforce a stronger or different scope.
