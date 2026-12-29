# Roadmap

What 1.0 includes and what is open. Informative, not normative. The rule stays: keep the core small, and make things easy through blueprints and docs, not through core options.

## In 1.0

- The flow runner: flows, stages, environments and treatments as YAML; a blind runner; loops, also inside each other, that go back on a fail; stalls that resume; a time limit per task (a token budget belongs to the stage that spends, such as the agent stage); retries; git snapshots; fork.
- Container and host environments; the access matrix shown and confirmed before a run.
- Experiments on disk with a frozen suite and frozen arms; resume by repeating the command.
- Blueprints in their own repository (`agenttrial-blueprints`), a dummy starter in the tool, suites that only name a blueprint, and `build` before `run`. A helper to carry a 0.x suite over is planned.
- A runner that is blind to stages: arms are treatment folders, no stage flags ([ADR-0023](adr/0023-the-runner-is-blind-to-stages.md)).
- Blueprints for TypeScript, Go and Java (Gradle) with minimal example suites, each proven in real containers with the stub and with a real model.
- Skills for users: `suite-design`, `blueprint-design` and `run-experiment`.

## Open

- **Line churn in the report** (computable from the git snapshots).
- **Windows paths** in the scrubber (a known limit: it targets Unix paths).
- **Other agents** (a command-line coding agent as a stage) and **other environments** (a remote runner), each a stage or an environment, never a core change.
- **A comparison view** over several runs. Reports stay per run, unjudged.

## Non-goals

A hosted service, a database, a public leaderboard, judging results inside the recorder.
