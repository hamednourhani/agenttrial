# agenttrial Documentation

This is the map of the docs. If you are new, read the [project README](../README.md) first, then pick what you want to do.

## Start here

- [Quick start](guides/quickstart.md): a free run in about ten minutes, then a run with a model.
- [Running experiments](guides/experiments.md): compare arms, replicate, resume after a stall, fork, read results.
- [Writing a suite](guides/suite-authoring.md): tasks, hidden checks and the brief that define an experiment.
- [Loops](guides/loops.md): how stages repeat, and how loops inside loops go back on a fail, with diagrams.
- [Glossary](GLOSSARY.md): what flow, stage, arm, run, try, stall and attempt mean here.

## Working with an AI assistant

- [Using agenttrial](agents/using-agenttrial.md) · [Authoring suites](agents/authoring-suites.md) · [Analyzing runs](agents/analyzing-runs.md): short playbooks.
- The guided skills `suite-design`, `blueprint-design` and `run-experiment` live in `.claude/skills/` (see the [README](../README.md#let-an-ai-assistant-guide-you)). With no flow of your own, `blueprint-design` picks a blueprint for you.

## Reference

- [CLI](reference/cli.md): commands, flags, `--json`, exit codes, what lands on disk.
- [What a run records, and check codes](reference/observability.md): files, scrubbing, every check code.
- [Schemas](../schemas/README.md): the YAML kinds (suite, flow, stage, environment, treatment, state), with examples.
- [The starter blueprint](../blueprints/starter/README.md) (a dummy that ships with the tool). Real blueprints are in the `agenttrial-blueprints` repository.

## How it works and why

- [Architecture](architecture.md): the model, the runner, access, experiments, resume, threat model, layout.
- [Scenarios](scenarios.md): fifteen concrete cases walked through the design.
- [Design decisions (ADRs)](adr/README.md): the decision record. 0013 to 0024 describe the 1.0 design.
- [Proof runs](proof-runs.md): what was run with real containers and a real model, and how to repeat it.
- [Roadmap](roadmap.md): what is open and what is not a goal.
- [Design proposals (RFCs)](design/README.md): the design record of the flow runner, and earlier proposals kept as history.

## For contributors

- [AGENTS.md](../AGENTS.md): toolchain, invariants, and the definition of done.
- [Gatekeep skill](../.claude/skills/gatekeep/SKILL.md): the pre-PR and pre-release review against the invariants.
