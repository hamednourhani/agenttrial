# Flow v1: draft YAML schemas and examples

Part of [RFC-0004](../0004-flow-runner-and-stage-model.md). **Drafts for review, not rules.** Nothing here is loaded by the tool yet. The schemas are written in YAML (JSON Schema vocabulary, written as YAML), and so are the examples; JSON is no longer used for new schemas.

## What is here

```
flow-v1/
  schemas/
    suite.schema.yaml                  the frozen measuring stick: tasks, default flow, named data
    flow.schema.yaml                   stage NAMES in three phases (setup, task, finish) plus `repeat`
    stage.schema.yaml                  a self-describing step: run, settings, reads, exposes, decides
    environment.schema.yaml            a named place to run; only the envelope is checked by core
    environment-container.schema.yaml  what the container component checks about its own spec
    treatment.schema.yaml              one arm: per-stage changes and extra stages (version v6)
    stage-result.schema.yaml           what a stage writes to /out/result.json
  examples/orders-go/                  a small suite with three arms: plain, model-b, with-judge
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
4. **`report`** is a reserved reader name for the run report.

## How an arm changes things (treatment v6)

An arm never has model, prompt or context fields. It changes stages. Because access must stay explicit on both sides, adding a stage means saying so on both sides, inside the arm's frozen, hashed treatment:

```yaml
spec:
  add_stages: [{name: judge, insert: {phase: task, before: acceptance}}]
  data_to: {task: [judge]}                       # the suite's data, extra reader for this arm
  stages:
    write:
      reads_add:   [judge.feedback]              # the agent reads what the judge exposed
      exposes_add: [{data: workspace, to: [judge]}]   # the owner exposes the code to the judge
    report:
      reads_add:   [judge.result]
```

## How to check the drafts

The schemas parse as JSON Schema 2020-12. A small throwaway checker (kept outside the repository for now, because the project environment has no YAML parser yet) was run over the examples. It validates every file against its schema, applies the cross-file rules below, and also confirms that deliberately broken variants are refused:

- a stage without `reads` or `exposes`
- a reader the owner did not allow, and suite data a stage may not read
- two deciding stages, an unknown stage in a flow, an unknown insert point
- a host stage without an explicit `unenforced`
- a typo inside the container environment spec, and a `model` field on a treatment
- an added judge without the matching exposure from the owner

All four example arms and all broken variants behave as expected.

## Questions found while drafting (for the review)

1. **Qualified data names** (`write.workspace`). Needed because two stages both expose `result`. OK?
2. **Both sides must agree** adds lines when an arm adds a stage (`data_to`, `reads_add`, `exposes_add`). It is explicit and hashed, but verbose. Blueprints can hide the typing. Keep it strict?
3. **Who runs `report`?** In the example it is a host stage with `unenforced: [reads]`. It is probably a built-in reader instead, not a stage file. Decide.
4. **`settings`** is written to `/in/settings.json` for the stage. Is a file the right channel, or should settings also be passed as environment variables?
5. **The agent's turn loop.** The flow repeats the `task` list until the deciding stage passes (`repeat`), and feedback reaches the agent as data it reads on the next pass. How the engine hands a stage its previous feedback, and how a long agent session fits into one call, still needs its own design.
6. **Treatment version.** The existing treatment schema is at `v5` (JSON). This draft calls the YAML one `v6` so the line stays continuous. Other kinds start at `v1`. Alternatively every YAML kind restarts at `v1` for a clean break at 1.0.0.
7. **`decides` is optional.** A flow with no deciding stage is "observe only". Should the first version of the flow runner support it, or require one deciding stage?
8. **Image placeholders.** The examples use clearly fake image references (`example.invalid`) so no real image is implied.
