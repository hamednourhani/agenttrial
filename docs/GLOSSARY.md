# Glossary

This page defines the terms used across the code, schemas, CLI, and docs, such as suite, arm, run, iteration, and attempt. Check it whenever a word in another page is unclear. It is for everyone.

Each concept has exactly one word.

| Term | Exact Definition |
| --- | --- |
| **Suite Pack** | A treatment-neutral directory containing `suite.json`, ordered task prompts, black-box scenarios, optional `standing_brief.md`, and optional `hooks.py`. Contains zero model, agent, or `--context` treatment settings. |
| **Scenario** | One named black-box acceptance test (`{task_id}:{name}`) inside a `scenario/v1` file, executed against a fresh system instance. |
| **Active Set** | The cumulative set of scenarios from `task_01..current_task` minus any scenario IDs retired by a later task's `supersedes` list. |
| **Regression** | A scenario ID belonging to an earlier task (`scenario.task_id != current_task_id`) that fails during an iteration. |
| **Experiment** | One longitudinal comparison identified by a unique `experiment_id` (`--experiment-id` or auto-generated `exp_<unique_id>`). Owns exactly one frozen `snapshot/` shared by all its arms. |
| **Snapshot** | The immutable copy of a Suite Pack's runtime files stored under `<runs_root>/<experiment_id>/snapshot/` at experiment creation, with origin metadata in `snapshot/provenance.json`. |
| **Arm** | A named treatment configuration inside an experiment (e.g., `unguided`, `guided`, `model-x`). Frozen in `treatments/<arm>/treatment.json`. Supports arbitrary N arms. |
| **Run** | One independent replicate execution of an arm, identified by `run_id` (default `run-01`). Supports K replicates per arm; reports list replicates separately without averaging. |
| **Treatment** | The frozen identity of what an arm tests, stored in `treatments/<arm>/treatment.json` (canonical field list: [reference/schemas.md](reference/schemas.md)). Cannot change when resuming an arm. |
| **Limits** | Operational safety caps (`max_iters`, `max_task_tokens`, `auto_smoke_retries`, `step_cap`), plus resumable operational overrides (`max_response_tokens`, `request_timeout`, `provider_retries`). Logged on `task_started.limits` and/or `limits_changed` on resume. |
| **Task** | One ordered blind requirement in a Suite Pack (e.g., `task_01`, `task_02`), executed cumulatively on the workspace left by prior passed tasks. |
| **Session** | The agent's conversation memory. Under the default `cold_per_task` mode, one fresh session starts per `(task_id, attempt)` and continues across iterations within that attempt. |
| **Iteration** | One outer repair cycle within a task (`1..max_iters`): one agent turn, optional smoke-fix turns, and one black-box gate evaluation. |
| **Attempt** | One 1-based execution of a task (`1, 2, ...`). Resuming a stalled or crashed task resets the workspace to `base_commit` and increments `attempt`. |
| **Smoke Check** | A fast, neutral compile/import/boot check (verifying callable `handle`) run after each agent turn inside a fresh subprocess. Advisory only; zero scenarios revealed. |
| **Gate** | The cumulative black-box acceptance evaluator run in a fresh subprocess (`python_subprocess`). Sole pass/fail authority for a task. |
| **Gate Feedback** | The deterministic, capped, path-scrubbed summary of gate failures produced by core's `FeedbackFormatter` and passed back to the agent for the next iteration. |
| **Stall** | A non-passing task outcome caused by exhausting a budget or limit (`max_iters`, `token_cap`, `step_cap`, `context_overflow`). Exits `6`; resumable. |
| **Infra Error** | A provider or transport failure (HTTP 5xx, rate-limit exhaustion, network drop) distinct from a model stall. Exits `7`; resumable. |
| **Fork** | Creating a new arm (in the same experiment or a new experiment) by cloning an existing arm's git workspace at a passed task commit via `--fork-from`, recording `forked_from` (with optional `experiment_id` and `inherited_task_ids`) in the new arm's `treatment.json`. |

This file is the source of truth for terminology; keep code identifiers aligned with these terms.
