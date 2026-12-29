# Decisions made without you (to review together)

Each entry: what I chose, why, how to undo. Newest last.

1. **PyYAML added** as the YAML library, behind a strict loader wrapper (duplicate keys, 1.1 booleans and tags rejected). Files: `pyproject.toml`, `tests/allowed_deps.txt`, `uv.lock`. Undo: swap the loader module; one place.
2. **New code lives side by side with the old engine** (`flow/`, `flowio/`, `blueprints/`), and the `agenttrial` script stays the old CLI until the cutover. Why: the compatibility corpus and INV-05 are yours to change. Undo: n/a, the cutover is the decision.
3. **Smoke check is a stage in the loop**, not a separate retry inside an iteration. A failing smoke check is reported to the agent in the next round together with the gate feedback; the gate still runs every round. Differs from 0.7.0, where smoke retries did not consume iterations. Why: keeps the core generic.
4. **All Dockerfiles live in `docker/`** (your request), built with `docker/build.sh`, with the program code as build context from `blueprints/longitudinal-python/programs`. Image tags are local (`agenttrial-stage-agent:dev`); the frozen hash records the image id.
