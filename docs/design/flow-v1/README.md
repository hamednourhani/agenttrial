> **Superseded.** The current drafts are in [docs/v1/schemas](../../v1/schemas/README.md). This folder predates the shared-workspace access model and stays as reference.

# Flow v1: draft YAML schemas and examples

> **Out of date.** These drafts were written before the access model changed to three folders per stage with explicit wiring in the flow ([ADR-0015](../../v1/adr/0015-access-enforcement.md)). They are rewritten in step 2, after the ADRs are agreed. Do not review them for access rules yet.

Part of [RFC-0004](../0004-flow-runner-and-stage-model.md). **Drafts for review, not rules.** Nothing here is loaded by the tool yet. The schemas are written in YAML (JSON Schema vocabulary, written as YAML), and so are the examples; JSON is no longer used for new schemas.

## What is here

```
flow-v1/
  schemas/
    suite.schema.yaml                  the frozen measuring stick: tasks, default flow, named data
    flow.schema.yaml                   stage NAMES in three phases (setup, task, finish)
    stage.schema.yaml                  a self-describing step: run (command, env), reads, exposes
    environment.schema.yaml            a named place to run; only the envelope is checked by core
    environment-container.schema.yaml  what the container component checks about its own spec
    treatment.schema.yaml              one arm: per-stage changes and extra stages (version v6)
    stage-result.schema.yaml           what a stage writes to /out/result.json
    flow-state.schema.yaml             the runner's own state file (separate from the logs)
  examples/orders-go/                  a small suite with three arms: plain, model-b, with-judge
  examples/state/state.yaml            a sample runner state file
```

Every file has the same outer shape: `kind`, `version`, `name`, `spec`. Core checks that envelope only. The inside of `spec` belongs to the component that owns it (golden rule G3).

## How the pieces connect

```
 suite.yaml ---default flow---> flows/default.yaml ---names---> stages/*.yaml
      |                                                              |
      | data: {name: {path, to: [stage, ...]}}            run.environment (a name)
      v                                                              v
 named data that stages may read                         environments/*.yaml
```

## The data model in four lines

1. **Suite data** has a plain name (`scenarios`, `task`). The suite lists who may read it in `to`.
2. **Stage data** is written by a stage under `/out/<data>` and is addressed by readers as `<stage>.<data>` (`write.workspace`). Qualified names let two stages both expose a `result`.
3. **Both sides must agree** (rule 1): a stage reads `X` only if the owner of `X` lists that stage in `to`, and the stage lists `X` in its own `reads`. `validate` refuses anything else. A missing `reads` or `exposes` is also an error (no defaults).
4. **Nothing is reserved.** The report is an ordinary stage (any script in any image) and an arm can turn it off. The run log is written by the runner and cannot be turned off.

## Phase 1 and phase 2

The first runner is **blind**: names only, every stage runs once in order, results are recorded verbatim, and nothing is decided or looped. So `decides` and `repeat` are **not** in these schemas. They arrive in phase 2 (see RFC-0004, section 3.7), together with the ask-fix judge mode.

## Versions

Existing kinds continue their numbers (`Suite` v2, `Treatment` v6). New kinds start at v1 (`Flow`, `Stage`, `Environment`, stage result).

## How an arm changes things (treatment v6)

An arm never has model, prompt or context fields. It changes stages. Because access must stay explicit on both sides, adding a stage means saying so on both sides, inside the arm's frozen, hashed treatment:

```yaml
spec:
  add_stages: [{name: judge, insert: {phase: task, before: acceptance}}]
  data_to: {task: [judge]}                       # the suite's data, extra reader for this arm
  stages:
    write:
      exposes_add: [{data: workspace, to: [judge]}]   # the owner exposes the code to the judge
    report:
      reads_add:   [judge.result]                # the report reads what the judge exposed
```

## How to check the drafts

The schemas parse as JSON Schema 2020-12. A small throwaway checker (kept outside the repository for now, because the project environment has no YAML parser yet) was run over the examples. It validates every file against its schema, applies the cross-file rules below, and also confirms that deliberately broken variants are refused:

- a stage without `reads` or `exposes`
- a reader the owner did not allow, and suite data a stage may not read
- an unknown stage in a flow, a stage listed twice, a file name that differs from the stage name, an unknown insert point
- data read before it is produced, and turning off a stage that another stage reads
- `decides` or `repeat` (not part of phase 1)
- a host stage without an explicit `unenforced`
- a typo inside the container environment spec, and a `model` field on a treatment
- an added judge without the matching exposure from the owner

All four example arms and all broken variants behave as expected.

## Decided during review

- **The report is an ordinary stage** that can be turned off and can run any script in any image.
- **Versions:** existing kinds bump once (Suite v2, Treatment v6); new kinds start at v1.
- **First runner:** blind, stubs for everything, no deciding stages, no loops (phase 1).
- **Retries and limits:** a `retry` attribute on the stage (default none, only for `error` and `timeout`) and a task time limit in the flow, both applied by the runner. The runner keeps its own `FlowState` file and attempt folders; logs are optional.
- **Configuration:** a stage is configured only through command arguments and environment variables (`run.env` for fixed values, `run.pass_env` for names whose values come from the host). No settings file. A wrapper in the image acts on them.

## Still open

1. **Qualified data names** (`write.workspace`). Needed because two stages both expose a `result`. OK?
2. **Both sides must agree** adds lines when an arm adds a stage (`data_to`, `reads_add`, `exposes_add`). It is explicit and hashed, but verbose. Blueprints can hide the typing. Keep it strict?
3. **Phase 2 design:** how a stage gets feedback from an earlier iteration, how a long agent session fits one call, and how a deciding stage and `repeat` look. Own design step.
4. **Image placeholders.** The examples use clearly fake image references (`example.invalid`) so no real image is implied.
