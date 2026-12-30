# agenttrial

[![CI](https://github.com/hamednourhani/agenttrial/actions/workflows/ci.yml/badge.svg)](https://github.com/hamednourhani/agenttrial/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/agenttrial?cacheSeconds=3600)](https://pypi.org/project/agenttrial/)
[![Python](https://img.shields.io/pypi/pyversions/agenttrial)](https://pypi.org/project/agenttrial/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**Find out, with evidence, whether a change to your AI coding setup actually helps.**

`agenttrial` gives an AI coding agent the same tasks, one after another, under different setups (a model, a guide, a setting). It checks the work with tests the agent cannot see, and it records everything that happened. You compare setups on facts, not on impressions.

**[Install](docs/start/install.md)** | **[Quick start: a free run in 5 minutes](docs/start/quickstart.md)** | **[All docs](docs/README.md)**

## A question it answers

> *Does adding a coding guide help a model keep a growing Python project working?*

```mermaid
flowchart LR
    S["Suite<br/>tasks that build on each other,<br/>hidden checks after every task"] --> B["build once<br/>check and freeze"]
    B --> A1["arm: control<br/>model only"]
    B --> A2["arm: with-guide<br/>model + guide.md"]
    A1 --> R1["REPORT.md<br/>tries, stalls, tokens, cost,<br/>earlier checks that broke again"]
    A2 --> R2["REPORT.md<br/>same columns"]
```

Both arms get the same frozen tasks and the same hidden checks. The only difference is the folder that describes each arm, and an arm can never change once it has run. Run each arm a few times, put the reports side by side, and decide for yourself.

## See it work, free

The starter experiment needs no model, no key and no Docker. A fake agent gives fixed answers, so you see every part of the tool.

```bash
agenttrial build --suite examples/starter --blueprint blueprints/starter \
  --runs-root ~/runs --experiment try-01
agenttrial run --runs-root ~/runs --experiment try-01 --arm stub --yes
agenttrial report --runs-root ~/runs --experiment try-01
```

Before anything runs, the **plan** shows who may read and write what. The agent can read the task and the brief but not `checks`, so the hidden answers stay hidden:

```
path           agent         gate
checks         -             read
code           write         read
feedback       read          -
feedback/gate  -             write
prompts        read          -
task.md        read          -
```

The run ends with `done: 2 task(s) finished`, and `REPORT.md` says what happened. Task 1 needed two tries: the first answer failed the hidden check, the second passed.

| unit | tries | last loop stage ended | first pass | steps |
| --- | --- | --- | --- | --- |
| task_01 | 2 | pass | 2 | 2 |
| task_02 | 1 | pass | 1 | 1 |

The second arm of the starter never gets task 1 right. It stops with `stalled` (exit code 6), keeps everything, and the same command continues it later. [Follow the whole walk-through](docs/start/quickstart.md).

## What you get

- **Fair comparisons.** Every setup (an **arm**) runs on the same frozen copy of the tasks and checks, and an arm can never change after it starts. Change one thing, keep a control, compare. [Compare two setups](docs/how-to/compare-setups.md)
- **Hidden checks stay hidden.** In the ready-made blueprints each step of the flow runs in its own container and sees only the folders it is allowed to see. [Access and isolation](docs/architecture.md#8-access-and-isolation)
- **Any flow you can describe.** The steps and their order are plain YAML files: an agent, a build check, a gate, a reviewer, metrics, loops inside loops. The tool knows none of them by name. [Make a blueprint](docs/how-to/make-a-blueprint.md)
- **Any model.** Anything behind an OpenAI-compatible endpoint. The key stays in your shell and reaches the stage by name only.
- **Honest numbers.** Tries, stalls, errors, tokens and cost are recorded as they happened. The report states facts and leaves the verdict to you. [Read the results](docs/how-to/read-the-results.md)
- **Stops are safe.** A stalled or crashed run continues with the same command, and no finished task runs twice. Fork a new run from any finished task. [Resume](docs/how-to/resume-a-run.md) | [Fork](docs/how-to/fork-a-run.md)
- **Nothing private in the results.** Local paths and secrets are hidden in everything saved, so results can be shared. [What a run records](docs/reference/observability.md#4-how-secrets-and-local-paths-are-kept-out)
- **An AI assistant can do the work.** Three skills let an assistant design a suite, pick a blueprint and run the experiment, asking you only what it must. [Use an AI assistant](docs/how-to/use-an-ai-assistant.md)

## The flow is data

What runs, and in what order, is a small YAML file. This is the flow of the ready-made Python blueprint: the agent and a build check repeat on their own up to 4 times, then the gate runs, and the whole group repeats up to 10 times until the gate passes. Then metrics run once.

```yaml
task:
  - loop:                        # repeat until the gate passes (up to 10 tries)
      max_tries: 10
      stages:
        - loop:                  # repeat until the build check passes (up to 4 tries)
            max_tries: 4
            stages:
              - stage: agent
              - stage: smoke
        - stage: gate            # the hidden checks of every task so far
  - stage: metrics               # once per task, after the loops
```

A stage that does not pass sends its own loop back to the start; a loop that runs out of tries fails the loop around it, or stalls the task. [How loops work](docs/concepts/loops.md) draws every case. Want a reviewer before the gate, or a different language? Add a stage file and a line in the flow: the tool does not change.

## Ready-made blueprints

A **blueprint** is the machinery of one kind of experiment: the flow, its stages, where they run, and the programs and images they use. Four are ready, each with an example suite and a free stub arm:

| Blueprint | What it does |
| --- | --- |
| `python-dev-one-gate` | a model builds a Python package task by task; one gate re-runs the hidden scenarios of every task so far |
| `go-dev-one-gate` | the same for a Go program |
| `java-dev-one-gate` | the same for a Java (Gradle) program |
| `typescript-dev-one-gate` | the same for a TypeScript program |

They live in [agenttrial-blueprints](https://github.com/hamednourhani/agenttrial-blueprints). This repository ships only a dummy, `starter`, to try the tool.

## How it fits together

| Part | What it is | Who makes it |
| --- | --- | --- |
| **Suite** | the content: tasks in order, a public brief, the hidden checks | you, or [an assistant](docs/how-to/use-an-ai-assistant.md) ([design a suite](docs/how-to/design-a-suite.md)) |
| **Blueprint** | the machinery: the flow, its stages, where they run, their programs | pick a ready-made one, or [make one](docs/how-to/make-a-blueprint.md) |
| **Arm** | one setup to test: a folder saying what is different (model, guide, settings) | you ([compare two setups](docs/how-to/compare-setups.md)) |
| **Experiment** | one suite and one blueprint, built once, with all its arms and runs | `agenttrial build`, then `agenttrial run` per arm |

The runner in the middle is small and does not know what any stage means. How the parts connect, and why: [architecture](docs/architecture.md). All the words: [glossary](docs/GLOSSARY.md).

## Documentation

| | |
| --- | --- |
| **Get started** | [Install](docs/start/install.md), [Quick start](docs/start/quickstart.md) |
| **How-to guides** | [Run an experiment](docs/how-to/run-an-experiment.md), [Compare two setups](docs/how-to/compare-setups.md), [Resume a run](docs/how-to/resume-a-run.md), [Fork a run](docs/how-to/fork-a-run.md), [Read the results](docs/how-to/read-the-results.md), [Design a suite](docs/how-to/design-a-suite.md), [Make a blueprint](docs/how-to/make-a-blueprint.md), [Use an AI assistant](docs/how-to/use-an-ai-assistant.md) |
| **Reference** | [Commands](docs/reference/cli.md), [Files](docs/reference/files.md), [What a run records](docs/reference/observability.md), [Glossary](docs/GLOSSARY.md) |
| **Concepts and design** | [Architecture](docs/architecture.md), [How loops work](docs/concepts/loops.md), [Design decisions](docs/adr/README.md), [Proof runs](docs/proof-runs.md), [Roadmap](docs/roadmap.md) |
| **Related repositories** | [agenttrial-blueprints](https://github.com/hamednourhani/agenttrial-blueprints) (blueprints and example suites), [agenttrial-suites](https://github.com/hamednourhani/agenttrial-suites) (real suites), [agenttrial-runs](https://github.com/hamednourhani/agenttrial-runs) (published runs) |

## Upgrading from 0.x

Version 1 does not read runs made by 0.x: it names them and refuses. Open them with 0.7.x. A 0.x suite must be written again for a blueprint (a migration helper is planned). See the [changelog](CHANGELOG.md).

## Contributing

Start with [CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md): setup, the rules every change follows, tests and `scripts/check.sh`. Notable changes are in [CHANGELOG.md](CHANGELOG.md).

## License

MIT. See [LICENSE](LICENSE).
