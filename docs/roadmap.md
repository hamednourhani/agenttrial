# Roadmap

What 1.0 includes and what is open. Informative, not normative. The rule stays: keep the core small, and make things easy through blueprints and docs, not through core options.

## In 1.0

- The flow runner: flows, stages, environments and treatments as YAML; a blind runner; loops with a deciding stage; stalls that resume; token and time brakes; retries; git snapshots; fork.
- Container and host environments; the access matrix shown and confirmed before a run.
- Experiments on disk with a frozen suite and frozen arms; resume by repeating the command.
- The `longitudinal-python` blueprint, and `migrate-suite` to carry a 0.x suite over.
- Skills for users: `suite-design` and `run-experiment`.

## Open

- **More blueprints.** Go, Java and TypeScript suites ran on 0.7 through the `command` adapters. In 1.0 each is a blueprint (a checks image and three stage files); none is shipped yet.
- **Flag layer that fits any flow.** The treatment flags (`--model`, `--context`, ...) assume the blueprint's `agent` and `gate` stage names. Another flow writes its treatment file by hand.
- **Line churn in the report** (computable from the git snapshots).
- **`--mount` instead of `-v`** for paths that contain `:` or `,`; scrubbing of very short secrets and of Windows paths.
- **Other agents** (a command-line coding agent as a stage) and **other environments** (a remote runner), each a stage or an environment, never a core change.
- **A comparison view** over several runs. Reports stay per run, unjudged.

## Non-goals

A hosted service, a database, a public leaderboard, judging results inside the recorder.
