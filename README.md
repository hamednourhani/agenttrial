# agenttrial

[![CI](https://github.com/hamednourhani/agenttrial/actions/workflows/ci.yml/badge.svg)](https://github.com/hamednourhani/agenttrial/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/agenttrial?cacheSeconds=3600)](https://pypi.org/project/agenttrial/)
[![Python](https://img.shields.io/pypi/pyversions/agenttrial)](https://pypi.org/project/agenttrial/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://github.com/hamednourhani/agenttrial/blob/main/LICENSE)
[![Last commit](https://img.shields.io/github/last-commit/hamednourhani/agenttrial)](https://github.com/hamednourhani/agenttrial/commits/main)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Pyright](https://img.shields.io/badge/type%20checked-pyright-blue)](https://github.com/microsoft/pyright)
[![Docs](https://img.shields.io/badge/docs-read-blue)](https://github.com/hamednourhani/agenttrial/blob/main/docs/README.md)

**Find out, with evidence, whether a change to your AI workflow actually helps.**

`agenttrial` is an experiment runner for AI workflows. It sends the same series of tasks through a workflow (an agent, a chain of steps, a pipeline) under different setups (a model, a prompt, a guide, a setting). It checks every result with hidden checks the workflow cannot see, and it records everything that happened. You compare setups on facts, not on impressions.

The tool does not care what the workflow does: the steps, the checks and the numbers to collect are yours to define. Ready-made examples build software with a coding agent.

**[Install](https://github.com/hamednourhani/agenttrial/blob/main/docs/start/install.md)** | **[Quick start: a free run in 5 minutes](https://github.com/hamednourhani/agenttrial/blob/main/docs/start/quickstart.md)** | **[All docs](https://github.com/hamednourhani/agenttrial/blob/main/docs/README.md)**

## The question it answers

*Does adding a coding guide help a model grow a project while keeping good code structure and quality?*

Two setups, called **arms**, work on the same tasks with the same hidden checks. The only difference is what you chose to change. You read the two reports side by side and decide.

```mermaid
flowchart LR
    S["Suite<br/>tasks that build on each other,<br/>hidden checks after every task"] --> B["Build once<br/>check and freeze"]
    B --> A1["Arm: control<br/>model only"]
    B --> A2["Arm: with a guide<br/>model + guide"]
    A1 --> R1["Report"]
    A2 --> R2["Report"]
```

## How it works

```mermaid
flowchart TB
    subgraph write["You provide"]
        SU["Suite: the content<br/>tasks, brief, hidden checks"]
        BL["Blueprint: the machinery<br/>stages, flow, where they run"]
        AR["Arms: what differs<br/>model, guide, settings"]
    end
    SU --> BU["agenttrial build<br/>check the pair, freeze a copy"]
    BL --> BU
    BU --> RU["agenttrial run, one arm at a time<br/>every task goes through the flow"]
    AR --> RU
    RU --> RE["agenttrial report<br/>facts per run, no verdict"]
```

1. **Pick or write a suite and a blueprint.** The suite is what to solve; the blueprint is how the experiment runs.
2. **Build once.** The pair is checked and frozen, so nothing can change under a running experiment.
3. **Run each arm.** An arm is frozen when it first runs and never changes.
4. **Read the report.** Tries, stalls, tokens and cost, as they happened.

## What happens to each task

The steps of a task and their order are a flow. A step that does not pass sends its loop back for another try, and the agent gets the feedback. A loop that runs out of tries stops the run, which keeps everything and continues later.

```mermaid
flowchart LR
    T["Task text"] --> AG["Agent<br/>writes the code"]
    AG --> CK["Build check"]
    CK -->|"fails"| AG
    CK -->|"passes"| GA["Gate<br/>hidden checks of every task so far"]
    GA -->|"fails: feedback"| AG
    GA -->|"passes"| ME["Metrics"]
    ME --> NX["Next task"]
```

The names in this picture belong to one ready-made blueprint. The tool knows none of them: every step, and the loops around them, are plain files you can change.

## What you get

- **Fair comparisons.** Every arm runs on the same frozen tasks and checks, and an arm never changes once it has run. [Compare two setups](https://github.com/hamednourhani/agenttrial/blob/main/docs/how-to/compare-setups.md)
- **Hidden checks stay hidden.** Each step runs in its own container and sees only the folders it is allowed to see. [Access and isolation](https://github.com/hamednourhani/agenttrial/blob/main/docs/architecture.md#8-access-and-isolation)
- **Any flow you can describe.** An agent, a build check, a gate, a reviewer, loops inside loops: all are files, and the tool does not change. [Make a blueprint](https://github.com/hamednourhani/agenttrial/blob/main/docs/how-to/make-a-blueprint.md)
- **Any model.** Anything behind an OpenAI-compatible endpoint. The key stays in your shell.
- **Honest numbers.** Tries, stalls, errors, tokens and cost are recorded as they happened, and the report leaves the verdict to you. [Read the results](https://github.com/hamednourhani/agenttrial/blob/main/docs/how-to/read-the-results.md)
- **Safe stops.** A stalled or crashed run continues with the same command, and no finished task runs twice. A new run can start from any finished task. [Resume](https://github.com/hamednourhani/agenttrial/blob/main/docs/how-to/resume-a-run.md) | [Fork](https://github.com/hamednourhani/agenttrial/blob/main/docs/how-to/fork-a-run.md)
- **Nothing private in the results.** Local paths and secrets are hidden in everything saved, so results can be shared.
- **An AI assistant can do the work.** Three skills design a suite, pick a blueprint and run the experiment. [Use an AI assistant](https://github.com/hamednourhani/agenttrial/blob/main/docs/how-to/use-an-ai-assistant.md)

## Ready-made blueprints

Ready-made blueprints are in [agenttrial-blueprints](https://github.com/hamednourhani/agenttrial-blueprints), each with an example suite and a free arm that needs no model. There are two families:

- **Coding blueprints:** a model builds a program task by task, in Python, Go, Java or TypeScript, and a gate re-checks every task so far. One variant adds an LLM judge before the gate.
- **Bench blueprints:** a model answers fixed cases and a scorer with no model compares the answers with a hidden key. The use case (finding bugs, puzzles, prompt injection) is the suite.

Real suites are in [agenttrial-suites](https://github.com/hamednourhani/agenttrial-suites) and published runs in [agenttrial-runs](https://github.com/hamednourhani/agenttrial-runs). This repository ships only a dummy blueprint, `starter`, to try the tool.

## The parts

| Part | What it is | Who makes it |
| --- | --- | --- |
| **Suite** | the content: tasks in order, a public brief, the hidden checks | you, or [an assistant](https://github.com/hamednourhani/agenttrial/blob/main/docs/how-to/use-an-ai-assistant.md) ([design a suite](https://github.com/hamednourhani/agenttrial/blob/main/docs/how-to/design-a-suite.md)) |
| **Blueprint** | the machinery: the flow, its stages, where they run, their programs | pick a ready-made one, or [make one](https://github.com/hamednourhani/agenttrial/blob/main/docs/how-to/make-a-blueprint.md) |
| **Arm** | one setup to test: a folder saying what is different | you ([compare two setups](https://github.com/hamednourhani/agenttrial/blob/main/docs/how-to/compare-setups.md)) |
| **Experiment** | one suite and one blueprint, built once, with all its arms and runs | `agenttrial build`, then `agenttrial run` per arm |

How the parts connect, and why the runner stays small: [architecture](https://github.com/hamednourhani/agenttrial/blob/main/docs/architecture.md). All the words: [glossary](https://github.com/hamednourhani/agenttrial/blob/main/docs/GLOSSARY.md).

## Start here

| | |
| --- | --- |
| **Get started** | [Install](https://github.com/hamednourhani/agenttrial/blob/main/docs/start/install.md), [Quick start](https://github.com/hamednourhani/agenttrial/blob/main/docs/start/quickstart.md) |
| **How-to guides** | [Run an experiment](https://github.com/hamednourhani/agenttrial/blob/main/docs/how-to/run-an-experiment.md), [Compare two setups](https://github.com/hamednourhani/agenttrial/blob/main/docs/how-to/compare-setups.md), [Resume a run](https://github.com/hamednourhani/agenttrial/blob/main/docs/how-to/resume-a-run.md), [Fork a run](https://github.com/hamednourhani/agenttrial/blob/main/docs/how-to/fork-a-run.md), [Read the results](https://github.com/hamednourhani/agenttrial/blob/main/docs/how-to/read-the-results.md), [Design a suite](https://github.com/hamednourhani/agenttrial/blob/main/docs/how-to/design-a-suite.md), [Make a blueprint](https://github.com/hamednourhani/agenttrial/blob/main/docs/how-to/make-a-blueprint.md), [Use an AI assistant](https://github.com/hamednourhani/agenttrial/blob/main/docs/how-to/use-an-ai-assistant.md) |
| **Reference** | [Commands](https://github.com/hamednourhani/agenttrial/blob/main/docs/reference/cli.md), [Files](https://github.com/hamednourhani/agenttrial/blob/main/docs/reference/files.md), [What a run records](https://github.com/hamednourhani/agenttrial/blob/main/docs/reference/observability.md), [Glossary](https://github.com/hamednourhani/agenttrial/blob/main/docs/GLOSSARY.md) |
| **Concepts and design** | [Architecture](https://github.com/hamednourhani/agenttrial/blob/main/docs/architecture.md), [How loops work](https://github.com/hamednourhani/agenttrial/blob/main/docs/concepts/loops.md), [Design decisions](https://github.com/hamednourhani/agenttrial/blob/main/docs/adr/README.md), [Proof runs](https://github.com/hamednourhani/agenttrial/blob/main/docs/proof-runs.md), [Roadmap](https://github.com/hamednourhani/agenttrial/blob/main/docs/roadmap.md) |
| **Related repositories** | [agenttrial-blueprints](https://github.com/hamednourhani/agenttrial-blueprints) (blueprints and example suites), [agenttrial-suites](https://github.com/hamednourhani/agenttrial-suites) (real suites), [agenttrial-runs](https://github.com/hamednourhani/agenttrial-runs) (published runs) |

## Upgrading from 0.x

Version 1 does not read runs made by 0.x: it names them and refuses. Open them with 0.7.x. A 0.x suite must be written again for a blueprint (a migration helper is planned). See the [changelog](https://github.com/hamednourhani/agenttrial/blob/main/CHANGELOG.md).

## Contributing

Start with [CONTRIBUTING.md](https://github.com/hamednourhani/agenttrial/blob/main/CONTRIBUTING.md) and [AGENTS.md](https://github.com/hamednourhani/agenttrial/blob/main/AGENTS.md): setup, the rules every change follows, tests and `scripts/check.sh`. Notable changes are in [CHANGELOG.md](https://github.com/hamednourhani/agenttrial/blob/main/CHANGELOG.md).

## License

MIT. See [LICENSE](https://github.com/hamednourhani/agenttrial/blob/main/LICENSE).
