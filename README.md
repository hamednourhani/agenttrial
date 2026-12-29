# agenttrial

[![CI](https://github.com/hamednourhani/agenttrial/actions/workflows/ci.yml/badge.svg)](https://github.com/hamednourhani/agenttrial/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/agenttrial?cacheSeconds=3600)](https://pypi.org/project/agenttrial/)
[![Python](https://img.shields.io/pypi/pyversions/agenttrial)](https://pypi.org/project/agenttrial/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**Find out, with evidence, whether a change to your AI coding setup actually helps.**

`agenttrial` gives an AI coding agent the same tasks, one after another, under different setups (a model, a guide, a setting), checks the work with tests the agent cannot see, and records everything that happened. You compare the setups on facts, not on impressions.

**[Install](docs/start/install.md)** | **[Quick start: a free run in 5 minutes](docs/start/quickstart.md)** | **[All docs](docs/README.md)**

```mermaid
flowchart LR
    S["suite: tasks + hidden checks"] --> B["build once: check and freeze"]
    B --> A1["arm 'control'"]
    B --> A2["arm 'with-guide'"]
    A1 --> L1["each task: agent, then checks;<br/>a fail sends the agent back"]
    A2 --> L2["each task: agent, then checks;<br/>a fail sends the agent back"]
    L1 --> R["REPORT.md per run"]
    L2 --> R
```

## What it does

- **Fair comparisons.** Every setup (an **arm**) runs on the same frozen copy of the tasks and checks, and an arm can never change after it starts. Change one thing, keep a control, compare. [Compare two setups](docs/how-to/compare-setups.md)
- **Hidden checks stay hidden.** In the ready-made blueprints each step of the flow runs in its own container and sees only the folders it is allowed to see. Before anything runs, the plan shows who can read what. [Quick start, step 2](docs/start/quickstart.md#2-look-at-the-plan)
- **Any flow you can describe.** The steps and their order are plain YAML files: an agent, a build check, a gate, a reviewer, metrics, loops inside loops. The tool knows none of them by name. [Make a blueprint](docs/how-to/make-a-blueprint.md) | [How loops work](docs/concepts/loops.md)
- **Ready-made experiments in four languages.** Python, Go, Java and TypeScript blueprints, each with an example suite and a free stub arm. [agenttrial-blueprints](https://github.com/hamednourhani/agenttrial-blueprints) | [Run an experiment](docs/how-to/run-an-experiment.md)
- **Any model.** Anything behind an OpenAI-compatible endpoint. The key stays in your shell and is passed by name only.
- **Honest numbers.** Tries, stalls, errors, tokens and cost are recorded as they happened. The report states facts and leaves the verdict to you. [Read the results](docs/how-to/read-the-results.md)
- **Stops are safe.** A stalled or crashed run continues with the same command, and no finished task runs twice. Fork a new run from any finished task. [Resume](docs/how-to/resume-a-run.md) | [Fork](docs/how-to/fork-a-run.md)
- **Nothing private in the results.** Local paths and secrets are hidden in everything saved, so results can be shared. [What a run records](docs/reference/observability.md#4-how-secrets-and-local-paths-are-kept-out)
- **An AI assistant can do the work.** Three skills let an assistant design a suite, pick a blueprint and run the experiment, asking you only what it must. [Use an AI assistant](docs/how-to/use-an-ai-assistant.md)

## What it looks like

The free starter experiment, from the [quick start](docs/start/quickstart.md) (no model, no Docker):

```bash
agenttrial build --suite examples/starter --blueprint blueprints/starter \
  --runs-root ~/runs --experiment try-01
agenttrial run --runs-root ~/runs --experiment try-01 --arm stub --yes
agenttrial report --runs-root ~/runs --experiment try-01
```

```
[ok] read the suite and its blueprint: suite 'starter', blueprint 'starter'
[ok] check the suite against its blueprint: 2 tasks, 2 stages
[ok] freeze the snapshot: experiment 'try-01' created
...
done: 2 task(s) finished
```

`REPORT.md` for that run: task 1 needed two tries (the first answer failed the hidden check, the second passed).

| unit | tries | last loop stage ended | first pass | steps |
| --- | --- | --- | --- | --- |
| task_01 | 2 | pass | 2 | 2 |
| task_02 | 1 | pass | 1 | 1 |

## How it fits together

| Part | What it is | Who makes it |
| --- | --- | --- |
| **Suite** | the content: tasks in order, a public brief, the hidden checks | you, or [an assistant](docs/how-to/use-an-ai-assistant.md) ([design a suite](docs/how-to/design-a-suite.md)) |
| **Blueprint** | the machinery: the flow, its stages, where they run, their programs | pick a [ready-made one](https://github.com/hamednourhani/agenttrial-blueprints), or [make one](docs/how-to/make-a-blueprint.md) |
| **Arm** | one setup to test: a folder saying what is different (model, guide, settings) | you ([compare two setups](docs/how-to/compare-setups.md)) |
| **Experiment** | one suite and one blueprint, built once, with all its arms and runs | `agenttrial build`, then `agenttrial run` per arm |

All the words: [glossary](docs/GLOSSARY.md).

## Documentation

| | |
| --- | --- |
| **Get started** | [Install](docs/start/install.md), [Quick start](docs/start/quickstart.md) |
| **How-to guides** | [Run an experiment](docs/how-to/run-an-experiment.md), [Compare two setups](docs/how-to/compare-setups.md), [Resume a run](docs/how-to/resume-a-run.md), [Fork a run](docs/how-to/fork-a-run.md), [Read the results](docs/how-to/read-the-results.md), [Design a suite](docs/how-to/design-a-suite.md), [Make a blueprint](docs/how-to/make-a-blueprint.md), [Use an AI assistant](docs/how-to/use-an-ai-assistant.md) |
| **Reference** | [Commands](docs/reference/cli.md), [Files](docs/reference/files.md), [What a run records](docs/reference/observability.md), [Glossary](docs/GLOSSARY.md) |
| **Concepts and design** | [How loops work](docs/concepts/loops.md), [Architecture](docs/architecture.md), [Design decisions](docs/adr/README.md), [Proof runs](docs/proof-runs.md), [Roadmap](docs/roadmap.md) |
| **Related repositories** | [agenttrial-blueprints](https://github.com/hamednourhani/agenttrial-blueprints) (blueprints and example suites), [agenttrial-suites](https://github.com/hamednourhani/agenttrial-suites) (real suites), [agenttrial-runs](https://github.com/hamednourhani/agenttrial-runs) (published runs) |

## Upgrading from 0.x

Version 1 does not read runs made by 0.x: it names them and refuses. Open them with 0.7.x. A 0.x suite must be written again for a blueprint (a migration helper is planned). See the [changelog](CHANGELOG.md).

## Contributing

Start with [CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md): setup, the rules every change follows, tests and `scripts/check.sh`. Notable changes are in [CHANGELOG.md](CHANGELOG.md).

## License

MIT. See [LICENSE](LICENSE).
