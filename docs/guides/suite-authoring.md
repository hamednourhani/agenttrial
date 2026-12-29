# Guide: Writing a Suite

A **suite** is the reusable exam that every arm runs. It holds the ordered tasks, the public brief, the hidden checks, and the flow files. It holds nothing about which model, guide or token budget you are testing: that is a treatment.

A suite is the content of an experiment: tasks, hidden checks, a brief, and arms. It names a **blueprint**, which holds how the experiment runs (flow, stages, environments, programs, images). Pick one from the `agenttrial-blueprints` repository (for example `python-dev-one-gate`: an agent writes a Python package task by task, and after each task hidden scenarios check the whole package), and read its README for what a suite must supply. This page uses the dummy [starter blueprint](../../blueprints/starter/README.md) that ships with the tool. For another flow, language or stage, write or copy a blueprint and read [the schemas](../../schemas/README.md).

Want help? The `suite-design` skill in `.claude/skills/` does all of this with you, starting from the blueprint.

## 1. Start from the example

```bash
cp -r examples/starter my-suite
rm -rf my-suite/README.md my-suite/treatments/stub my-suite/treatments/wrong   # their scripts replay the example's tasks
```

What is in it:

| Path | What it is | Who may read it |
| --- | --- | --- |
| `suite.yaml` | The task list, the default flow, and which folders become part of the workspace. | the runner |
| `tasks/task_NN.md` | One task prompt each. Describe behavior you can observe from outside. | agent (current task only) |
| `prompts/standing_brief.md` | The public contract, shown before every task. | agent |
| `files/checks/scenarios/task_NN.json` | The hidden checks of each task. | gate only |
| `flows/default.yaml`, `stages/`, `environments/` | The flow, its four stages, and the two images. | the runner |

The flow file says who may read what. Only the `container` environment enforces it: the `host` environment enforces nothing, so a stage there can reach anything this user can. Keep stages that run a model or generated code in containers. The agent stage reads `task.md`, `prompts` and `feedback`; it cannot read `checks`. Run `agenttrial inspect my-suite` any time to see the matrix.

## 2. Write the brief

`prompts/standing_brief.md` is the public contract. Put only the interface and neutral ground rules in it, never hints about file layout, design patterns or the hidden checks. For the Python blueprint the agent builds a package that exposes a factory (`create_system()`) returning a fresh object with `handle(request: dict) -> dict`.

```markdown
# Public Interface Contract

Expose `app.create_system()` returning a fresh instance with `handle(request: dict) -> dict`.

- Success: `{"ok": true, "data": { ... }}`
- Rejection: `{"ok": false, "error": {"code": "<CODE>", "message": "..."}}`

Keep state in memory. Do not write to disk or call the network.
```

## 3. Write the tasks

One file per task in `tasks/`, listed in order in `suite.yaml` under `spec.tasks`. Each describes observable behavior only: operations, inputs, outputs, error codes. Never name internal classes or hint at later tasks. A good suite grows by accumulation: task 2 builds on task 1 and may deliberately change one earlier rule.

## 4. Write the hidden scenarios

`files/checks/scenarios/<task_id>.json` has the same name as its task. Scenarios are hidden from the agent and are the only pass or fail judge. Each scenario runs against a **fresh** `create_system()` and compares `handle()` responses only.

```json
{
  "schema_version": "1",
  "task_id": "task_02",
  "title": "Reservations",
  "scenarios": [
    {
      "name": "reserve_reduces_stock",
      "supersedes": ["task_01:reject_zero_qty_legacy"],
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

The rules the gate applies:

- **Cumulative.** After task N, the gate runs every scenario of tasks 1 to N, minus the ids that a later scenario lists in its `supersedes` array (use it when a rule changes on purpose; each id must belong to an earlier task). A scenario id is `task_id:name`; a name must not contain `:`.
- **Strict equality.** Scalars compare with exact types (`True != 1`, `1.0 != 1`); dicts need the exact key set; lists the exact length.
- **Step fields.** `request`, `expect_ok`, and optionally `expect_data`, `expect_error_code`, `expect_strict_int_fields` (a list of fields that must be real ints), `repeat: n` (expands the step `n` times and substitutes `{i}`, counting from 0), `max_duration_ms`.
- **Deterministic.** No random ids, clocks or network.
- **An empty active set fails.** At least one scenario must exist.
- **Hooks.** An optional `hooks.py` can check extra invariants after a scenario passes (set `INVARIANT_HOOK` in `stages/gate.yaml` and `"run_hook": true` on the scenario). It runs inside the gate's child process.
- **Isolation.** Each evaluation runs in a fresh child process with a timeout; a crash, hang or stray `print` cannot corrupt the verdict.

If gate feedback would reveal expected values, set `--max-rounds 1` for the experiment (one attempt per task).

## 5. Point the stages at your package

In `stages/smoke.yaml` and `stages/gate.yaml`, set `PACKAGE` (the package name) and `TARGET` (`module:factory`). The example uses `app` and `app:create_system`.

## 6. Validate, then prove it for free

```bash
uv run agenttrial validate my-suite --blueprint <blueprint-folder>
uv run agenttrial inspect my-suite --blueprint <blueprint-folder>
```

Then write a **reference stub script**: a JSON file with the correct files for each task, put it in an arm folder (copy `examples/starter/treatments/stub/` and replace `stub/script.json`, name it `reference` in `treatment.yaml`), and run it. Every task must pass. Then break one rule on purpose and check that the gate fails at the intended scenario. This proves the checks can both pass and fail before you spend any money.

```bash
uv run agenttrial build --suite my-suite --blueprint <blueprint-folder> \
  --runs-root /tmp/proof --experiment proof --arm reference --treatment arms/reference
uv run agenttrial run --runs-root /tmp/proof --experiment proof --arm reference --max-rounds 1 --yes
```

The stub script format is the one in `examples/starter/treatments/stub/stub/script.json`: `{"schema_version": "1", "tasks": [{"task_id": ..., "files": {path: text}}, ...]}`, one entry per task.

## 7. Keep the suite treatment-neutral

Never put a guide, a model or a token budget in the suite's data. Put guides in the arm folder next to the suite and give it to `build` with `--treatment`. That is what lets two arms differ in exactly one thing.

## Where to keep it

Suites live in their own repository (for example `agenttrial-suites`), results in a separate folder (`--runs-root`). Never put results inside the suite or this repository.
