# Playbook: Authoring Suites (For Suite Authors & Their AI Assistants)

How to write a suite that runs. The long version with every rule is the [suite authoring guide](../guides/suite-authoring.md); this is the short loop.

## 1. Start from a blueprint

Do not design a flow from scratch. Copy `examples/minimal` (it uses the [longitudinal-python blueprint](../../blueprints/longitudinal-python/README.md)) and change the tasks, the hidden scenarios, the brief and the package name.

## 2. The loop

1. Write `prompts/standing_brief.md` (public contract only), `tasks/task_NN.md` (observable behavior only), and `files/checks/scenarios/task_NN.json` (hidden checks). List the tasks in `suite.yaml`.
2. `agenttrial validate <suite>` until it says `valid`. Fix every listed problem by its code (see [observability](../reference/observability.md#5-check-codes)).
3. `agenttrial inspect <suite>` and read the access matrix: the agent must not be able to read the checks.
4. **Prove it for free:** write a reference stub script (the correct files per task) and run it with `--agent stub`. Every task must pass.
5. **Mutation test:** break one rule on purpose per important check and confirm the gate fails at that scenario. A check that cannot fail proves nothing.

## 3. The `handle()` protocol (Python blueprint)

The agent builds a package exposing a factory (`create_system()`); the object it returns has `handle(request: dict) -> {"ok": bool, "data": ..., "error": {"code": str, "message": str}}`. `ok` must be a strict bool. A fresh instance is made per scenario. Scenarios compare with exact types and exact key sets; `supersedes` retires an earlier scenario when a rule changes on purpose.

## 4. Rules that keep it fair

- No treatment in the suite: no model, guide, agent or token budget. Guides go in `--context` on an arm.
- Deterministic scenarios: no clocks, random ids or network.
- Never hint at the hidden checks or at later tasks in a task or the brief.
- If gate feedback would reveal expected values, run with `--max-rounds 1`.
- Other languages: replace the `smoke`, `gate` and `metrics` stage files and the checks image; the flow does not change (blueprint README, "What you can change").
