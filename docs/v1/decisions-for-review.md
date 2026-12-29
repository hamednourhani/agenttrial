# Decisions made without you (to review together)

Each entry: what I chose, why, how to undo. Newest last.

1. **PyYAML added** as the YAML library, behind a strict loader wrapper (duplicate keys, 1.1 booleans and tags rejected). Files: `pyproject.toml`, `tests/allowed_deps.txt`, `uv.lock`. Undo: swap the loader module; one place.
2. **New code lives side by side with the old engine** (`flow/`, `flowio/`, `blueprints/`), and the `agenttrial` script stays the old CLI until the cutover. Why: the compatibility corpus and INV-05 are yours to change. Undo: n/a, the cutover is the decision.
3. **Smoke check is a stage in the loop**, not a separate retry inside an iteration. A failing smoke check is reported to the agent in the next round together with the gate feedback; the gate still runs every round. Differs from 0.7.0, where smoke retries did not consume iterations. Why: keeps the core generic.
4. **All Dockerfiles live in `docker/`** (your request), built with `docker/build.sh`, with the program code as build context from `blueprints/longitudinal-python/programs`. Image tags are local (`agenttrial-stage-agent:dev`); the frozen hash records the image id.
5. **Migrated suites are copies with new names** (`codebase-decay-b2b-retail-py-v1`, `codebase-decay-b2b-retail-py-compact-v1`, `karvian-facts-v1`) on branch `migrate/v1`; the old folders stay as they are (your request).
6. **Container environment lives in `flowio/`, not in the core**, because it names a container engine (INV-03). The core only has the `Environment` contract plus `host` and `stub`.
7. **`requirements()` now receives (stage, environment) pairs** so a component can check its own environment settings (image, engine). ADR-0017 should be amended with this when you review it.
8. **Skills point to blueprints** (your request): when a user has no flow, the skills propose the blueprint first. Changing skill text is part of M9; I do not add new skills.
9. **Blueprint programs wrap the 0.7.0 adapters** that are installed in the image (agent, smoke, gate, metrics), so behavior is identical by construction. At the cutover those modules move into the blueprint programs folder. Why: parity with the least risk and time. Undo: copy the modules into `programs/`.
10. **Churn metrics come from the runner's git**, not from a git folder in the workspace: the metrics stage reports size and complexity; line churn per task is computed by the report from the snapshot commits.
11. **Final docs review by an Opus agent** (your request): at the end of M9 an Opus subagent reads the whole v1 folder as a new user (clarity, right direction, quick start, advanced options still visible); its findings are applied or listed here.
12. **Stub agent still needs the key variable defined**: the agent stage always declares AGENT_API_KEY; for AGENT=stub the CLI passes a dummy value so $0 runs work. Alternative: let treatments override pass_env (schema change, not done).
11b. **The Opus review also covers the code** (your later message): structure, refactors, code comments, ADR consistency; findings are applied or listed here.
13. **Commit trailers**: 23 commits on `next/v1` carry a `Co-Authored-By` trailer with the model name. You asked for none. They are already pushed, so removing them needs a history rewrite and a force push, which my permissions deny. New commits have no trailer. Fix when you merge: squash-merge with a clean message (the trailer lines are dropped when you edit the message), or run a rewrite yourself.
