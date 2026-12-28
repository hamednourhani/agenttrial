# agenttrial Documentation

This is the map of the docs. If you are new, read the [project README](../README.md) first, then pick the section that matches what you want to do.

## Start here

- [Run experiments](guides/experiments.md): create, resume after a stall, extend with a new arm, replicate, fork.
- [Write a Suite Pack](guides/suite-authoring.md): the tasks, scenarios, and brief that define an experiment.
- [Glossary](GLOSSARY.md): what arm, run, iteration, attempt, and regression mean here.

## Working with an AI assistant

These pages are also printed by `agenttrial guide using`, `agenttrial guide suites`, and `agenttrial guide analysis`.

- [Using agenttrial](agents/using-agenttrial.md)
- [Authoring suites](agents/authoring-suites.md)
- [Analyzing runs](agents/analyzing-runs.md)
- The guided skills `suite-design` and `run-experiment` live in `.claude/skills/` (see the [README](../README.md#let-an-ai-assistant-guide-you)).

## Reference

- [CLI](reference/cli.md): flags, `--json` shapes, exit codes.
- [Observability](reference/observability.md): console output, logs, `status` states, and what is never hidden.
- [Schemas](reference/schemas.md): JSON Schemas, examples, and path-privacy rules.
- [Contracts](reference/contracts.md): the typed interfaces adapters implement.

## Adapters

- [direct_api](adapters/direct-api.md): the agent that talks to an OpenAI-compatible chat endpoint.
- [local_git](adapters/local-git.md): isolated per-run workspaces.
- [python_callable](adapters/python-callable-smoke.md): the smoke check.
- [python_subprocess](adapters/python-subprocess-gate.md): the black-box gate.
- [command](adapters/command.md): the language-neutral build smoke check and black-box gate (Go, Java, any toolchain).
- [Metrics collectors](adapters/metrics-collectors.md): `baseline_git` and `python_ast`.

## How it works and why

- [Architecture](architecture.md): pipeline, lifecycle, resume and fork, locking, threat model, repository layout.
- [Design decisions (ADRs)](adr/README.md): the accepted decisions, kept as an append-only record.
- [Roadmap](roadmap.md): deferred work and non-goals.
- [Design proposals (RFCs)](design/README.md): drafts under discussion. Not binding until turned into an ADR plus a check.

## For contributors

- [AGENTS.md](../AGENTS.md): toolchain, invariants, and the definition of done.
- [Gatekeep skill](../.claude/skills/gatekeep/SKILL.md): the pre-PR and pre-release review against the invariants.
