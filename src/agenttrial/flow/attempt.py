"""One attempt of one stage: read what it produced and turn it into a recorded result."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from agenttrial.flow.environment import Outcome

RUNTIME_CHECKS: dict[str, str] = {
    "RT_INPUT_MISSING": "a declared input that does not exist stops the stage from running (error)",
    "RT_RESULT_MISSING": "a stage that wrote no result.json is recorded as error",
    "RT_RESULT_INVALID": "a result.json that breaks the result contract is recorded as error",
    "RT_TIMEOUT": "a stage over its time limit is an infrastructure error, never a task failure",
    "RT_CRASH": "a stage that crashed is an infrastructure error, never a task failure",
    "RT_SCRUB": "every output is scrubbed and findings are recorded without values",
    "RT_SKIPPED": "a stage that is turned off or not reached is recorded as skipped with a reason",
    "RT_BRAKE_TASK_TIMEOUT": "a task over its active-time limit stops, reason noted (not a fail)",
    "RT_BRAKE_TOKEN_CAP": "a task over its token limit stops, reason noted (not a fail)",
    "RT_LOOP_STALLED": "a loop that used all its rounds without a pass stops the run (resumable)",
    "RT_LOOP_STAGE_ERROR": "a stage error inside a loop stops the run (resumable, not a fail)",
    "RT_ATTEMPTS_EXHAUSTED": "an interrupted attempt still counts, so nothing is retried forever",
    "RT_FROZEN_MISMATCH": "a resume with a different frozen hash is refused",
    "RT_NOT_CONFIRMED": "a run does not start until the access plan is confirmed",
}

_STATUSES = ("pass", "fail", "error", "skipped")
_USAGE = ("tokens_in", "tokens_out", "cost", "steps")


def runner_result(status: str, check: str, summary: str) -> dict[str, Any]:
    """A result the runner makes itself (the stage produced none)."""
    return {"status": status, "summary": summary, "details": {"check": check}}


def validate_result(obj: Any) -> str | None:
    """None when the object matches the stage-result contract, else why not."""
    if not isinstance(obj, dict):
        return "result.json must be an object"
    extra = set(obj) - {"status", "summary", "details", "usage"}
    if extra:
        return f"unknown fields {sorted(extra)}"
    if obj.get("status") not in _STATUSES:
        return f"status must be one of {list(_STATUSES)}"
    if not isinstance(obj.get("summary"), str) or len(obj["summary"]) > 2000:
        return "summary must be text of at most 2000 characters"
    if "details" in obj and not isinstance(obj["details"], dict):
        return "details must be an object"
    usage = obj.get("usage", {})
    if not isinstance(usage, dict) or set(usage) - set(_USAGE):
        return f"usage may only hold {list(_USAGE)}"
    for key, val in usage.items():
        if (
            isinstance(val, bool)
            or not isinstance(val, int | float)
            or val < 0
            or not math.isfinite(val)
        ):
            return f"usage.{key} must be a number >= 0"
    return None


def interpret(
    outcome: Outcome, result_dir: Path, seconds: float | None
) -> tuple[dict[str, Any], str | None]:
    """The result to record and the cause that decides a retry ('timeout', 'error' or None)."""
    if outcome.kind == "timeout":
        limit = f" after {seconds:g}s" if seconds else ""
        return runner_result("error", "RT_TIMEOUT", f"the stage timed out{limit}"), "timeout"
    if outcome.kind == "crashed":
        return runner_result(
            "error", "RT_CRASH", f"the stage crashed: {outcome.log[:300]}"
        ), "error"
    path = result_dir / "result.json"
    if not path.is_file():
        return runner_result(
            "error", "RT_RESULT_MISSING", "the stage wrote no result.json"
        ), "error"
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return runner_result(
            "error", "RT_RESULT_INVALID", f"result.json is not valid JSON: {exc}"
        ), "error"
    why = validate_result(obj)
    if why is not None:
        return runner_result(
            "error", "RT_RESULT_INVALID", f"result.json does not match the contract: {why}"
        ), "error"
    return obj, ("error" if obj["status"] == "error" else None)
