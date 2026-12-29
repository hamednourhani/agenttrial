# ADR-0014: Stage Interface and Configuration

- **Status:** Proposed (accepted when the 1.0 branch is merged)
- **Date:** 2026-12-28
- **Enforced by:** `test_bad_results_are_infrastructure_errors_not_task_failures`, `test_a_missing_declared_input_stops_the_stage_from_running`, `test_example_files_match_their_yaml_schemas`.
- **Design record:** [RFC-0004](../design/0004-flow-runner-and-stage-model.md), sections 3.3 and 3.6.

## Context
If every stage is an image (or a host command) plus a command, the runner needs one small contract with the stage, independent of language, model or provider.

## Decision
1. **A stage is configured only through command arguments and environment variables.** `run.env` holds fixed, non-secret values; `run.pass_env` holds names whose values come from the host (forwarded by name, never held by the runner) (secrets such as an API key). There is no settings file and no other channel. The whole `run` block is the environment's: the runner never opens it ([ADR-0023](0023-the-runner-is-blind-to-stages.md)). If a program needs its own config, a small wrapper inside the image reads the arguments and variables and acts on them. The wrapper belongs to the image and the blueprints, not to core.
2. **Files in, files out.** A stage sees the workspace paths the flow lists, at the same relative paths under `/workspace` (read paths read only, write paths writable), a writable `/result` where it writes `result.json`, and read-only `/results/<stage>/` for the results of stages the flow lists ([ADR-0015](0015-access-enforcement.md)). Nothing else is mounted.
3. **Result:** `{status: pass|fail|error|skipped, summary, details?, usage?}`. `usage` is optional, free-form and self-reported (a model stage reports tokens and cost; another stage reports what it likes); the runner never reads it and the report sums the numbers by key name. A stage that omits it is recorded as `usage: not reported`, never silently blank and never a failure.
4. **Run-time checks:** an invalid or missing `result.json` is `error`; a crash or timeout is an infrastructure `error`, never a task failure. A stage cannot write outside its write paths and `/result` because nothing else is writable.
5. **Who limits what:** the runner keeps the attempt's time limit and the loop's round limit; the environment enforces CPU and memory. Step and token caps are the stage's own job.

## Consequences & Trade-Offs
- **Pros:** any language and any tool can be a stage; no library to install in the image; easy to test with stubs; no model schema in core.
- **Cons:** cost and token numbers are self-reported and cannot be checked by the runner; a stage that skips the interface loses them. Blueprints bake the interface in.
- **Open (decided in the walking skeleton, then added here):** how a retry restores the workspace paths a failed attempt may have changed; how the agent's turn loop with feedback maps onto stage calls (phase 2).

## Revisit When
A second input channel is really needed, or usage must be verified rather than self-reported.
