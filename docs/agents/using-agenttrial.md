# Playbook: Using `agenttrial` (For Operators & Their AI Assistants)

This playbook explains how to run, resume, fork, monitor, and troubleshoot experiments with `agenttrial`. It is for operators and for AI assistants helping them. It is also printed by `agenttrial guide using`, and it is the authoritative short reference for this topic.

---

## 1. Command Map

These are the commands you will use most:

- `agenttrial validate <suite_path>` - check a suite before spending money
- `agenttrial inspect <suite_path> --json` - list tasks and required adapters
- `agenttrial run ...` - create (`--suite`), resume/extend (`--experiment-id`), or fork (`--fork-from`)
- `agenttrial status <experiment_id> --json` - check live/stale/stalled/infra state and `next_action`
- `agenttrial report <experiment_id>` - print per-arm/per-task summary and write `REPORT.md`
- `agenttrial schemas show <kind>` - inspect bundled JSON Schemas without cloning the repo
- `agenttrial guide {using,suites,analysis}` - print built-in playbooks

All logs go to `stderr`; results and `--json` output go to `stdout`.

---

## 2. Choose Between Create, Extend, Resume, and Fork

Ask these questions in order to decide which form of `agenttrial run` to use:

1. **Brand-new experiment?** Use `--suite <path> --arm <name> [--experiment-id <id>]`. This freezes `snapshot/` once.
2. **Adding a new arm to an existing experiment?** Omit `--suite`; pass `--experiment-id <id> --arm <new_arm>` with treatment flags. Reuses frozen `snapshot/`.
3. **Resuming a stalled/failed `(arm, run_id)`?** Omit `--suite` and **omit all treatment flags**. Pass only `--experiment-id <id> --arm <arm>` plus any changed limit flags (e.g., `--max-task-tokens 32000000`) or `--tasks`.
4. **Branching a new arm from an existing passed task?** Omit `--suite`; pass `--experiment-id <id> --arm <new_arm> --fork-from [<source_exp>/]<src_arm>:<src_run>@<task_id>` plus the new arm's treatment flags. Passing `<source_exp>/` into a brand-new `--experiment-id` clones the verified source snapshot automatically (keeps baseline experiments clean).

---

## 3. Read the Exit Code and Decide What to Do

Every run ends with an exit code. This table says what each one means and what to do next:

| Exit | Meaning | Action |
| --- | --- | --- |
| `0` | Success | Run `agenttrial report <id>` |
| `1` | Internal runner bug | Read `.logs/<arm>/<run_id>.log` (scrubbed traceback); report bug |
| `2` | Bad CLI usage / frozen treatment flag on resume | Fix flags (on resume, omit treatment flags) |
| `3` | Suite/schema validation error | Run `agenttrial validate <suite_path>` and fix reported path/schema error |
| `4` | Missing experiment/artifact/incomplete snapshot | Check `--runs-root` / `$AGENTTRIAL_RUNS_ROOT` and `experiment_id` |
| `5` | Conflict (lock held, ID exists, snapshot hash mismatch) | Check `agenttrial status <id> --json` and inspect `.locks/` |
| `6` | Model stall (`max_iters`, `token_cap`, `step_cap`, `context_overflow`) | Inspect `run-log.jsonl` and decide whether to resume with raised limit (disclose the change!) |
| `7` | Infra error (HTTP 5xx, 429 exhaustion, network) | Wait and resume the same command (not a model stall) |

---

## 4. Follow the Safety & Cost Rules

Keep these rules in mind, especially before real API runs:

- **Warn before expensive runs:** Check task count and `--max-task-tokens` before starting a multi-task real API arm. Offer an offline `stub` dry run first.
- **Never edit** `snapshot/`, `treatments/`, or `run-log.jsonl` by hand.
- **Never pass secret values** on the CLI; pass only `--api-key-env <ENV_VAR_NAME>` (required with `--base-url`).
- **Never re-run passed tasks** manually; resume skips them automatically.
- **Check live progress** via `stderr` prefix (`HH:MM:SS <LEVEL> <exp> <arm>/<run> <task> a<attempt> i<iter>`) or `agenttrial status <id> --json` (`running` vs `stale`).
