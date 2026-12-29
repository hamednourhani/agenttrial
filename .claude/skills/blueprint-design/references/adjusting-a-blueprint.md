# Changes users ask for, and what each one means

Always work on the user's **copy** of a blueprint (step 5 of the skill), never on the catalog's. After each change, explain only what changed: the flow picture before and after, what it costs, and what it cannot do. Then ask once: "does this fit now?".

Files in a blueprint: `blueprint.yaml` (name, needs), `flows/default.yaml` (the flow), `stages/<name>.yaml` (one per stage), `environments/*.yaml`, `programs/`, `images/`.

| The user asks for | Change | Cost or limit to say |
| --- | --- | --- |
| more or fewer tries for a task | `max_tries` on the loop in `flows/default.yaml` (a loop with none gets 10) | each try is one more model call. For a single run only: `--max-tries N` on `run`, which replaces the number of every loop |
| more or fewer build-check fixes | `max_tries` of the inner loop around the AI stage and the build check | the fixes do not use the task's tries |
| no build check | take the stage out of the flow in the copy; or turn it off for one arm (`enabled: false` in the arm's `treatment.yaml`) | the report then has no `smoke_checks`; an arm can only turn a stage off, never add one |
| a review stage (a judge that reads the code before the tests) | add `stages/<name>.yaml`, a program that writes `feedback/<name>`, and an entry in the loop, before the gate; the AI stage lists that feedback folder in its `read` | one more stage per try; an AI judge also costs model calls |
| a repair stage that fixes what the gate found | add a stage and a loop of its own: stage and gate repeat on their own, inside the task loop (see the nested loops in [docs/concepts/loops.md](../../../../docs/concepts/loops.md)) | the tries multiply: 10 x 10 means up to 100 gate runs |
| a stage before or after the loops | add it outside the loop block (before it, for setup per task; after it, for something that must not send the task back) | it runs once per task |
| another language or build command | `BUILD_COMMAND`, `RUN_COMMAND` in the suite's `settings/system.json`, or in the stage's `run.env` (an arm may override); a new toolchain needs the checks image changed | the image must contain the toolchain; Docker is needed |
| other limits on time, memory, network | `timeout_seconds` in the stage file; `limits` in the environment file; `network` in the stage's `run` block | a host stage enforces nothing |
| a different model, provider or prompt | not a blueprint change: it is an **arm** (a `treatment.yaml`); go back to suite-design | |
| stop after the first failure of a task | `--max-tries 1` for the run, or `max_tries: 1` on the loop | the AI gets no feedback loop |
| extra numbers in the report | the stage writes them under `usage` in its result (for example `smoke_checks`); the report adds up every number by name | the report knows no stage by name |

## What the tool cannot do (say so, offer the nearest)

- A stage cannot go back to a stage of its choice. A failure always goes back to the **start of its own loop**. If you need another route, put those stages in their own loop.
- An arm cannot add a stage or change the order of stages. Stages are in the flow; an arm may turn one off.
- The runner reads only each stage's status (`pass`, `fail`, ...). It never reads what a result says, so a rule like "go back only if the test failed with error X" is not possible.
- The `host` environment enforces nothing: it is for trying the tool, not for a stage that runs a model or generated code.

## Rules to keep when editing a flow

- A stage lists the folders it may read and write. The hidden tests folder may be listed only for the stages that must see it (the gate, the build check if it needs settings), never for the AI stage.
- A stage that gives feedback replaces its whole feedback folder on every run, and leaves it empty when it passes. The runner does not do this.
- Two stages must not write the same folder as the suite's own data.
- After any change: `agenttrial validate <suite> --blueprint <folder>`, then `agenttrial inspect <suite> --blueprint <folder>` and read the access plan.

## Before and after, as the user sees it

```
before: loop (10 tries):  agent -> smoke -> gate
after:  loop (10 tries):  loop (4 tries): agent -> smoke ;  judge ;  gate
```

Say in words: "the AI is now reviewed before the hidden tests run, so a bad idea is caught earlier; it adds one model call per try".
