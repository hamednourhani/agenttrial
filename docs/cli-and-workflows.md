# CLI Reference & Workflows

> **Status:** Authoritative CLI specification (Seam 5)
> **Related docs:** [architecture.md](architecture.md) · [schemas.md](schemas.md) · [contracts.md](contracts.md) · [suite-authoring.md](suite-authoring.md)

---

## 1. Installation

`agenttrial` exposes a single installable CLI entrypoint via `[project.scripts]`:

```bash
# Install globally via uv (recommended)
uv tool install git+https://github.com/hamednourhani/agenttrial.git

# Or via pipx
pipx install git+https://github.com/hamednourhani/agenttrial.git

# Or run from a local checkout
uv sync && uv run agenttrial --help
```

No sibling repository layout is assumed — `agenttrial` runs cleanly from any working directory.

---

## 2. Output Root Precedence & Location Echo

`agenttrial` resolves `<runs_root>` in strict priority order:

1. **CLI flag:** `--runs-root <path>`
2. **Environment variable:** `$AGENTTRIAL_RUNS_ROOT`
3. **Default:** `./agenttrial_runs` (in the current working directory)

To track published experiments in git, simply point `--runs-root` or `$AGENTTRIAL_RUNS_ROOT` at your chosen git repository.

**Runtime echo vs. persisted privacy:**
- On startup and completion, the CLI prints the resolved `experiment_id`, active runs root, and exact resume/status commands to the terminal so humans and scripts always know where outputs live.
- Workstation absolute paths are **never** written into persisted files (`snapshot/provenance.json`, `treatments/`, `run-log.jsonl`, or `README.md`).

---

## 3. Command Reference

All inspection/check commands support `--json` for deterministic machine-readable output (designed for CI scripts and future LLM agent skills).

### `agenttrial validate <suite_path> [--json]`
Validates a local Suite Pack with **zero LLM calls**:
- Checks `suite.json` exists and conforms to its registered JSON Schema (`schemas/suite/vN.schema.json`).
- Checks strict path containment (rejects `../` or symlinks escaping `suite_root`).
- Checks all referenced task/scenario/brief/config files exist.
- Checks required adapter `type` values exist in `AdapterRegistry`.
- Syntax-checks optional `hooks.py` (without executing domain logic).

### `agenttrial inspect <suite_path> [--json]`
Resolves and prints the canonical `SuiteSpec`: `suite_id`, `schema_version`, ordered task list, smoke-check/gate/metrics adapter selections, and git origin metadata (`git_commit`, `git_dirty`, computed `sha256`).

### `agenttrial adapters [--json]`
Lists all registered adapters grouped by contract (`workspace`, `agent`, `smoke_check`, `gate`, `metrics`), clearly marking defaults (e.g., `baseline_git`).

### `agenttrial schemas [--json]`
Lists all committed schema kinds (`suite`, `provenance`, `treatment`, `run-log`), supported versions, and schema paths so tooling and agent skills can discover exact contracts deterministically.

### `agenttrial run [options]`
Creates a new experiment **or** resumes/extends an existing experiment.

**Create mode (new experiment):**
- `--suite <path>` *(required)* — local path to a treatment-neutral Suite Pack.
- `--arm <name>` *(required)* — arbitrary user-chosen arm name (e.g., `unguided`, `guided`, `model-pro`).
- `--experiment-id <id>` *(optional)* — custom ID; if omitted, auto-generates `exp_<unique_id>`.
- `--run-id <id>` *(optional, default `run-01`)* — run identifier for repeated trials of the same arm.
- `--context <paths>` *(optional)* — comma-separated ordered list of file paths and/or directory paths.
- `--agent <adapter>` *(optional, default `direct_api`)* — registered `Agent` adapter type.
- `--model <name>` *(required for LLM adapters)* — model identifier.
- `--metrics <list>` *(optional)* — comma-separated metrics collectors (defaults to suite selection or `baseline_git`).
- `--max-iters <n>` *(optional)* / `--max-task-tokens <n>` *(optional)* — per-task budgets.
- `--require-clean` *(optional)* — fail if the source suite git working tree has uncommitted edits.
- `--runs-root <path>` *(optional)* — override output root.
- `--json` *(optional)* — emit structured summary JSON on completion.

**Resume / extend mode (existing experiment):**
- `--experiment-id <id>` *(required; `--suite` is NOT needed — loads frozen `snapshot/` automatically)*.
- `--arm <name>` *(required)* — resume an incomplete arm or add a brand-new arm to the same frozen experiment.
- `--run-id <id>` *(optional, default `run-01`)* — resume an existing run or start a new replicate (`run-02`, ...).
- When resuming an existing `(arm, run_id)`, `agenttrial` verifies the treatment matches `treatments/<arm>.json`.

### `agenttrial status <experiment_id> [--runs-root <path>] [--json]`
Reports `experiment_id`, suite provenance (`suite_id`, `git_commit`, `git_dirty`, `sha256`), every arm/run with completed vs. pending tasks, stalls, and total cost/tokens so far.

### `agenttrial report <experiment_id> [--runs-root <path>] [--json]`
Regenerates `<runs_root>/<experiment_id>/README.md` deterministically from `task_finished` events in `run-log.jsonl` (compact summary table: `pass/total`, `first-try`, `cost_usd`, tokens, wall time, regressions).

---

## 4. How `--context` Works

`--context` is the community-standard treatment flag for supplying rules, guides, skills, or architectural docs to an arm:

```bash
--context ./AGENTS.md,./docs/rules/,./notes/style.md
```

1. **Preserves exact order:** Entries are processed left-to-right.
2. **Deterministic folder expansion:** Directories expand recursively using sorted relative paths.
3. **Immutable snapshot copy:** Every resolved file is copied into `treatments/<arm>/context/` (with an order prefix, e.g., `01_AGENTS.md`, `02_architecture.md`), and its sanitized label + `sha256` hash are recorded in `treatments/<arm>.json`.
4. **Never touches the suite:** Adding or changing `--context` never modifies the Suite Pack or its git SHA.

---

## 5. Exit Codes

Predictable exit codes let shell scripts, CI jobs, and future agent skills handle errors reliably:

| Exit Code | Meaning |
| --- | --- |
| `0` | Success (validation passed, command succeeded, or run completed). |
| `1` | Unexpected internal error. |
| `2` | CLI usage / invalid flag combination (e.g., passing both invalid create/resume options). |
| `3` | Suite validation error (schema mismatch, missing file, path traversal, or `--require-clean` failure). |
| `4` | Unknown adapter or schema version. |
| `5` | Experiment lookup / consistency error (missing `experiment_id`, duplicate create ID, or treatment mismatch on resume). |
| `6` | Task stalled (agent hit `max_iters` or `max_task_tokens` budget without passing the gate — recorded honestly in `run-log.jsonl`). |

---

## 6. Common Workflows (Recipes)

### Recipe A — Two-Arm A/B Trial (Unguided vs. `--context`)

```bash
# 1. Start control arm with explicit ID
agenttrial run \
  --suite ../agenttrial-suites/b2b-retail-py \
  --arm unguided \
  --model deepseek-flash \
  --experiment-id b2b-py-context-ab

# 2. Add treatment arm against the EXACT SAME frozen snapshot
agenttrial run \
  --experiment-id b2b-py-context-ab \
  --arm guided \
  --model deepseek-flash \
  --context ./AGENTS.md,./docs/architecture-rules/

# 3. Inspect & generate minimal deterministic report
agenttrial status b2b-py-context-ab
agenttrial report b2b-py-context-ab
```

### Recipe B — Adding a 3rd Arm or Repeated Run Later

```bash
# Add a 3rd arm comparing a different model on the same frozen snapshot
agenttrial run \
  --experiment-id b2b-py-context-ab \
  --arm guided-alt-model \
  --model another-model \
  --context ./AGENTS.md,./docs/architecture-rules/

# Run a second trial (replicate) of the unguided arm
agenttrial run \
  --experiment-id b2b-py-context-ab \
  --arm unguided \
  --run-id run-02 \
  --model deepseek-flash
```

### Recipe C — Deep Post-Run Analysis with an AI Agent

The built-in `agenttrial report` intentionally emits only a compact, deterministic summary from `task_finished` events. For deep root-cause analysis (why a task retried, where regressions clustered, how tool calls grew over time), point an engineer or coding agent at:
- `agenttrial_runs/<experiment_id>/run-log.jsonl` (per-iteration `iteration_finished` events + `extensions`)
- `schemas/run-log/v1.schema.json` (authoritative field definitions)
- `agenttrial_runs/<experiment_id>/code/<arm>/<run_id>/` (clean exported final code)
- `agenttrial_runs/<experiment_id>/treatments/<arm>/` (exact context files used)
