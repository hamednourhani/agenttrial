# agenttrial documentation

Pick what you want to do. Every page shows real commands and what they print.

## Get started

| Page | What you get |
| --- | --- |
| [Install](start/install.md) | the command on your machine, and the ready-made blueprints |
| [Quick start](start/quickstart.md) | a whole experiment in five minutes, for free: no model, no key, no Docker |

## How-to guides

One task per page, step by step.

| Page | Use it when you want to |
| --- | --- |
| [Run an experiment](how-to/run-an-experiment.md) | run a real model on a ready-made blueprint |
| [Compare two setups](how-to/compare-setups.md) | test one change (a guide, a model, a setting) against a control |
| [Resume a run](how-to/resume-a-run.md) | continue after a stall, a crash or a partial run |
| [Fork a run](how-to/fork-a-run.md) | start a new run from the code of an earlier one |
| [Read the results](how-to/read-the-results.md) | understand the report and dig into what each stage did |
| [Design a suite](how-to/design-a-suite.md) | write your own tasks and hidden checks, and prove them for free |
| [Make a blueprint](how-to/make-a-blueprint.md) | change the flow: other stages, another language |
| [Use an AI assistant](how-to/use-an-ai-assistant.md) | let an assistant design, run and report for you |

## Reference

Exact facts, each with an example.

| Page | What is in it |
| --- | --- |
| [Commands](reference/cli.md) | every command and flag, exit codes |
| [Files](reference/files.md) | every file kind (suite, blueprint, flow, stage, environment, treatment, result) and its fields |
| [What a run records](reference/observability.md) | every file on disk, how secrets are kept out, every check code |
| [Glossary](GLOSSARY.md) | what each word means here |
| [Schemas](../schemas/README.md) | the YAML schemas behind the file kinds |
| [Starter blueprint](../blueprints/starter/README.md) | the dummy blueprint that ships with the tool |

## Concepts and design

Why it works the way it does. For reviewers, contributors and the curious.

| Page | What is in it |
| --- | --- |
| [How loops work](concepts/loops.md) | how stages repeat, and loops inside loops, with pictures of good and bad cases |
| [Architecture](architecture.md) | the model, the runner, what a stage can see, freezing, resume, threat model, code layout |
| [Scenarios](scenarios.md) | fifteen concrete cases walked through the design |
| [Design decisions (ADRs)](adr/README.md) | the record of every decision; 0013 to 0024 describe version 1 |
| [Proof runs](proof-runs.md) | what was run with real containers and a real model, and how to repeat it |
| [Roadmap](roadmap.md) | what is open, and what is not a goal |
| [Design proposals (RFCs)](design/README.md) | drafts and history behind the decisions |

## For AI assistants

Short playbooks an assistant can follow: [using agenttrial](agents/using-agenttrial.md), [authoring suites](agents/authoring-suites.md), [analyzing runs](agents/analyzing-runs.md). The guided skills are described in [use an AI assistant](how-to/use-an-ai-assistant.md).

## For contributors

[CONTRIBUTING.md](../CONTRIBUTING.md) and [AGENTS.md](../AGENTS.md): setup, the rules every change follows, tests, and `scripts/check.sh`. The [gatekeep skill](../.claude/skills/gatekeep/SKILL.md) is the review before a pull request.
