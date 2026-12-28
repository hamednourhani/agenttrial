"""Thin CLI shell for agenttrial.

All results and ``--json`` payloads are written strictly to ``stdout``; all logs,
progress lines, warnings, and resume hints go to ``stderr``.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import shlex
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from agenttrial import __version__
from agenttrial.adapters import (
    BASELINE_GIT_CONFIG_SCHEMA,
    COMMAND_GATE_CONFIG_SCHEMA,
    COMMAND_SMOKE_CONFIG_SCHEMA,
    DIRECT_API_CONFIG_SCHEMA,
    DIRECT_API_CONFIG_VERSION,
    PROMPT_TEMPLATE_VERSION,
    PYTHON_AST_CONFIG_SCHEMA,
    PYTHON_CALLABLE_CONFIG_SCHEMA,
    PYTHON_SUBPROCESS_CONFIG_SCHEMA,
    STUB_AGENT_CONFIG_SCHEMA,
    STUB_AGENT_CONFIG_VERSION,
    TOOL_SET_VERSION,
    BaselineGitMetrics,
    CommandGate,
    CommandSmokeCheck,
    DirectApiAgent,
    LocalGitWorkspace,
    PricingSnapshot,
    PythonAstMetrics,
    PythonCallableSmokeCheck,
    PythonSubprocessGate,
    StubAgent,
    compute_stub_script_sha256,
    load_prompt_asset,
    load_tool_schemas_asset,
    lookup_pricing,
    normalize_base_url,
    pricing_to_config,
)
from agenttrial.contracts.defaults import (
    DEFAULT_AUTO_SMOKE_RETRIES,
    DEFAULT_MAX_ITERS,
    DEFAULT_MAX_RESPONSE_TOKENS,
    DEFAULT_MAX_TASK_TOKENS,
    DEFAULT_PROVIDER_RETRIES,
    DEFAULT_REQUEST_TIMEOUT_SECONDS,
    DEFAULT_STEP_CAP,
)
from agenttrial.contracts.types import TaskLimits, TreatmentSpec
from agenttrial.core import (
    AdapterConfigError,
    AdapterRegistry,
    DirtySuiteError,
    EventLogger,
    ExperimentEngine,
    ExperimentExistsError,
    ForkError,
    InvalidContextError,
    IterationFinishedEvent,
    LockHeldError,
    PathScrubber,
    RunConfig,
    RunOutcome,
    SchemaRegistry,
    SchemaValidationError,
    SnapshotIncompleteError,
    SnapshotIntegrityError,
    Snapshotter,
    SuiteResolutionError,
    SuiteSpec,
    TaskFinishedEvent,
    TaskRangeError,
    TreatmentFrozenError,
    TreatmentInput,
    UnknownAdapterError,
    UnsupportedSchemaVersionError,
    is_lock_held,
    load_treatment,
    lock_paths,
    natural_sort_key,
    read_run_state,
    stub_script_snapshot_path,
    validate_suite,
)
from agenttrial.report import (
    build_report_data,
    render_report_text,
    write_report_markdown,
)

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
_GUIDE_FILES = {
    "using": "using-agenttrial.md",
    "suites": "authoring-suites.md",
    "analysis": "analyzing-runs.md",
}
_DEFAULT_BASE_URL = "https://api.openai.com/v1"
_PKG_ROOT = Path(__file__).resolve().parent
_REPO_ROOT = _PKG_ROOT.parents[1]


def _runs_root_flag(raw_runs_root: str | None) -> str:
    if not raw_runs_root:
        return ""
    return f" --runs-root {shlex.quote(str(raw_runs_root))}"


def _format_cost(cost: float | None) -> str:
    return "n/a" if cost is None else f"${cost:.4f}"


def _resource_path(repo_rel: str, packaged_rel: str) -> Path:
    repo_candidate = _REPO_ROOT / repo_rel
    if repo_candidate.exists():
        return repo_candidate
    return _PKG_ROOT / "_resources" / packaged_rel


def _runner_git_commit() -> str | None:
    if not (_REPO_ROOT / ".git").exists():
        return None
    proc = subprocess.run(
        ["git", "-C", str(_REPO_ROOT), "rev-parse", "HEAD"],
        check=False,
        capture_output=True,
        text=True,
    )
    sha = proc.stdout.strip()
    return sha if proc.returncode == 0 and len(sha) == 40 else None


def _resolve_runs_root(cli_value: str | None) -> Path:
    if cli_value:
        return Path(cli_value)
    env_value = os.environ.get("AGENTTRIAL_RUNS_ROOT")
    if env_value:
        return Path(env_value)
    return Path("agenttrial_runs")


def _validate_id(value: str, label: str) -> str:
    if not _ID_RE.match(value):
        msg = f"Invalid {label} {value!r}: must match ^[a-z0-9][a-z0-9._-]{{0,63}}$"
        raise ValueError(msg)
    return value


def _write_json(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, indent=2) + "\n")


def _emit_error(
    exit_code: int,
    code: str,
    message: str,
    *,
    hint: str = "",
    as_json: bool = False,
) -> int:
    if as_json:
        _write_json(
            {
                "ok": False,
                "exit_code": exit_code,
                "error": {"code": code, "message": message, "hint": hint},
            }
        )
    else:
        sys.stderr.write(f"ERROR [{code}]: {message}\n")
        if hint:
            sys.stderr.write(f"Hint: {hint}\n")
    return exit_code


def _emit_schema_error(exc: SchemaValidationError, *, as_json: bool = False) -> int:
    hint = ""
    if isinstance(exc, UnsupportedSchemaVersionError) and exc.upgrade_required:
        hint = "Upgrade agenttrial (for example: pip install -U agenttrial)."
    return _emit_error(3, "E_VALIDATION_FAILED", str(exc), hint=hint, as_json=as_json)


def _build_default_registry(
    *,
    stub_script_path: Path | None = None,
    base_url: str = _DEFAULT_BASE_URL,
    request_timeout: float = DEFAULT_REQUEST_TIMEOUT_SECONDS,
    provider_retries: int = DEFAULT_PROVIDER_RETRIES,
    log_http: bool = False,
) -> AdapterRegistry:
    registry = AdapterRegistry()
    registry.register_workspace("local_git", LocalGitWorkspace)

    def _make_stub(_treatment: TreatmentSpec, _api_key: str | None) -> StubAgent:
        if stub_script_path is None:
            msg = "--stub-script is required when running --agent stub"
            raise ValueError(msg)
        return StubAgent(stub_script_path)

    def _make_direct_api(treatment: TreatmentSpec, api_key: str | None) -> DirectApiAgent:
        return DirectApiAgent(
            treatment,
            api_key,
            base_url=base_url,
            timeout_seconds=request_timeout,
            max_retries=provider_retries,
            log_http=log_http,
        )

    registry.register_agent("stub", _make_stub, STUB_AGENT_CONFIG_SCHEMA, STUB_AGENT_CONFIG_VERSION)
    registry.register_agent(
        "direct_api", _make_direct_api, DIRECT_API_CONFIG_SCHEMA, DIRECT_API_CONFIG_VERSION
    )
    registry.register_smoke_check("command", CommandSmokeCheck, COMMAND_SMOKE_CONFIG_SCHEMA)
    registry.register_gate("command", CommandGate, COMMAND_GATE_CONFIG_SCHEMA)
    registry.register_smoke_check(
        "python_callable",
        PythonCallableSmokeCheck,
        config_schema=PYTHON_CALLABLE_CONFIG_SCHEMA,
    )
    registry.register_gate(
        "python_subprocess",
        PythonSubprocessGate,
        config_schema=PYTHON_SUBPROCESS_CONFIG_SCHEMA,
    )
    registry.register_metrics(
        "baseline_git",
        BaselineGitMetrics,
        config_schema=BASELINE_GIT_CONFIG_SCHEMA,
    )
    registry.register_metrics(
        "python_ast",
        PythonAstMetrics,
        config_schema=PYTHON_AST_CONFIG_SCHEMA,
    )
    return registry


def build_parser() -> argparse.ArgumentParser:
    """Build the canonical ``agenttrial`` CLI ``ArgumentParser``."""
    parser = argparse.ArgumentParser(
        prog="agenttrial",
        description="Controlled, reproducible, longitudinal A/B experiment runner.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_val = sub.add_parser("validate", help="Validate a Suite Pack without running any LLM.")
    p_val.add_argument("suite_path")
    p_val.add_argument("--json", action="store_true", dest="as_json")

    p_ins = sub.add_parser("inspect", help="Print resolved SuiteSpec and ordered tasks.")
    p_ins.add_argument("suite_path")
    p_ins.add_argument("--json", action="store_true", dest="as_json")

    p_adp = sub.add_parser("adapters", help="List registered adapters per contract.")
    p_adp.add_argument("--json", action="store_true", dest="as_json")

    p_sch = sub.add_parser("schemas", help="List or print bundled JSON Schemas.")
    p_sch.add_argument("action", nargs="?", choices=["show"])
    p_sch.add_argument("kind", nargs="?")
    p_sch.add_argument("--json", action="store_true", dest="as_json")

    p_gui = sub.add_parser("guide", help="Print built-in playbooks to stdout.")
    p_gui.add_argument("topic", choices=tuple(_GUIDE_FILES.keys()))

    p_sta = sub.add_parser("status", help="Show provenance, arm states, and progress.")
    p_sta.add_argument("experiment_id")
    p_sta.add_argument("--runs-root")
    p_sta.add_argument("--json", action="store_true", dest="as_json")

    p_rep = sub.add_parser("report", help="Print summary and write REPORT.md.")
    p_rep.add_argument("experiment_id")
    p_rep.add_argument("--runs-root")
    p_rep.add_argument("--json", action="store_true", dest="as_json")

    p_run = sub.add_parser("run", help="Create, resume, extend, or fork an experiment arm.")
    p_run.add_argument("--runs-root")
    p_run.add_argument("--suite")
    p_run.add_argument("--require-clean", action="store_true")
    p_run.add_argument("--experiment-id")
    p_run.add_argument("--arm")
    p_run.add_argument("--arm-description")
    p_run.add_argument("--run-id", default="run-01")
    p_run.add_argument("--tasks")
    p_run.add_argument("--fork-from")
    p_run.add_argument("--agent", choices=["direct_api", "stub"])
    p_run.add_argument("--stub-script")
    p_run.add_argument("--base-url")
    p_run.add_argument("--api-key-env")
    p_run.add_argument("--model")
    p_run.add_argument("--temperature")
    p_run.add_argument("--reasoning-effort")
    p_run.add_argument("--max-response-tokens", type=int)
    p_run.add_argument("--context", action="append")
    p_run.add_argument("--metrics")
    p_run.add_argument("--price-input-uncached", type=float)
    p_run.add_argument("--price-input-cached", type=float)
    p_run.add_argument("--price-output", type=float)
    p_run.add_argument("-v", "--verbose", action="store_true")
    p_run.add_argument("-q", "--quiet", action="store_true")
    p_run.add_argument("--log-level")
    p_run.add_argument("--log-http", action="store_true")
    p_run.add_argument("--max-iters", type=int, default=DEFAULT_MAX_ITERS)
    p_run.add_argument("--max-task-tokens", type=int, default=DEFAULT_MAX_TASK_TOKENS)
    p_run.add_argument("--auto-smoke-retries", type=int, default=DEFAULT_AUTO_SMOKE_RETRIES)
    p_run.add_argument("--step-cap", type=int, default=DEFAULT_STEP_CAP)
    p_run.add_argument("--request-timeout", type=float, default=DEFAULT_REQUEST_TIMEOUT_SECONDS)
    p_run.add_argument("--provider-retries", type=int, default=DEFAULT_PROVIDER_RETRIES)
    p_run.add_argument("--json", action="store_true", dest="as_json")

    return parser


def _has_treatment_flags(args: argparse.Namespace) -> bool:
    return any(
        (
            args.arm_description is not None,
            args.agent is not None,
            args.stub_script is not None,
            args.base_url is not None,
            args.model is not None,
            args.temperature is not None,
            args.reasoning_effort is not None,
            bool(args.context),
            args.metrics is not None,
            args.price_input_uncached is not None,
            args.price_input_cached is not None,
            args.price_output is not None,
        )
    )


def _resolve_console_level(args: argparse.Namespace) -> int:
    if args.log_level:
        return int(getattr(logging, str(args.log_level).upper(), logging.INFO))
    if args.verbose:
        return logging.DEBUG
    if args.quiet:
        return logging.WARNING
    return logging.INFO


def _cmd_validate(args: argparse.Namespace, schemas: SchemaRegistry) -> int:
    result = validate_suite(
        Path(args.suite_path),
        registry=schemas,
        adapter_registry=_build_default_registry(),
    )
    errors = [
        {"code": issue.code, "path": issue.path, "message": issue.message}
        for issue in result.issues
    ]
    if args.as_json:
        _write_json(
            {
                "valid": result.valid,
                "suite_id": result.suite_id,
                "task_count": len(result.task_ids),
                "errors": errors,
            }
        )
    elif result.valid:
        sys.stdout.write(
            f"VALID: suite_id={result.suite_id} tasks={len(result.task_ids)}\n"
        )
    else:
        sys.stderr.write(f"INVALID: {len(errors)} error(s) in {args.suite_path}\n")
        for err in errors:
            sys.stderr.write(f"  - [{err['code']}] {err['path']}: {err['message']}\n")
    return 0 if result.valid else 3


def _cmd_inspect(args: argparse.Namespace, schemas: SchemaRegistry) -> int:
    result = validate_suite(
        Path(args.suite_path),
        registry=schemas,
        adapter_registry=_build_default_registry(),
    )
    if not result.valid or result.suite is None:
        return _emit_error(
            3,
            "E_VALIDATION_FAILED",
            f"Suite validation failed with {len(result.issues)} issue(s).",
            hint="Run `agenttrial validate <suite_path>` for details.",
            as_json=args.as_json,
        )
    suite = result.suite
    payload = {
        "suite_id": suite.suite_id,
        "tasks": list(result.task_ids),
        "adapters": {
            "smoke_check": suite.smoke_check.type,
            "gate": suite.gate.type,
            "metrics": [m.type for m in suite.metrics],
        },
    }
    if args.as_json:
        _write_json(payload)
    else:
        sys.stdout.write(
            f"Suite: {suite.suite_id} ({suite.title})\n"
            f"Tasks ({len(result.task_ids)}): {', '.join(result.task_ids)}\n"
            f"Smoke: {suite.smoke_check.type}\n"
            f"Gate:  {suite.gate.type}\n"
            f"Metrics: {', '.join(m.type for m in suite.metrics) or 'baseline_git'}\n"
        )
    return 0


def _cmd_adapters(args: argparse.Namespace) -> int:
    listing = _build_default_registry().list_adapters()
    if args.as_json:
        _write_json(listing)
    else:
        for contract, names in listing.items():
            sys.stdout.write(f"{contract}: {', '.join(names)}\n")
    return 0


def _cmd_schemas(args: argparse.Namespace, schemas: SchemaRegistry) -> int:
    if args.action == "show":
        if not args.kind:
            return _emit_error(
                2,
                "E_BAD_USAGE",
                "Missing schema kind for `schemas show <kind>`.",
                as_json=args.as_json,
            )
        try:
            schema = schemas.get_schema(args.kind)
        except SchemaValidationError as exc:
            return _emit_error(4, "E_NOT_FOUND", str(exc), as_json=args.as_json)
        _write_json(schema)
        return 0

    supported = schemas.supported_versions()
    if args.as_json:
        _write_json(supported)
    else:
        for kind, versions in supported.items():
            sys.stdout.write(f"{kind}: {', '.join(versions)}\n")
    return 0


def _cmd_guide(args: argparse.Namespace) -> int:
    filename = _GUIDE_FILES[args.topic]
    path = _resource_path(f"docs/agents/{filename}", f"guides/{filename}")
    if not path.is_file():
        return _emit_error(4, "E_NOT_FOUND", f"Playbook not found: {filename}")
    sys.stdout.write(path.read_text(encoding="utf-8"))
    return 0


def _cmd_status(args: argparse.Namespace, schemas: SchemaRegistry) -> int:
    as_json = bool(args.as_json)
    try:
        experiment_id = _validate_id(args.experiment_id, "experiment-id")
    except ValueError as exc:
        return _emit_error(2, "E_BAD_USAGE", str(exc), as_json=as_json)

    runs_root = _resolve_runs_root(args.runs_root)
    rr_flag = _runs_root_flag(args.runs_root)
    experiment_dir = runs_root / experiment_id
    if not experiment_dir.is_dir():
        return _emit_error(
            4,
            "E_NOT_FOUND",
            f"Experiment {experiment_id!r} not found under {runs_root}",
            as_json=as_json,
        )

    snapshotter = Snapshotter(registry=schemas)
    try:
        provenance = snapshotter.verify_snapshot(experiment_dir)
        suite: SuiteSpec = schemas.load_file("suite", experiment_dir / "snapshot" / "suite.json")
        schemas.check_experiment_treatments(experiment_dir)
        events = EventLogger(
            experiment_dir / "run-log.jsonl", PathScrubber(), schemas
        ).read_events()
    except SnapshotIncompleteError as exc:
        return _emit_error(4, "E_NOT_FOUND", str(exc), as_json=as_json)
    except SnapshotIntegrityError as exc:
        return _emit_error(5, "E_SNAPSHOT_MISMATCH", str(exc), as_json=as_json)
    except SchemaValidationError as exc:
        return _emit_schema_error(exc, as_json=as_json)

    tasks_dir = experiment_dir / "snapshot" / suite.tasks_dir
    all_task_ids = sorted(
        (p.stem for p in tasks_dir.glob("*.md") if p.is_file()),
        key=natural_sort_key,
    )

    treatments_dir = experiment_dir / "treatments"
    arm_names = (
        sorted(p.name for p in treatments_dir.iterdir() if (p / "treatment.json").is_file())
        if treatments_dir.is_dir()
        else []
    )
    arms_status: list[dict[str, Any]] = []
    for arm in arm_names:
        treatment = load_treatment(experiment_dir, arm, schemas)
        inherited = (
            set(treatment.forked_from.inherited_task_ids)
            if treatment.forked_from is not None
            else set()
        )
        run_ids = sorted(
            {e.run_id for e in events if e.arm == arm} or {"run-01"}
        )
        for run_id in run_ids:
            lock_path, state_path = lock_paths(experiment_dir, arm, run_id)
            held = is_lock_held(lock_path)
            run_state = read_run_state(state_path)
            passed = {
                e.task_id
                for e in events
                if isinstance(e, TaskFinishedEvent)
                and e.arm == arm
                and e.run_id == run_id
                and e.passed
            }
            finished = [
                e
                for e in events
                if isinstance(e, TaskFinishedEvent) and e.arm == arm and e.run_id == run_id
            ]
            last_tf = finished[-1] if finished else None
            pending_ids = [t for t in all_task_ids if t not in passed and t not in inherited]
            pending = len(pending_ids)
            next_task: str | None = pending_ids[0] if pending_ids else None
            stop_reason: str | None = last_tf.stop_reason if last_tf is not None else None

            arm_iters = [
                e
                for e in events
                if isinstance(e, IterationFinishedEvent) and e.arm == arm and e.run_id == run_id
            ]
            total_in = sum(e.input_tokens for e in arm_iters)
            total_out = sum(e.output_tokens for e in arm_iters)
            total_cost: float | None = (
                sum(e.cost_usd for e in arm_iters if e.cost_usd is not None)
                if arm_iters and all(e.cost_usd is not None for e in arm_iters)
                else None
            )

            resume_cmd = f"agenttrial run --experiment-id {experiment_id} --arm {arm}{rr_flag}"
            report_cmd = f"agenttrial report {experiment_id}{rr_flag}"

            if held:
                state_str = "running"
                next_action = "wait"
            elif run_state is not None and run_state.stage in {
                "agent_turn",
                "smoke_check",
                "gate",
                "metrics",
            }:
                state_str = "stale"
                next_action = resume_cmd
            elif last_tf is not None and last_tf.stop_reason == "infra_error":
                state_str = "infra_error"
                next_action = resume_cmd
            elif last_tf is not None and not last_tf.passed:
                state_str = "stalled"
                next_action = resume_cmd
            elif pending == 0 and all_task_ids:
                state_str = "passed"
                next_action = report_cmd
            elif passed:
                state_str = "partial"
                next_action = resume_cmd
            else:
                state_str = "pending"
                next_action = resume_cmd

            arms_status.append(
                {
                    "arm": arm,
                    "run_id": run_id,
                    "description": treatment.description,
                    "state": state_str,
                    "passed": len(passed),
                    "inherited": len(inherited),
                    "pending": pending,
                    "next_task": next_task,
                    "input_tokens": total_in,
                    "output_tokens": total_out,
                    "cost_usd": total_cost,
                    "stop_reason": stop_reason,
                    "next_action": next_action,
                }
            )

    total_tasks = len(all_task_ids)
    payload = {
        "experiment_id": experiment_id,
        "suite_sha256": provenance.suite.sha256,
        "arms": arms_status,
    }
    if as_json:
        _write_json(payload)
    else:
        sys.stdout.write(
            f"Experiment: {experiment_id} (suite_sha256={provenance.suite.sha256[:12]}...)\n"
        )
        for item in arms_status:
            next_task_part = f" next_task={item['next_task']}" if item["next_task"] else ""
            sys.stdout.write(
                f"  {item['arm']}/{item['run_id']}: state={item['state']} "
                f"passed={item['passed']}/{total_tasks} inherited={item['inherited']} "
                f"pending={item['pending']}{next_task_part} "
                f"tokens={item['input_tokens']:,}/{item['output_tokens']:,} "
                f"cost={_format_cost(item['cost_usd'])} "
                f"stop_reason={item['stop_reason'] or '-'} "
                f"next='{item['next_action']}'\n"
            )
    return 0


def _cmd_report(args: argparse.Namespace, schemas: SchemaRegistry) -> int:
    as_json = bool(args.as_json)
    try:
        experiment_id = _validate_id(args.experiment_id, "experiment-id")
    except ValueError as exc:
        return _emit_error(2, "E_BAD_USAGE", str(exc), as_json=as_json)

    runs_root = _resolve_runs_root(args.runs_root)
    experiment_dir = runs_root / experiment_id
    if not experiment_dir.is_dir():
        return _emit_error(
            4,
            "E_NOT_FOUND",
            f"Experiment {experiment_id!r} not found under {runs_root}",
            as_json=as_json,
        )

    try:
        data = build_report_data(experiment_dir, schemas)
        report_path = write_report_markdown(experiment_dir, data)
    except (FileNotFoundError, SnapshotIncompleteError) as exc:
        return _emit_error(4, "E_NOT_FOUND", str(exc), as_json=as_json)
    except SchemaValidationError as exc:
        return _emit_schema_error(exc, as_json=as_json)

    sys.stderr.write(f"Wrote {report_path}\n")
    if as_json:
        _write_json(data)
    else:
        sys.stdout.write(render_report_text(data) + "\n")
    return 0


def _drop_none(values: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in values.items() if v is not None}


def _build_treatment_input_from_args(
    args: argparse.Namespace,
) -> tuple[TreatmentInput, Path | None, str]:
    agent_name = str(args.agent)
    temperature: float | None
    if args.temperature is None:
        temperature = 0.0
    elif str(args.temperature).lower() == "none":
        temperature = None
    else:
        temperature = float(args.temperature)

    reasoning_effort: str | None = None
    if args.reasoning_effort is not None:
        cleaned_effort = str(args.reasoning_effort).strip()
        if not cleaned_effort:
            msg = "--reasoning-effort must be a non-empty string"
            raise ValueError(msg)
        reasoning_effort = cleaned_effort

    max_response_tokens = int(args.max_response_tokens or DEFAULT_MAX_RESPONSE_TOKENS)
    context_paths = tuple(Path(p) for p in (args.context or []))
    metrics_collectors = (
        tuple(m.strip() for m in str(args.metrics).split(",") if m.strip())
        if args.metrics
        else None
    )

    if agent_name == "stub":
        if not args.stub_script:
            msg = "--stub-script is required when --agent stub is used"
            raise ValueError(msg)
        script_path = Path(args.stub_script)
        if not script_path.is_file():
            msg = f"Stub script not found: {script_path}"
            raise FileNotFoundError(msg)
        return (
            TreatmentInput(
                agent="stub",
                model=None,
                max_response_tokens=max_response_tokens,
                agent_config=_drop_none(
                    {
                        "temperature": temperature,
                        "reasoning_effort": reasoning_effort,
                        "stub_script_sha256": compute_stub_script_sha256(script_path),
                    }
                ),
                stub_script_path=script_path,
                context_paths=context_paths,
                metrics_collectors=metrics_collectors,
                description=args.arm_description,
            ),
            script_path,
            _DEFAULT_BASE_URL,
        )

    # direct_api
    if args.base_url and not args.api_key_env:
        msg = "--api-key-env is required whenever --base-url is provided"
        raise ValueError(msg)
    if not args.model:
        msg = "--model is required when --agent direct_api is used"
        raise ValueError(msg)

    raw_base_url = str(args.base_url or _DEFAULT_BASE_URL)
    norm_url, host_label, url_sha = normalize_base_url(raw_base_url)
    api_key_env = str(args.api_key_env or "OPENAI_API_KEY")
    _preamble, prompt_sha = load_prompt_asset()
    _tools, tools_sha = load_tool_schemas_asset()

    pricing: PricingSnapshot | None = lookup_pricing(
        _resource_path("pricing.json", "pricing.json"),
        host_label,
        str(args.model),
    )
    if (
        args.price_input_uncached is not None
        or args.price_input_cached is not None
        or args.price_output is not None
    ):
        pricing = PricingSnapshot(
            version="override",
            host=host_label,
            model=str(args.model),
            input_uncached_per_1m=float(
                args.price_input_uncached
                if args.price_input_uncached is not None
                else (pricing.input_uncached_per_1m if pricing else 0.0)
            ),
            input_cached_per_1m=float(
                args.price_input_cached
                if args.price_input_cached is not None
                else (pricing.input_cached_per_1m if pricing else 0.0)
            ),
            output_per_1m=float(
                args.price_output
                if args.price_output is not None
                else (pricing.output_per_1m if pricing else 0.0)
            ),
        )

    return (
        TreatmentInput(
            agent="direct_api",
            model=str(args.model),
            max_response_tokens=max_response_tokens,
            agent_config=_drop_none(
                {
                    "provider": "openai-compatible",
                    "base_url": norm_url,
                    "base_url_label": host_label,
                    "base_url_sha256": url_sha,
                    "api_key_env": api_key_env,
                    "temperature": temperature,
                    "reasoning_effort": reasoning_effort,
                    "prompt_template_version": PROMPT_TEMPLATE_VERSION,
                    "prompt_sha256": prompt_sha,
                    "tool_set_version": TOOL_SET_VERSION,
                    "tool_schema_sha256": tools_sha,
                    "pricing": pricing_to_config(pricing),
                }
            ),
            context_paths=context_paths,
            metrics_collectors=metrics_collectors,
            description=args.arm_description,
        ),
        None,
        norm_url,
    )


def _cmd_run(args: argparse.Namespace, schemas: SchemaRegistry) -> int:
    as_json = bool(args.as_json)
    if not args.experiment_id or not args.arm:
        return _emit_error(
            2,
            "E_BAD_USAGE",
            "--experiment-id and --arm are required for `agenttrial run`.",
            as_json=as_json,
        )
    try:
        experiment_id = _validate_id(args.experiment_id, "experiment-id")
        arm = _validate_id(args.arm, "arm")
        run_id = _validate_id(args.run_id, "run-id")
    except ValueError as exc:
        return _emit_error(2, "E_BAD_USAGE", str(exc), as_json=as_json)

    if args.max_response_tokens is not None and int(args.max_response_tokens) < 1:
        return _emit_error(
            2,
            "E_BAD_USAGE",
            "--max-response-tokens must be >= 1.",
            as_json=as_json,
        )
    if float(args.request_timeout) <= 0:
        return _emit_error(
            2,
            "E_BAD_USAGE",
            "--request-timeout must be > 0.",
            as_json=as_json,
        )
    if int(args.provider_retries) < 0:
        return _emit_error(
            2,
            "E_BAD_USAGE",
            "--provider-retries must be >= 0.",
            as_json=as_json,
        )

    runs_root = _resolve_runs_root(args.runs_root)
    rr_flag = _runs_root_flag(args.runs_root)
    experiment_dir = runs_root / experiment_id
    is_suite_create = args.suite is not None
    is_cross_fork_create = (
        not is_suite_create
        and not experiment_dir.is_dir()
        and bool(args.fork_from and "/" in str(args.fork_from))
    )
    is_create = is_suite_create or is_cross_fork_create
    if not is_create and not experiment_dir.is_dir():
        return _emit_error(
            4,
            "E_NOT_FOUND",
            f"Experiment {experiment_id!r} not found under {runs_root}.",
            hint="Pass --suite <path> to create a new experiment.",
            as_json=as_json,
        )

    if not is_create:
        try:
            schemas.check_experiment_treatments(experiment_dir)
        except SchemaValidationError as exc:
            return _emit_schema_error(exc, as_json=as_json)

    arm_treatment_path = experiment_dir / "treatments" / arm / "treatment.json"
    is_existing_arm = not is_create and arm_treatment_path.is_file()

    treatment_input: TreatmentInput | None = None
    stub_script_path: Path | None = None
    base_url = _DEFAULT_BASE_URL
    api_key: str | None = None

    if is_existing_arm:
        if _has_treatment_flags(args):
            return _emit_error(
                2,
                "E_TREATMENT_FROZEN",
                f"Treatment is frozen for arm {arm!r}; omit treatment flags on resume.",
                hint=f"agenttrial run --experiment-id {experiment_id} --arm {arm}",
                as_json=as_json,
            )
        try:
            frozen = load_treatment(experiment_dir, arm, schemas)
        except SchemaValidationError as exc:
            return _emit_schema_error(exc, as_json=as_json)
        frozen_config = frozen.agent_config
        env_var = args.api_key_env or frozen_config.get("api_key_env")
        if env_var:
            api_key = os.environ.get(env_var)
        if frozen_config.get("base_url"):
            base_url = str(frozen_config["base_url"])
        elif frozen_config.get("base_url_label"):
            base_url = f"https://{frozen_config['base_url_label']}/v1"
        if frozen.agent == "stub":
            snap_script = stub_script_snapshot_path(experiment_dir, arm)
            if not snap_script.is_file():
                return _emit_error(
                    4,
                    "E_NOT_FOUND",
                    f"Snapshotted stub script missing for arm {arm!r}.",
                    as_json=as_json,
                )
            stub_script_path = snap_script
    else:
        if not args.agent:
            return _emit_error(
                2,
                "E_BAD_USAGE",
                "--agent is required when creating a new arm.",
                as_json=as_json,
            )
        try:
            treatment_input, stub_script_path, base_url = _build_treatment_input_from_args(args)
        except FileNotFoundError as exc:
            return _emit_error(4, "E_NOT_FOUND", str(exc), as_json=as_json)
        except (ValueError, json.JSONDecodeError) as exc:
            if isinstance(exc, json.JSONDecodeError):
                return _emit_error(
                    3,
                    "E_VALIDATION_FAILED",
                    f"Invalid stub script JSON: {exc}",
                    as_json=as_json,
                )
            return _emit_error(2, "E_BAD_USAGE", str(exc), as_json=as_json)
        new_api_key_env = treatment_input.agent_config.get("api_key_env")
        if new_api_key_env:
            api_key = os.environ.get(new_api_key_env)

    sys.stderr.write(
        f"agenttrial run: experiment_id={experiment_id} arm={arm} run_id={run_id} "
        f"runs_root={runs_root}\n"
    )

    log_http = bool(args.log_http)
    registry = _build_default_registry(
        stub_script_path=stub_script_path,
        base_url=base_url,
        request_timeout=float(args.request_timeout),
        provider_retries=int(args.provider_retries),
        log_http=log_http,
    )
    engine = ExperimentEngine(registry, schema_registry=schemas)
    limits = TaskLimits(
        max_iters=int(args.max_iters),
        max_task_tokens=int(args.max_task_tokens),
        auto_smoke_retries=int(args.auto_smoke_retries),
        step_cap=int(args.step_cap),
    )
    run_config = RunConfig(
        runs_root=runs_root,
        experiment_id=experiment_id,
        arm=arm,
        run_id=run_id,
        limits=limits,
        max_response_tokens_override=(
            int(args.max_response_tokens) if args.max_response_tokens is not None else None
        ),
        request_timeout=float(args.request_timeout),
        provider_retries=int(args.provider_retries),
        suite_dir=Path(args.suite) if is_suite_create else None,
        require_clean=bool(args.require_clean),
        tasks_spec=args.tasks,
        fork_from=args.fork_from,
        treatment_input=treatment_input,
        api_key=api_key,
        runner_version=__version__,
        runner_git_commit=_runner_git_commit(),
        console_level=_resolve_console_level(args),
        log_http=log_http,
    )

    try:
        summary = engine.run(run_config)
    except TreatmentFrozenError as exc:
        return _emit_error(2, "E_TREATMENT_FROZEN", str(exc), as_json=as_json)
    except ForkError as exc:
        msg = str(exc)
        if "has no passed tasks" in msg or "has not passed" in msg or "does not exist" in msg:
            return _emit_error(4, "E_NOT_FOUND", msg, as_json=as_json)
        return _emit_error(2, "E_BAD_USAGE", msg, as_json=as_json)
    except (InvalidContextError, TaskRangeError, UnknownAdapterError) as exc:
        return _emit_error(2, "E_BAD_USAGE", str(exc), as_json=as_json)
    except SchemaValidationError as exc:
        return _emit_schema_error(exc, as_json=as_json)
    except (SuiteResolutionError, AdapterConfigError) as exc:
        return _emit_error(3, "E_VALIDATION_FAILED", str(exc), as_json=as_json)
    except (SnapshotIncompleteError, FileNotFoundError) as exc:
        return _emit_error(4, "E_NOT_FOUND", str(exc), as_json=as_json)
    except ExperimentExistsError as exc:
        return _emit_error(5, "E_ALREADY_EXISTS", str(exc), as_json=as_json)
    except DirtySuiteError as exc:
        return _emit_error(5, "E_DIRTY_SUITE", str(exc), as_json=as_json)
    except SnapshotIntegrityError as exc:
        return _emit_error(5, "E_SNAPSHOT_MISMATCH", str(exc), as_json=as_json)
    except LockHeldError as exc:
        return _emit_error(5, "E_LOCK_HELD", str(exc), as_json=as_json)
    except ValueError as exc:
        return _emit_error(3, "E_VALIDATION_FAILED", str(exc), as_json=as_json)

    exit_code = (
        0
        if summary.outcome == RunOutcome.PASSED
        else (7 if summary.outcome == RunOutcome.INFRA_ERROR else 6)
    )
    rr_flag = _runs_root_flag(args.runs_root)
    if exit_code == 0:
        sys.stderr.write(
            f"agenttrial done: exit_code={exit_code} "
            f"next='agenttrial report {experiment_id}{rr_flag}'\n"
        )
    else:
        sys.stderr.write(
            f"agenttrial done: exit_code={exit_code} "
            f"resume='agenttrial run --experiment-id {experiment_id} --arm {arm}{rr_flag}'\n"
        )
    if as_json:
        payload: dict[str, Any] = {
            "ok": exit_code == 0,
            "experiment_id": summary.experiment_id,
            "arm": summary.arm,
            "run_id": summary.run_id,
            "outcome": summary.outcome.value,
            "tasks_passed": summary.tasks_passed,
            "exit_code": exit_code,
        }
        if exit_code in {6, 7}:
            err_code = "E_INFRA_ERROR" if exit_code == 7 else "E_STALLED"
            payload["error"] = {
                "code": err_code,
                "message": (
                    f"Run stopped on {summary.stopped_task_id or 'unknown'} "
                    f"({summary.stop_reason or summary.outcome.value})."
                ),
                "hint": f"agenttrial run --experiment-id {experiment_id} --arm {arm}{rr_flag}",
            }
        _write_json(payload)
    else:
        sys.stdout.write(
            f"{summary.experiment_id} {summary.arm}/{summary.run_id}: "
            f"{summary.outcome.value} (tasks_passed={summary.tasks_passed})\n"
        )
    return exit_code


def main(argv: Sequence[str] | None = None) -> int:
    """Run the ``agenttrial`` CLI and return a process exit code (0-7)."""
    parser = build_parser()
    raw_argv = list(argv) if argv is not None else sys.argv[1:]
    try:
        args = parser.parse_args(raw_argv)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 2
        return code

    schemas = SchemaRegistry()
    try:
        if args.command == "validate":
            return _cmd_validate(args, schemas)
        if args.command == "inspect":
            return _cmd_inspect(args, schemas)
        if args.command == "adapters":
            return _cmd_adapters(args)
        if args.command == "schemas":
            return _cmd_schemas(args, schemas)
        if args.command == "guide":
            return _cmd_guide(args)
        if args.command == "status":
            return _cmd_status(args, schemas)
        if args.command == "report":
            return _cmd_report(args, schemas)
        if args.command == "run":
            return _cmd_run(args, schemas)
    except Exception as exc:  # noqa: BLE001 - map unexpected internal error to exit 1
        return _emit_error(
            1,
            "E_INTERNAL",
            f"{type(exc).__name__}: {exc}",
            as_json=bool(getattr(args, "as_json", False)),
        )
    return _emit_error(2, "E_BAD_USAGE", f"Unknown command: {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
