# How to design a suite

A **suite** is the exam every arm takes: the tasks, in order, and the hidden checks that judge them. This page writes one for a ready-made blueprint, proves it works for free, and keeps it fair.

Prefer help? An AI assistant can do this with you: see [use an AI assistant](use-an-ai-assistant.md).

## What a suite is, and what it is not

```
suite (the content)                    blueprint (the machinery)
  suite.yaml   which blueprint, tasks    flow: which stages, in which order
  tasks/       one file per task         stages: what each one runs
  prompts/     the public brief          environments: containers, images
  files/       hidden checks, settings   programs: the agent, the gate ...
  treatments/  optional ready arms
```

A suite holds only content. It names the blueprint it runs on, and the blueprint says what the suite must supply. A suite never holds a model, a guide or a budget: those belong to an arm, so two arms can differ in exactly one thing.

## Before you start

- `agenttrial` is [installed](../start/install.md), and you did the [quick start](../start/quickstart.md).
- You picked a blueprint. This page uses `python-dev-one-gate` from the [blueprints repository](https://github.com/hamednourhani/agenttrial-blueprints): a model builds a Python package task by task, and after each task a gate runs the hidden scenarios of every task so far.

## 1. Read what the blueprint needs

Its `blueprint.yaml` lists the folders a suite must supply:

```yaml
needs:
  prompts: the public brief the agent reads before every task
  checks: the hidden scenarios, read only by the gate
  settings: system.json with facts about the program the agent writes (PACKAGE, TARGET, INVARIANT_HOOK), read by the smoke check and the gate
```

## 2. Copy the example suite

Every blueprint has a small example suite. Copy it and remove its ready-made arm (its answers fit the example's tasks, not yours):

```bash
cp -r agenttrial-blueprints/examples/python-dev-one-gate my-suite
rm -rf my-suite/treatments
```

```
my-suite/
  suite.yaml
  tasks/task_01.md, task_02.md
  prompts/standing_brief.md
  files/checks/scenarios/task_01.json, task_02.json
  files/settings/system.json
```

## 3. Name it and list the tasks

```yaml
kind: Suite
version: v2
name: my-inventory
spec:
  blueprint: python-dev-one-gate
  description: "An inventory service, built in four tasks."
  tasks:
    - {id: task_01, file: tasks/task_01.md}
    - {id: task_02, file: tasks/task_02.md}
  files:
    - {from: prompts, to: prompts}
    - {from: files/checks, to: checks}
    - {from: files/settings, to: settings}
```

`files` places suite folders into the workspace under the names the blueprint needs (`from` is in the suite, `to` is in the workspace). Tasks run in this order on the same code, and a later task is never shown early.

## 4. Write the brief

`prompts/standing_brief.md` is the public contract. The agent reads it before every task. Give the interface and neutral ground rules, never hints about the hidden checks:

```markdown
# Standing brief

Implement a Python package named `app` that exposes `create_system()` returning a fresh
object with a `handle(request: dict) -> dict` method.

- On success: `{"ok": True, "data": <dict>}`
- On failure: `{"ok": False, "error": {"code": "<UPPER_SNAKE_CODE>", "message": "<text>"}}`
```

Then say where the package is in `files/settings/system.json`, so the smoke check and the gate can find it:

```json
{"PACKAGE": "app", "TARGET": "app:create_system", "INVARIANT_HOOK": ""}
```

## 5. Write the tasks

One file per task in `tasks/`. Describe behavior you can see from outside: operations, inputs, outputs, error codes. Do not name internal classes, and do not hint at later tasks. A good suite grows: task 2 builds on task 1, and may change one earlier rule on purpose.

```markdown
# Task 02: reservations

Add `{"op": "reserve", "id": ..., "qty": n}`. It holds stock for an order.
Reserving more than is in stock fails with the code `INSUFFICIENT_STOCK`.
```

## 6. Write the hidden checks

For this blueprint, each task has a scenario file with the same name: `files/checks/scenarios/task_02.json`. The agent never sees it.

```json
{
  "schema_version": "1",
  "task_id": "task_02",
  "title": "Reservations",
  "scenarios": [
    {
      "name": "reserve_more_than_stock_fails",
      "steps": [
        {"request": {"op": "create_item", "id": "SKU-1"}, "expect_ok": true},
        {"request": {"op": "adjust", "id": "SKU-1", "qty": 5}, "expect_ok": true},
        {"request": {"op": "reserve", "id": "SKU-1", "qty": 9}, "expect_ok": false,
         "expect_error_code": "INSUFFICIENT_STOCK"}
      ]
    }
  ]
}
```

How the gate uses them:

- **Every task so far.** After task 3, the gate runs the scenarios of tasks 1, 2 and 3. A scenario of an earlier task that fails again is a **regression**.
- **Changing a rule on purpose.** A later scenario can list `"supersedes": ["task_01:old_name"]`; the old scenario is then no longer run.
- **Exact comparison.** Types must match (`true` is not `1`), objects need the exact keys, lists the exact length. The number `1` is also not `1.0`. A program written in JavaScript, TypeScript, Go or Java must print whole numbers without a decimal point; mark a field in `expect_strict_int_fields` when the difference matters, and check how your language writes numbers as JSON.
- **Fresh object.** Each scenario starts with a new `create_system()`.
- **Step fields:** `request`, `expect_ok`, and optionally `expect_data`, `expect_error_code`, `expect_strict_int_fields`, `repeat: n` (`{i}` in the request counts from 0).
- **Scenario fields:** `name`, `steps`, and optionally `max_duration_ms` (a time limit for the whole scenario; put on a step it is silently ignored).
- **Deterministic.** No clocks, random ids or network.
- **Extra checks (optional).** A `hooks.py` function can check more after a scenario passes: name it in `INVARIANT_HOOK` in `settings/system.json` and set `"run_hook": true` on the scenario. **Python blueprint only:** the Go, Java and TypeScript gates ignore `INVARIANT_HOOK` and `run_hook` without a message.
- **Isolated.** Each check runs in a fresh child process with a time limit, so a crash, a hang or a stray `print` cannot change the verdict.

The exact rules for each blueprint are in its README.

`agenttrial validate` checks that the folders each stage `needs` exist; it does not read the scenario files or `settings/system.json`. Check those with the conformance test or a run of the reference solution.

## 7. Check it

```bash
agenttrial validate my-suite \
  --blueprint agenttrial-blueprints/blueprints/longitudinal/python-dev-one-gate
agenttrial inspect my-suite \
  --blueprint agenttrial-blueprints/blueprints/longitudinal/python-dev-one-gate
```

`validate` prints `valid`, or lists every problem with a code ([all codes](../reference/observability.md#5-check-codes)). In the `inspect` plan, check that the agent stage cannot read `checks`.

## 8. Prove it for free

Before you pay for a model, prove two things: the checks **can pass**, and they **can fail**.

1. **Can pass.** Write a reference arm that replays correct code. Copy the example's stub arm (`agenttrial-blueprints/examples/python-dev-one-gate/treatments/stub`) to `arms/reference`, set `name: reference`, and put your correct files per task in `stub/script.json`:

   ```json
   {"schema_version": "1", "tasks": [
     {"task_id": "task_01", "files": {"app/__init__.py": "..."}},
     {"task_id": "task_02", "files": {"app/__init__.py": "..."}}
   ]}
   ```

   ```bash
   agenttrial build \
     --suite my-suite \
     --blueprint agenttrial-blueprints/blueprints/longitudinal/python-dev-one-gate \
     --runs-root /tmp/proof \
     --experiment proof
   agenttrial run \
     --runs-root /tmp/proof \
     --experiment proof \
     --arm reference \
     --treatment arms/reference \
     --max-tries 1 \
     --yes
   ```

   Every task must pass on the first try.

2. **Can fail.** Break one rule in a copy of the script (a second arm, for example `broken`), run it, and check that the gate fails at the scenario you meant. A check that cannot fail proves nothing.

## Keep it fair

- No hints. The brief and the tasks never mention the hidden checks or later tasks.
- No treatment in the suite. A guide, a model or a token budget goes in an arm.
- If the gate's feedback would give away expected values, run with `--max-tries 1` (one try per task).
- Keep suites in their own repository, and results (`--runs-root`) outside both.

## Next

- [Run an experiment](run-an-experiment.md) with your suite.
- [Files reference: suite](../reference/files.md#suite).
- Need a different flow or language? [Make a blueprint](make-a-blueprint.md).
