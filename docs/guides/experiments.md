# Guide: Running Experiments, Resuming & Forking

> **Status:** Normative
> **Read this when:** Running an offline smoke test, launching a multi-arm A/B trial, resuming after a stall, forking an arm, or generating reports.
> **Source of truth:** Full CLI flags and exit codes live in [../reference/cli.md](../reference/cli.md).

---

## 1. Offline Trial With the `stub` Agent

Verify the full runner loop with zero API keys or external suite repos:

```bash
uv run agenttrial validate examples/minimal-v1

uv run agenttrial run \
  --suite examples/minimal-v1 \
  --arm baseline \
  --agent stub \
  --experiment-id demo-offline

uv run agenttrial status demo-offline
uv run agenttrial report demo-offline
```

---

## 2. Two-Arm A/B Experiment (Control vs `--context`)

```bash
# Arm 1 (CREATE mode): freezes snapshot/ once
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
- `--context` is **repeatable**. Files are injected into the system prompt in exact CLI order (folders expand in sorted relative path order, skipping dot-dirs).
- `--session-mode` defaults to `continuous`. Pass `--session-mode cold_per_task` to opt into a fresh session per task.
- `--tasks task_01..task_10` lets you run tasks in slices.

---

## 3. Resuming After a Stall (With Raised Limits)

If `task_12` stalls at the token cap (exit `6`), the arm stops cleanly without running `task_13` on broken code. Raise the cap and resume:

```bash
agenttrial run \
  --experiment-id context-ab-01 \
  --arm guided \
  --agent direct_api \
  --base-url https://api.example.com/v1 \
  --api-key-env MY_PROVIDER_API_KEY \
  --model your-model-name \
  --context ./AGENTS.md \
  --context ./docs/rules/ \
  --max-task-tokens 16000000
```

What happens automatically:
- Tasks `01..11` (already passed) are skipped.
- Workspace resets to `task_12`'s clean `base_commit`.
- `attempt` increments (`1 -> 2`) with fresh iteration/token counters.
- `experiment_note` events (`task_resumed`, `limits_changed`) are appended to `run-log.jsonl` and displayed in `REPORT.md`.
- Failed attempt tokens and cost remain included in totals; `task_12`'s pass/fail status is its latest `task_finished`.

If an API HTTP 5xx or network drop occurs, the runner exits `7` (`infra_error`), which is resumable without being mislabeled as a model stall.

---

## 4. Forking a New Arm Mid-Experiment (`--fork-from`)

To test a different model or context starting from an existing arm's passed-task checkpoint:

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

The runner copies `guided:run-01`'s workspace at `task_10`'s commit into `.workspaces/guided-alt-model/run-01/`, records `forked_from` in `treatments/guided-alt-model.json`, and runs from `task_11` onward.

---

## 5. Reporting & Deep Analysis

```bash
# Terminal summary + atomically write <experiment_id>/REPORT.md
agenttrial report context-ab-01

# Machine-readable summary for scripts or AI agents
agenttrial report context-ab-01 --json
```

`REPORT.md` never touches a human-authored `README.md` inside the experiment directory. For deep root-cause analysis (MTTR curves, blast radius, tool-call breakdowns, regressions), inspect `run-log.jsonl` directly or pass it to an analysis script/agent.
