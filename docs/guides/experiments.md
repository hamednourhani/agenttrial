# Guide: Running Experiments

This guide takes you from zero to a real A/B experiment with `agenttrial` - starting with the **minimum required flags**, then walking step by step into slicing, pricing, limits, resuming stalls, replicates, forking, and monitoring.

If any term below is unfamiliar (arm, run, snapshot, iteration, attempt, regression), see the [glossary](../GLOSSARY.md).

> **Real published examples (for humans and AI agents):**
> - **Suites:** [agenttrial-suites](https://github.com/hamednourhani/agenttrial-suites) - includes [`codebase-decay-b2b-retail-py`](https://github.com/hamednourhani/agenttrial-suites/tree/main/codebase-decay-b2b-retail-py) (37 sequential tasks, 68 active black-box scenarios, reference implementation, treatment guide, and mutation tests).
> - **Published runs & reports:** [agenttrial-runs](https://github.com/hamednourhani/agenttrial-runs) - real outputs produced by `agenttrial` so you can inspect `REPORT.md`, `run-log.jsonl`, `snapshot/`, `treatments/`, and final generated code.

---

## Before You Start

1. **Install `agenttrial` from PyPI** (Python 3.11+): `pip install agenttrial` (or `pipx install agenttrial` / `uv tool install agenttrial`).
2. **Get a Suite Pack:** Clone [agenttrial-suites](https://github.com/hamednourhani/agenttrial-suites), or author your own with the [suite authoring guide](suite-authoring.md).
3. **Check provider support:** Today `agenttrial` ships with the **`direct_api`** adapter for **OpenAI-compatible APIs** (requires `--base-url`, `--model`, and `--api-key-env`) and the offline **`stub`** adapter. Suites can target Python (`python_subprocess`) or any language with a command-line toolchain (the `command` gate, with Go, Java and TypeScript examples in `examples/`). Additional agent adapters (such as CLI coding agents), gates for servers and GUIs, and container isolation are planned for upcoming releases - see the [roadmap](../roadmap.md). Export your provider's API key in your shell first, for example:
   ```bash
   export DEEPSEEK_API_KEY="your-key-here"
   ```
   `agenttrial` accepts only the **environment variable name** via `--api-key-env` (never the secret itself), so the wrong key is never sent to a third-party host.

---

## 1. Your First Real Experiment (Minimum Essential Flags)

An experiment compares two or more setups (called **arms**) against the exact same frozen snapshot of a suite. Here we run [`codebase-decay-b2b-retail-py`](https://github.com/hamednourhani/agenttrial-suites/tree/main/codebase-decay-b2b-retail-py): an **`unguided`** control arm vs. a **`guided`** arm that receives `treatments/path_a_guide.md`.

### Step 1: Validate the suite (free, no LLM calls)

```bash
git clone https://github.com/hamednourhani/agenttrial-suites.git
agenttrial validate agenttrial-suites/codebase-decay-b2b-retail-py/suite
```

### Step 2: Run the control arm (creates the experiment)

Passing `--suite` creates the experiment, atomically copies the suite into `snapshot/` (with `provenance.json` written last), and runs the `unguided` arm:

```bash
agenttrial run \
  --suite agenttrial-suites/codebase-decay-b2b-retail-py/suite \
  --experiment-id b2b-retail-demo \
  --arm unguided \
  --agent direct_api \
  --base-url https://api.deepseek.com/v1 \
  --api-key-env DEEPSEEK_API_KEY \
  --model deepseek-flash
```

### Step 3: Add a treatment arm (reuses the frozen snapshot)

Omitting `--suite` switches to **extend mode** on the exact same `--experiment-id`. Add one or more `--context` files or folders so only the treatment changes:

```bash
agenttrial run \
  --experiment-id b2b-retail-demo \
  --arm guided \
  --agent direct_api \
  --base-url https://api.deepseek.com/v1 \
  --api-key-env DEEPSEEK_API_KEY \
  --model deepseek-flash \
  --context agenttrial-suites/codebase-decay-b2b-retail-py/treatments/path_a_guide.md
```

- `--context` is **repeatable** and preserves exact CLI order. Folders expand in sorted relative path order and skip dot-directories (recording skipped entries in `context_skipped`).
- All `--context` files are copied into `treatments/<arm>/context/` when the arm is created; editing the live files later never affects a running or resumed arm.
- Add an optional `--arm-description "<text>"` to record a short human description on the arm (frozen in `treatment.json`, path-scrubbed, and shown in `REPORT.md`, `report --json`, and `status --json`).

### Step 4: Generate the report

```bash
agenttrial report b2b-retail-demo
agenttrial report b2b-retail-demo --json
```

`report` prints a side-by-side summary (tokens, cost, passes, regressions, and recorded notes) and atomically writes `./agenttrial_runs/b2b-retail-demo/REPORT.md` (byte-identical on regeneration, no local paths, never overwrites a human-authored `README.md`).

---

## 2. Try It Offline First (`stub` Agent, Zero Cost)

Before paying for API calls on a new machine or new suite, you can run the entire runner loop locally with no API key using the scripted `stub` agent and the bundled `examples/minimal-v1` suite:

```bash
agenttrial validate examples/minimal-v1

agenttrial run \
  --suite examples/minimal-v1 \
  --experiment-id demo-offline \
  --arm baseline \
  --agent stub \
  --stub-script examples/minimal-v1/stub_script.json

agenttrial status demo-offline
agenttrial report demo-offline
```

---

## 3. Going Deeper: Advanced Options

Once the basics work, layer these options in as needed.

### Run a small slice first & choose where results live

Before running all 37 tasks, run a cheap 3-task slice into a dedicated results directory (for example a clone of [agenttrial-runs](https://github.com/hamednourhani/agenttrial-runs)). Add `--require-clean` to fail fast if the suite git repository has uncommitted changes:

```bash
agenttrial run \
  --suite agenttrial-suites/codebase-decay-b2b-retail-py/suite \
  --require-clean \
  --experiment-id b2b-retail-pilot \
  --arm unguided \
  --tasks task_01..task_03 \
  --runs-root ./agenttrial-runs/experiments \
  --agent direct_api \
  --base-url https://api.deepseek.com/v1 \
  --api-key-env DEEPSEEK_API_KEY \
  --model deepseek-flash
```

Results directory precedence: `--runs-root` -> `$AGENTTRIAL_RUNS_ROOT` -> `./agenttrial_runs/`.

### Label arms & compare different providers

Every arm freezes its own OpenAI-compatible `--base-url`, `--api-key-env` (env var name only), `--model`, `--temperature`, pricing, and optional `--arm-description` inside `treatments/<arm>/treatment.json`. Because `snapshot/` stays treatment-neutral, different arms in the same experiment can target different providers without leaking keys across endpoints:

```bash
agenttrial run \
  --experiment-id b2b-retail-demo \
  --arm alt-provider \
  --arm-description "Alternative OpenAI-compatible provider comparison" \
  --agent direct_api \
  --base-url https://api.openai.com/v1 \
  --api-key-env OPENAI_API_KEY \
  --model gpt-5-mini
```

### Supply pricing for custom models or hosts

If your `(host, model)` pair is not in the bundled `pricing.json`, costs print as `n/a` (never `$0`). Pass USD per 1M tokens when creating each arm so both arms record identical pricing:

```bash
agenttrial run \
  --suite agenttrial-suites/codebase-decay-b2b-retail-py/suite \
  --experiment-id b2b-retail-priced \
  --arm unguided \
  --agent direct_api \
  --base-url https://api.deepseek.com/v1 \
  --api-key-env DEEPSEEK_API_KEY \
  --model deepseek-flash \
  --price-input-uncached 0.28 \
  --price-input-cached 0.028 \
  --price-output 0.42
```

For reasoning models that reject a `temperature` parameter, pass `--temperature none`.

### Understand & adjust operational safety caps

Defaults are intentionally generous safety nets so multi-file runs do not stall prematurely:

| Flag | Default | What it caps |
| --- | ---: | --- |
| `--max-iters` | `10` | Gate retries per task |
| `--max-task-tokens` | `20000000` | Total input + output tokens per task |
| `--max-response-tokens` | `16384` | Output tokens per single model reply |
| `--step-cap` | `150` | Model turns (+ tool calls) per iteration |
| `--auto-smoke-retries` | `3` | Auto pre-gate boot-fix turns (`0` skips smoke check) |
| `--request-timeout` | `240.0` | Seconds to wait per HTTP request |
| `--provider-retries` | `5` | Retries on HTTP `429`/`5xx`/network errors |

**Tighten on demand** for budget-sensitive experiments (for example `--max-iters 3 --max-task-tokens 2000000`). **Important:** operational limits are not remembered between invocations - repeat non-default limit flags on replicates and resumes.

### Resume after a stall (exit `6`) or provider error (exit `7`)

**Omit all treatment flags** on resume (passing `--arm-description`, `--model`, `--temperature`, `--context`, or `--metrics` exits `2` with `E_TREATMENT_FROZEN`). Optional flags accepted on resume are the 7 operational flags above plus `--tasks` and `--api-key-env`:

```bash
agenttrial run \
  --experiment-id b2b-retail-demo \
  --arm guided \
  --max-task-tokens 32000000 \
  --step-cap 200
```

What happens automatically on resume:
- **Already-passed tasks are skipped.**
- **Live `--context` files are never re-read** - frozen copies in `treatments/<arm>/context/` are used.
- **If a task stalled mid-way**, the workspace resets cleanly to that task's `base_commit` and restarts as `attempt 2` (or higher).
- **`run-log.jsonl` is strictly append-only:** failed attempts keep their full logs, tokens, and cost in the totals.
- **Changes are recorded honestly** via `experiment_note` events (`task_resumed`, `limits_changed`, `runner_changed`), surfaced under `## Notes` in `REPORT.md`.

### Run replicates (`--run-id`)

To measure variance across multiple runs of the exact same arm, pass a new `--run-id` and omit all treatment flags (repeating your experiment's operational limit flags):

```bash
agenttrial run \
  --experiment-id b2b-retail-demo \
  --arm guided \
  --run-id run-02
```

`report` lists every replicate individually with zero cross-run averaging.

### Branch mid-experiment or across experiments with `--fork-from`

Forking clones an existing arm's git workspace at a passed task checkpoint (preserving full history) so you can test a treatment swap without re-paying for the prefix of tasks that already passed.

**Same experiment:**

```bash
agenttrial run \
  --experiment-id b2b-retail-demo \
  --arm guided-alt-model \
  --fork-from guided:run-01@task_10 \
  --agent direct_api \
  --base-url https://api.deepseek.com/v1 \
  --api-key-env DEEPSEEK_API_KEY \
  --model deepseek-chat \
  --context agenttrial-suites/codebase-decay-b2b-retail-py/treatments/path_a_guide.md
```

**New separate experiment (keeps the baseline experiment clean):**

```bash
agenttrial run \
  --experiment-id b2b-retail-pro-fork \
  --arm pro-guided \
  --fork-from b2b-retail-demo/guided:run-01@task_10 \
  --agent direct_api \
  --base-url https://api.deepseek.com/v1 \
  --api-key-env DEEPSEEK_API_KEY \
  --model deepseek-v4-pro \
  --context agenttrial-suites/codebase-decay-b2b-retail-py/treatments/path_a_guide.md
```

- When `--suite` is omitted and the target `--experiment-id` does not exist yet, `agenttrial` verifies and clones the source experiment's `snapshot/` automatically (preserving `suite_sha256`).
- When forking into an existing experiment, `agenttrial` checks that both experiments share the exact same `suite_sha256`.
- The source arm's lock must be free and its `.workspaces/<arm>/<run_id>` checkout must exist (on a fresh machine, restore it from the archived git bundle first with `git clone <bundle> <runs_root>/<source_exp>/.workspaces/<arm>/<run_id>`).
- `REPORT.md` marks the forked arm (`Forked from guided at task_10` or `Forked from b2b-retail-demo/guided at task_10`), keeps inherited tasks' costs attributed to the source arm, and remains fully readable standalone even if the source experiment folder is later moved or deleted.

### Monitor progress & debug failures

- **Live status:** `agenttrial status b2b-retail-demo --json` (shows `running | stale | stalled | infra_error | partial | pending | passed`, tokens, cost so far, and `next_action`).
- **Verbose console output:** add `-v` (or `-q` for warnings/errors only).
- **Operator debug log:** `<runs_root>/<experiment_id>/.logs/<arm>/<run_id>.log` (path-scrubbed, gitignored).
- **Redacted HTTP wire log:** add `--log-http` when diagnosing provider quirks (writes redacted JSONL request/response exchanges to `.logs/<arm>/<run_id>.http.jsonl` only).

---

## Related Pages

- Authoritative CLI flags, `--json` shapes, and exit codes: [../reference/cli.md](../reference/cli.md)
- Logging, console output, and no-silent-degradation rules: [../reference/observability.md](../reference/observability.md)
- Reading and interpreting results honestly: [../agents/analyzing-runs.md](../agents/analyzing-runs.md)
