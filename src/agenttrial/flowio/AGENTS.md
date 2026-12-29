# `src/agenttrial/flowio/` rules (adds to the root `AGENTS.md`)

Everything that touches the outside world: YAML files, experiments on disk, containers, locks, the command line.

- It imports the standard library, `agenttrial.flow` and itself. PyYAML is imported only by `yamlio.py` (INV-02).
- Container-engine names stay in `container.py` and the experiment code that resolves images; never in `flow/`.
- No stage names and no stage purposes anywhere in this folder (ADR-0023). Arms come from treatment folders, secrets from a stage's `pass_env`, the report from `record.jsonl`. A new flag that changes a stage is refused; write it in the treatment or the stage file.
- Every exit code is documented in `docs/reference/cli.md`; a new command or flag is documented there in the same PR (INV-13).
- Writes that must not be half done (experiment, arm) go through a staging folder and an atomic rename.
