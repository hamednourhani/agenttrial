# Quick start

Run a whole experiment in about five minutes, for free. No model, no key and no Docker: a fake agent gives fixed answers, so you can see every part of the tool work.

**Before you start:** [install agenttrial](install.md) from a clone and activate its environment (this page uses the example files in the repository). If you installed with pip, create the files shown [at the end of this page](#the-starter-files) instead.

## What you will run

```
for each task (two tasks):

   agent  ---->  gate          the gate compares the answers with hidden expected answers
     ^             |
     +--- fail ----+           a fail sends the agent back for another try (up to 3)
```

- The **suite** (`examples/starter`) is the content: two tasks, a short brief, the hidden expected answers.
- The **blueprint** (`blueprints/starter`) is the machinery: the flow above, its two stages and the small programs they run.
- An **arm** is one setup you test. The suite ships two: `stub` gives the right answers (task 1 needs a second try), `wrong` never gets task 1 right.

## 1. Check the suite

```bash
agenttrial validate examples/starter \
  --blueprint blueprints/starter
```

It prints `valid`. If something is wrong it lists every problem at once, each with a code.

## 2. Look at the plan

```bash
agenttrial inspect examples/starter \
  --blueprint blueprints/starter
```

Part of what it prints:

```
path           agent         gate
checks         -             read
code           write         read
feedback       read          -
feedback/gate  -             write
prompts        read          -
task.md        read          -
```

This table is the most important output of the tool: it shows which stage may read or write which folder. The agent can read the task and the brief, but **not** `checks`. That is how the checks stay hidden.

The plan also warns that these two stages run directly on your machine, where nothing enforces the table. That is fine for this dummy. The ready-made blueprints run their stages in containers, which do enforce it.

## 3. Build the experiment

```bash
agenttrial build \
  --suite examples/starter \
  --blueprint blueprints/starter \
  --runs-root ~/runs \
  --experiment try-01
```

```
[ok] read the suite and its blueprint: suite 'starter', blueprint 'starter'
[ok] check the suite against its blueprint: 2 tasks, 2 stages
[ok] freeze the snapshot: experiment 'try-01' created
[ok] prepare the environments of every stage: local: runs directly on this machine; nothing to prepare
[ok] check this machine: container engine, images and tools are ready (keys are checked when an arm runs)

built: ready to run.
Next: agenttrial run --runs-root ~/runs --experiment try-01 --arm stub
```

`build` copies the suite and the blueprint into `~/runs/try-01/snapshot/` and freezes them. From now on the experiment does not need the original folders. You build an experiment once; every arm runs from the same frozen copy.

## 4. Run an arm

```bash
agenttrial run \
  --runs-root ~/runs \
  --experiment try-01 \
  --arm stub \
  --yes
```

It ends with `done: 2 task(s) finished`. Without `--yes`, it shows the plan and asks you to confirm first.

Now run the arm that fails on purpose:

```bash
agenttrial run \
  --runs-root ~/runs \
  --experiment try-01 \
  --arm wrong \
  --yes
```

It ends with `stalled` and exit code 6: task 1 used all 3 tries without a pass. Nothing is lost. Running the same command again would try the task again (see [resume a run](../how-to/resume-a-run.md)).

## 5. See the results

```bash
agenttrial status \
  --runs-root ~/runs \
  --experiment try-01
agenttrial report \
  --runs-root ~/runs \
  --experiment try-01
```

`status` prints one line per run:

```
stub:run-01 finished, 2 of 2 tasks done
wrong:run-01 stalled task_01 (loop-1 try 3), 0 of 2 tasks done
```

`report` writes a `REPORT.md` for each run. This is the one for `stub`:

| unit | tries | last loop stage ended | first pass | steps |
| --- | --- | --- | --- | --- |
| task_01 | 2 | pass | 2 | 2 |
| task_02 | 1 | pass | 1 | 1 |

Task 1 needed 2 tries: the first answer was wrong, the gate said so, and the second try passed. `steps` is a number the agent stage reported about itself; real stages also report tokens and cost.

"done" means the runner reached the end. It does not say the work was good: the report does.

## What you just did

You built one experiment and ran two arms on the same frozen suite. That is the whole tool. A real experiment works the same way, with a real blueprint, a model, and stages in containers.

## Next

- [Run an experiment](../how-to/run-an-experiment.md) with a real model.
- [Compare two setups](../how-to/compare-setups.md), for example with and without a guide.
- [Design your own suite](../how-to/design-a-suite.md).
- Not sure what a word means? See the [glossary](../GLOSSARY.md).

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
        max_tries: 3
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
"""Stub agent: writes the answer its script lists for this task and try. No model, no key."""

from __future__ import annotations

import json
import os
from pathlib import Path


def main() -> None:
    workspace = Path(os.environ["AGENTTRIAL_WORKSPACE"])
    unit = os.environ["AGENTTRIAL_UNIT"]
    try_number = int(os.environ.get("AGENTTRIAL_TRY", "1"))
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
            answer = answers[min(max(try_number - 1, 0), len(answers) - 1)]
            target = workspace / "code" / "answers" / f"{unit}.txt"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(answer, encoding="utf-8")
            out = {
                "status": "pass",
                "summary": f"wrote the answer for {unit} (try {try_number})",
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
  description: "The stub never gets task_01 right: the loop runs out its tries and stalls."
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
