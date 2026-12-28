# Playbook: Authoring Suites (For Suite Authors & Their AI Assistants)

This playbook is a short procedure for writing, migrating, or validating a Suite Pack for `agenttrial`. It is for suite authors and their AI assistants, and it is also printed by `agenttrial guide suites`.

---

## 1. Follow the Authoring Loop

Work through these steps in order:

1. **Author** `suite.json`, optional `standing_brief.md`, paired `tasks/task_NN.md` + `scenarios/task_NN.json`, and optional `hooks.py`.
2. **Validate:** `agenttrial validate <suite_path>` (fix any schema, pairing, `supersedes`, containment, or syntax errors).
3. **Inspect:** `agenttrial inspect <suite_path> --json` (confirm natural task order and adapter names).
4. **Dry run offline:** Run with `--agent stub --stub-script <path>` to confirm the gate passes on a reference script and fails on broken code.
5. **Mutation-test** the reference implementation so every important behavior fails when broken before running any real LLM.

---

## 2. Understand the `handle()` Contract

The system under test is driven through a single `handle()` method. These points apply to `python_callable` + `python_subprocess`; for other languages the `command` gate sends the same requests as JSON lines instead ([../adapters/command.md](../adapters/command.md)):
- `target()` (`module:callable`) returns a fresh system object per scenario (shared across steps inside that scenario).
- Object must expose `handle(request: dict) -> {"ok": bool, "data": Any, "error": {"code": str, "message": str}}`.
- `ok` is a strict `bool`; failing calls (`ok: false`) include `error` with `code`.
- Scalars compare with exact Python types (`True != 1`, `1.0 != 1`); dicts compare with exact key sets; lists compare elementwise with exact length.
- `repeat` uses **0-based** `{i}` (`0..repeat-1`).
- Invariant hooks are **opt-in**: set `"run_hook": true` (and optional `"hook_args": {}`) on each scenario that should run `hooks.py:audit_invariants(system, ctx)`.
- Gate writes verdicts to a temp result file, so stray `print()` calls do not crash grading.

---

## 3. Fix Common `validate` Errors

If `validate` fails, look for one of these causes:

- **Unpaired task/scenario file:** Ensure every `tasks/<stem>.md` has a matching `scenarios/<stem>.json`.
- **Invalid `supersedes` target:** Target must exist in a strictly **earlier** task; scenario `name` must not contain `:`.
- **Path escapes `suite_root`:** Replace `../` or external symlinks with suite-local files.
- **Treatment field in `suite.json`:** Move `model`, `context`, `guides`, or token caps out of `suite.json` to CLI run flags.
- **Unknown key in `scenario/v1`:** Move hook flags under `hook_args`; only allowed top-level keys are `schema_version`, `task_id`, optional `title`, and `scenarios`.

---

## 4. Keep Suites Clean

- Copy `examples/minimal-v1/` as a starting template (it includes a tiny `AGENTS.md`).
- Never put real domain suites inside the `agenttrial` runner repo; keep them in a separate suites repo (e.g., `agenttrial-suites`).

---

## Related pages

Full rules: [../guides/suite-authoring.md](../guides/suite-authoring.md), [../reference/schemas.md](../reference/schemas.md), and [../adapters/python-subprocess-gate.md](../adapters/python-subprocess-gate.md).
