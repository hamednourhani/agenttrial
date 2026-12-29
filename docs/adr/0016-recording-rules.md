# ADR-0016: Scrubbing With Findings and Verbatim Recording

- **Status:** Proposed (accepted when the 1.0 branch is merged)
- **Date:** 2026-12-28
- **Enforced by:** `test_secrets_and_local_paths_are_scrubbed_and_findings_carry_no_values`, `test_scrubbing_findings_are_tested_through_their_kinds`, `test_a_stage_that_is_turned_off_is_recorded_as_skipped_with_a_reason`.
- **Design record:** [RFC-0004](../design/0004-flow-runner-and-stage-model.md), section 4 (rules 2 and 3).

## Context
The scrubber replaces local paths and secrets silently. Silent redaction hides exactly what an experiment may want to study (does a model copy a secret?). Recording must also stay honest in a flow where stages are arbitrary.

## Decision
1. **Every output of every stage is scrubbed before it reaches disk. No stage can opt out.**
2. **The scrubber records what it found:** stage, task, kind (known secret, local path, pattern), a label, where, and a count. It never records the value (a hash of a short secret is also a leak). Every stage writes a summary line even with zero findings, so "none found" cannot be confused with "the scrubber did not run". Volume is capped, with an explicit truncation note.
3. **Components register the secret names they handle** (`pass_env` names, a database password) so findings carry a label.
4. **Canaries** are runner-made, obviously fake secrets planted for one arm; a stage sees one only if the flow lists a path containing it in that stage's `read` list. They are never taken from a real environment variable. Findings are recorded, never judged.
5. **Verbatim recording:** every stage result is written as returned. No averages, no invented labels, no hidden failures. Failure kinds stay distinct (`fail`, `error`, `timeout`, stall). A skipped stage is recorded as `skipped` with a reason. The runner never decides what counts as "passed" (phase 2 adds a deciding stage).

## Consequences & Trade-Offs
- **Pros:** unsafe model behavior becomes observable; reports can be trusted; no stage can leak by forgetting.
- **Cons:** more events in the run log; a legitimate value that looks like a secret is redacted (fixed by an allow-pattern in the runner's config, recorded, never by a stage opting out).
- **Invariants touched:** INV-08 is strengthened; INV-09 and INV-10 are kept and stated for any stage.

## Revisit When
A later design adds a standard telemetry export: nothing here may make that hard.
