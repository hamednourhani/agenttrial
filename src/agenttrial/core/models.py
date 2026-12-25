"""Canonical frozen dataclasses for schema-validated suite, provenance, and log objects.

Core, adapters, and report generation consume these typed models exclusively
after validation and in-memory upcasting via ``SchemaRegistry``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

from agenttrial.contracts.types import (
    AgentStopReason,
    DiffStats,
    ErrorInfo,
    Failure,
    FailureClass,
    SmokeKind,
    StopReason,
    TaskLimits,
)

NoteKind = Literal[
    "limits_changed",
    "task_resumed",
    "runner_changed",
    "arm_forked",
    "runner_error",
    "free",
]
LoggedSmokeKind = Literal[
    "ok",
    "skipped",
    "boot_syntax",
    "boot_runtime",
    "missing_method",
    "timeout",
    "crash",
]


@dataclass(frozen=True)
class AdapterConfigBlock:
    """Adapter discriminator plus raw adapter-owned configuration mapping."""

    type: str
    config: Mapping[str, Any]


@dataclass(frozen=True)
class SuiteSpec:
    """Canonical language-agnostic, treatment-neutral Suite Pack manifest."""

    schema_version: str
    suite_id: str
    title: str
    standing_brief: str | None
    tasks_dir: str
    tasks_order: Literal["natural"]
    smoke_check: AdapterConfigBlock
    gate: AdapterConfigBlock
    metrics: tuple[AdapterConfigBlock, ...]


@dataclass(frozen=True)
class ScenarioStep:
    """Single black-box request/expectation step inside a ``scenario/v1`` scenario."""

    request: Mapping[str, Any]
    expect_ok: bool
    has_expect_data: bool
    expect_data: Any
    expect_error_code: str | None
    expect_strict_int_fields: tuple[str, ...]
    repeat: int


@dataclass(frozen=True)
class ScenarioSpec:
    """One black-box scenario (fresh system instance per scenario)."""

    name: str
    steps: tuple[ScenarioStep, ...]
    supersedes: tuple[str, ...]
    max_duration_ms: int | None
    run_hook: bool
    hook_args: Mapping[str, Any]


@dataclass(frozen=True)
class ScenarioFileSpec:
    """Parsed ``scenario/v1`` file paired 1:1 with one task prompt."""

    schema_version: str
    task_id: str
    title: str | None
    scenarios: tuple[ScenarioSpec, ...]


@dataclass(frozen=True)
class SuiteProvenance:
    """Frozen suite identity recorded in ``snapshot/provenance.json``."""

    suite_id: str
    suite_schema_version: str
    git_commit: str | None
    git_dirty: bool | None
    sha256: str


@dataclass(frozen=True)
class RunnerProvenance:
    """Runner identity recorded in ``snapshot/provenance.json``."""

    name: str
    version: str
    git_commit: str | None


@dataclass(frozen=True)
class ProvenanceSpec:
    """Canonical ``provenance/v1`` document written last during snapshot creation."""

    schema_version: str
    experiment_id: str
    created_at: str
    suite: SuiteProvenance
    runner: RunnerProvenance


@dataclass(frozen=True)
class FeedbackTruncated:
    """Truncation summary when gate failures exceed the feedback cap."""

    shown: int
    total: int


@dataclass(frozen=True)
class MetricsEntry:
    """Serialized metrics collector outcome stored on ``task_finished``."""

    available: bool
    values: Mapping[str, Any]
    error: str | None


@dataclass(frozen=True)
class TaskStartedEvent:
    """``run-log/v2`` event emitted at the start of each task attempt."""

    schema_version: str
    event: Literal["task_started"]
    experiment_id: str
    arm: str
    run_id: str
    task_id: str
    attempt: int
    timestamp: str
    base_commit: str
    runner_version: str
    runner_git_commit: str | None
    limits: TaskLimits
    request_timeout: float | None = None
    provider_retries: int | None = None


@dataclass(frozen=True)
class IterationFinishedEvent:
    """``run-log/v1`` event emitted after each outer iteration (or infra abort)."""

    schema_version: str
    event: Literal["iteration_finished"]
    experiment_id: str
    arm: str
    run_id: str
    task_id: str
    attempt: int
    iteration: int
    timestamp: str
    agent_stop_reason: AgentStopReason
    provider_retries: int
    backoff_ms: int
    smoke_retries: int
    smoke_passed_final: bool | None
    smoke_kind: LoggedSmokeKind | SmokeKind | None
    smoke_summary: str
    gate_passed: bool | None
    active_passed: int | None
    active_total: int | None
    failed_ids: tuple[str, ...]
    failures: tuple[Failure, ...]
    feedback_truncated: FeedbackTruncated | None
    regression_task_ids: tuple[str, ...]
    failure_class: FailureClass | None
    diff_stats: DiffStats
    input_tokens: int
    cached_tokens: int
    output_tokens: int
    reasoning_tokens: int | None
    served_model: str | None
    cost_usd: float | None
    tool_calls: int
    wall_time_ms: int
    error: ErrorInfo | None
    extensions: Mapping[str, Any]


@dataclass(frozen=True)
class TaskFinishedEvent:
    """``run-log/v1`` event emitted when a task attempt reaches a terminal state."""

    schema_version: str
    event: Literal["task_finished"]
    experiment_id: str
    arm: str
    run_id: str
    task_id: str
    attempt: int
    timestamp: str
    passed: bool
    stop_reason: StopReason
    error: ErrorInfo | None
    iterations_used: int
    regression_task_ids: tuple[str, ...]
    total_input_tokens: int
    total_cached_tokens: int
    total_output_tokens: int
    total_reasoning_tokens: int | None
    total_cost_usd: float | None
    total_wall_time_ms: int
    metrics: Mapping[str, MetricsEntry]


@dataclass(frozen=True)
class ExperimentNoteEvent:
    """``run-log/v1`` event recording lifecycle notes and operator annotations."""

    schema_version: str
    event: Literal["experiment_note"]
    experiment_id: str
    arm: str
    run_id: str
    task_id: str | None
    timestamp: str
    note_kind: NoteKind
    message: str
    details: Mapping[str, Any]


RunLogEvent = (
    TaskStartedEvent
    | IterationFinishedEvent
    | TaskFinishedEvent
    | ExperimentNoteEvent
)


@dataclass(frozen=True)
class ValidationIssue:
    """Single structured issue returned by ``validate_suite``."""

    code: str
    path: str
    message: str


@dataclass(frozen=True)
class SuiteValidationResult:
    """Aggregated outcome of validating a Suite Pack directory."""

    valid: bool
    suite_id: str | None
    task_ids: tuple[str, ...]
    issues: tuple[ValidationIssue, ...]
    suite: SuiteSpec | None
