# Guide: Running Experiments, Resuming & Forking

> **Status:** Normative
> **Read this when:** Running an offline smoke test, launching a multi-arm A/B trial, resuming after a stall, forking an arm, or generating reports.
> **Source of truth:** Full CLI flags, `--json` shapes, and exit codes live in [../reference/cli.md](../reference/cli.md).

---

## 1. Offline Trial With the Scripted `stub` Agent

Verify the full runner loop with zero API keys or external suite repos:

```bash
uv run agenttrial validate examples/minimal-v1

uv run agenttrial run \
  --suite examples/minimal-v1 \
  --arm baseline \
  --agent stub \
  --stub-script examples/minimal-v1/stub_script.json \
  --experiment-id demo-offline

uv run agenttrial status demo-offline
uv run agenttrial report demo-offline
```

---

## 2. Two-Arm A/B Experiment (Control vs `--context`)

`--api-key-env` is required whenever `--base-url` is provided:

```bash
# Arm 1 (CREATE mode): atomically freezes snapshot/ once
agenttrial run \
  --suite path/to/my-suite \
  --arm unguided \
  --agent direct_api \
  --base-url https://api.example.com/v1 \
  --api-key-env MY_PROVIDER_API_KEY \
  --model your-model-name \
  --experiment-id context-ab-01

# Arm 2 (EXTEND mode): omits --suite, reuses frozen snapshot/
agenttrial run \
  --experiment-id context-ab-01 \
  --arm guided \
  --agent direct_api \
  --base-url https://api.example.com/v1 \
  --api-key-env MY_PROVIDER_API_KEY \
  --model your-model-name \
  --context ./AGENTS.md \
  --context ./docs/rules/
```

Notes:
- `--context` is **repeatable**. Files enter the system prompt in exact CLI order (folders expand in sorted relative path order, skipping dot-dirs and recording them in `context_skipped`).
- Phase 1 uses `cold_per_task` sessions (fresh session per `(task_id, attempt)`, continuous across iterations within it).
- `--tasks task_01..task_10` runs tasks in slices. Use `-v` for verbose stderr progress or check `.logs/<arm>/<run_id>.log` for DEBUG diagnostics.

---

## 3. Resuming After a Stall (With Raised Limits)

If `task_12` stalls at the token cap (exit `6`), the arm stops cleanly without running `task_13` on broken code. **Omit all treatment flags** on resume (passing any treatment flag exits `2` with `E_TREATMENT_FROZEN`) - `agenttrial` loads the frozen treatment directly from `treatments/guided/treatment.json`:

```bash
agenttrial run \
  --experiment-id context-ab-01 \
  --arm guided \
  --max-task-tokens 16000000
```

What happens automatically:
- Already-passed tasks (`01..11`) are skipped.
- Live external `--context` files are **never** re-read.
- Workspace resets to `task_12`'s clean `base_commit`.
- `attempt` increments (`1 -> 2`) with fresh iteration/token counters.
- `experiment_note` events (`task_resumed`, `limits_changed`) are appended to `run-log.jsonl` and shown in `REPORT.md`.
- Failed attempt tokens and cost remain in totals (reports sum all `iteration_finished` events).

If an API HTTP 5xx or network drop occurs, the runner exits `7` (`infra_error`), which is resumable without being mislabeled as a model stall.

---

## 4. Forking a New Arm Mid-Experiment (`--fork-from`)

Branch a new arm from an existing arm's passed-task checkpoint (for a mid-stream treatment swap or to avoid re-paying for the prefix):

```bash
agenttrial run \
  --experiment-id context-ab-01 \
  --arm guided-alt-model \
  --fork-from guided:run-01@task_10 \
  --agent direct_api \
  --base-url https://api.example.com/v1 \
  --api-key-env MY_PROVIDER_API_KEY \
  --model alt-model-name \
  --context ./AGENTS.md
```

`agenttrial` requires the source `(arm, run_id)` lock to be free, clones its git workspace preserving full history, records `forked_from` (with `inherited_task_ids`) in `treatments/guided-alt-model/treatment.json`, runs from `task_11` onward, and prints `Forked from guided at task_10` in `REPORT.md`.

---

## 5. Reporting & Deep Analysis

```bash
# Print per-arm/per-task summary and atomically write <experiment_id>/REPORT.md
agenttrial report context-ab-01

# Machine-readable summary for scripts or AI agents
agenttrial report context-ab-01 --json
```

`REPORT.md` is byte-identical on regeneration (no generation timestamp or local paths) and never touches a human-authored `README.md` inside the experiment directory.
