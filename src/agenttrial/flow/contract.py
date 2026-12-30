"""The whole contract between the runner and a stage (ADR-0023). Pure data, one reviewed place.

The runner reads only the names listed here. Everything else a stage file, a treatment or a
result holds is stage-owned: the runner hands it to the stage's environment or stores it, and
never looks inside. A name is added here only with a reason, in a reviewed change; tests compare
this list with the schemas, the result check and the source, so the list cannot drift.
"""

from __future__ import annotations

# What the runner reads in a stage file (`spec`), and why.
STAGE_FILE: dict[str, str] = {
    "environment": "picks the component that runs the stage",
    "run": "OPAQUE: handed to the environment, which checks and uses it",
    "timeout_seconds": "the runner's own clock for one attempt",
    "retry": "the runner re-runs an attempt that could not run properly",
    "unenforced": "an explicit, recorded opt-out of an access scope the environment cannot enforce",
    "description": "text for people, never read",
}

# What the runner reads in a blueprint file (`spec`), and why. A suite names its blueprint; the
# blueprint says how the experiment runs. The runner never learns what a need means.
BLUEPRINT_FILE: dict[str, str] = {
    "flow": "which flow file is the default",
    "task_file": "the workspace path where the current task text is placed",
    "needs": "workspace names the suite must supply; only their existence is checked",
    "description": "text for people, never read",
}

# What a treatment may change on a stage the suite already has, and why.
TREATMENT_STAGE: dict[str, str] = {
    "enabled": "the runner skips the stage and records why",
    "run": "OPAQUE: deep-merged over the stage's `run` block",
    "read_add": "access lists are the runner's (the flow grants access)",
    "write_add": "access lists are the runner's (the flow grants access)",
    "results_add": "which earlier results the stage receives",
}

# What the runner reads in a stage's result, and why.
STAGE_RESULT_READ: dict[str, str] = {
    "status": "decides what happens next (pass, fail, error, skipped)",
    "summary": "one line for the record",
}
# Stored verbatim (scrubbed) and never read by the runner.
STAGE_RESULT_OPAQUE: tuple[str, ...] = ("details", "usage")

# How many tries a loop gets when the flow does not say (`max_tries` is optional on a loop).
DEFAULT_MAX_TRIES = 10

# The brakes the flow can set. They watch a clock and count tries; they read no result.
FLOW_LIMITS: dict[str, str] = {
    "task_timeout_seconds": "active time per task",
}

# Variables the runner sets for every stage, whatever it is.
FACTS: dict[str, str] = {
    "AGENTTRIAL_UNIT": "the task (or setup, finish) the stage runs for",
    "AGENTTRIAL_TRY": "the loop try, 0 outside a loop",
    "AGENTTRIAL_ATTEMPT": "the attempt number",
}
# Set by an environment, not by the runner core: where the workspace and results are mounted.
ENVIRONMENT_FACTS: tuple[str, ...] = (
    "AGENTTRIAL_BLUEPRINT",
    "AGENTTRIAL_WORKSPACE",
    "AGENTTRIAL_RESULT_DIR",
    "AGENTTRIAL_RESULTS_",
)
