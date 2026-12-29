# Playbook: Authoring Suites (For Suite Authors & Their AI Assistants)

How to write a suite that runs. The long version, with examples, is [design a suite](../how-to/design-a-suite.md); this is the short loop.

## 1. Start from a blueprint

Do not design a flow from scratch. A suite holds only content (tasks, hidden scenarios, brief, arms) and names a blueprint, which holds how it runs. Pick a blueprint from the `agenttrial-blueprints` catalog, copy its example suite, and change the tasks, the hidden scenarios and the brief (what its `blueprint.yaml` `needs` lists). The dummy [starter blueprint](../../blueprints/starter/README.md) ships with the tool for trying it out.

## 2. The loop

1. Write `prompts/standing_brief.md` (public contract only), `tasks/task_NN.md` (observable behavior only), and `files/checks/scenarios/task_NN.json` (hidden checks). List the tasks in `suite.yaml`.
2. `agenttrial validate <suite> --blueprint <folder>` until it says `valid`. Fix every listed problem by its code (see [observability](../reference/observability.md#5-check-codes)).
3. `agenttrial inspect <suite> --blueprint <folder>` and read the access matrix: the stage that writes the code must not be able to read the checks.
4. **Prove it for free:** write a reference stub script (the correct files per task), put it in an arm folder (copy the `treatments/stub/` arm of the blueprint's example suite), and run that arm. Every task must pass.
5. **Mutation test:** break one rule on purpose per important check and confirm the gate fails at that scenario. A check that cannot fail proves nothing.

## 3. The `handle()` protocol (Python blueprint)

The agent builds a package exposing a factory (`create_system()`); the object it returns has `handle(request: dict) -> {"ok": bool, "data": ..., "error": {"code": str, "message": str}}`. `ok` must be a strict bool. A fresh instance is made per scenario. Scenarios compare with exact types and exact key sets; `supersedes` retires an earlier scenario when a rule changes on purpose.

## 4. Rules that keep it fair

- No treatment in the suite's data: no model, guide or token budget. Guides go in an arm folder, given with `--treatment`.
- Run every stage that executes a model or generated code in a `container` environment. The `host` environment enforces nothing (it only warns, with `unenforced`); keep it for trusted, harmless stages, and propose a container instead.
- Deterministic scenarios: no clocks, random ids or network.
- Never hint at the hidden checks or at later tasks in a task or the brief.
- If gate feedback would reveal expected values, run with `--max-tries 1`.
- Other languages or flows: pick or copy another blueprint ([make a blueprint](../how-to/make-a-blueprint.md)); the suite never holds stages or a flow.
