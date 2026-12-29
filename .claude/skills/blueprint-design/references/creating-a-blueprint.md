# Creating a new blueprint: the essential parts

Make a new blueprint only when no existing one can be changed to fit (another language, another kind of work). Start from the closest: copy it, then replace the parts that differ. The dummy [starter](../../../../blueprints/starter/README.md) is the smallest example; the `typescript-dev-one-gate` blueprint is the smallest real one.

## The parts

```
<name>/
  blueprint.yaml        name, what it does, the flow to use, where the task text goes, what a suite must supply
  flows/default.yaml    the stages in order, with the loops, and the folders each may read and write
  stages/<stage>.yaml   one per stage: its environment, its command, its time limit, its retries
  environments/*.yaml   where stages run: a container (an image built from a Dockerfile) or the host
  programs/             the code the stages run (any language)
  images/<x>/Dockerfile the image a container environment builds
  treatment-templates/  a starting arm folder for suite authors
  README.md             what it does, the flow picture, the stages table, the report columns
```

## Steps

1. **Say what the stages are.** One line per stage: what it does, what it reads, what it writes. Decide which stage must never see the hidden checks (the one that does the work).
2. **Copy the closest blueprint** to the user's folder and rename it (`name` in `blueprint.yaml`, image names in the environment files).
3. **Write the flow** in `flows/default.yaml`: stages in order, a `loop` around the ones that repeat until they pass (`max_tries` on each), later stages outside the loop. Read [docs/concepts/loops.md](../../../../docs/concepts/loops.md) for how a failure goes back.
4. **Write the stage files** and the programs. A stage program reads and writes only the folders it was given, and writes one result file: a status (`pass`, `fail`, `error`), a one-line summary, and optionally `usage` numbers the report adds up. A stage that gives feedback replaces its feedback folder on every run and leaves it empty when it passes.
5. **Choose where each stage runs.** A stage that runs a model or generated code goes in a container environment (`type: container`, with `build: dockerfile:`). Use the host only to try the machinery.
6. **Declare what a suite must supply** in `needs` (for example prompts, checks, settings); the suite maps its files to those names.
7. **Write the README** with the flow picture, the stages table and the report columns. Every blueprint README has these.
8. **Add an example suite** (`examples/<name>`) with a free stub arm, so the blueprint can be tried without a model.
9. **Check it:** `agenttrial validate <suite> --blueprint <folder>`, then `agenttrial inspect`, then the free proof of suite-design step 6 (`agenttrial build`, then `agenttrial run` with the stub arm).
10. **Test the programs** without Docker (run each program on a temporary workspace) and keep the tests with the blueprint.

## Values the tool gives every stage

`AGENTTRIAL_UNIT` (the task), `AGENTTRIAL_TRY` (how many times this stage has started in the task), `AGENTTRIAL_ATTEMPT`, the folder of the workspace and the folder for the result. A container gets only the folders the flow lists.

## Be honest about

- A new blueprint costs real work: programs, an image, a README and tests. Offer a changed copy first.
- The runner knows no stage by name. Everything a stage means is in its own program.
- Images are rebuilt by `agenttrial build` and may differ slightly between builds; nothing records an image digest.
