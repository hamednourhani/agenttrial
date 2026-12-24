# agenttrial

Controlled, reproducible, longitudinal A/B experiment runner for AI coding setups - measure how **context, skills, models, and coding agents** perform as a codebase evolves over sequential blind tasks (`T01 -> T0N`).

Most coding benchmarks are single-shot (one prompt, pass or fail). `agenttrial` runs an ordered sequence of requirements on an accumulating codebase, enforcing cumulative black-box acceptance gating, snapshot-first reproducibility, and honest telemetry across arbitrary treatment arms.

```mermaid
flowchart LR
    S["Suite Snapshot<br/>(frozen once)"] --> W["Isolated Workspace<br/>(local_git)"]
    W --> A["Agent Turn<br/>(direct_api / stub)"]
    A --> K["Auto Smoke Check<br/>(bounded retries)"]
    K --> G["Black-Box Gate<br/>(python_subprocess)"]
    G --> M["Optional Metrics<br/>(baseline_git, python_ast)"]
    M --> L["run-log.jsonl & REPORT.md"]
```

---

## Offline Quickstart (No API Key Required)

Run the bundled toy suite (`examples/minimal-v1`) immediately with the scripted `stub` agent:

```bash
# Install for local development
git clone git@github.com:hamednourhani/agenttrial.git
cd agenttrial
uv sync

# 1. Validate the bundled toy fixture
uv run agenttrial validate examples/minimal-v1

# 2. Run an offline experiment using the scripted stub agent (zero API calls)
uv run agenttrial run \
  --suite examples/minimal-v1 \
  --arm baseline \
  --agent stub \
  --stub-script examples/minimal-v1/stub_script.json \
  --experiment-id quickstart-demo

# 3. Inspect status and print + write REPORT.md
uv run agenttrial status quickstart-demo
uv run agenttrial report quickstart-demo
```

## Real API Example

Point `--suite` at any local Suite Pack (for example, a clone of [agenttrial-suites](https://github.com/hamednourhani/agenttrial-suites)). `--api-key-env` is required whenever `--base-url` is provided (so the wrong provider key is never sent to a third-party host):

```bash
# Control arm (creates frozen snapshot)
agenttrial run \
  --suite path/to/your-suite \
  --arm unguided \
  --agent direct_api \
  --base-url https://api.example.com/v1 \
  --api-key-env MY_PROVIDER_API_KEY \
  --model your-model-name \
  --experiment-id my-trial

# Treatment arm with repeatable ordered --context inputs (reuses frozen snapshot)
agenttrial run \
  --experiment-id my-trial \
  --arm guided \
  --agent direct_api \
  --base-url https://api.example.com/v1 \
  --api-key-env MY_PROVIDER_API_KEY \
  --model your-model-name \
  --context ./AGENTS.md \
  --context ./docs/rules/

# Print per-arm/per-task summary to terminal and write REPORT.md
agenttrial report my-trial
```

Experiments are stored under `--runs-root`, then `$AGENTTRIAL_RUNS_ROOT`, defaulting to `./agenttrial_runs/<experiment_id>/`.

---

## CLI Summary

All logs go to `stderr`; results and deterministic `--json` output go to `stdout`. See [docs/reference/cli.md](docs/reference/cli.md) for full flags, `--json` shapes, error codes, and exit codes (`0-7`):

- `validate <suite_path>` - validate `suite.json`, scenarios, containment, and `hooks.py` syntax
- `inspect <suite_path>` - print resolved `SuiteSpec`, ordered tasks, and required adapters
- `adapters` - list registered adapters per contract
- `schemas` / `schemas show <kind>` - list or print bundled JSON Schemas
- `guide {using,suites,analysis}` - print built-in playbooks for users and AI assistants
- `run` - create (`--suite`), resume/extend (`--experiment-id`), or fork (`--fork-from`)
- `status <experiment_id>` - show provenance, live/stale state, progress, and stalls/infra errors
- `report <experiment_id>` - print per-arm/per-task summary (or `--json`) and write `<experiment_id>/REPORT.md`

---

## I Want To...

| Goal | Document |
| --- | --- |
| Run experiments with an AI assistant | [docs/agents/using-agenttrial.md](docs/agents/using-agenttrial.md) |
| Author a suite with an AI assistant | [docs/agents/authoring-suites.md](docs/agents/authoring-suites.md) |
| Analyze `run-log.jsonl` honestly with an AI assistant | [docs/agents/analyzing-runs.md](docs/agents/analyzing-runs.md) |
| Understand exact terms (arm, run, iteration, attempt, regression) | [docs/GLOSSARY.md](docs/GLOSSARY.md) |
| Understand pipeline, lifecycle, threat model, and repo layout | [docs/architecture.md](docs/architecture.md) |
| Run experiments, resume stalls, or fork arms | [docs/guides/experiments.md](docs/guides/experiments.md) |
| Write a treatment-neutral Suite Pack | [docs/guides/suite-authoring.md](docs/guides/suite-authoring.md) |
| Inspect CLI flags, `--json` contracts, and exit codes | [docs/reference/cli.md](docs/reference/cli.md) |
| Inspect logging, console output, `.logs/`, and `status` states | [docs/reference/observability.md](docs/reference/observability.md) |
| Add or review a `Protocol` contract or adapter | [docs/reference/contracts.md](docs/reference/contracts.md) |
| Inspect JSON Schemas, examples, and path-privacy rules | [docs/reference/schemas.md](docs/reference/schemas.md) |
| Review Phase 1 implementation order (Steps 1-8) | [docs/phases/phase1-plan.md](docs/phases/phase1-plan.md) |
| See deferred Phase 2+ plans and non-goals | [docs/roadmap.md](docs/roadmap.md) |
| Understand key design trade-offs (ADRs) | [docs/adr/README.md](docs/adr/README.md) |
| Contribute to `agenttrial` itself | [AGENTS.md](AGENTS.md) |

---

## License

MIT - see [LICENSE](LICENSE).
