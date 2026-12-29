# `src/agenttrial/flowio/` rules (adds to the root `AGENTS.md`)

Everything that touches the outside world: YAML files, experiments on disk, containers, locks, the command line.

- It imports the standard library, `agenttrial.flow` and itself. PyYAML is imported only by `yamlio.py` (INV-02).
- Container-engine names stay in `container.py` and the experiment code that resolves images; never in `flow/`.
- Names of the blueprint's stages (`AGENT_STAGE`, `GATE_STAGE`) live only in `blueprint.py`; the treatment flags use them. A second blueprint should not need changes elsewhere.
- Every exit code is documented in `docs/reference/cli.md`; a new command or flag is documented there in the same PR (INV-13).
- Writes that must not be half done (experiment, arm, migrated suite) go through a staging folder and an atomic rename.
