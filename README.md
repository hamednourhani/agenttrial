# agenttrial

[![CI](https://github.com/hamednourhani/agenttrial/actions/workflows/ci.yml/badge.svg)](https://github.com/hamednourhani/agenttrial/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/agenttrial?cacheSeconds=3600)](https://pypi.org/project/agenttrial/)
[![Python](https://img.shields.io/pypi/pyversions/agenttrial)](https://pypi.org/project/agenttrial/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**Find out, with evidence, whether a change to your AI coding setup actually helps.**

`agenttrial` runs a **flow** (a list of stages) over many tasks and records exactly what happened. The flow is data, so the same tool runs "an agent builds a program task by task and hidden checks re-run after each task", or a flow of your own with other stages and other languages.

- **Fair comparisons:** every setup (**arm**) gets the same frozen suite, and an arm never changes after it is created.
- **Blind and isolated:** stages run in containers and see only the folders the flow lists for them. The agent cannot read the hidden checks, and the plan shows this before anything runs.
- **Honest accounting:** every result, stall, retry, token count and cost is recorded verbatim, and `REPORT.md` states facts and leaves the verdict to you.
- **Built for real runs:** a stall or crash resumes by running the same command again; fork a run from any finished task; local paths and secrets are scrubbed from everything saved.

> **Background:** `agenttrial` grew out of a codebase-decay experiment described in [The game didn't change, new players joined](https://hamednourhani.de/daily/2026/12/20-the-game-didnt-change-new-players-joined/) and [Building the testbed for codebase decay](https://hamednourhani.de/daily/2026/12/23-building-the-testbed-for-codebase-decay/).

```mermaid
flowchart LR
    S["Suite + blueprint (frozen snapshot)"] --> T["for each task"]
    T --> A["agent stage"]
    A --> K["smoke stage"]
    K --> G["gate stage<br/>(hidden checks)"]
    G -->|not passed| A
    G -->|passed| M["metrics stage"]
    M --> R["results + REPORT.md"]
```

## How you use it (five steps)

1. **Install** `agenttrial` (`pip install agenttrial`, or `uv sync` in a clone).
2. **Pick a blueprint:** the machinery of one kind of experiment (flow, stages, environments, programs, images). Real ones are in the [agenttrial-blueprints](https://github.com/hamednourhani/agenttrial-blueprints) catalog; you can write your own. This repository ships only a dummy, [`starter`](blueprints/starter/README.md), to try the tool. `agenttrial` itself knows no blueprint and no stage.
3. **Write or pick a suite:** the content (tasks, hidden checks, brief). A suite names its blueprint and holds nothing about how it runs. Example suites are in the blueprints catalog and in [agenttrial-suites](https://github.com/hamednourhani/agenttrial-suites).
4. **Build once:** `agenttrial build` checks the suite against the blueprint, freezes a snapshot of both, builds the images of every stage and checks your machine. It says what it did, what failed, and what to run next. One experiment is built once.
5. **Run the arms:** `agenttrial run --arm <name>` runs one arm (a setup you compare). The first run of an arm freezes its folder; the experiment is not built again.

## Quick start (free, about five minutes, no Docker)

You need Python 3.11+ and [uv](https://docs.astral.sh/uv/). The dummy blueprint and its tiny suite are in this repository; the [quick start](docs/guides/quickstart.md) also shows every file, so you can create them without a clone.

```bash
git clone https://github.com/hamednourhani/agenttrial.git
cd agenttrial
uv sync

uv run agenttrial validate examples/starter --blueprint blueprints/starter
uv run agenttrial build --suite examples/starter --blueprint blueprints/starter \
  --runs-root ~/runs --experiment try-01
uv run agenttrial run --runs-root ~/runs --experiment try-01 --arm stub --yes
```

`build` ends with the `run` command to use. The suite ships the `stub` arm, so no folder is needed. The run ends with `done: 2 task(s) finished`; the `stub` arm needs no model and no key. The dummy blueprint runs on your machine without isolation (the plan says so). For a real experiment pick a blueprint from the catalog, which runs stages in containers.

## Run with a model

An arm is a folder with a `treatment.yaml`; it says what differs in this run (here: the model). Start from the blueprint's `treatment-templates/model/` (in the catalog).

```bash
cp -r <blueprint>/treatment-templates/model arms/control   # then edit MODEL, BASE_URL and `name`
export AGENT_API_KEY="$MY_KEY"     # the stage reads this name; the value stays in your shell
uv run agenttrial build --suite my-suite --blueprint <blueprint-folder> \
  --runs-root ~/runs --experiment exp-01
uv run agenttrial run --runs-root ~/runs --experiment exp-01 --arm control \
  --treatment arms/control --tasks task_01..task_01 --yes
uv run agenttrial report --runs-root ~/runs --experiment exp-01
```

Any OpenAI-compatible endpoint works. Run the same `run` command again to resume (the arm folder is only needed the first time). A second arm is a second folder (for example the same one plus a `context` guide): run it with its own `--arm` and `--treatment`, with no new `build`; see [running experiments](docs/guides/experiments.md).

## Make your own suite

Copy an example suite from the catalog (or [`examples/starter`](examples/starter/README.md)) and change the tasks, the hidden checks and the brief ([guide](docs/guides/suite-authoring.md)), or let an assistant do it.

## Let an AI assistant guide you

Three vendor-agnostic skills (plain Markdown, work with any assistant). Say "show me how it works" and the first one runs a free demo with no questions:

- [`suite-design`](.claude/skills/suite-design/SKILL.md) turns an idea into a validated, proven suite; with no goal it runs the free demo and asks only whether to accept it, know more, or make your own.
- [`blueprint-design`](.claude/skills/blueprint-design/SKILL.md) picks the blueprint for you (an example from the catalog), says what it picked and why with a picture of its flow, and helps you copy, change or create your own when you want.
- [`run-experiment`](.claude/skills/run-experiment/SKILL.md) checks readiness, asks once before spending money, runs the arms, monitors, and writes an honest summary.

Open this repo in your assistant and say: *"Use the suite-design skill. I want to find out whether ..."*

## Commands

Results and `--json` go to standard output; logs to standard error. Exit codes `0` to `7` ([reference](docs/reference/cli.md)).

- `validate <suite> --blueprint <folder>`: read and compile a suite with its blueprint; every problem is listed.
- `inspect <suite> --blueprint <folder>`: print the plan (access matrix, networks, warnings).
- `build`: get an experiment ready, once: check the suite against its blueprint, freeze a snapshot of both, build the images of every stage and check the machine. Always before `run`.
- `run`: run an arm of a built experiment (the first run of an arm freezes its treatment folder), or resume; fork with `--fork-from`. The runner has no flag that changes a stage: stages are changed in their files and in the arm.
- `status`: one line per run (`created`, `running`, `partial`, `interrupted`, `stalled`, `finished`).
- `report`: write `REPORT.md` for every run.

## Going further (advanced)

- **Other languages or stages:** a flow is YAML and the runner knows no stage by name. Write a blueprint (its `blueprint.yaml`, flow, stage files, environments, programs and images); the [agenttrial-blueprints](https://github.com/hamednourhani/agenttrial-blueprints) catalog has Python, TypeScript, Go and Java ones to copy. See the [starter README](blueprints/starter/README.md) and the [schemas](schemas/README.md).
- **Limits and brakes:** `--max-tries`, a time limit per task, per-stage timeouts and retries, CPU and memory limits per stage. A stage that spends (a model) keeps its own budget.
- **Upgrading from 0.x:** version 1 cannot read runs made by 0.x (it names them and refuses); open them with 0.7.x. A 0.x suite is not read by version 1; write a new suite for a blueprint (a migration helper is planned). See the [changelog](CHANGELOG.md).

## Learn more

- **Start:** [quick start](docs/guides/quickstart.md) · [running experiments](docs/guides/experiments.md) · [writing a suite](docs/guides/suite-authoring.md) · [glossary](docs/GLOSSARY.md)
- **Reference:** [CLI](docs/reference/cli.md) · [what a run records, and check codes](docs/reference/observability.md) · [schemas](schemas/README.md)
- **Playbooks for assistants:** [using](docs/agents/using-agenttrial.md) · [authoring suites](docs/agents/authoring-suites.md) · [analyzing runs](docs/agents/analyzing-runs.md)
- **Design:** [architecture](docs/architecture.md) · [scenarios walked through the design](docs/scenarios.md) · [ADRs](docs/adr/README.md) · [roadmap](docs/roadmap.md) · [proof runs](docs/proof-runs.md)
- **Real suites and runs:** [agenttrial-suites](https://github.com/hamednourhani/agenttrial-suites) · [agenttrial-runs](https://github.com/hamednourhani/agenttrial-runs)

## Contributing

Start with [CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md): local setup, the invariants, tests and `scripts/check.sh`. See [CHANGELOG.md](CHANGELOG.md) for notable changes.

## License

MIT. See [LICENSE](LICENSE).
