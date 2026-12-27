"""Core longitudinal experiment orchestration engine.

Implements snapshot-first execution, turn-result state transitions, bounded smoke
retries, resume without re-reading live ``--context``, history-preserving arm
forking, metrics isolation, and no-silent-degradation logging/telemetry.
"""

from __future__ import annotations

import contextvars
import logging
import re
import shutil
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from agenttrial.contracts.defaults import (
    DEFAULT_MAX_RESPONSE_TOKENS,
    DEFAULT_PROVIDER_RETRIES,
    DEFAULT_REQUEST_TIMEOUT_SECONDS,
    DEFAULT_TASK_LIMITS,
    get_package_version,
)
from agenttrial.contracts.protocols import Agent, Metrics, SmokeCheck, Workspace
from agenttrial.contracts.types import (
    AgentRequest,
    AgentResult,
    AgentStopReason,
    DiffStats,
    ErrorInfo,
    ExecutionTelemetry,
    Failure,
    FailureClass,
    ForkOrigin,
    GateResult,
    PricingSnapshot,
    SmokeResult,
    StopReason,
    TaskLimits,
    TreatmentSpec,
)
from agenttrial.core.event_log import EventLogger
from agenttrial.core.feedback import FEEDBACK_FORMATTER_VERSION, FeedbackFormatter
from agenttrial.core.locks import LockHeldError, RunLock, is_lock_held, lock_paths
from agenttrial.core.logging_setup import (
    clear_log_context,
    configure_logging,
    set_log_context,
)
from agenttrial.core.models import (
    AdapterConfigBlock,
    ExperimentNoteEvent,
    ProvenanceSpec,
    RunLogEvent,
    SuiteSpec,
    TaskFinishedEvent,
    TaskStartedEvent,
)
from agenttrial.core.registry import AdapterRegistry
from agenttrial.core.schemas import (
    CURRENT_RUN_LOG_SCHEMA_VERSION,
    SchemaRegistry,
    SchemaValidationError,
)
from agenttrial.core.scrubber import PathScrubber
from agenttrial.core.snapshot import Snapshotter, SuiteResolver
from agenttrial.core.treatment import (
    InvalidContextError,
    copy_stub_script_snapshot,
    load_snapshotted_context_blocks,
    load_treatment,
    snapshot_context_inputs,
    treatment_paths,
    validate_context_inputs,
    write_treatment,
)
from agenttrial.core.validator import natural_sort_key

_FORK_SPEC_RE = re.compile(
    r"^(?:(?P<exp>[a-z0-9][a-z0-9._-]{0,63})/)?"
    r"(?P<arm>[a-z0-9][a-z0-9._-]{0,63})"
    r"(?::(?P<run_id>[a-z0-9][a-z0-9._-]{0,63}))?"
    r"(?:@(?P<task_id>[A-Za-z0-9_-]+))?$"
)


class RunOutcome(StrEnum):
    """Typed engine return value mapped to CLI exit codes in Step 7."""

    PASSED = "passed"
    STALLED = "stalled"
    INFRA_ERROR = "infra_error"


class TreatmentFrozenError(ValueError):
    """Raised when treatment-identity flags are supplied while resuming an existing arm."""


class ForkError(ValueError):
    """Raised when ``--fork-from`` references an invalid or unpassed source target."""


class TaskRangeError(ValueError):
    """Raised when ``--tasks`` specifies an invalid task range or unknown task ID."""


@dataclass(frozen=True)
class TreatmentInput:
    """Treatment parameters supplied only when creating a new arm or forked arm."""

    agent: str
    provider: str | None = None
    base_url: str | None = None
    base_url_label: str | None = None
    base_url_sha256: str | None = None
    api_key_env: str | None = None
    model: str | None = None
    temperature: float | None = 0.0
    max_response_tokens: int = DEFAULT_MAX_RESPONSE_TOKENS
    prompt_template_version: str | None = None
    prompt_sha256: str | None = None
    tool_set_version: str | None = None
    tool_schema_sha256: str | None = None
    stub_script_sha256: str | None = None
    stub_script_path: Path | None = None
    context_paths: tuple[Path, ...] = ()
    pricing: PricingSnapshot | None = None
    metrics_collectors: tuple[str, ...] | None = None
    description: str | None = None
    reasoning_effort: str | None = None


@dataclass(frozen=True)
class RunConfig:
    """Configuration for a single ``ExperimentEngine.run`` invocation."""

    runs_root: Path
    experiment_id: str
    arm: str
    run_id: str = "run-01"
    limits: TaskLimits = DEFAULT_TASK_LIMITS
    max_response_tokens_override: int | None = None
    request_timeout: float = DEFAULT_REQUEST_TIMEOUT_SECONDS
    provider_retries: int = DEFAULT_PROVIDER_RETRIES
    suite_dir: Path | None = None
    require_clean: bool = False
    tasks_spec: str | None = None
    fork_from: str | None = None
    treatment_input: TreatmentInput | None = None
    api_key: str | None = None
    runner_version: str = get_package_version()
    runner_git_commit: str | None = None
    workspace_adapter: str = "local_git"
    console_level: int = logging.INFO
    console_stream: Any = None
    heartbeat_seconds: float = 30.0
    log_http: bool = False


@dataclass(frozen=True)
class RunSummary:
    """Summary returned by ``ExperimentEngine.run``."""

    outcome: RunOutcome
    experiment_id: str
    arm: str
    run_id: str
    tasks_passed: int
    stopped_task_id: str | None
    stop_reason: StopReason | None
    log_path: Path


def _utc_now_iso() -> str:
    return datetime.now(tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def derive_failure_class(
    failures: tuple[Failure, ...],
    current_task_id: str,
) -> FailureClass | None:
    """Derive ``failure_class`` from gate failures (highest precedence first)."""
    if not failures:
        return None
    if any(item.kind == "timeout" for item in failures):
        return "timeout"
    if any(item.kind == "boot_syntax" for item in failures):
        return "boot_syntax"
    if any(item.kind in {"boot_runtime", "crash"} for item in failures):
        return "boot_runtime"
    if any(item.task_id != current_task_id for item in failures):
        return "regression"
    return "semantic"


def _select_task_ids(all_task_ids: tuple[str, ...], tasks_spec: str | None) -> tuple[str, ...]:
    if not tasks_spec:
        return all_task_ids
    if ".." in tasks_spec:
        start_id, end_id = tasks_spec.split("..", 1)
        if start_id not in all_task_ids or end_id not in all_task_ids:
            msg = f"Task range {tasks_spec!r} references unknown task ID"
            raise TaskRangeError(msg)
        start_idx = all_task_ids.index(start_id)
        end_idx = all_task_ids.index(end_id)
        if start_idx > end_idx:
            msg = f"Task range {tasks_spec!r} start is after end"
            raise TaskRangeError(msg)
        return all_task_ids[start_idx : end_idx + 1]
    if tasks_spec not in all_task_ids:
        msg = f"Unknown task ID in --tasks: {tasks_spec!r}"
        raise TaskRangeError(msg)
    return (tasks_spec,)


def _parse_fork_spec(spec: str) -> tuple[str | None, str, str, str | None]:
    match = _FORK_SPEC_RE.match(spec)
    if match is None:
        msg = f"Invalid --fork-from specification: {spec!r}"
        raise ForkError(msg)
    return (
        match.group("exp"),
        match.group("arm"),
        match.group("run_id") or "run-01",
        match.group("task_id"),
    )


_EXTENSION_MAP_MAX_KEYS = 1000
_EXTENSION_OTHER_KEY = "<other>"


def _is_count(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _merge_extension_counters(
    base: Mapping[str, Any], extra: Mapping[str, Any]
) -> dict[str, Any]:
    """Merge one adapter's extension dict: sum integer counts and ``{str: count}`` maps.

    Adapter ``extensions`` entries storing raw ``int`` or ``{str: int}`` values are
    treated as additive counters across turns (non-additive metadata should not use
    raw ints). Merged count maps are capped at ``_EXTENSION_MAP_MAX_KEYS`` normal keys,
    with overflow folded into ``_EXTENSION_OTHER_KEY``. Any other value present in
    both keeps the base value (first turn wins); keys only present in ``extra`` are added.
    """
    merged = dict(base)
    for key, extra_val in extra.items():
        if key not in merged:
            merged[key] = extra_val
            continue
        base_val = merged[key]
        if _is_count(base_val) and _is_count(extra_val):
            merged[key] = base_val + extra_val
        elif isinstance(base_val, dict) and isinstance(extra_val, dict):
            if all(
                isinstance(k, str) and _is_count(c)
                for k, c in (*base_val.items(), *extra_val.items())
            ):
                counts = dict(base_val)
                regular_keys = sum(1 for k in counts if k != _EXTENSION_OTHER_KEY)
                for name, count in extra_val.items():
                    if name in counts:
                        counts[name] = counts[name] + count
                    elif name == _EXTENSION_OTHER_KEY:
                        counts[name] = count
                    elif regular_keys >= _EXTENSION_MAP_MAX_KEYS:
                        counts[_EXTENSION_OTHER_KEY] = (
                            counts.get(_EXTENSION_OTHER_KEY, 0) + count
                        )
                    else:
                        counts[name] = count
                        regular_keys += 1
                merged[key] = counts
    return merged


def _merge_telemetry(base: ExecutionTelemetry, extra: ExecutionTelemetry) -> ExecutionTelemetry:
    reasoning: int | None
    if base.reasoning_tokens is None or extra.reasoning_tokens is None:
        reasoning = None
    else:
        reasoning = base.reasoning_tokens + extra.reasoning_tokens
    cost: float | None
    if base.cost_usd is None or extra.cost_usd is None:
        cost = None
    else:
        cost = base.cost_usd + extra.cost_usd
    extensions = dict(base.extensions)
    for k, v in extra.extensions.items():
        if k in extensions and isinstance(extensions[k], dict) and isinstance(v, dict):
            extensions[k] = _merge_extension_counters(extensions[k], v)
        else:
            extensions[k] = v
    return ExecutionTelemetry(
        input_tokens=base.input_tokens + extra.input_tokens,
        cached_tokens=base.cached_tokens + extra.cached_tokens,
        output_tokens=base.output_tokens + extra.output_tokens,
        reasoning_tokens=reasoning,
        served_model=extra.served_model or base.served_model,
        cost_usd=cost,
        tool_calls=base.tool_calls + extra.tool_calls,
        wall_time_ms=base.wall_time_ms + extra.wall_time_ms,
        provider_retries=base.provider_retries + extra.provider_retries,
        backoff_ms=base.backoff_ms + extra.backoff_ms,
        extensions=extensions,
    )


def _sum_optional_float(values: Sequence[float | None]) -> float | None:
    if not values or any(v is None for v in values):
        return None
    return float(sum(v for v in values if v is not None))


def _sum_optional_int(values: Sequence[int | None]) -> int | None:
    if not values or any(v is None for v in values):
        return None
    return int(sum(v for v in values if v is not None))


def _failure_to_dict(item: Failure) -> dict[str, Any]:
    return {
        "kind": item.kind,
        "task_id": item.task_id,
        "scenario": item.scenario,
        "step_index": item.step_index,
        "expected": item.expected,
        "actual": item.actual,
    }


def _error_to_dict(err: ErrorInfo | None) -> dict[str, Any] | None:
    if err is None:
        return None
    return {
        "kind": err.kind,
        "http_status": err.http_status,
        "message": err.message,
    }


def _snapshot_task_ids(snapshot_dir: Path, suite: SuiteSpec) -> tuple[str, ...]:
    tasks_dir = snapshot_dir / suite.tasks_dir
    stems = [p.stem for p in tasks_dir.glob("*.md") if p.is_file()]
    return tuple(sorted(stems, key=natural_sort_key))


def _limits_diff(old: TaskLimits, new: TaskLimits) -> dict[str, dict[str, int]]:
    diffs: dict[str, dict[str, int]] = {}
    for field_name in ("max_iters", "max_task_tokens", "auto_smoke_retries", "step_cap"):
        old_val = int(getattr(old, field_name))
        new_val = int(getattr(new, field_name))
        if old_val != new_val:
            diffs[field_name] = {"old": old_val, "new": new_val}
    return diffs


def _extract_prev_op_limits(
    events: Sequence[RunLogEvent],
    arm: str,
    run_id: str,
    initial_response_tokens: int,
) -> tuple[int, float | None, int | None]:
    """Return latest recorded ``(max_response_tokens, request_timeout, provider_retries)``."""
    prev_resp = initial_response_tokens
    prev_timeout: float | None = None
    prev_retries: int | None = None
    for event in events:
        if event.arm != arm or event.run_id != run_id:
            continue
        if isinstance(event, TaskStartedEvent):
            if event.request_timeout is not None:
                prev_timeout = event.request_timeout
            if event.provider_retries is not None:
                prev_retries = event.provider_retries
            continue
        if (
            not isinstance(event, ExperimentNoteEvent)
            or event.note_kind != "limits_changed"
        ):
            continue
        resp_diff = event.details.get("max_response_tokens")
        if isinstance(resp_diff, dict):
            new_cap = resp_diff.get("new")
            if isinstance(new_cap, int) and not isinstance(new_cap, bool):
                prev_resp = new_cap
        timeout_diff = event.details.get("request_timeout")
        if isinstance(timeout_diff, dict):
            new_timeout = timeout_diff.get("new")
            if isinstance(new_timeout, (int, float)) and not isinstance(new_timeout, bool):
                prev_timeout = float(new_timeout)
        retries_diff = event.details.get("provider_retries")
        if isinstance(retries_diff, dict):
            new_retries = retries_diff.get("new")
            if isinstance(new_retries, int) and not isinstance(new_retries, bool):
                prev_retries = new_retries
    return prev_resp, prev_timeout, prev_retries


def _compute_resume_limits_diff(
    reference_limits: TaskLimits,
    new_limits: TaskLimits,
    prev_op: tuple[int, float | None, int | None],
    new_op: tuple[int, float, int],
) -> dict[str, dict[str, int | float]]:
    diffs: dict[str, dict[str, int | float]] = {
        k: dict(v) for k, v in _limits_diff(reference_limits, new_limits).items()
    }
    names = ("max_response_tokens", "request_timeout", "provider_retries")
    for name, old_val, new_val in zip(names, prev_op, new_op, strict=True):
        if old_val is not None and old_val != new_val:
            diffs[name] = {"old": old_val, "new": new_val}
    return diffs


def _resolve_metrics_blocks(
    suite: SuiteSpec,
    requested_names: Sequence[str],
) -> tuple[AdapterConfigBlock, ...]:
    suite_by_name = {block.type: block for block in suite.metrics}
    ordered: list[str] = []
    for name in ("baseline_git", *requested_names):
        if name not in ordered:
            ordered.append(name)
    return tuple(
        suite_by_name.get(name, AdapterConfigBlock(type=name, config={}))
        for name in ordered
    )


def _find_fork_source_commit(
    events: Sequence[RunLogEvent],
    source_arm: str,
    source_run_id: str,
    target_task_id: str | None,
    all_task_ids: tuple[str, ...],
    workspace: Workspace,
    source_ws_path: Path,
) -> tuple[str, str, tuple[str, ...]]:
    passed_tasks: list[str] = []
    last_started_base: dict[str, str] = {}
    for event in events:
        if event.arm != source_arm or event.run_id != source_run_id:
            continue
        if isinstance(event, TaskStartedEvent):
            last_started_base[event.task_id] = event.base_commit
        elif isinstance(event, TaskFinishedEvent) and event.passed:
            if event.task_id not in passed_tasks:
                passed_tasks.append(event.task_id)

    if not passed_tasks:
        msg = f"Source arm {source_arm}/{source_run_id} has no passed tasks to fork from"
        raise ForkError(msg)

    chosen_task = target_task_id if target_task_id is not None else passed_tasks[-1]
    if chosen_task not in passed_tasks:
        msg = f"Task {chosen_task!r} has not passed in {source_arm}/{source_run_id}"
        raise ForkError(msg)

    ordered_passed = tuple(sorted(passed_tasks, key=natural_sort_key))
    chosen_idx = all_task_ids.index(chosen_task)
    inherited = tuple(t for t in ordered_passed if all_task_ids.index(t) <= chosen_idx)

    # Prefer the next task's base_commit when available; otherwise use source HEAD.
    next_commit: str | None = None
    for later_task in all_task_ids[chosen_idx + 1 :]:
        if later_task in last_started_base:
            next_commit = last_started_base[later_task]
            break
    commit = next_commit if next_commit is not None else workspace.current_commit(source_ws_path)
    return chosen_task, commit, inherited


class ExperimentEngine:
    """Orchestrate longitudinal A/B/N experiment runs from frozen snapshots."""

    def __init__(
        self,
        adapter_registry: AdapterRegistry,
        schema_registry: SchemaRegistry | None = None,
    ) -> None:
        self._adapters = adapter_registry
        self._schemas = schema_registry if schema_registry is not None else SchemaRegistry()
        self._resolver = SuiteResolver(registry=self._schemas)
        self._snapshotter = Snapshotter(registry=self._schemas)

    def _emit_note(
        self,
        event_logger: EventLogger,
        config: RunConfig,
        *,
        note_kind: str,
        message: str,
        task_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        payload: dict[str, Any] = {
            "schema_version": CURRENT_RUN_LOG_SCHEMA_VERSION,
            "event": "experiment_note",
            "experiment_id": config.experiment_id,
            "arm": config.arm,
            "run_id": config.run_id,
            "task_id": task_id,
            "timestamp": _utc_now_iso(),
            "note_kind": note_kind,
            "message": message,
        }
        if details is not None:
            payload["details"] = details
        event_logger.append(payload)

    def _build_new_treatment(
        self,
        experiment_dir: Path,
        config: RunConfig,
        suite: SuiteSpec,
        fork_origin: ForkOrigin | None,
        scrubber: PathScrubber,
    ) -> TreatmentSpec:
        inp = config.treatment_input
        if inp is None:
            msg = f"Treatment parameters required when creating new arm {config.arm!r}"
            raise ValueError(msg)
        context_blocks, context_skipped = snapshot_context_inputs(
            inp.context_paths,
            experiment_dir,
            config.arm,
        )
        collectors = (
            inp.metrics_collectors
            if inp.metrics_collectors is not None
            else tuple(b.type for b in suite.metrics) or ("baseline_git",)
        )
        if "baseline_git" not in collectors:
            collectors = ("baseline_git", *collectors)
        description: str | None = None
        if inp.description is not None:
            cleaned_desc = inp.description.strip()
            if cleaned_desc:
                description = scrubber.scrub(cleaned_desc)
        spec = TreatmentSpec(
            experiment_id=config.experiment_id,
            arm=config.arm,
            agent=inp.agent,
            provider=inp.provider,
            base_url_label=inp.base_url_label,
            base_url_sha256=inp.base_url_sha256,
            api_key_env=inp.api_key_env,
            model=inp.model,
            temperature=inp.temperature,
            max_response_tokens=inp.max_response_tokens,
            session_mode="cold_per_task",
            prompt_template_version=inp.prompt_template_version,
            prompt_sha256=inp.prompt_sha256,
            tool_set_version=inp.tool_set_version,
            tool_schema_sha256=inp.tool_schema_sha256,
            stub_script_sha256=inp.stub_script_sha256,
            feedback_formatter_version=FEEDBACK_FORMATTER_VERSION,
            context=context_blocks,
            context_skipped=context_skipped,
            pricing=inp.pricing,
            metrics_collectors=collectors,
            forked_from=fork_origin,
            base_url=inp.base_url,
            description=description,
            reasoning_effort=inp.reasoning_effort,
        )
        if inp.agent == "stub" and inp.stub_script_path is not None:
            copy_stub_script_snapshot(inp.stub_script_path, experiment_dir, config.arm)
        write_treatment(experiment_dir, spec, self._schemas)
        return spec

    def _collect_metrics(
        self,
        collectors: Sequence[Metrics],
        names: Sequence[str],
        workspace_path: Path,
        base_commit: str,
        logger: logging.Logger,
    ) -> dict[str, dict[str, Any]]:
        results: dict[str, dict[str, Any]] = {}
        for name, collector in zip(names, collectors, strict=True):
            try:
                res = collector.collect(workspace_path, base_commit, {})
            except Exception as exc:  # noqa: BLE001 - isolate non-gating metrics failures
                logger.warning("metrics collector %s failed: %s", name, exc)
                results[name] = {
                    "available": False,
                    "values": {},
                    "error": str(exc),
                }
                continue
            if not res.available:
                logger.warning("metrics collector %s unavailable: %s", name, res.error or "unknown")
            results[name] = {
                "available": res.available,
                "values": dict(res.values),
                "error": res.error,
            }
        return results

    def _run_smoke_stage(
        self,
        smoke_check: SmokeCheck,
        agent: Agent,
        workspace_path: Path,
        smoke_config: dict[str, Any],
        request_base: AgentRequest,
        max_retries: int,
        logger: logging.Logger,
        *,
        allow_retries: bool,
    ) -> tuple[SmokeResult | None, int, ExecutionTelemetry | None, AgentResult | None]:
        if max_retries == 0:
            return None, 0, None, None

        smoke = smoke_check.check(workspace_path, smoke_config)
        retries_used = 0
        extra_telemetry: ExecutionTelemetry | None = None
        last_agent_result: AgentResult | None = None
        rem_tokens = request_base.remaining_tokens

        while not smoke.passed and allow_retries and retries_used < max_retries:
            if rem_tokens is not None and rem_tokens <= 0:
                logger.warning("smoke retry skipped: remaining token budget exhausted")
                break
            retries_used += 1
            if smoke.kind in {"timeout", "crash"}:
                logger.error(
                    "smoke %s (%s) -> retrying %d/%d",
                    smoke.kind,
                    smoke.summary,
                    retries_used,
                    max_retries,
                )
            else:
                logger.warning(
                    "smoke FAIL (%s) -> retrying %d/%d",
                    smoke.kind,
                    retries_used,
                    max_retries,
                )

            fix_req = AgentRequest(
                task_id=request_base.task_id,
                attempt=request_base.attempt,
                kind="smoke_feedback",
                iteration=request_base.iteration,
                workspace_path=workspace_path,
                prompt=(
                    f"Smoke check failed ({smoke.kind}): {smoke.summary}\n"
                    "Fix the issue so the package imports and initializes cleanly."
                ),
                standing_brief=request_base.standing_brief,
                context_blocks=request_base.context_blocks,
                max_response_tokens=request_base.max_response_tokens,
                remaining_tokens=rem_tokens,
                step_cap=request_base.step_cap,
                session_mode=request_base.session_mode,
            )
            fix_res = agent.run_turn(fix_req)
            last_agent_result = fix_res
            if rem_tokens is not None:
                used = fix_res.telemetry.input_tokens + fix_res.telemetry.output_tokens
                rem_tokens = max(0, rem_tokens - used)
            extra_telemetry = (
                fix_res.telemetry
                if extra_telemetry is None
                else _merge_telemetry(extra_telemetry, fix_res.telemetry)
            )
            if fix_res.stop_reason in {
                "infra_error",
                "token_cap",
                "step_cap",
                "context_overflow",
            }:
                return smoke, retries_used, extra_telemetry, fix_res
            smoke = smoke_check.check(workspace_path, smoke_config)

        if not smoke.passed and smoke.kind in {"timeout", "crash"}:
            logger.error("smoke %s final: %s", smoke.kind, smoke.summary)

        return smoke, retries_used, extra_telemetry, last_agent_result

    def _prepare_arm_and_treatment(
        self,
        experiment_dir: Path,
        config: RunConfig,
        suite: SuiteSpec,
        target_provenance: ProvenanceSpec,
        all_task_ids: tuple[str, ...],
        existing_events: Sequence[RunLogEvent],
        workspace: Workspace,
        workspace_path: Path,
        event_logger: EventLogger,
        scrubber: PathScrubber,
        logger: logging.Logger,
    ) -> TreatmentSpec:
        treatment_path, _ = treatment_paths(experiment_dir, config.arm)
        is_new_arm = not treatment_path.is_file()

        if config.fork_from is not None:
            if not is_new_arm:
                msg = f"Cannot use --fork-from with existing arm {config.arm!r}"
                raise ForkError(msg)
            src_exp, src_arm, src_run_id, src_task = _parse_fork_spec(config.fork_from)
            if src_exp == config.experiment_id:
                src_exp = None
            if src_exp is not None:
                src_exp_dir = config.runs_root / src_exp
                if not src_exp_dir.is_dir():
                    msg = f"Source experiment {src_exp!r} does not exist under runs root"
                    raise ForkError(msg)
                src_prov = self._snapshotter.verify_snapshot(src_exp_dir)
                if src_prov.suite.sha256 != target_provenance.suite.sha256:
                    msg = (
                        f"Cannot fork across incompatible suite snapshots: "
                        f"{src_exp} ({src_prov.suite.sha256[:12]}...) != "
                        f"{config.experiment_id} ({target_provenance.suite.sha256[:12]}...)"
                    )
                    raise ForkError(msg)
                self._schemas.check_experiment_treatments(src_exp_dir)
                src_events = EventLogger(
                    src_exp_dir / "run-log.jsonl",
                    scrubber,
                    self._schemas,
                ).read_events()
                src_label = f"{src_exp}/{src_arm}"
            else:
                src_exp_dir = experiment_dir
                src_events = existing_events
                src_label = src_arm

            src_lock_path, _ = lock_paths(src_exp_dir, src_arm, src_run_id)
            if is_lock_held(src_lock_path):
                msg = f"Cannot fork: source lock held for {src_label}/{src_run_id}"
                logger.error("%s", msg)
                raise LockHeldError(msg)
            src_ws = src_exp_dir / ".workspaces" / src_arm / src_run_id
            if not src_ws.is_dir() or not any(src_ws.iterdir()):
                msg = (
                    f"Source workspace for {src_label}/{src_run_id} does not exist "
                    f"(restore its git bundle into .workspaces/{src_arm}/{src_run_id} first)"
                )
                raise ForkError(msg)
            chosen_task, commit, inherited = _find_fork_source_commit(
                src_events,
                src_arm,
                src_run_id,
                src_task,
                all_task_ids,
                workspace,
                src_ws,
            )
            fork_origin = ForkOrigin(
                arm=src_arm,
                run_id=src_run_id,
                task_id=chosen_task,
                commit=commit,
                inherited_task_ids=inherited,
                experiment_id=src_exp,
            )
            workspace.init_from_commit(src_ws, commit, workspace_path)
            treatment = self._build_new_treatment(
                experiment_dir, config, suite, fork_origin, scrubber
            )
            msg = f"Forked arm {config.arm} from {src_label}/{src_run_id} at {chosen_task}"
            logger.info("%s", msg)
            note_details: dict[str, Any] = {
                "source_arm": src_arm,
                "source_run_id": src_run_id,
                "commit": commit,
                "inherited_task_ids": list(inherited),
            }
            if src_exp is not None:
                note_details["source_experiment_id"] = src_exp
            self._emit_note(
                event_logger,
                config,
                note_kind="arm_forked",
                task_id=chosen_task,
                message=msg,
                details=note_details,
            )
            return treatment

        if is_new_arm:
            treatment = self._build_new_treatment(
                experiment_dir, config, suite, None, scrubber
            )
            workspace.prepare(workspace_path)
            return treatment

        if config.treatment_input is not None:
            msg = (
                f"Treatment is frozen for arm {config.arm!r}; "
                "omit treatment flags on resume"
            )
            raise TreatmentFrozenError(msg)
        treatment = load_treatment(experiment_dir, config.arm, self._schemas)
        if not workspace_path.exists():
            workspace.prepare(workspace_path)
        return treatment

    def run(self, config: RunConfig) -> RunSummary:
        """Create, resume, extend, or fork an experiment arm and return ``RunSummary``."""
        dirty_suite_warning = False
        created_experiment_dir: Path | None = None
        parsed_fork_exp: str | None = None
        if config.fork_from is not None:
            parsed_fork_exp, _, _, _ = _parse_fork_spec(config.fork_from)
            if parsed_fork_exp == config.experiment_id:
                parsed_fork_exp = None

        if config.suite_dir is not None:
            resolved = self._resolver.resolve(
                config.suite_dir,
                require_clean=config.require_clean,
            )
            if config.treatment_input is not None:
                validate_context_inputs(config.treatment_input.context_paths)
            dirty_suite_warning = resolved.git_dirty is True
            experiment_dir = self._snapshotter.create_experiment_dir(
                config.runs_root,
                config.experiment_id,
            )
            created_experiment_dir = experiment_dir
            try:
                target_provenance = self._snapshotter.create_snapshot(
                    resolved,
                    experiment_dir,
                    config.experiment_id,
                    runner_version=config.runner_version,
                    runner_git_commit=config.runner_git_commit,
                )
            except BaseException:
                shutil.rmtree(experiment_dir, ignore_errors=True)
                raise
        elif (
            not (config.runs_root / config.experiment_id).exists()
            and parsed_fork_exp is not None
        ):
            if config.treatment_input is not None:
                validate_context_inputs(config.treatment_input.context_paths)
            src_exp_dir = config.runs_root / parsed_fork_exp
            if not src_exp_dir.is_dir():
                msg = f"Source experiment {parsed_fork_exp!r} does not exist under runs root"
                raise ForkError(msg)
            self._schemas.check_experiment_treatments(src_exp_dir)
            experiment_dir = self._snapshotter.create_experiment_dir(
                config.runs_root,
                config.experiment_id,
            )
            created_experiment_dir = experiment_dir
            try:
                target_provenance = self._snapshotter.clone_snapshot(
                    src_exp_dir,
                    experiment_dir,
                    config.experiment_id,
                    runner_version=config.runner_version,
                    runner_git_commit=config.runner_git_commit,
                )
            except BaseException:
                shutil.rmtree(experiment_dir, ignore_errors=True)
                raise
        else:
            experiment_dir = config.runs_root / config.experiment_id
            target_provenance = self._snapshotter.verify_snapshot(experiment_dir)
            self._schemas.check_experiment_treatments(experiment_dir)
            if config.treatment_input is not None:
                validate_context_inputs(config.treatment_input.context_paths)

        snapshot_dir = experiment_dir / "snapshot"
        suite: SuiteSpec = self._schemas.load_file("suite", snapshot_dir / "suite.json")
        all_task_ids = _snapshot_task_ids(snapshot_dir, suite)
        try:
            selected_task_ids = _select_task_ids(all_task_ids, config.tasks_spec)
        except BaseException:
            if created_experiment_dir is not None:
                shutil.rmtree(created_experiment_dir, ignore_errors=True)
            raise

        if (
            config.max_response_tokens_override is not None
            and config.max_response_tokens_override < 1
        ):
            msg = "max_response_tokens must be >= 1"
            raise ValueError(msg)

        workspace_path = experiment_dir / ".workspaces" / config.arm / config.run_id
        scrubber = PathScrubber(
            workspace_root=workspace_path,
            snapshot_root=snapshot_dir,
            runs_root=config.runs_root,
            secrets=(config.api_key,) if config.api_key else (),
        )

        run_lock = RunLock(experiment_dir, config.arm, config.run_id)
        try:
            run_lock.acquire()
        except LockHeldError as exc:
            logging.getLogger("agenttrial.engine").error(  # noqa: TRY400 - expected lock error
                "lock held for %s/%s: %s",
                config.arm,
                config.run_id,
                exc,
            )
            raise

        set_log_context(
            experiment_id=config.experiment_id,
            arm=config.arm,
            run_id=config.run_id,
        )
        log_handle = configure_logging(
            experiment_dir,
            config.arm,
            config.run_id,
            scrubber,
            console_level=config.console_level,
            stream=config.console_stream,
            log_http=config.log_http,
        )
        logger = log_handle.logger
        event_logger = EventLogger(experiment_dir / "run-log.jsonl", scrubber, self._schemas)
        formatter = FeedbackFormatter(scrubber)

        arm_prepared = False
        try:
            if config.log_http:
                logger.info(
                    "http wire logging enabled (.logs/%s/%s.http.jsonl)",
                    config.arm,
                    config.run_id,
                )
            if dirty_suite_warning:
                logger.warning("source suite git tree is dirty (recorded git_dirty=true)")

            existing_events = event_logger.read_events()
            workspace = self._adapters.create_workspace(config.workspace_adapter)
            treatment = self._prepare_arm_and_treatment(
                experiment_dir,
                config,
                suite,
                target_provenance,
                all_task_ids,
                existing_events,
                workspace,
                workspace_path,
                event_logger,
                scrubber,
                logger,
            )
            arm_prepared = True

            if treatment.context_skipped:
                skipped_labels = ", ".join(s.label for s in treatment.context_skipped)
                logger.warning("skipped --context entries: %s", skipped_labels)
            if treatment.pricing is None and not (
                treatment.agent == "stub" and treatment.model is None
            ):
                logger.warning(
                    "pricing unknown for (%s, %s); reporting cost as n/a",
                    treatment.base_url_label or "-",
                    treatment.model or "-",
                )

            agent = self._adapters.create_agent(treatment.agent, treatment, config.api_key)
            smoke_check = self._adapters.create_smoke_check(suite.smoke_check)
            gate = self._adapters.create_gate(suite.gate)
            metrics_blocks = _resolve_metrics_blocks(suite, treatment.metrics_collectors)
            metrics_names = tuple(block.type for block in metrics_blocks)
            metrics_collectors = tuple(
                self._adapters.create_metrics(block) for block in metrics_blocks
            )

            standing_brief = (
                (snapshot_dir / suite.standing_brief).read_text(encoding="utf-8")
                if suite.standing_brief is not None
                else None
            )
            context_blocks = load_snapshotted_context_blocks(experiment_dir, treatment)

            effective_max_response_tokens = (
                config.max_response_tokens_override
                if config.max_response_tokens_override is not None
                else treatment.max_response_tokens
            )

            passed_tasks: set[str] = set()
            if treatment.forked_from is not None:
                passed_tasks.update(treatment.forked_from.inherited_task_ids)
            last_started_by_task: dict[str, TaskStartedEvent] = {}
            last_started_overall: TaskStartedEvent | None = None
            for event in existing_events:
                if event.arm != config.arm or event.run_id != config.run_id:
                    continue
                if isinstance(event, TaskStartedEvent):
                    last_started_by_task[event.task_id] = event
                    last_started_overall = event
                elif isinstance(event, TaskFinishedEvent) and event.passed:
                    passed_tasks.add(event.task_id)
            prev_op_limits = _extract_prev_op_limits(
                existing_events, config.arm, config.run_id, treatment.max_response_tokens
            )
            new_op_limits = (
                effective_max_response_tokens,
                config.request_timeout,
                config.provider_retries,
            )
            limits_note_emitted = False

            served_model_warned = False
            tasks_passed_count = len(passed_tasks)
            export_dir = experiment_dir / "code" / config.arm / config.run_id
            next_pending = next((t for t in selected_task_ids if t not in passed_tasks), None)
            logger.info(
                "start: %d tasks, %d passed, next %s",
                len(selected_task_ids),
                tasks_passed_count,
                next_pending or "none",
            )

            for task_id in selected_task_ids:
                if task_id in passed_tasks:
                    continue

                prior_start = last_started_by_task.get(task_id)
                reference_limits = (
                    prior_start.limits
                    if prior_start is not None
                    else (last_started_overall.limits if last_started_overall is not None else None)
                )
                if prior_start is not None:
                    attempt = prior_start.attempt + 1
                    base_commit = prior_start.base_commit
                    workspace.reset_to_commit(workspace_path, base_commit)
                    resume_msg = f"Resuming {task_id} at attempt {attempt} from {base_commit[:8]}"
                    logger.info("%s", resume_msg)
                    self._emit_note(
                        event_logger,
                        config,
                        note_kind="task_resumed",
                        task_id=task_id,
                        message=resume_msg,
                        details={"attempt": attempt, "base_commit": base_commit},
                    )
                else:
                    attempt = 1
                    base_commit = workspace.current_commit(workspace_path)

                if not limits_note_emitted and reference_limits is not None:
                    diffs = _compute_resume_limits_diff(
                        reference_limits, config.limits, prev_op_limits, new_op_limits
                    )
                    if diffs:
                        limits_msg = f"Limits changed on resume for {task_id}: {diffs}"
                        logger.info("%s", limits_msg)
                        self._emit_note(
                            event_logger,
                            config,
                            note_kind="limits_changed",
                            task_id=task_id,
                            message=limits_msg,
                            details=diffs,
                        )
                        limits_note_emitted = True

                if prior_start is not None and (
                    prior_start.runner_version != config.runner_version
                    or prior_start.runner_git_commit != config.runner_git_commit
                ):
                    runner_msg = (
                        f"Runner changed on resume: "
                        f"{prior_start.runner_version} -> {config.runner_version}"
                    )
                    logger.info("%s", runner_msg)
                    self._emit_note(
                        event_logger,
                        config,
                        note_kind="runner_changed",
                        task_id=task_id,
                        message=runner_msg,
                        details={
                            "old_version": prior_start.runner_version,
                            "new_version": config.runner_version,
                            "old_git_commit": prior_start.runner_git_commit,
                            "new_git_commit": config.runner_git_commit,
                        },
                    )

                set_log_context(task_id=task_id, attempt=attempt, iteration=None)
                event_logger.append(
                    {
                        "schema_version": CURRENT_RUN_LOG_SCHEMA_VERSION,
                        "event": "task_started",
                        "experiment_id": config.experiment_id,
                        "arm": config.arm,
                        "run_id": config.run_id,
                        "task_id": task_id,
                        "attempt": attempt,
                        "timestamp": _utc_now_iso(),
                        "base_commit": base_commit,
                        "runner_version": config.runner_version,
                        "runner_git_commit": config.runner_git_commit,
                        "limits": {
                            "max_iters": config.limits.max_iters,
                            "max_task_tokens": config.limits.max_task_tokens,
                            "auto_smoke_retries": config.limits.auto_smoke_retries,
                            "step_cap": config.limits.step_cap,
                            "request_timeout": config.request_timeout,
                            "provider_retries": config.provider_retries,
                        },
                    }
                )

                task_prompt = (snapshot_dir / suite.tasks_dir / f"{task_id}.md").read_text(
                    encoding="utf-8"
                )
                next_prompt = task_prompt
                next_kind = "task"
                attempt_tokens = 0
                iter_inputs: list[int] = []
                iter_cached: list[int] = []
                iter_outputs: list[int] = []
                iter_reasoning: list[int | None] = []
                iter_costs: list[float | None] = []
                iter_wall_ms = 0
                iterations_used = 0
                last_regressions: tuple[str, ...] = ()
                final_stop_reason: StopReason = "max_iters"
                final_error: ErrorInfo | None = None

                for iteration in range(1, config.limits.max_iters + 1):
                    iterations_used = iteration
                    set_log_context(iteration=iteration)
                    run_lock.write_state(
                        "agent_turn",
                        task_id=task_id,
                        attempt=attempt,
                        iteration=iteration,
                    )

                    remaining = max(0, config.limits.max_task_tokens - attempt_tokens)
                    req = AgentRequest(
                        task_id=task_id,
                        attempt=attempt,
                        kind="task" if next_kind == "task" else "gate_feedback",
                        iteration=iteration,
                        workspace_path=workspace_path,
                        prompt=next_prompt,
                        standing_brief=standing_brief,
                        context_blocks=context_blocks,
                        max_response_tokens=effective_max_response_tokens,
                        remaining_tokens=remaining,
                        step_cap=config.limits.step_cap,
                        session_mode=treatment.session_mode,
                    )
                    stop_hb = threading.Event()
                    hb_start = time.monotonic()

                    def _heartbeat(
                        _stop: threading.Event = stop_hb,
                        _start: float = hb_start,
                    ) -> None:
                        while not _stop.wait(config.heartbeat_seconds):
                            elapsed = int(time.monotonic() - _start)
                            logger.debug("agent turn %ds elapsed", elapsed)

                    hb_thread: threading.Thread | None = None
                    if config.heartbeat_seconds > 0:
                        hb_ctx = contextvars.copy_context()
                        hb_thread = threading.Thread(
                            target=hb_ctx.run,
                            args=(_heartbeat,),
                            daemon=True,
                        )
                        hb_thread.start()
                    try:
                        agent_res = agent.run_turn(req)
                    finally:
                        stop_hb.set()
                        if hb_thread is not None:
                            hb_thread.join(timeout=1.0)
                    telemetry = agent_res.telemetry
                    agent_stop: AgentStopReason = agent_res.stop_reason
                    turn_error = agent_res.error

                    if telemetry.provider_retries > 0:
                        logger.warning(
                            "provider retried %d time(s) (backoff %dms)",
                            telemetry.provider_retries,
                            telemetry.backoff_ms,
                        )
                    if (
                        not served_model_warned
                        and telemetry.served_model is not None
                        and treatment.model is not None
                        and telemetry.served_model != treatment.model
                    ):
                        served_model_warned = True
                        mismatch_msg = (
                            f"served_model {telemetry.served_model!r} differs from "
                            f"requested model {treatment.model!r}"
                        )
                        logger.warning("%s", mismatch_msg)
                        self._emit_note(
                            event_logger,
                            config,
                            note_kind="free",
                            task_id=task_id,
                            message=mismatch_msg,
                            details={
                                "requested_model": treatment.model,
                                "served_model": telemetry.served_model,
                            },
                        )

                    if agent_stop == "infra_error":
                        logger.error(
                            "provider error %s -> infra_error (exit 7). "
                            "Resume: agenttrial run --experiment-id %s --arm %s",
                            turn_error.message if turn_error else "unknown",
                            config.experiment_id,
                            config.arm,
                        )
                        diff = workspace.diff_stats(workspace_path, base_commit)
                        iter_inputs.append(telemetry.input_tokens)
                        iter_cached.append(telemetry.cached_tokens)
                        iter_outputs.append(telemetry.output_tokens)
                        iter_reasoning.append(telemetry.reasoning_tokens)
                        iter_costs.append(telemetry.cost_usd)
                        iter_wall_ms += telemetry.wall_time_ms
                        event_logger.append(
                            {
                                "schema_version": CURRENT_RUN_LOG_SCHEMA_VERSION,
                                "event": "iteration_finished",
                                "experiment_id": config.experiment_id,
                                "arm": config.arm,
                                "run_id": config.run_id,
                                "task_id": task_id,
                                "attempt": attempt,
                                "iteration": iteration,
                                "timestamp": _utc_now_iso(),
                                "agent_stop_reason": "infra_error",
                                "provider_retries": telemetry.provider_retries,
                                "backoff_ms": telemetry.backoff_ms,
                                "smoke_retries": 0,
                                "smoke_passed_final": None,
                                "smoke_kind": None,
                                "smoke_summary": "",
                                "gate_passed": None,
                                "active_passed": None,
                                "active_total": None,
                                "failed_ids": [],
                                "failures": [],
                                "feedback_truncated": None,
                                "regression_task_ids": [],
                                "failure_class": None,
                                "diff_stats": {
                                    "files_changed": diff.files_changed,
                                    "lines_added": diff.lines_added,
                                    "lines_deleted": diff.lines_deleted,
                                },
                                "input_tokens": telemetry.input_tokens,
                                "cached_tokens": telemetry.cached_tokens,
                                "output_tokens": telemetry.output_tokens,
                                "reasoning_tokens": telemetry.reasoning_tokens,
                                "served_model": telemetry.served_model,
                                "cost_usd": telemetry.cost_usd,
                                "tool_calls": telemetry.tool_calls,
                                "wall_time_ms": telemetry.wall_time_ms,
                                "error": _error_to_dict(turn_error),
                                "extensions": dict(telemetry.extensions),
                            }
                        )
                        final_stop_reason = "infra_error"
                        final_error = turn_error
                        break

                    if agent_stop == "context_overflow":
                        logger.error(
                            "context_overflow (exit 6): %s",
                            turn_error.message if turn_error else "context length exceeded",
                        )

                    # Smoke stage: skipped when auto_smoke_retries == 0; no retries on agent cap.
                    run_lock.write_state(
                        "smoke_check",
                        task_id=task_id,
                        attempt=attempt,
                        iteration=iteration,
                    )
                    smoke, smoke_retries, smoke_extra, smoke_agent_res = self._run_smoke_stage(
                        smoke_check,
                        agent,
                        workspace_path,
                        dict(suite.smoke_check.config),
                        req,
                        config.limits.auto_smoke_retries,
                        logger,
                        allow_retries=(agent_stop == "completed"),
                    )
                    if smoke_extra is not None:
                        telemetry = _merge_telemetry(telemetry, smoke_extra)
                    if (
                        smoke_agent_res is not None
                        and smoke_agent_res.stop_reason
                        in {"token_cap", "step_cap", "context_overflow"}
                    ):
                        agent_stop = smoke_agent_res.stop_reason
                        if smoke_agent_res.error is not None:
                            turn_error = smoke_agent_res.error
                    if smoke_agent_res is not None and smoke_agent_res.stop_reason == "infra_error":
                        agent_stop = "infra_error"
                        turn_error = smoke_agent_res.error
                        logger.error(
                            "provider error during smoke retry %s -> infra_error (exit 7). "
                            "Resume: agenttrial run --experiment-id %s --arm %s",
                            turn_error.message if turn_error else "unknown",
                            config.experiment_id,
                            config.arm,
                        )
                        diff = workspace.diff_stats(workspace_path, base_commit)
                        iter_inputs.append(telemetry.input_tokens)
                        iter_cached.append(telemetry.cached_tokens)
                        iter_outputs.append(telemetry.output_tokens)
                        iter_reasoning.append(telemetry.reasoning_tokens)
                        iter_costs.append(telemetry.cost_usd)
                        iter_wall_ms += telemetry.wall_time_ms
                        event_logger.append(
                            {
                                "schema_version": CURRENT_RUN_LOG_SCHEMA_VERSION,
                                "event": "iteration_finished",
                                "experiment_id": config.experiment_id,
                                "arm": config.arm,
                                "run_id": config.run_id,
                                "task_id": task_id,
                                "attempt": attempt,
                                "iteration": iteration,
                                "timestamp": _utc_now_iso(),
                                "agent_stop_reason": "infra_error",
                                "provider_retries": telemetry.provider_retries,
                                "backoff_ms": telemetry.backoff_ms,
                                "smoke_retries": smoke_retries,
                                "smoke_passed_final": False if smoke else None,
                                "smoke_kind": smoke.kind if smoke else None,
                                "smoke_summary": smoke.summary if smoke else "",
                                "gate_passed": None,
                                "active_passed": None,
                                "active_total": None,
                                "failed_ids": [],
                                "failures": [],
                                "feedback_truncated": None,
                                "regression_task_ids": [],
                                "failure_class": None,
                                "diff_stats": {
                                    "files_changed": diff.files_changed,
                                    "lines_added": diff.lines_added,
                                    "lines_deleted": diff.lines_deleted,
                                },
                                "input_tokens": telemetry.input_tokens,
                                "cached_tokens": telemetry.cached_tokens,
                                "output_tokens": telemetry.output_tokens,
                                "reasoning_tokens": telemetry.reasoning_tokens,
                                "served_model": telemetry.served_model,
                                "cost_usd": telemetry.cost_usd,
                                "tool_calls": telemetry.tool_calls,
                                "wall_time_ms": telemetry.wall_time_ms,
                                "error": _error_to_dict(turn_error),
                                "extensions": dict(telemetry.extensions),
                            }
                        )
                        final_stop_reason = "infra_error"
                        final_error = turn_error
                        break

                    # Gate stage always runs (even on partial work or failing smoke).
                    run_lock.write_state(
                        "gate",
                        task_id=task_id,
                        attempt=attempt,
                        iteration=iteration,
                    )
                    gate_res: GateResult = gate.evaluate(
                        snapshot_dir,
                        workspace_path,
                        task_id,
                        dict(suite.gate.config),
                    )
                    infra_gate_kinds = sorted(
                        {f.kind for f in gate_res.failures if f.kind in {"timeout", "crash"}}
                    )
                    if infra_gate_kinds:
                        logger.error(
                            "gate %s failure(s) detected on %s",
                            ", ".join(infra_gate_kinds),
                            task_id,
                        )

                    formatted_text, capped_failures, truncated = formatter.format_failures(
                        gate_res.failures
                    )
                    if truncated is not None:
                        logger.info(
                            "gate feedback truncated: showing %d of %d failures",
                            truncated.shown,
                            truncated.total,
                        )

                    regression_ids = tuple(
                        sorted(
                            {f.task_id for f in gate_res.failures if f.task_id != task_id},
                            key=natural_sort_key,
                        )
                    )
                    last_regressions = regression_ids
                    failure_class = derive_failure_class(gate_res.failures, task_id)
                    diff: DiffStats = workspace.diff_stats(workspace_path, base_commit)

                    iter_inputs.append(telemetry.input_tokens)
                    iter_cached.append(telemetry.cached_tokens)
                    iter_outputs.append(telemetry.output_tokens)
                    iter_reasoning.append(telemetry.reasoning_tokens)
                    iter_costs.append(telemetry.cost_usd)
                    iter_wall_ms += telemetry.wall_time_ms
                    attempt_tokens += telemetry.input_tokens + telemetry.output_tokens

                    smoke_kind = "skipped" if smoke is None else smoke.kind
                    smoke_passed_final = None if smoke is None else smoke.passed
                    smoke_summary = "" if smoke is None else scrubber.scrub(smoke.summary)

                    trunc_dict: dict[str, int] | None = (
                        None
                        if truncated is None
                        else {"shown": truncated.shown, "total": truncated.total}
                    )
                    event_logger.append(
                        {
                            "schema_version": CURRENT_RUN_LOG_SCHEMA_VERSION,
                            "event": "iteration_finished",
                            "experiment_id": config.experiment_id,
                            "arm": config.arm,
                            "run_id": config.run_id,
                            "task_id": task_id,
                            "attempt": attempt,
                            "iteration": iteration,
                            "timestamp": _utc_now_iso(),
                            "agent_stop_reason": agent_stop,
                            "provider_retries": telemetry.provider_retries,
                            "backoff_ms": telemetry.backoff_ms,
                            "smoke_retries": smoke_retries,
                            "smoke_passed_final": smoke_passed_final,
                            "smoke_kind": smoke_kind,
                            "smoke_summary": smoke_summary,
                            "gate_passed": gate_res.passed,
                            "active_passed": gate_res.active_passed,
                            "active_total": gate_res.active_total,
                            "failed_ids": list(gate_res.failed_ids[:15]),
                            "failures": [_failure_to_dict(f) for f in capped_failures],
                            "feedback_truncated": trunc_dict,
                            "regression_task_ids": list(regression_ids),
                            "failure_class": failure_class,
                            "diff_stats": {
                                "files_changed": diff.files_changed,
                                "lines_added": diff.lines_added,
                                "lines_deleted": diff.lines_deleted,
                            },
                            "input_tokens": telemetry.input_tokens,
                            "cached_tokens": telemetry.cached_tokens,
                            "output_tokens": telemetry.output_tokens,
                            "reasoning_tokens": telemetry.reasoning_tokens,
                            "served_model": telemetry.served_model,
                            "cost_usd": telemetry.cost_usd,
                            "tool_calls": telemetry.tool_calls,
                            "wall_time_ms": telemetry.wall_time_ms,
                            "error": _error_to_dict(turn_error),
                            "extensions": dict(telemetry.extensions),
                        }
                    )

                    if gate_res.passed:
                        cost_str = (
                            f"${sum(c for c in iter_costs if c is not None):.4f}"
                            if iter_costs and all(c is not None for c in iter_costs)
                            else "n/a"
                        )
                        iter_label = "iter" if iteration == 1 else "iters"
                        logger.info(
                            "gate PASS %d/%d (%d %s, %s, %.1fs)",
                            gate_res.active_passed,
                            gate_res.active_total,
                            iteration,
                            iter_label,
                            cost_str,
                            iter_wall_ms / 1000.0,
                        )
                        final_stop_reason = "passed"
                        final_error = None
                        break

                    if (
                        agent_stop == "step_cap"
                        or agent_stop == "token_cap"
                        or agent_stop == "context_overflow"
                    ):
                        final_stop_reason = agent_stop
                        final_error = turn_error
                        break

                    if attempt_tokens >= config.limits.max_task_tokens:
                        final_stop_reason = "token_cap"
                        final_error = None
                        break

                    if iteration < config.limits.max_iters:
                        logger.info(
                            "gate FAIL %d/%d, class=%s -> retrying iter %d/%d",
                            gate_res.active_passed,
                            gate_res.active_total,
                            failure_class or "-",
                            iteration + 1,
                            config.limits.max_iters,
                        )
                    else:
                        logger.info(
                            "gate FAIL %d/%d, class=%s -> max_iters (%d) reached",
                            gate_res.active_passed,
                            gate_res.active_total,
                            failure_class or "-",
                            config.limits.max_iters,
                        )
                    next_prompt = formatted_text
                    next_kind = "gate_feedback"

                passed = final_stop_reason == "passed"
                if passed:
                    workspace.commit_task(workspace_path, task_id)
                    passed_tasks.add(task_id)
                    tasks_passed_count = len(passed_tasks)

                run_lock.write_state(
                    "metrics",
                    task_id=task_id,
                    attempt=attempt,
                    iteration=iterations_used,
                )
                metrics_payload = self._collect_metrics(
                    metrics_collectors,
                    metrics_names,
                    workspace_path,
                    base_commit,
                    logger,
                )
                workspace.export_clean(workspace_path, export_dir)

                event_logger.append(
                    {
                        "schema_version": CURRENT_RUN_LOG_SCHEMA_VERSION,
                        "event": "task_finished",
                        "experiment_id": config.experiment_id,
                        "arm": config.arm,
                        "run_id": config.run_id,
                        "task_id": task_id,
                        "attempt": attempt,
                        "timestamp": _utc_now_iso(),
                        "passed": passed,
                        "stop_reason": final_stop_reason,
                        "error": _error_to_dict(final_error),
                        "iterations_used": max(1, iterations_used),
                        "regression_task_ids": list(last_regressions),
                        "total_input_tokens": sum(iter_inputs),
                        "total_cached_tokens": sum(iter_cached),
                        "total_output_tokens": sum(iter_outputs),
                        "total_reasoning_tokens": _sum_optional_int(iter_reasoning),
                        "total_cost_usd": _sum_optional_float(iter_costs),
                        "total_wall_time_ms": iter_wall_ms,
                        "metrics": metrics_payload,
                    }
                )

                if not passed:
                    outcome = (
                        RunOutcome.INFRA_ERROR
                        if final_stop_reason == "infra_error"
                        else RunOutcome.STALLED
                    )
                    run_lock.write_state(
                        outcome.value,
                        task_id=task_id,
                        attempt=attempt,
                        iteration=iterations_used,
                    )
                    return RunSummary(
                        outcome=outcome,
                        experiment_id=config.experiment_id,
                        arm=config.arm,
                        run_id=config.run_id,
                        tasks_passed=tasks_passed_count,
                        stopped_task_id=task_id,
                        stop_reason=final_stop_reason,
                        log_path=log_handle.log_path,
                    )

            run_lock.write_state("passed", task_id=None, attempt=None, iteration=None)
            return RunSummary(
                outcome=RunOutcome.PASSED,
                experiment_id=config.experiment_id,
                arm=config.arm,
                run_id=config.run_id,
                tasks_passed=tasks_passed_count,
                stopped_task_id=None,
                stop_reason="passed",
                log_path=log_handle.log_path,
            )
        except (
            TreatmentFrozenError,
            ForkError,
            TaskRangeError,
            LockHeldError,
            InvalidContextError,
            SchemaValidationError,
        ) as exc:
            logger.error("%s", exc)  # noqa: TRY400 - expected user error, no traceback
            raise
        except Exception as exc:  # noqa: BLE001 - record runner_error note then re-raise
            logger.exception("internal runner error (see %s)", log_handle.log_path)
            self._emit_note(
                event_logger,
                config,
                note_kind="runner_error",
                message=f"{type(exc).__name__}: {exc}",
            )
            run_lock.write_state("error", task_id=None, attempt=None, iteration=None)
            raise
        finally:
            run_lock.release()
            clear_log_context()
            log_handle.close()
            if created_experiment_dir is not None and not arm_prepared:
                shutil.rmtree(created_experiment_dir, ignore_errors=True)
