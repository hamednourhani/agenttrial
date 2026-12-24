# Glossary

> **Status:** Normative
> **Read this when:** Checking exact terminology used across code, schemas, CLI, and docs.
> **Source of truth:** This file (keep code identifiers aligned with these terms).

One word per concept:

| Term | Exact Definition |
| --- | --- |
| **Suite Pack** | A treatment-neutral directory containing `suite.json`, ordered task prompts, black-box scenarios, optional `standing_brief.md`, and optional `hooks.py`. Contains zero model, agent, or `--context` treatment settings. |
| **Experiment** | One longitudinal comparison identified by a unique `experiment_id` (`--experiment-id` or auto-generated `exp_<unique_id>`). Owns exactly one frozen `snapshot/` shared by all its arms. |
| **Snapshot** | The immutable copy of a Suite Pack's runtime files stored under `<runs_root>/<experiment_id>/snapshot/` at experiment creation, with origin metadata in `snapshot/provenance.json`. |
| **Arm** | A named treatment configuration inside an experiment (e.g., `unguided`, `guided`, `model-x`). Frozen in `treatments/<arm>.json`. An experiment supports arbitrary N arms. |
| **Run** | One independent replicate execution of an arm, identified by `run_id` (default `run-01`). Supports K replicates per arm; reports list replicates separately without averaging. |
| **Treatment** | The frozen identity of what an arm tests: agent adapter, model, provider, temperature, `session_mode`, prompt/tool/formatter versions, context hashes, pricing snapshot, and metrics collectors. Cannot change when resuming an arm. |
| **Limits** | Operational safety caps (`max_iters`, `max_task_tokens`, `auto_smoke_retries`, `step_cap`). Logged on every `task_started.limits` and changeable on resume (which automatically records a `limits_changed` note). |
| **Task** | One ordered blind requirement in a Suite Pack (e.g., `task_01`, `task_02`), executed cumulatively on the workspace left by prior passed tasks. |
| **Iteration** | One outer repair cycle within a task (`1..max_iters`): one agent turn, up to `auto_smoke_retries` smoke-fix turns, and one black-box gate evaluation. |
| **Attempt** | One 1-based execution of a task (`1, 2, ...`). Resuming a stalled or crashed task resets the workspace to `base_commit` and increments `attempt`. |
| **Smoke Check** | A fast, neutral compile/import/boot check run automatically after each agent turn inside a fresh subprocess. Advisory only; zero scenarios revealed. |
| **Gate** | The cumulative black-box acceptance evaluator run in a fresh subprocess (`python_subprocess`). Sole pass/fail authority for a task. |
| **Fork** | Creating a new arm starting from an existing arm's passed-task git commit via `--fork-from`, recording `forked_from` in the new arm's treatment file. |
