# Quick start

Goal: run one experiment in about five minutes, free, with nothing to install but `agenttrial`. Then see how a real one works.

You need Python 3.11+ and [uv](https://docs.astral.sh/uv/) (or `pip install agenttrial`).

How this works, in five steps: **install** `agenttrial`; **pick a blueprint** (the machinery of one kind of experiment: flow, stages, environments, programs, images); **write or pick a suite** (the content: tasks, hidden checks, brief; it names its blueprint); **build** (check, freeze, prepare); **run**. The `agenttrial` command knows no blueprint and no stage. Real blueprints are in the [agenttrial-blueprints](https://github.com/hamednourhani/agenttrial-blueprints) catalog; this page uses the dummy `starter` that ships with the tool, so you need no Docker, no model and no key.

## 1. Get the starter

Either clone this repository (`blueprints/starter/` and `examples/starter/` are in it), or create the files shown at the end of this page (sixteen small files). Then:

```bash
uv sync                    # in a clone; with pip you already have the command
```

## 2. Check the suite against its blueprint

```bash
uv run agenttrial validate examples/starter --blueprint blueprints/starter   # "valid", or every problem listed
uv run agenttrial inspect examples/starter --blueprint blueprints/starter    # the plan: who may read and write what
```

The plan is the important part. In this suite the stage that writes the answers can read the task and the brief but **not** the checks; the stage that judges can read the checks. That is how the checks stay hidden. The runner knows nothing about those roles: it enforces the lists in the flow. The starter runs on your machine (the `host` environment), which enforces nothing, so the plan warns about it; real blueprints run stages in containers.

## 3. Build once, then run an arm, for free

An **arm** is a folder with a `treatment.yaml`: what differs in this run. The suite ships two, in `examples/starter/treatments/`: `stub` (answers right) and `wrong` (never gets task 1 right, so the loop stalls on purpose).

```bash
uv run agenttrial build --suite examples/starter --blueprint blueprints/starter \
  --runs-root ~/runs --experiment try-01
uv run agenttrial run --runs-root ~/runs --experiment try-01 --arm stub --yes
```

`build` prints one line per step (read, check, freeze the snapshot, prepare the environments of every stage, check this machine), says what failed if anything did, and ends with the `run` command to use next. An experiment is built once. If a step fails, fix the problem and run the same `build` again: it continues where it stopped. `run` runs one arm; the first run of an arm freezes its folder (here from the suite's own `treatments/stub/`), and later runs of it need no folder. `run` refuses an experiment that was never built.

The run ends with `done: 2 task(s) finished`. The frozen snapshot of the suite and the blueprint is in `~/runs/try-01/snapshot/`, so the run does not need either folder any more.

## 4. A real experiment

Pick a blueprint from the catalog, for example `python-dev-one-gate`, and a suite for it (the catalog has an example suite for each blueprint; the [agenttrial-suites](https://github.com/hamednourhani/agenttrial-suites) repository has real ones). Make an arm from the blueprint's template and fill in the model and the endpoint.

```bash
cp -r <blueprint-folder>/treatment-templates/model arms/control
# edit arms/control/treatment.yaml: set `name: control`, MODEL, BASE_URL (and the optional PRICE_* values)
export AGENT_API_KEY="$MY_KEY"   # the stage reads this name; the value stays in your shell
uv run agenttrial build --suite <suite> --blueprint <blueprint-folder> \
  --runs-root ~/runs --experiment exp-01
uv run agenttrial run --runs-root ~/runs --experiment exp-01 --arm control \
  --treatment arms/control --tasks task_01..task_01 --yes
```

`build` builds the images of every stage of the blueprint (needs Docker running); it does this once, for all arms. `--tasks task_01..task_01` runs one task: a cheap first look. A cost appears in the report only if the treatment sets all three `PRICE_*` values; otherwise it shows `n/a`.

**Resume:** if a run stops (exit 6 or 7) or you used `--tasks`, run the same `run` command again (the `--treatment` folder is only needed the first time). A finished `--tasks` range is refused so nothing is paid for twice; give the next range or drop `--tasks`. An arm never changes once it has run: to test something else, use a new `--arm`.

## 5. Look at the result

```bash
uv run agenttrial status --runs-root ~/runs --experiment try-01
uv run agenttrial report --runs-root ~/runs --experiment try-01
```

`report` writes `REPORT.md` for every run (rounds, how the deciding stage ended, and whatever numbers the stages reported, such as tokens and cost). The files a run produced are in `~/runs/try-01/code/<arm>/<run>/`. "done" means the runner finished, not that the work was good: read the report.

## 6. Make your own suite

Copy an example suite, then change what the blueprint says it needs (see its README and `needs` in its `blueprint.yaml`): the tasks (`tasks/`), the hidden checks, the brief. The [suite authoring guide](suite-authoring.md) walks through it. You can also ask an AI assistant: the `suite-design` skill in `.claude/skills/` does it for you, starting from a blueprint.

A suite never holds a flow, stages or environments. If you need another flow, write or copy a blueprint.

## Exit codes

0 done, 1 unexpected error, 2 bad usage, 3 invalid suite or blueprint, 4 not found (or `run` before `build`), 5 conflict (exists, locked, changed, finished range, or a run from the 0.x line), 6 a task stalled (resume it), 7 infrastructure (a stage failed, or Docker, git, an image or a key is missing).

## Advanced options

- **Compare setups:** a second arm folder in the same experiment, run with its own `--arm` and `--treatment` and no new `build` (for example the first one plus a context guide listed under `files:`); arms never share a workspace. See [running experiments](experiments.md).
- **Fork:** `--fork-from other-arm:run-01@task_05 --run-id run-02` starts from another run's code after `task_05`; `--fork-from other-experiment/arm:run-01@task_05` takes it from another experiment built from the same suite and blueprint.
- **Limits:** `--max-rounds` (rounds per task; `--max-iters` still works). A stage's own budget (the Python agent's `MAX_TASK_TOKENS`) is set in its `run.env`.
- **Your own flow, stages or language:** write or copy a blueprint (see the [starter README](../../blueprints/starter/README.md)), or read [the schemas](../../schemas/README.md) and [ADR-0013](../adr/0013-flow-runner-and-stage-model.md).
- **All commands and flags:** [cli.md](../reference/cli.md).

## The starter files

These are the files of the dummy blueprint and its suite, exactly as they are in this repository (a test keeps this page and the files identical).

### The blueprint (`blueprints/starter/`)

**`blueprint.yaml`**

```yaml
kind: Blueprint
version: v1
name: starter
title: Starter (a dummy blueprint to try the tool)
spec:
  description: "A tiny, free flow that runs on this machine with no model and no Docker: a stub agent writes an answer per task and a gate checks all answers so far."
  flow: default
  task_file: task.md
  needs:
    prompts: the public brief the agent reads before every task
    checks: the hidden expected answers, read only by the gate
```

**`flows/default.yaml`**

```yaml
kind: Flow
version: v1
name: default
spec:
  task:
    - loop:
        max_rounds: 3
        decides: gate
        stages:
          - stage: agent
            read: [task.md, prompts, feedback]
            write: [code, agent-state]
          - stage: gate
            read: [code, checks]
            write: [feedback/gate]
  limits:
    task_timeout_seconds: 300
```

**`environments/local.yaml`**

```yaml
kind: Environment
version: v1
name: local
title: "This machine (no isolation, nothing is enforced; for trusted stub programs only)"
spec:
  type: host
```

**`stages/agent.yaml`**

```yaml
kind: Stage
version: v1
name: agent
title: Stub agent (replays the answers of the arm's script; no model)
spec:
  environment: local
  timeout_seconds: 60
  unenforced: [read, write]
  run:
    command: [sh, -c, 'python3 "$AGENTTRIAL_BLUEPRINT/programs/agent.py"']
    env:
      SCRIPT: stub/script.json
```

**`stages/gate.yaml`**

```yaml
kind: Stage
version: v1
name: gate
title: Gate (every answer so far must equal the hidden expected answer)
spec:
  environment: local
  timeout_seconds: 60
  unenforced: [read, write]
  run:
    command: [sh, -c, 'python3 "$AGENTTRIAL_BLUEPRINT/programs/gate.py"']
```

**`programs/agent.py`**

```python
"""Stub agent: writes the answer its script lists for this task and round. No model, no key."""

from __future__ import annotations

import json
import os
from pathlib import Path


def main() -> None:
    workspace = Path(os.environ["AGENTTRIAL_WORKSPACE"])
    unit = os.environ["AGENTTRIAL_UNIT"]
    round_number = int(os.environ.get("AGENTTRIAL_ROUND", "1"))
    script_path = workspace / os.environ.get("SCRIPT", "stub/script.json")
    result = Path(os.environ["AGENTTRIAL_RESULT_DIR"]) / "result.json"
    if not script_path.is_file():
        why = "no script: this stage needs the arm's stub/script.json"
        out = {"status": "error", "summary": why}
    else:
        answers = json.loads(script_path.read_text(encoding="utf-8")).get(unit, [])
        if not answers:
            out = {"status": "fail", "summary": f"the script has no answer for {unit}"}
        else:
            answer = answers[min(max(round_number - 1, 0), len(answers) - 1)]
            target = workspace / "code" / "answers" / f"{unit}.txt"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(answer, encoding="utf-8")
            out = {
                "status": "pass",
                "summary": f"wrote the answer for {unit} (round {round_number})",
                "usage": {"steps": 1},
            }
    result.write_text(json.dumps(out), encoding="utf-8")


if __name__ == "__main__":
    main()
```

**`programs/gate.py`**

```python
"""Gate: every task so far must have its answer, equal to the hidden expected one."""

from __future__ import annotations

import json
import os
from pathlib import Path


def main() -> None:
    workspace = Path(os.environ["AGENTTRIAL_WORKSPACE"])
    unit = os.environ["AGENTTRIAL_UNIT"]
    expected = json.loads((workspace / "checks" / "expected.json").read_text(encoding="utf-8"))
    ids = list(expected)
    so_far = ids[: ids.index(unit) + 1] if unit in ids else ids
    wrong = [
        t
        for t in so_far
        if not (workspace / "code" / "answers" / f"{t}.txt").is_file()
        or (workspace / "code" / "answers" / f"{t}.txt").read_text(encoding="utf-8") != expected[t]
    ]
    feedback = workspace / "feedback" / "gate"
    feedback.mkdir(parents=True, exist_ok=True)
    text = "all answers so far are right" if not wrong else f"wrong or missing: {', '.join(wrong)}"
    (feedback / "feedback.txt").write_text(text + "\n", encoding="utf-8")
    out = {
        "status": "pass" if not wrong else "fail",
        "summary": f"{len(so_far) - len(wrong)} of {len(so_far)} answers right",
        "details": {"wrong": wrong},
    }
    (Path(os.environ["AGENTTRIAL_RESULT_DIR"]) / "result.json").write_text(
        json.dumps(out), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
```

### The suite (`examples/starter/`)

**`suite.yaml`**

```yaml
kind: Suite
version: v2
name: starter
spec:
  description: "Two tiny tasks to try the whole tool for free: no model, no Docker, no key."
  blueprint: starter
  tasks:
    - {id: task_01, file: tasks/task_01.md}
    - {id: task_02, file: tasks/task_02.md}
  files:
    - {from: prompts, to: prompts}
    - {from: files/checks, to: checks}
```

**`tasks/task_01.md`**

```markdown
# Task 01

Write the greeting into answers/task_01.txt.
```

**`tasks/task_02.md`**

```markdown
# Task 02

Write the name of the planet into answers/task_02.txt.
```

**`prompts/standing_brief.md`**

```markdown
# Standing brief

Each task has one answer file. Write only the answer.
```

**`files/checks/expected.json`**

```json
{
  "task_01": "hello",
  "task_02": "earth"
}
```

**`treatments/stub/treatment.yaml`**

```yaml
kind: Treatment
version: v6
name: stub
spec:
  description: "The stub answers right: a free run that finishes."
  stages:
    agent:
      read_add: [stub]
  files:
    - {from: stub, to: stub}
```

**`treatments/stub/stub/script.json`**

```json
{
  "task_01": ["wrong", "hello"],
  "task_02": ["earth"]
}
```

**`treatments/wrong/treatment.yaml`**

```yaml
kind: Treatment
version: v6
name: wrong
spec:
  description: "The stub never gets task_01 right: the loop runs out its rounds and stalls."
  stages:
    agent:
      read_add: [stub]
  files:
    - {from: stub, to: stub}
```

**`treatments/wrong/stub/script.json`**

```json
{
  "task_01": ["wrong"],
  "task_02": ["earth"]
}
```
