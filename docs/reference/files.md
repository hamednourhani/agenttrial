# Files reference

Every file `agenttrial` reads or writes is YAML (or JSON) with the same four top-level fields:

```yaml
kind: Suite          # what this file is
version: v2          # the version of that kind
name: my-suite       # its name: lowercase letters, digits, - and _
spec:                # the content
  ...
```

An optional `title` is a label for people. This page shows each kind with an example, then its fields. The exact rules are the schemas in [`schemas/`](../../schemas/README.md).

| Kind | File | Who writes it |
| --- | --- | --- |
| [Suite](#suite) | `suite.yaml` in a suite folder | suite author |
| [Blueprint](#blueprint) | `blueprint.yaml` in a blueprint folder | blueprint author |
| [Flow](#flow) | `flows/<name>.yaml` in a blueprint | blueprint author |
| [Stage](#stage) | `stages/<name>.yaml` in a blueprint | blueprint author |
| [Environment](#environment) | `environments/<name>.yaml` in a blueprint | blueprint author |
| [Treatment](#treatment) | `treatment.yaml` in an arm folder | you, for each arm |
| [Stage result](#stage-result) | `result.json`, written by a stage program | the stage |

Paths in these files are always relative, with no `..` and no folders that start with a dot.

## Suite

The content of an experiment. It names its blueprint and holds nothing about how it runs.

```yaml
kind: Suite
version: v2
name: starter
spec:
  description: "Two tiny tasks to try the whole tool for free."
  blueprint: starter
  tasks:
    - {id: task_01, file: tasks/task_01.md}
    - {id: task_02, file: tasks/task_02.md}
  files:
    - {from: prompts, to: prompts}
    - {from: files/checks, to: checks}
```

| Field | Meaning |
| --- | --- |
| `blueprint` | the `name` of the blueprint it runs on |
| `tasks` | the tasks, in order: an `id` and the `file` with its text. A later task is never shown early. |
| `files` | suite folders placed in the workspace before the first task: `from` (in the suite) and `to` (in the workspace). Together they must supply every name the blueprint `needs`. |
| `description` | one line for people |

A suite folder can also ship ready arms in `treatments/<arm>/`. How to write one: [design a suite](../how-to/design-a-suite.md).

## Blueprint

How one kind of experiment runs. The folder also holds `flows/`, `stages/`, `environments/`, `programs/` and `images/`.

```yaml
kind: Blueprint
version: v1
name: starter
title: Starter (a dummy blueprint to try the tool)
spec:
  description: "A tiny, free flow that runs on this machine."
  flow: default
  task_file: task.md
  needs:
    prompts: the public brief the agent reads before every task
    checks: the hidden expected answers, read only by the gate
```

| Field | Meaning |
| --- | --- |
| `flow` | the flow to use: a file in `flows/` |
| `task_file` | where in the workspace the runner places the text of the current task |
| `needs` | workspace names a suite must supply, each with the reason. Only that they exist is checked. |
| `description` | what it does, for people |

How to write one: [make a blueprint](../how-to/make-a-blueprint.md).

## Flow

The stages, in order, and the folders each one may see.

```yaml
kind: Flow
version: v1
name: default
spec:
  setup: []                      # once, before the first task
  task:                          # for every task, in order
    - loop:
        max_tries: 10
        stages:
          - loop:
              max_tries: 4
              stages:
                - stage: agent
                  read: [task.md, prompts, feedback]
                  write: [code]
                - stage: smoke
                  read: [code]
                  write: [feedback/smoke]
          - stage: gate
            read: [code, checks]
            write: [feedback/gate]
    - stage: metrics
      read: [code]
      write: []
      results: [gate]            # it receives the gate's latest result, read only
  finish: []                     # once, after the last task
  limits:
    task_timeout_seconds: 3600
```

| Field | Meaning |
| --- | --- |
| `setup`, `task`, `finish` | three lists of stages: once before all tasks, once per task, once after all tasks. Loops are allowed only in `task`. |
| `stage` | the name of a stage file |
| `read` | workspace folders or files the stage may read. Required, may be empty. |
| `write` | workspace folders the stage may write (and read). Required, may be empty. The runner saves these after each step. |
| `results` | earlier stages whose latest `result.json` this stage receives, read only |
| `loop` | a group that repeats until all its stages pass |
| `loop.max_tries` | how many tries the loop gets; 10 when left out. `run --max-tries` replaces it for every loop. |
| `limits.task_timeout_seconds` | the most active time one task may take; when it is used up, the task stops with the reason recorded |

A stage may be listed only once in a flow. Inside a loop, a stage can read what a later stage of the same loop wrote in the previous try: that is how the agent gets the gate's feedback. All cases, with pictures: [how loops work](../concepts/loops.md).

## Stage

One step: what to run, where, and how long it may take. A stage file has no access lists; those are in the flow.

```yaml
kind: Stage
version: v1
name: agent
title: Coding agent (OpenAI-compatible chat API)
spec:
  environment: agent-image
  timeout_seconds: 3600
  run:
    command: [python, /opt/stage/agent.py]
    env:
      MAX_TASK_TOKENS: "20000000"
    pass_env: [AGENT_API_KEY]
    network: bridge
  retry:
    max_attempts: 2
    when: [error, timeout]
```

| Field | Meaning |
| --- | --- |
| `environment` | the environment file it runs in. Left out means this machine (the host). |
| `run` | how to run it. The runner never reads it: it hands it to the environment, which checks it. See the table below. |
| `timeout_seconds` | the most time one attempt may take. Over it is a timeout: an infrastructure error, never a task fail. |
| `retry` | run the stage again when it could not run properly: up to `max_attempts`, for the outcomes in `when` (`error`, `timeout`). A `fail` is never retried. |
| `unenforced` | `[read, write]`: required for a stage on the host, which cannot enforce the folder lists. It is printed in the plan as a warning. |

The `run` block of the two environment types:

| Key | Host | Container | Meaning |
| --- | --- | --- | --- |
| `command` | yes | yes | the command and its arguments, as a list |
| `env` | yes | yes | fixed variables (not secrets) |
| `pass_env` | yes | yes | names of variables taken from your shell, for example a key. Only the name is written anywhere; a container gets it with `-e NAME`. |
| `network` | - | yes | `none` (the default) or a network name such as `bridge` |
| `limits` | - | yes | CPU and memory for this stage |

The variables every stage program gets (`AGENTTRIAL_WORKSPACE`, `AGENTTRIAL_UNIT`, ...) are listed in [make a blueprint](../how-to/make-a-blueprint.md#4-write-its-program).

## Environment

Where stages run.

**This machine.** Nothing is enforced: a stage can reach anything your user can. Use it only for trusted, harmless programs.

```yaml
kind: Environment
version: v1
name: local
spec:
  type: host
```

**A container.** Only the folders the flow lists are mounted, there is no network unless the stage asks, and secrets come in by name.

```yaml
kind: Environment
version: v1
name: agent-image
spec:
  type: container
  image: my-blueprint-agent:dev
  build:
    dockerfile: images/agent/Dockerfile
  limits:
    cpus: 2
    memory: 2g
```

| Field | Meaning |
| --- | --- |
| `type` | `host` or `container` |
| `image` | the image to use |
| `build.dockerfile` | build the image from this Dockerfile (in the blueprint) at `agenttrial build` |
| `build.network` | the network used while building the image |
| `engine` | `docker` (default) or `podman` |
| `env` | fixed, non-secret variables for every stage in it (for example proxy settings) |
| `limits` | `cpus`, `memory`, `timeout_seconds` |
| `engine_args` | extra raw flags for the engine, for special setups |
| `tmp_exec` | `true` lets programs run from `/tmp` (by default `/tmp` cannot run programs); the Go checks image needs it |
| `how_to_get` | the hint shown when the image is missing, for example how to build or pull it |

## Treatment

What one arm changes. It lives in an arm folder (`treatment.yaml` plus any files it brings), and it is frozen when the arm first runs.

```yaml
kind: Treatment
version: v6
name: with-guide              # must equal the arm name given to `run --arm`
spec:
  description: "The control setup plus a coding guide."
  stages:
    agent:
      run:
        env:
          MODEL: "my-model-name"
          BASE_URL: "https://api.my-provider.example/v1"
      read_add: [notes]
    smoke:
      enabled: false
  files:
    - {from: context, to: prompts/context}
```

| Field | Meaning |
| --- | --- |
| `stages.<stage>.enabled` | `false` turns the stage off. It is recorded as `skipped`, and counts as passed. |
| `stages.<stage>.run` | merged over the stage's `run` block: mappings merge key by key, anything else is replaced. So `run.env.MODEL` sets one variable and keeps the others, and `run.pass_env: []` removes the key. |
| `stages.<stage>.read_add`, `write_add` | extra folders the stage may read or write in this arm |
| `stages.<stage>.results_add` | extra earlier stages whose result it receives |
| `files` | files from the arm folder placed in the workspace, like suite files |
| `canaries` | fake secrets the runner places at a workspace path, each with a `label`. If one shows up in what is saved, it is recorded as a finding (only the label, never the value). |

A treatment can change only stages the flow already has. It cannot add a stage or change the order. Which settings a stage reads (`MODEL`, `MAX_TASK_TOKENS`, ...) is in its blueprint's README. How to use it: [compare two setups](../how-to/compare-setups.md).

## Stage result

The one file a stage program must write, in `$AGENTTRIAL_RESULT_DIR/result.json`.

```json
{
  "status": "fail",
  "summary": "3 of 5 scenarios passed",
  "details": {"failed": ["task_01:reserve", "task_02:cancel"]},
  "usage": {"regressions": 1}
}
```

| Field | Meaning |
| --- | --- |
| `status` | `pass`; `fail` (the work is not good yet: the loop tries again); `error` (the stage itself broke: the task stops); `skipped` |
| `summary` | one line, in the stage's own words |
| `details` | anything. Stored, never read by the runner. |
| `usage` | numbers the stage reports about itself. The report adds them up per task, one column per name. |

A missing or broken `result.json` is an infrastructure error (`RT_RESULT_MISSING`, `RT_RESULT_INVALID`), never a task fail.
