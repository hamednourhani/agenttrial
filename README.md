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
    S["Suite (frozen)"] --> T["for each task"]
    T --> A["agent stage"]
    A --> K["smoke stage"]
    K --> G["gate stage<br/>(hidden checks)"]
    G -->|not passed| A
    G -->|passed| M["metrics stage"]
    M --> R["results + REPORT.md"]
```

## How you use it (four steps)

1. **Install** `agenttrial` (`pip install agenttrial`, or `uv sync` in a clone).
2. **Pick a blueprint**: a ready-made flow with its stage programs and Dockerfiles. This repository ships [`longitudinal-python`](blueprints/longitudinal-python/README.md), and you can write your own or use one from another repository. `agenttrial` itself knows no blueprint and no stage.
3. **Build its images** once (for ours: `docker/build.sh` in a clone). A run that needs an image you have not built stops before it starts and says how to get it.
4. **Run.**

## Quick start (free, about ten minutes)

You need Python 3.11+, [uv](https://docs.astral.sh/uv/), Docker, and a clone of this repository (it holds the blueprint and the example).

```bash
git clone https://github.com/hamednourhani/agenttrial.git
cd agenttrial
uv sync
docker/build.sh                                    # step 3: builds the two stage images, once

uv run agenttrial validate examples/minimal        # the suite is valid
uv run agenttrial inspect examples/minimal         # who may read and write what

export AGENT_API_KEY=unused                        # the stage asks for a key; the stub ignores it
uv run agenttrial run --runs-root ~/runs --experiment try-01 \
  --suite examples/minimal --arm stub --yes
```

The suite ships a `stub` arm that replays a script, so this costs nothing. It ends with `done: 2 task(s) finished`. The full walk-through, including a real model, is the [quick start](docs/guides/quickstart.md).

## Run with a model

An arm is a folder with a `treatment.yaml`; it says what differs in this run (here: the model). Start from the blueprint's [template](blueprints/longitudinal-python/treatment-templates/model/treatment.yaml).

```bash
cp -r blueprints/longitudinal-python/treatment-templates/model arms/control   # then edit MODEL, BASE_URL and `name`
export AGENT_API_KEY="$MY_KEY"     # the stage reads this name; the value stays in your shell
uv run agenttrial run --runs-root ~/runs --experiment exp-01 --suite my-suite \
  --arm control --treatment arms/control --tasks task_01..task_01 --yes
uv run agenttrial report --runs-root ~/runs --experiment exp-01
```

Any OpenAI-compatible endpoint works. Run the same command again to resume. A second arm is a second folder (for example the same one plus a `context` guide); see [running experiments](docs/guides/experiments.md).

## Make your own suite

Copy [`examples/minimal`](examples/minimal/README.md) and change the tasks, the hidden checks and the brief ([guide](docs/guides/suite-authoring.md)), or let an assistant do it.

## Let an AI assistant guide you

Two vendor-agnostic skills (plain Markdown, work with any assistant):

- [`suite-design`](.claude/skills/suite-design/SKILL.md) turns an idea into a validated, proven suite, starting from a blueprint if you have no flow of your own.
- [`run-experiment`](.claude/skills/run-experiment/SKILL.md) checks readiness, asks once before spending money, runs the arms, monitors, and writes an honest summary.

Open this repo in your assistant and say: *"Use the suite-design skill. I want to find out whether ..."*

## Commands

Results and `--json` go to standard output; logs to standard error. Exit codes `0` to `7` ([reference](docs/reference/cli.md)).

- `validate <suite>`: read and compile a suite; every problem is listed.
- `inspect <suite>`: print the plan (access matrix, networks, warnings).
- `run`: create an experiment and an arm (a treatment folder), run, or resume; fork with `--fork-from`. The runner has no flag that changes a stage: stages are changed in their files and in the arm.
- `status`: one line per run (`created`, `running`, `partial`, `interrupted`, `stalled`, `finished`).
- `report`: write `REPORT.md` for every run.

## Going further (advanced)

- **Other languages or stages:** a flow is YAML and the runner knows no stage by name. Write a blueprint: its flow, its stage files, its images. This repository ships blueprints and a minimal example for [Python](blueprints/longitudinal-python/README.md), [TypeScript](blueprints/longitudinal-typescript/README.md), [Go](blueprints/longitudinal-go/README.md) and [Java with Gradle](blueprints/longitudinal-java/README.md). See the [blueprint README](blueprints/longitudinal-python/README.md#what-you-can-change-advanced) and the [schemas](schemas/README.md).
- **Limits and brakes:** `--max-rounds`, `--max-task-tokens`, per-stage timeouts and retries, CPU and memory limits per stage.
- **Upgrading from 0.x:** version 1 cannot read runs made by 0.x (it names them and refuses); open them with 0.7.x. A suite carries over with the blueprint's `tools/migrate_0x_suite.py`. See the [changelog](CHANGELOG.md).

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
