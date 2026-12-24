# agenttrial

Controlled, reproducible, longitudinal A/B experiments for AI coding setups — measure how **context, skills, models, and coding agents** actually perform on evolving codebases.

Most coding benchmarks are **single-shot** (one prompt, pass or fail). `agenttrial` measures something different: **how an AI-built codebase ages over a sequence of evolving requirements** (`T01 -> T0N`) under strict blind delivery, cumulative black-box acceptance gating, and snapshot-first reproducibility.

---

## Core Principles

1. **Black-box behavior is the sole gate.** Arms are judged strictly against the same cumulative external acceptance suite — never internal structure or unit tests.
2. **Primary outcomes vs. supporting metrics.** Primary outcomes are external pass/fail, extension cost (`cost_usd`, tokens, iterations, wall time), and regression risk. Structural/codebase metrics are optional, non-gating supporting evidence.
3. **Honest, unjudged reporting.** Every result — including upfront overhead, nulls, negatives, and stalls — is recorded verbatim.
4. **Treatment-neutral Suite Packs.** Suites define *only* the problem and its black-box gate. Treatments (`--context`, model, agent adapter, caps) are always supplied at run time so suites stay immutable across A/B arms.
5. **Schema-first & pluggable core.** Formal JSON Schemas (with in-memory upcasting) and explicit Python `Protocol` contracts keep the core small and extendable without rewriting it.

---

## Quickstart

### Install

```bash
# With uv (recommended)
uv tool install git+https://github.com/hamednourhani/agenttrial.git

# Or with pipx
pipx install git+https://github.com/hamednourhani/agenttrial.git
```

For local development:

```bash
git clone git@github.com:hamednourhani/agenttrial.git
cd agenttrial
uv sync
uv run agenttrial --help
```

### Validate & Run a Suite

```bash
# 1. Validate the bundled toy fixture suite (zero LLM calls)
agenttrial validate examples/minimal-v1

# 2. Run an unguided control arm (auto-generates experiment_id: exp_<unique_id>)
agenttrial run \
  --suite path/to/your-suite \
  --arm unguided \
  --model deepseek-flash \
  --experiment-id my-first-trial

# 3. Add a treatment arm with ordered --context files/folders (reuses frozen snapshot!)
agenttrial run \
  --experiment-id my-first-trial \
  --arm guided \
  --model deepseek-flash \
  --context ./AGENTS.md,./docs/rules/

# 4. Inspect status & regenerate the minimal deterministic report
agenttrial status my-first-trial
agenttrial report my-first-trial
```

---

## CLI Commands Overview

All read/inspection commands support deterministic `--json` output for scripts and AI agent skills.

| Command | Purpose | `--json` |
| --- | --- | --- |
| `agenttrial validate <suite_path>` | Validate `suite.json`, path containment, referenced files, and optional `hooks.py` syntax (zero LLM calls) | Yes |
| `agenttrial inspect <suite_path>` | Print canonical resolved `SuiteSpec`, ordered tasks, and required adapters | Yes |
| `agenttrial adapters` | List registered adapters per contract (`workspace`, `agent`, `smoke_check`, `gate`, `metrics`) | Yes |
| `agenttrial schemas` | List supported schema versions and paths (`suite`, `provenance`, `treatment`, `run-log`) | Yes |
| `agenttrial run ...` | Create a new experiment (`--suite`, `--arm`, optional `--context`, optional `--experiment-id`) **or** resume/extend (`--experiment-id`, `--arm`, optional `--run-id`) | Optional |
| `agenttrial status <experiment_id>` | Show provenance, arms, completed/pending tasks, and active stalls | Yes |
| `agenttrial report <experiment_id>` | Regenerate the minimal deterministic `README.md` summary from `run-log.jsonl` | Optional |

### Runs Root Precedence

`agenttrial` resolves where experiments are stored in strict order:
1. `--runs-root <path>` CLI flag
2. `$AGENTTRIAL_RUNS_ROOT` environment variable
3. `./agenttrial_runs` in the current working directory

At startup and completion, the CLI echoes the resolved `experiment_id`, active runs root, and resume command. Persisted artifacts **never** store workstation absolute paths.

---

## Experiment Directory Layout

Every experiment is self-contained, snapshot-first, and keyed by `experiment_id`:

```text
agenttrial_runs/<experiment_id>/
├── snapshot/              # Frozen suite copy (immutable once created) + provenance.json
├── treatments/            # Per-arm config snapshots (<arm>.json) + copied --context files
├── .workspaces/           # Local (.gitignored) isolated git workspaces per <arm>/<run_id>
├── code/                  # Clean exported final code per <arm>/<run_id> (no .git/bytecode)
├── run-log.jsonl          # Append-only schema-validated event stream (4 event types)
└── README.md              # Minimal deterministic summary report
```

Real experiment suites live separately (e.g., [agenttrial-suites](https://github.com/hamednourhani/agenttrial-suites)) — `agenttrial` itself ships only the engine, schemas, contract tests, and one minimal toy fixture (`examples/minimal-v1/`).

---

## Documentation Map

| Document | Audience | What It Covers |
| --- | --- | --- |
| [AGENTS.md](AGENTS.md) | Contributors & AI agents | Operating rules, invariants, module boundaries, definition of done |
| [docs/architecture.md](docs/architecture.md) | Everyone | High-level to low-level architecture, pipeline, 5 seams, snapshot-first lifecycle, repo layout |
| [docs/contracts.md](docs/contracts.md) | Engine & adapter authors | The 5 `Protocol` contracts, `AdapterRegistry`, layered optional metrics, future agent bundles, contract tests |
| [docs/schemas.md](docs/schemas.md) | Tooling, suite & skill authors | Schema Registry + upcaster, all 4 JSON Schemas (`suite`, `provenance`, `treatment`, `run-log`) with examples |
| [docs/suite-authoring.md](docs/suite-authoring.md) | Suite authors | Treatment-neutral Suite Packs, black-box contract rules, `"supersedes"`, mutation testing, optional `hooks.py` |
| [docs/cli-and-workflows.md](docs/cli-and-workflows.md) | CLI users & agent skills | Full CLI reference, `--context`, `--json`, exit codes, recipes for create/extend/resume/report/analysis |
| [docs/roadmap.md](docs/roadmap.md) | Contributors & stakeholders | Phased evolution (Phase 1 -> Phase 4), non-goals, anti-bloat guardrails |
| [docs/adr/README.md](docs/adr/README.md) | Contributors & reviewers | Architecture Decision Records explaining key design choices and trade-offs |

---

## License

MIT — see [LICENSE](LICENSE).
