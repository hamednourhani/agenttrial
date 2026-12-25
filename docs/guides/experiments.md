# Guide: Running Experiments, Resuming & Forking

This guide shows how to run an experiment with `agenttrial`: first an offline trial, then a real two-arm A/B comparison, and then how to resume after a stall, fork a new arm, and generate reports. It is for anyone operating the runner. If any word below is unfamiliar (arm, run, snapshot, attempt), see the [glossary](../GLOSSARY.md).

---

## 1. Run an Offline Trial With the Scripted `stub` Agent

Start here if you want to check that everything works before spending money. The scripted `stub` agent needs no API keys and no external suite repository, yet it exercises the full runner loop. These commands validate the bundled example suite, run one arm against it, and then show its status and report:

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

## 2. Run a Two-Arm A/B Experiment (Control vs `--context`)

An experiment compares treatments, each called an arm. The example below runs a control arm (`unguided`) and then a second arm (`guided`) that adds context files. The first command creates the experiment and freezes a snapshot of the suite. The second command reuses that snapshot. Note that `--api-key-env` is required whenever `--base-url` is provided:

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

A few things to know about these commands:
- `--context` is **repeatable**. Files enter the system prompt in exact CLI order (folders expand in sorted relative path order, skipping dot-dirs and recording them in `context_skipped`).
- Phase 1 uses `cold_per_task` sessions (fresh session per `(task_id, attempt)`, continuous across iterations within it).
- `--tasks task_01..task_10` runs tasks in slices. Use `-v` for verbose stderr progress or check `.logs/<arm>/<run_id>.log` for DEBUG diagnostics.

---

## 3. Resume After a Stall (With Raised Limits)

Sometimes an arm stops because the model hit a limit. For example, if `task_12` stalls at the token cap (exit `6`), the arm stops cleanly without running `task_13` on broken code. You can then resume it, optionally with a higher limit. **Omit all treatment flags** on resume (passing any treatment flag exits `2` with `E_TREATMENT_FROZEN`) - `agenttrial` loads the frozen treatment directly from `treatments/guided/treatment.json`. This example resumes the `guided` arm with a raised token cap:

```bash
agenttrial run \
  --experiment-id context-ab-01 \
  --arm guided \
  --max-task-tokens 16000000
```

Optional flags accepted on resume (also usable at start): `--max-iters`, `--max-task-tokens`, `--max-response-tokens` (records a `limits_changed` note when changed), `--auto-smoke-retries`, `--step-cap`, `--request-timeout`, `--provider-retries`, `--tasks`, and `--api-key-env`.

On resume, the following happens automatically:
- Already-passed tasks (`01..11`) are skipped.
- Live external `--context` files are **never** re-read.
- Workspace resets to `task_12`'s clean `base_commit`.
- `attempt` increments (`1 -> 2`) with fresh iteration/token counters.
- `experiment_note` events (`task_resumed`, `limits_changed`) are appended to `run-log.jsonl` and shown in `REPORT.md`.
- Failed attempt tokens and cost remain in totals (reports sum all `iteration_finished` events).

A provider or network problem is handled differently from a model stall. If an API HTTP 5xx or network drop occurs, the runner exits `7` (`infra_error`), which is resumable without being mislabeled as a model stall.

---

## 4. Fork a New Arm Mid-Experiment (`--fork-from`)

Forking branches a new arm from an existing arm's passed-task checkpoint. Use it for a mid-stream treatment swap or to avoid re-paying for the prefix of tasks that already passed. This example forks `guided-alt-model` from the `guided` arm after `task_10`:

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

When you run this, `agenttrial` requires the source `(arm, run_id)` lock to be free, clones its git workspace preserving full history, records `forked_from` (with `inherited_task_ids`) in `treatments/guided-alt-model/treatment.json`, runs from `task_11` onward, and prints `Forked from guided at task_10` in `REPORT.md`.

---

## 5. Generate Reports & Analyze Results

Use `report` to see how each arm did. The first command prints the summary and writes `REPORT.md`; the second gives the same information in a form scripts can read:

```bash
# Print per-arm/per-task summary and atomically write <experiment_id>/REPORT.md
agenttrial report context-ab-01

# Machine-readable summary for scripts or AI agents
agenttrial report context-ab-01 --json
```

`REPORT.md` is byte-identical on regeneration (no generation timestamp or local paths) and never touches a human-authored `README.md` inside the experiment directory.

---

## Related pages

Full CLI flags, `--json` shapes, and exit codes live in [../reference/cli.md](../reference/cli.md), which is the authoritative reference. For interpreting the results, see [../agents/analyzing-runs.md](../agents/analyzing-runs.md).
