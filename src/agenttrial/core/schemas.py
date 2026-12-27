"""Versioned JSON Schema registry and in-memory upcaster chain.

Every external input and persisted JSON/JSONL record is validated against
``schemas/<kind>/v<N>.schema.json``, upcast along ``vN -> vN+1 -> ... -> latest``,
and parsed into a canonical frozen dataclass.
"""

from __future__ import annotations

import copy
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

from jsonschema import Draft202012Validator

from agenttrial.contracts.types import (
    AgentStopReason,
    ContextBlock,
    ContextSkipped,
    DiffStats,
    ErrorInfo,
    Failure,
    FailureClass,
    FailureKind,
    ForkOrigin,
    PricingSnapshot,
    SessionMode,
    StopReason,
    TaskLimits,
    TreatmentSpec,
)
from agenttrial.core.models import (
    AdapterConfigBlock,
    ExperimentNoteEvent,
    FeedbackTruncated,
    IterationFinishedEvent,
    LoggedSmokeKind,
    MetricsEntry,
    NoteKind,
    ProvenanceSpec,
    RunLogEvent,
    RunnerProvenance,
    ScenarioFileSpec,
    ScenarioSpec,
    ScenarioStep,
    SuiteProvenance,
    SuiteSpec,
    TaskFinishedEvent,
    TaskStartedEvent,
)

UpcasterFn = Callable[[dict[str, Any]], dict[str, Any]]
ParserFn = Callable[[dict[str, Any]], Any]

_VERSION_FILE_RE = re.compile(r"^v(\d+)\.schema\.json$")
_REPO_SCHEMAS_DIR = Path(__file__).resolve().parents[3] / "schemas"
_PACKAGED_SCHEMAS_DIR = Path(__file__).resolve().parents[1] / "_resources" / "schemas"
_DEFAULT_SCHEMAS_DIR = (
    _REPO_SCHEMAS_DIR if _REPO_SCHEMAS_DIR.is_dir() else _PACKAGED_SCHEMAS_DIR
)


CURRENT_TREATMENT_SCHEMA_VERSION = "4"
CURRENT_RUN_LOG_SCHEMA_VERSION = "2"


class SchemaValidationError(ValueError):
    """Raised when a payload fails schema version lookup or Draft 2020-12 validation."""

    def __init__(self, kind: str, version: str | None, errors: tuple[str, ...]) -> None:
        self.kind = kind
        self.version = version
        self.errors = errors
        joined = "; ".join(errors)
        super().__init__(f"{kind} (v{version or '?'}) schema validation failed: {joined}")


class UnsupportedSchemaVersionError(SchemaValidationError):
    """Raised when a payload declares a ``schema_version`` not supported by this runner."""

    def __init__(
        self,
        kind: str,
        version: str,
        *,
        latest_supported: str,
        upgrade_required: bool,
    ) -> None:
        self.latest_supported = latest_supported
        self.upgrade_required = upgrade_required
        if upgrade_required:
            detail = (
                f"unsupported schema_version {version!r} for {kind}: newer than "
                f"latest supported ({latest_supported!r}); upgrade agenttrial to continue"
            )
        else:
            detail = f"unsupported schema_version {version!r} for {kind}"
        super().__init__(kind, version, (detail,))


def _parse_adapter_block(raw: dict[str, Any]) -> AdapterConfigBlock:
    config = {k: v for k, v in raw.items() if k != "type"}
    return AdapterConfigBlock(type=str(raw["type"]), config=config)


def _parse_suite(data: dict[str, Any]) -> SuiteSpec:
    tasks = data["tasks"]
    metrics_raw = data.get("metrics", [])
    return SuiteSpec(
        schema_version=data["schema_version"],
        suite_id=data["suite_id"],
        title=data["title"],
        standing_brief=data.get("standing_brief"),
        tasks_dir=tasks["dir"],
        tasks_order=tasks["order"],
        smoke_check=_parse_adapter_block(data["smoke_check"]),
        gate=_parse_adapter_block(data["gate"]),
        metrics=tuple(_parse_adapter_block(entry) for entry in metrics_raw),
    )


def _parse_scenario_file(data: dict[str, Any]) -> ScenarioFileSpec:
    scenarios: list[ScenarioSpec] = []
    for raw_sc in data["scenarios"]:
        steps = tuple(
            ScenarioStep(
                request=dict(step["request"]),
                expect_ok=bool(step["expect_ok"]),
                has_expect_data="expect_data" in step,
                expect_data=step.get("expect_data"),
                expect_error_code=step.get("expect_error_code"),
                expect_strict_int_fields=tuple(step.get("expect_strict_int_fields", ())),
                repeat=int(step.get("repeat", 1)),
            )
            for step in raw_sc["steps"]
        )
        scenarios.append(
            ScenarioSpec(
                name=raw_sc["name"],
                steps=steps,
                supersedes=tuple(raw_sc.get("supersedes", ())),
                max_duration_ms=raw_sc.get("max_duration_ms"),
                run_hook=bool(raw_sc.get("run_hook", False)),
                hook_args=dict(raw_sc.get("hook_args", {})),
            )
        )
    return ScenarioFileSpec(
        schema_version=data["schema_version"],
        task_id=data["task_id"],
        title=data.get("title"),
        scenarios=tuple(scenarios),
    )


def _parse_provenance(data: dict[str, Any]) -> ProvenanceSpec:
    suite = data["suite"]
    runner = data["runner"]
    return ProvenanceSpec(
        schema_version=data["schema_version"],
        experiment_id=data["experiment_id"],
        created_at=data["created_at"],
        suite=SuiteProvenance(
            suite_id=suite["suite_id"],
            suite_schema_version=suite["suite_schema_version"],
            git_commit=suite["git_commit"],
            git_dirty=suite["git_dirty"],
            sha256=suite["sha256"],
        ),
        runner=RunnerProvenance(
            name=runner["name"],
            version=runner["version"],
            git_commit=runner["git_commit"],
        ),
    )


def _parse_treatment(data: dict[str, Any]) -> TreatmentSpec:
    pricing_raw = data["pricing"]
    pricing = (
        None
        if pricing_raw is None
        else PricingSnapshot(
            version=pricing_raw["version"],
            host=pricing_raw["host"],
            model=pricing_raw["model"],
            input_uncached_per_1m=float(pricing_raw["input_uncached_per_1m"]),
            input_cached_per_1m=float(pricing_raw["input_cached_per_1m"]),
            output_per_1m=float(pricing_raw["output_per_1m"]),
        )
    )
    fork_raw = data["forked_from"]
    forked_from = (
        None
        if fork_raw is None
        else ForkOrigin(
            arm=fork_raw["arm"],
            run_id=fork_raw["run_id"],
            task_id=fork_raw["task_id"],
            commit=fork_raw["commit"],
            inherited_task_ids=tuple(fork_raw["inherited_task_ids"]),
            experiment_id=fork_raw.get("experiment_id"),
        )
    )
    return TreatmentSpec(
        experiment_id=data["experiment_id"],
        arm=data["arm"],
        agent=data["agent"],
        provider=data["provider"],
        base_url_label=data["base_url_label"],
        base_url_sha256=data["base_url_sha256"],
        api_key_env=data["api_key_env"],
        model=data["model"],
        temperature=None if data["temperature"] is None else float(data["temperature"]),
        max_response_tokens=int(data["max_response_tokens"]),
        session_mode=cast(SessionMode, data["session_mode"]),
        prompt_template_version=data["prompt_template_version"],
        prompt_sha256=data["prompt_sha256"],
        tool_set_version=data["tool_set_version"],
        tool_schema_sha256=data["tool_schema_sha256"],
        stub_script_sha256=data["stub_script_sha256"],
        feedback_formatter_version=data["feedback_formatter_version"],
        context=tuple(
            ContextBlock(
                order=int(item["order"]),
                label=item["label"],
                snapshot_path=item["snapshot_path"],
                sha256=item["sha256"],
                bytes=int(item["bytes"]),
            )
            for item in data["context"]
        ),
        context_skipped=tuple(
            ContextSkipped(label=item["label"], reason=item["reason"])
            for item in data["context_skipped"]
        ),
        pricing=pricing,
        metrics_collectors=tuple(data["metrics_collectors"]),
        forked_from=forked_from,
        base_url=data.get("base_url"),
        description=data.get("description"),
        reasoning_effort=data.get("reasoning_effort"),
    )


def _parse_error_info(raw: dict[str, Any] | None) -> ErrorInfo | None:
    if raw is None:
        return None
    return ErrorInfo(
        kind=raw["kind"],
        http_status=raw["http_status"],
        message=raw["message"],
    )


def _parse_run_log_event(data: dict[str, Any]) -> RunLogEvent:
    event = data["event"]
    if event == "task_started":
        limits = data["limits"]
        req_timeout = limits.get("request_timeout")
        prov_retries = limits.get("provider_retries")
        return TaskStartedEvent(
            schema_version=data["schema_version"],
            event="task_started",
            experiment_id=data["experiment_id"],
            arm=data["arm"],
            run_id=data["run_id"],
            task_id=data["task_id"],
            attempt=int(data["attempt"]),
            timestamp=data["timestamp"],
            base_commit=data["base_commit"],
            runner_version=data["runner_version"],
            runner_git_commit=data["runner_git_commit"],
            limits=TaskLimits(
                max_iters=int(limits["max_iters"]),
                max_task_tokens=int(limits["max_task_tokens"]),
                auto_smoke_retries=int(limits["auto_smoke_retries"]),
                step_cap=int(limits["step_cap"]),
            ),
            request_timeout=None if req_timeout is None else float(req_timeout),
            provider_retries=None if prov_retries is None else int(prov_retries),
        )
    if event == "iteration_finished":
        diff = data["diff_stats"]
        trunc = data["feedback_truncated"]
        return IterationFinishedEvent(
            schema_version=data["schema_version"],
            event="iteration_finished",
            experiment_id=data["experiment_id"],
            arm=data["arm"],
            run_id=data["run_id"],
            task_id=data["task_id"],
            attempt=int(data["attempt"]),
            iteration=int(data["iteration"]),
            timestamp=data["timestamp"],
            agent_stop_reason=cast(AgentStopReason, data["agent_stop_reason"]),
            provider_retries=int(data["provider_retries"]),
            backoff_ms=int(data["backoff_ms"]),
            smoke_retries=int(data["smoke_retries"]),
            smoke_passed_final=data["smoke_passed_final"],
            smoke_kind=cast(LoggedSmokeKind | None, data["smoke_kind"]),
            smoke_summary=data["smoke_summary"],
            gate_passed=data["gate_passed"],
            active_passed=data["active_passed"],
            active_total=data["active_total"],
            failed_ids=tuple(data["failed_ids"]),
            failures=tuple(
                Failure(
                    kind=cast(FailureKind, item["kind"]),
                    task_id=item["task_id"],
                    scenario=item["scenario"],
                    step_index=item["step_index"],
                    expected=item["expected"],
                    actual=item["actual"],
                )
                for item in data["failures"]
            ),
            feedback_truncated=(
                None
                if trunc is None
                else FeedbackTruncated(shown=int(trunc["shown"]), total=int(trunc["total"]))
            ),
            regression_task_ids=tuple(data["regression_task_ids"]),
            failure_class=cast(FailureClass | None, data["failure_class"]),
            diff_stats=DiffStats(
                files_changed=int(diff["files_changed"]),
                lines_added=int(diff["lines_added"]),
                lines_deleted=int(diff["lines_deleted"]),
            ),
            input_tokens=int(data["input_tokens"]),
            cached_tokens=int(data["cached_tokens"]),
            output_tokens=int(data["output_tokens"]),
            reasoning_tokens=data["reasoning_tokens"],
            served_model=data["served_model"],
            cost_usd=None if data["cost_usd"] is None else float(data["cost_usd"]),
            tool_calls=int(data["tool_calls"]),
            wall_time_ms=int(data["wall_time_ms"]),
            error=_parse_error_info(data["error"]),
            extensions=dict(data["extensions"]),
        )
    if event == "task_finished":
        return TaskFinishedEvent(
            schema_version=data["schema_version"],
            event="task_finished",
            experiment_id=data["experiment_id"],
            arm=data["arm"],
            run_id=data["run_id"],
            task_id=data["task_id"],
            attempt=int(data["attempt"]),
            timestamp=data["timestamp"],
            passed=bool(data["passed"]),
            stop_reason=cast(StopReason, data["stop_reason"]),
            error=_parse_error_info(data["error"]),
            iterations_used=int(data["iterations_used"]),
            regression_task_ids=tuple(data["regression_task_ids"]),
            total_input_tokens=int(data["total_input_tokens"]),
            total_cached_tokens=int(data["total_cached_tokens"]),
            total_output_tokens=int(data["total_output_tokens"]),
            total_reasoning_tokens=data["total_reasoning_tokens"],
            total_cost_usd=(
                None if data["total_cost_usd"] is None else float(data["total_cost_usd"])
            ),
            total_wall_time_ms=int(data["total_wall_time_ms"]),
            metrics={
                name: MetricsEntry(
                    available=bool(entry["available"]),
                    values=dict(entry["values"]),
                    error=entry["error"],
                )
                for name, entry in data["metrics"].items()
            },
        )
    if event == "experiment_note":
        return ExperimentNoteEvent(
            schema_version=data["schema_version"],
            event="experiment_note",
            experiment_id=data["experiment_id"],
            arm=data["arm"],
            run_id=data["run_id"],
            task_id=data.get("task_id"),
            timestamp=data["timestamp"],
            note_kind=cast(NoteKind, data["note_kind"]),
            message=data["message"],
            details=dict(data.get("details", {})),
        )
    raise SchemaValidationError("run-log", data.get("schema_version"), (f"unknown event: {event}",))


def _upcast_treatment_v1_to_v2(data: dict[str, Any]) -> dict[str, Any]:
    upgraded = copy.deepcopy(data)
    upgraded["schema_version"] = "2"
    upgraded.setdefault("description", None)
    return upgraded


def _upcast_treatment_v2_to_v3(data: dict[str, Any]) -> dict[str, Any]:
    upgraded = copy.deepcopy(data)
    upgraded["schema_version"] = "3"
    upgraded.setdefault("reasoning_effort", None)
    return upgraded


def _upcast_treatment_v3_to_v4(data: dict[str, Any]) -> dict[str, Any]:
    upgraded = copy.deepcopy(data)
    upgraded["schema_version"] = "4"
    fork_raw = upgraded.get("forked_from")
    if isinstance(fork_raw, dict):
        fork_copy = dict(fork_raw)
        fork_copy.setdefault("experiment_id", None)
        upgraded["forked_from"] = fork_copy
    return upgraded


def _upcast_run_log_v1_to_v2(data: dict[str, Any]) -> dict[str, Any]:
    upgraded = copy.deepcopy(data)
    upgraded["schema_version"] = "2"
    if upgraded.get("event") == "task_started":
        limits = dict(upgraded["limits"])
        limits.setdefault("request_timeout", None)
        limits.setdefault("provider_retries", None)
        upgraded["limits"] = limits
    return upgraded


DEFAULT_UPCASTERS: tuple[tuple[str, str, str, UpcasterFn], ...] = (
    ("treatment", "1", "2", _upcast_treatment_v1_to_v2),
    ("treatment", "2", "3", _upcast_treatment_v2_to_v3),
    ("treatment", "3", "4", _upcast_treatment_v3_to_v4),
    ("run-log", "1", "2", _upcast_run_log_v1_to_v2),
)

DEFAULT_PARSERS: dict[str, ParserFn] = {
    "suite": _parse_suite,
    "scenario": _parse_scenario_file,
    "provenance": _parse_provenance,
    "treatment": _parse_treatment,
    "run-log": _parse_run_log_event,
}


def _version_sort_key(version: str) -> tuple[int, str]:
    if version.isdigit():
        return (int(version), version)
    return (0, version)


class SchemaRegistry:
    """Registry of versioned JSON Schemas, in-memory upcasters, and typed parsers."""

    def __init__(self, schemas_dir: Path | None = None, *, autoload: bool = True) -> None:
        self._schemas: dict[str, dict[str, dict[str, Any]]] = {}
        self._validators: dict[str, dict[str, Draft202012Validator]] = {}
        self._latest: dict[str, str] = {}
        self._upcasters: dict[tuple[str, str], tuple[str, UpcasterFn]] = {}
        self._parsers: dict[str, ParserFn] = dict(DEFAULT_PARSERS)
        if autoload:
            self._load_dir(schemas_dir or _DEFAULT_SCHEMAS_DIR)
            for kind, from_ver, to_ver, fn in DEFAULT_UPCASTERS:
                if (
                    kind in self._schemas
                    and from_ver in self._schemas[kind]
                    and to_ver in self._schemas[kind]
                ):
                    self.register_upcaster(kind, from_ver, to_ver, fn)

    def _load_dir(self, schemas_dir: Path) -> None:
        if not schemas_dir.is_dir():
            return
        for kind_dir in sorted(p for p in schemas_dir.iterdir() if p.is_dir()):
            kind = kind_dir.name
            for schema_file in sorted(kind_dir.glob("v*.schema.json")):
                match = _VERSION_FILE_RE.match(schema_file.name)
                if match is None:
                    continue
                version = match.group(1)
                schema = json.loads(schema_file.read_text(encoding="utf-8"))
                self.register_version(kind, version, schema)

    def register_version(
        self,
        kind: str,
        version: str,
        schema: dict[str, Any],
        *,
        is_latest: bool = False,
    ) -> None:
        """Register a JSON Schema for ``(kind, version)`` and compile its validator."""
        Draft202012Validator.check_schema(schema)
        self._schemas.setdefault(kind, {})[version] = schema
        self._validators.setdefault(kind, {})[version] = Draft202012Validator(schema)
        current_latest = self._latest.get(kind)
        if is_latest or current_latest is None or (
            _version_sort_key(version) > _version_sort_key(current_latest)
        ):
            self._latest[kind] = version

    def register_upcaster(
        self,
        kind: str,
        from_version: str,
        to_version: str,
        fn: UpcasterFn,
    ) -> None:
        """Register an in-memory ``from_version -> to_version`` dict transformer."""
        self._upcasters[(kind, from_version)] = (to_version, fn)

    def register_parser(self, kind: str, parser: ParserFn) -> None:
        """Register a canonical dataclass parser for ``kind``."""
        self._parsers[kind] = parser

    def supported_versions(self) -> dict[str, list[str]]:
        """Return registered schema versions sorted numerically per schema kind."""
        return {
            kind: sorted(versions.keys(), key=_version_sort_key)
            for kind, versions in sorted(self._schemas.items())
        }

    def registered_parsers(self) -> set[str]:
        """Return the set of schema kinds that have a registered canonical parser."""
        return set(self._parsers.keys())

    def latest_version(self, kind: str) -> str:
        """Return the latest registered schema version string for ``kind``."""
        latest = self._latest.get(kind)
        if latest is None:
            raise SchemaValidationError(kind, None, (f"unknown schema kind: {kind}",))
        return latest

    def check_experiment_treatments(self, experiment_dir: Path) -> None:
        """Validate every existing ``treatments/*/treatment.json`` under ``experiment_dir``."""
        treatments_dir = experiment_dir / "treatments"
        if not treatments_dir.is_dir():
            return
        for arm_dir in sorted(p for p in treatments_dir.iterdir() if p.is_dir()):
            treatment_file = arm_dir / "treatment.json"
            if treatment_file.is_file():
                self.load_file("treatment", treatment_file)

    def get_schema(self, kind: str, version: str | None = None) -> dict[str, Any]:
        """Return the JSON Schema dict for ``kind`` (defaulting to its latest version)."""
        versions = self._schemas.get(kind)
        if not versions:
            raise SchemaValidationError(kind, version, (f"unknown schema kind: {kind}",))
        selected = version if version is not None else self._latest[kind]
        schema = versions.get(selected)
        if schema is None:
            raise SchemaValidationError(
                kind,
                selected,
                (f"unsupported schema version {selected!r} for {kind}",),
            )
        return copy.deepcopy(schema)

    def validate_raw(self, kind: str, data: Any) -> str:
        """Validate ``data`` against its declared ``schema_version`` and return that version."""
        if not isinstance(data, dict):
            raise SchemaValidationError(kind, None, ("payload must be a JSON object",))
        raw_version = data.get("schema_version")
        if not isinstance(raw_version, str):
            raise SchemaValidationError(
                kind,
                None,
                ("missing or non-string schema_version",),
            )
        validators = self._validators.get(kind)
        if not validators:
            raise SchemaValidationError(kind, raw_version, (f"unknown schema kind: {kind}",))
        validator = validators.get(raw_version)
        if validator is None:
            latest = self._latest[kind]
            upgrade_required = (
                raw_version.isdigit()
                and latest.isdigit()
                and int(raw_version) > int(latest)
            )
            raise UnsupportedSchemaVersionError(
                kind,
                raw_version,
                latest_supported=latest,
                upgrade_required=upgrade_required,
            )
        errors = sorted(validator.iter_errors(data), key=lambda err: list(err.absolute_path))
        if errors:
            messages = tuple(
                f"{'.'.join(str(p) for p in err.absolute_path) or '$'}: {err.message}"
                for err in errors
            )
            raise SchemaValidationError(kind, raw_version, messages)
        return raw_version

    def upcast(self, kind: str, data: dict[str, Any], version: str) -> dict[str, Any]:
        """Walk the in-memory upcaster chain from ``version`` to the latest version for ``kind``."""
        target = self._latest[kind]
        current = version
        payload = copy.deepcopy(data)
        visited: set[str] = set()
        while current != target:
            if current in visited:
                raise SchemaValidationError(
                    kind,
                    current,
                    (f"upcaster cycle detected at v{current} -> target v{target}",),
                )
            visited.add(current)
            step = self._upcasters.get((kind, current))
            if step is None:
                raise SchemaValidationError(
                    kind,
                    current,
                    (f"missing upcaster from v{current} toward latest v{target}",),
                )
            next_version, fn = step
            payload = fn(payload)
            current = next_version
        return payload

    def load(self, kind: str, data: Any) -> Any:
        """Validate, upcast to latest, and parse ``data`` into its canonical dataclass."""
        version = self.validate_raw(kind, data)
        latest_data = self.upcast(kind, data, version)
        if version != self._latest[kind]:
            # Confirm upcast output satisfies the latest schema before parsing.
            self.validate_raw(kind, latest_data)
        parser = self._parsers.get(kind)
        if parser is None:
            raise SchemaValidationError(
                kind,
                self._latest[kind],
                (f"no canonical parser registered for {kind}",),
            )
        return parser(latest_data)

    def load_file(self, kind: str, path: Path) -> Any:
        """Read a JSON file from ``path`` and load it via ``self.load``."""
        raw = json.loads(path.read_text(encoding="utf-8"))
        return self.load(kind, raw)
