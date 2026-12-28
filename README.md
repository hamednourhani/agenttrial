# agenttrial

[![CI](https://github.com/hamednourhani/agenttrial/actions/workflows/ci.yml/badge.svg)](https://github.com/hamednourhani/agenttrial/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/agenttrial?cacheSeconds=3600)](https://pypi.org/project/agenttrial/)
[![Python](https://img.shields.io/pypi/pyversions/agenttrial)](https://pypi.org/project/agenttrial/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**Find out, with evidence, whether a change to your AI coding setup actually helps.**

`agenttrial` is a controlled A/B experiment runner for AI coding agents. It runs an ordered sequence of tasks on a codebase that grows over time, so you can see how a guide, context file, skill, or model holds up as complexity accumulates:

- **Fair comparisons:** Every setup (**arm**) gets the exact same frozen snapshot of tasks and hidden black-box checks.
- **Blind, isolated execution:** Each task runs in its own git workspace; future tasks and test files are never visible to the agent.
- **Honest accounting:** Every pass, regression, stall, retry, token count, and dollar cost is appended to `run-log.jsonl` and summarized in a deterministic `REPORT.md` - the tool reports facts and leaves the verdict to you.
- **Built for real runs:** Resume stalled or interrupted runs with adjusted limits, fork an arm from any passed task, and keep local paths and secrets out of saved outputs.

> **Background & motivation:** `agenttrial` grew out of a codebase-decay experiment described in [The game didn't change, new players joined](https://hamednourhani.de/daily/2026/12/20-the-game-didnt-change-new-players-joined/) (the thesis) and [Building the testbed for codebase decay](https://hamednourhani.de/daily/2026/12/23-building-the-testbed-for-codebase-decay/) (the original harness design). Those posts explain the reasoning behind blind sequential tasks, isolated runs, and black-box gating - while `agenttrial` generalizes that design beyond codebase decay so you can test any AI coding question or domain with your own suites.

```mermaid
flowchart LR
    S["Suite Snapshot<br/>(frozen once)"] --> W["Isolated Workspace<br/>(local_git)"]
    W --> A["Agent Turn<br/>(direct_api / stub)"]
    A --> K["Auto Smoke Check<br/>(bounded retries)"]
    K --> G["Black-Box Gate<br/>(python_subprocess / command)"]
    G --> M["Optional Metrics<br/>(baseline_git, python_ast)"]
    M --> L["run-log.jsonl & REPORT.md"]
```

## Install

You need Python 3.11 or newer. Install `agenttrial` from PyPI:

```bash
# With pip (inside a virtualenv)
pip install agenttrial

# Or with pipx (isolated CLI)
pipx install agenttrial

# Or with uv (isolated CLI, or zero-install one-off with uvx)
uv tool install agenttrial
uvx agenttrial --help
```

Once installed, run `agenttrial` from any directory by passing `--suite` and `--runs-root`.

## Try It Offline Without an LLM (Stub Agent)

Want to see the full pipeline work before spending a cent? The bundled `stub` agent replays scripted file edits so you can test validation, snapshotting, black-box gating, metrics, and reporting locally with **no API key and zero cost**.

Clone the repository once to use the bundled toy suite (`examples/minimal-v1`):

```bash
git clone https://github.com/hamednourhani/agenttrial.git
cd agenttrial

# 1. Check that the example suite is valid
agenttrial validate examples/minimal-v1

# 2. Run it offline with the scripted stub agent
agenttrial run \
  --suite examples/minimal-v1 \
  --arm baseline \
  --agent stub \
  --stub-script examples/minimal-v1/stub_script.json \
  --experiment-id quickstart-demo

# 3. Inspect status, then print and write REPORT.md
agenttrial status quickstart-demo
agenttrial report quickstart-demo
```

Results are written to `./agenttrial_runs/quickstart-demo/`.

## Run a Real Experiment

> **Supported adapters today:** `agenttrial` currently ships with the **`direct_api`** agent adapter for **OpenAI-compatible APIs** (so you need a provider **`--base-url`**, **`--model`**, and an API key in an env var named by **`--api-key-env`**), plus the offline **`stub`** adapter above. Suites use Python black-box gates (`python_subprocess`) and smoke checks (`python_callable`), or the language-neutral `command` gate and smoke check for any language with a command-line toolchain (Go, Java and TypeScript examples ship with the repo). Additional agent adapters (such as CLI coding agents) and container isolation are planned for upcoming releases - see the [roadmap](docs/roadmap.md).

Quick checklist before running:
1. Install `agenttrial` (see [Install](#install)).
2. Clone [agenttrial-suites](https://github.com/hamednourhani/agenttrial-suites) (or author your own with the [suite authoring guide](docs/guides/suite-authoring.md)).
3. Export your provider's API key in your shell (for example `export DEEPSEEK_API_KEY=...`). `agenttrial` reads only the env var *name* you pass via `--api-key-env` so the wrong key is never sent to a third-party host.
4. Run the control arm, add a treatment arm on the same `--experiment-id`, and generate the report.

**1. Control arm (minimum required flags - creates the experiment and freezes the suite snapshot):**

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

**2. Treatment arm (omits `--suite` to reuse the frozen snapshot; adds `--context`):**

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

**3. Generate the report (prints summary and writes `REPORT.md`):**

```bash
agenttrial report b2b-retail-demo
```

Example `REPORT.md` output (arms compared side by side with no hidden averages or pre-judged verdicts):

| Arm / Run | Agent | Model | Passed | Inherited | Tokens (in/cached/out) | Cost | Wall (ms) | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `unguided/run-01` | `direct_api` | `example-model` | 10/10 | 0 | 1,152,397/1,014,656/65,445 | $0.0945 | 327754 | - |
| `guided/run-01` | `direct_api` | `example-model` | 10/10 | 0 | 1,984,120/1,790,464/82,310 | $0.1412 | 412890 | - |

See published real-world runs and reports in [agenttrial-runs](https://github.com/hamednourhani/agenttrial-runs).

Results are stored under `--runs-root`, then `$AGENTTRIAL_RUNS_ROOT`, and by default in `./agenttrial_runs/<experiment_id>/`.

### Useful Optional Flags

Add these only when you need them (safe defaults are already configured for multi-file runs):

```bash
# 1. Run a small slice into a custom results folder first
agenttrial run \
  --suite agenttrial-suites/codebase-decay-b2b-retail-py/suite \
  --experiment-id b2b-retail-demo \
  --arm unguided \
  --agent direct_api \
  --base-url https://api.deepseek.com/v1 \
  --api-key-env DEEPSEEK_API_KEY \
  --model deepseek-flash \
  --tasks task_01..task_03 \
  --runs-root ./runs

# 2. Label an arm and supply USD-per-1M-token pricing if not in pricing.json
#    (each arm can also target its own OpenAI-compatible --base-url and --api-key-env)
agenttrial run \
  --experiment-id b2b-retail-demo \
  --arm guided \
  --arm-description "Guided arm with custom pricing" \
  --agent direct_api \
  --base-url https://api.deepseek.com/v1 \
  --api-key-env DEEPSEEK_API_KEY \
  --model deepseek-flash \
  --context agenttrial-suites/codebase-decay-b2b-retail-py/treatments/path_a_guide.md \
  --price-input-uncached 0.28 \
  --price-input-cached 0.028 \
  --price-output 0.42

# 3. Tighten or raise operational safety caps on resume (no treatment flags)
agenttrial run \
  --experiment-id b2b-retail-demo \
  --arm guided \
  --max-iters 5 \
  --max-task-tokens 5000000 \
  --max-response-tokens 16384
```

For every flag, default, limit, and exit code, see the [CLI reference](docs/reference/cli.md) and the [running experiments guide](docs/guides/experiments.md) (resuming stalls, replicates, and `--fork-from`).

## Let an AI Assistant Guide You

Prefer to describe your experiment in plain English and let an assistant handle the files and commands? `agenttrial` includes two vendor-agnostic Markdown skills (they work with any assistant that can read them):

- [`suite-design`](.claude/skills/suite-design/SKILL.md) turns an idea (and any reference docs) into a validated, tested Suite Pack.
- [`run-experiment`](.claude/skills/run-experiment/SKILL.md) checks readiness, asks once before spending money, runs the arms, monitors progress, and writes an honest summary with caveats.

To start, copy both folders from `.claude/skills/` into your workspace (or open this repo in your assistant) and say: *"Use the suite-design skill. I want to find out whether ..."*

## Commands

Logs go to `stderr`. Results and deterministic `--json` output go to `stdout`. Exit codes are `0` to `7`.

- `validate <suite_path>`: check `suite.json`, scenarios, containment, and `hooks.py` syntax.
- `inspect <suite_path>`: print the resolved suite, its ordered tasks, and the adapters it needs.
- `adapters`: list the registered adapters per contract.
- `schemas` and `schemas show <kind>`: list or print the bundled JSON Schemas.
- `guide {using,suites,analysis}`: print the built-in playbooks.
- `run`: create an experiment (`--suite`), resume or extend it (`--experiment-id`), or fork an arm (`--fork-from`).
- `status <experiment_id>`: show provenance, live or stale state, progress, and stalls or infrastructure errors.
- `report <experiment_id>`: print the per-arm, per-task summary (or `--json`) and write `REPORT.md`.

## Learn More

Start at the top for everyday usage and work downward for suite authoring and internals. Browse the full [documentation index](docs/README.md).

**Getting started**
- [Running Experiments Guide](docs/guides/experiments.md): Step-by-step walkthrough for creating experiments, comparing providers, resuming stalls, running replicates, and branching arms.
- [CLI Reference](docs/reference/cli.md): Complete command reference with defaults, output formats, and exit codes.
- [agenttrial-suites](https://github.com/hamednourhani/agenttrial-suites) · [agenttrial-runs](https://github.com/hamednourhani/agenttrial-runs): Real benchmark suites and published experiment outputs you can inspect and run.
- [Glossary](docs/GLOSSARY.md): Shared vocabulary for arms, runs, snapshots, iterations, attempts, and regressions.

**Authoring suites & monitoring runs**
- [Suite Authoring Guide](docs/guides/suite-authoring.md): How to design, structure, and validate your own black-box Suite Pack.
- [Using agenttrial](docs/agents/using-agenttrial.md) · [Authoring Suites](docs/agents/authoring-suites.md) · [Analyzing Runs](docs/agents/analyzing-runs.md): Concise operational playbooks written for AI assistants.
- [Observability Reference](docs/reference/observability.md): Live console output, operator logs, and run-state tracking.

**Internals & extensibility**
- [Schemas & Path Privacy Reference](docs/reference/schemas.md): Versioned file formats, backward-compatible upcasting, and path-privacy rules.
- [Contracts & Adapter Registry](docs/reference/contracts.md): Typed boundaries and plugin interfaces between the core engine and adapters.
- [OpenAI-Compatible Agent](docs/adapters/direct-api.md) · [Local Git Workspace](docs/adapters/local-git.md) · [Python Smoke Check](docs/adapters/python-callable-smoke.md) · [Python Subprocess Gate](docs/adapters/python-subprocess-gate.md) · [Command Smoke Check and Gate](docs/adapters/command.md) · [Metrics Collectors](docs/adapters/metrics-collectors.md): Built-in adapter specifications.
- [Architecture](docs/architecture.md): Execution pipeline, lifecycle rules, threat model, and repository layout.
- [Architecture Decision Records](docs/adr/README.md) · [Roadmap](docs/roadmap.md): Permanent design rationale and planned future milestones.

## Contributing

Working on `agenttrial` itself? Start with [CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md). They cover local setup, architecture rules, tests, and the check suite (`scripts/check.sh`). See [CHANGELOG.md](CHANGELOG.md) for notable changes.

## License

MIT. See [LICENSE](LICENSE).
