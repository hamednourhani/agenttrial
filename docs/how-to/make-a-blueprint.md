# How to make a blueprint

A **blueprint** is the machinery of one kind of experiment: which stages run, in which order, where they run, and the programs they run. Make one when no ready-made blueprint fits, for example another language or an extra stage such as a reviewer.

Often you do not need a new one: copy the closest ready-made blueprint and change it. Prefer help? The `blueprint-design` skill picks or adapts one with you: see [use an AI assistant](use-an-ai-assistant.md).

## What is in a blueprint

```
my-blueprint/
  blueprint.yaml        its name, what it does, which flow to use, what a suite must supply
  flows/default.yaml    the stages in order, the loops, and the folders each stage may read and write
  stages/<stage>.yaml   one per stage: where it runs, the command, the time limit, retries
  environments/*.yaml   where stages run: a container (with its image) or this machine
  programs/             the code the stages run, in any language
  images/<x>/Dockerfile the images the container environments build
  README.md             what it does, a picture of the flow, the stages, the report columns
  VERSION               optional: the release version (the ready-made blueprints have one)
```

The tool never reads `VERSION`, but a build copies and hashes every file of the blueprint, so a run records which version it ran on. `agenttrial` itself knows no stage. "agent", "gate" or "reviewer" are names you choose; what a stage does is only in its program.

## 1. Start from a copy

The smallest example is the dummy [starter](../../blueprints/starter/README.md) in this repository. The smallest real one is `typescript-dev-one-gate` in the [blueprints repository](https://github.com/hamednourhani/agenttrial-blueprints).

```bash
cp -r blueprints/starter my-blueprint
```

Set a new `name` in `my-blueprint/blueprint.yaml`:

```yaml
kind: Blueprint
version: v1
name: my-blueprint
title: Starter with a reviewer
spec:
  description: "A stub agent writes an answer, a reviewer and a gate check it."
  flow: default
  task_file: task.md            # where the runner puts the text of the current task
  needs:                        # the folders a suite must supply, and why
    prompts: the public brief the agent reads before every task
    checks: the hidden expected answers, read only by the gate
```

## 2. Write the flow

The flow lists the stages and the folders each may `read` and `write`. This is what keeps checks hidden: a stage only sees the folders listed for it. Here a `reviewer` stage is added between the agent and the gate:

```yaml
kind: Flow
version: v1
name: default
spec:
  task:                          # runs for every task, in order
    - loop:
        max_tries: 3             # the loop repeats until all its stages pass
        stages:
          - stage: agent
            read: [task.md, prompts, feedback]
            write: [code, agent-state]
          - stage: reviewer
            read: [code]
            write: [feedback/reviewer]
          - stage: gate
            read: [code, checks]
            write: [feedback/gate]
  limits:
    task_timeout_seconds: 300
```

A stage that does not pass sends its loop back to the start; the agent then reads the feedback. Loops can hold loops. See [how loops work](../concepts/loops.md) for every case, with pictures.

## 3. Write a stage

`stages/reviewer.yaml`:

```yaml
kind: Stage
version: v1
name: reviewer
title: Reviewer (fails an empty answer)
spec:
  environment: local
  timeout_seconds: 60
  unenforced: [read, write]      # required on the host: says out loud that nothing enforces the lists
  run:
    command: [sh, -c, 'python3 "$AGENTTRIAL_BLUEPRINT/programs/reviewer.py"']
```

`run` belongs to the environment: the runner hands it over without reading it. `retry` (optional) runs the stage again after a crash or a timeout, never after a `fail`.

## 4. Write its program

A stage program can be in any language. It gets these variables:

| Variable | Value |
| --- | --- |
| `AGENTTRIAL_WORKSPACE` | the workspace folder (only the listed folders are there in a container) |
| `AGENTTRIAL_RESULT_DIR` | the folder where it must write `result.json` |
| `AGENTTRIAL_UNIT` | the current task, for example `task_02` |
| `AGENTTRIAL_TRY` | how many times this stage has started in this task |
| `AGENTTRIAL_ATTEMPT` | the attempt number (more than 1 after a retry) |
| `AGENTTRIAL_BLUEPRINT` | the blueprint folder (on the host) |
| `AGENTTRIAL_RESULTS_<STAGE>` | the result folder of an earlier stage, if the flow lists it under `results` |

It must write one `result.json`:

```json
{"status": "fail", "summary": "the answer for task_02 is empty",
 "details": {"empty": ["task_02"]}, "usage": {"empty_answers": 1}}
```

- `status`: `pass`, `fail` (the work is not good yet: the loop tries again) or `error` (the stage itself broke: the task stops).
- `summary`: one line, in the stage's own words.
- `details`: anything; the runner stores it and never reads it.
- `usage`: numbers; the report adds them up per task, one column per name.

`programs/reviewer.py`:

```python
import json, os
from pathlib import Path

workspace = Path(os.environ["AGENTTRIAL_WORKSPACE"])
unit = os.environ["AGENTTRIAL_UNIT"]
answer = workspace / "code" / "answers" / f"{unit}.txt"
empty = not answer.is_file() or not answer.read_text().strip()

feedback = workspace / "feedback" / "reviewer"
feedback.mkdir(parents=True, exist_ok=True)
(feedback / "feedback.txt").write_text("the answer is empty\n" if empty else "")

result = {"status": "fail" if empty else "pass",
          "summary": "empty answer" if empty else "answer present",
          "usage": {"empty_answers": int(empty)}}
(Path(os.environ["AGENTTRIAL_RESULT_DIR"]) / "result.json").write_text(json.dumps(result))
```

A stage that gives feedback should rewrite its feedback on every run, and leave it empty when it passes, so the agent never reads an old complaint.

## 5. Choose where stages run

The starter runs on this machine (`type: host`), which enforces nothing. For anything that runs a model or code a model wrote, use a container:

```yaml
kind: Environment
version: v1
name: checks-image
spec:
  type: container
  image: my-blueprint-checks:dev
  build:
    dockerfile: images/checks/Dockerfile
  limits: {cpus: 2, memory: 2g}
```

A container sees only the folders its stage lists, has no network unless the stage asks for it (`network: bridge` in its `run`), and gets a secret only by name (`pass_env: [AGENT_API_KEY]` in its `run`). `agenttrial build` builds the image.

## 6. Check it

Try it with the starter suite (it supplies `prompts` and `checks`):

```bash
agenttrial validate examples/starter \
  --blueprint my-blueprint
agenttrial inspect examples/starter \
  --blueprint my-blueprint
```

`validate` fails with `BLUEPRINT_MISMATCH` because the suite names `starter`; for a quick try, set `blueprint: my-blueprint` in a copy of the suite. In the `inspect` plan, check that the stage that does the work cannot read the hidden checks. Then `build` and `run` the free stub arm, as in the [quick start](../start/quickstart.md).

## 7. Finish it

- **README:** what it does, a picture of the flow, a table of the stages (reads, writes, what it does), the report columns, and the settings an arm can change.
- **An example suite** with a free stub arm, so anyone can try it without a model.
- **A treatment template** (`treatment-templates/`), a starting arm folder for users.
- **Tests** for the programs: run each one on a temporary workspace, without Docker.

## Next

- [How loops work](../concepts/loops.md).
- [Files reference](../reference/files.md): every field of a flow, stage and environment.
- [Design a suite](design-a-suite.md) for your blueprint.
