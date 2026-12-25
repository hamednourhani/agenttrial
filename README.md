# agenttrial

Find out, with evidence, whether a change to your AI coding setup (a context file, a guide, a skill, a model) actually helps.

`agenttrial` runs controlled A/B experiments on AI coding agents. Each setup (an **arm**) gets the same ordered list of tasks on a codebase that grows from task to task. After every task, hidden black-box tests decide pass or fail. You get a plain record of what happened: passes, stalls, errors, tokens, and cost. The tool reports facts and leaves the verdict to you.

Most coding benchmarks are one prompt, pass or fail. `agenttrial` is different: it measures how a setup holds up as code accumulates, and every run can be reproduced from a frozen snapshot of the suite.

> **Background & motivation:** `agenttrial` grew out of a codebase-decay experiment described in [The game didn't change, new players joined](https://hamednourhani.de/daily/2026/12/20-the-game-didnt-change-new-players-joined/) (the thesis) and [Building the testbed for codebase decay](https://hamednourhani.de/daily/2026/12/23-building-the-testbed-for-codebase-decay/) (the original harness design). Those posts explain the reasoning behind blind sequential tasks, isolated runs, and black-box gating - while `agenttrial` generalizes that design beyond codebase decay so you can test any AI coding question or domain with your own suites.

```mermaid
flowchart LR
    S["Suite Snapshot<br/>(frozen once)"] --> W["Isolated Workspace<br/>(local_git)"]
    W --> A["Agent Turn<br/>(direct_api / stub)"]
    A --> K["Auto Smoke Check<br/>(bounded retries)"]
    K --> G["Black-Box Gate<br/>(python_subprocess)"]
    G --> M["Optional Metrics<br/>(baseline_git, python_ast)"]
    M --> L["run-log.jsonl & REPORT.md"]
```

## Getting Started

You need Python 3.11 or newer. Install the `agenttrial` CLI directly from GitHub with any standard Python installer:

```bash
# Recommended: isolated CLI install with uv
uv tool install git+https://github.com/hamednourhani/agenttrial.git

# Or with pipx
pipx install git+https://github.com/hamednourhani/agenttrial.git

# Or into a virtualenv with pip
pip install git+https://github.com/hamednourhani/agenttrial.git
```

Once installed, run `agenttrial` from any directory by passing `--suite` and `--runs-root`.

## Offline Quickstart (No API Key Required)

To try the bundled toy suite with a scripted `stub` agent (no model call, zero cost), clone this repo with [uv](https://docs.astral.sh/uv/):

```bash
git clone git@github.com:hamednourhani/agenttrial.git
cd agenttrial
uv sync

# 1. Check that the bundled example suite is valid
uv run agenttrial validate examples/minimal-v1

# 2. Run it offline with the scripted stub agent
uv run agenttrial run \
  --suite examples/minimal-v1 \
  --arm baseline \
  --agent stub \
  --stub-script examples/minimal-v1/stub_script.json \
  --experiment-id quickstart-demo

# 3. Look at the status, then print and write REPORT.md
uv run agenttrial status quickstart-demo
uv run agenttrial report quickstart-demo
```

Results are written to `./agenttrial_runs/quickstart-demo/`.

## Let an AI Assistant Guide You

If you would rather describe what you want and let an assistant do the work, use the two bundled skills (plain Markdown, they work with any assistant that can read them):

- [`suite-design`](.claude/skills/suite-design/SKILL.md) turns an idea, and any documents you point to, into a validated and tested experiment.
- [`run-experiment`](.claude/skills/run-experiment/SKILL.md) runs it, watches it, and reports the results with caveats.

They ask only for your goal, the provider and model when needed, where to save the suite and the results, and one go-ahead before spending money. Everything else is decided for you and summarized at the end.

To start, open this repository (or copy both folders from `.claude/skills/` into your own suites repository, side by side) in your assistant and say: *"Use the suite-design skill. I want to find out whether ..."*

## Run a Real Experiment

Point `--suite` at any local Suite Pack (for example a clone of [agenttrial-suites](https://github.com/hamednourhani/agenttrial-suites)). `--api-key-env` is required whenever `--base-url` is given, so the wrong provider key is never sent to a third-party host.

**1. Run the control arm (creates the experiment):** Passing `--suite` starts a new experiment, freezes a snapshot of the suite, and runs the baseline (`unguided`) arm against the model specified by `--base-url`, `--api-key-env`, and `--model`.

```bash
agenttrial run \
  --suite path/to/your-suite \
  --arm unguided \
  --agent direct_api \
  --base-url https://api.example.com/v1 \
  --api-key-env MY_PROVIDER_API_KEY \
  --model your-model-name \
  --experiment-id my-trial
```

**2. Add a treatment arm (reuses the frozen snapshot):** Omitting `--suite` extends the same `--experiment-id` against the frozen snapshot. Pass one or more `--context` files or folders in order so only the treatment changes.

```bash
agenttrial run \
  --experiment-id my-trial \
  --arm guided \
  --agent direct_api \
  --base-url https://api.example.com/v1 \
  --api-key-env MY_PROVIDER_API_KEY \
  --model your-model-name \
  --context ./AGENTS.md \
  --context ./docs/rules/
```

**3. Generate the report:** Prints the per-arm, per-task summary (tokens, cost, passes, regressions) in the terminal and writes `REPORT.md`.

```bash
agenttrial report my-trial
```

Experiments are stored under `--runs-root`, then `$AGENTTRIAL_RUNS_ROOT`, and by default in `./agenttrial_runs/<experiment_id>/`.

For full usage details, see the [CLI reference (all commands, flags, limits, and exit codes)](docs/reference/cli.md) and the [running experiments guide (resuming, replicates, and forking)](docs/guides/experiments.md).

## Commands

Logs go to `stderr`. Results and the deterministic `--json` output go to `stdout`. Exit codes are `0` to `7`.

- `validate <suite_path>`: check `suite.json`, scenarios, containment, and `hooks.py` syntax.
- `inspect <suite_path>`: print the resolved suite, its ordered tasks, and the adapters it needs.
- `adapters`: list the registered adapters per contract.
- `schemas` and `schemas show <kind>`: list or print the bundled JSON Schemas.
- `guide {using,suites,analysis}`: print the built-in playbooks.
- `run`: create an experiment (`--suite`), resume or extend it (`--experiment-id`), or fork an arm (`--fork-from`).
- `status <experiment_id>`: show provenance, live or stale state, progress, and stalls or infrastructure errors.
- `report <experiment_id>`: print the per-arm, per-task summary (or `--json`) and write `REPORT.md`.

## Learn More

Start with the [documentation index](docs/README.md). Direct links:

**Use it**
- [Run experiments, resume stalls, fork arms](docs/guides/experiments.md)
- [Write a Suite Pack](docs/guides/suite-authoring.md)
- [Terms used throughout (arm, run, iteration, attempt, regression)](docs/GLOSSARY.md)
- Playbooks for AI assistants: [using agenttrial](docs/agents/using-agenttrial.md), [authoring suites](docs/agents/authoring-suites.md), [analyzing runs](docs/agents/analyzing-runs.md)

**Look things up**
- [CLI flags, `--json` shapes, and exit codes](docs/reference/cli.md)
- [Logging, console output, and `status` states](docs/reference/observability.md)
- [JSON Schemas, examples, and path-privacy rules](docs/reference/schemas.md)
- [Adapters](docs/adapters/direct-api.md): [local_git](docs/adapters/local-git.md), [python_callable](docs/adapters/python-callable-smoke.md), [python_subprocess](docs/adapters/python-subprocess-gate.md), [metrics](docs/adapters/metrics-collectors.md)

**Understand the design**
- [Architecture: pipeline, lifecycle, threat model, repo layout](docs/architecture.md)
- [Design decisions (ADRs)](docs/adr/README.md)
- [Roadmap and non-goals](docs/roadmap.md)

## Contributing

Working on `agenttrial` itself? Read [AGENTS.md](AGENTS.md) first. It covers the toolchain, the rules, and the checks every change must pass (`scripts/check.sh`).

## License

MIT. See [LICENSE](LICENSE).
