"""Suite Pack validation: schema checks, natural sort, pairing, supersedes, and path jail.

Never imports or executes agent or hook code; ``hooks.py`` is syntax-checked via ``ast.parse``.
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

from agenttrial.core.models import (
    AdapterConfigBlock,
    ScenarioFileSpec,
    SuiteSpec,
    SuiteValidationResult,
    ValidationIssue,
)
from agenttrial.core.registry import (
    AdapterConfigError,
    AdapterRegistry,
    UnknownAdapterError,
)
from agenttrial.core.schemas import SchemaRegistry, SchemaValidationError

_TASK_STEM_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_NATURAL_CHUNK_RE = re.compile(r"(\d+)")


def natural_sort_key(text: str) -> tuple[tuple[int, int | str], ...]:
    """Return a sort key placing ``task_2`` before ``task_10``."""
    parts = _NATURAL_CHUNK_RE.split(text)
    key: list[tuple[int, int | str]] = []
    for part in parts:
        if not part:
            continue
        if part.isdigit():
            key.append((0, int(part)))
        else:
            key.append((1, part))
    return tuple(key)


def resolve_contained_path(root: Path, relative: str) -> Path:
    """Resolve ``relative`` strictly inside ``root`` (rejects ``..`` and escaping symlinks)."""
    if not relative or "\x00" in relative:
        msg = f"invalid relative path: {relative!r}"
        raise ValueError(msg)
    rel_path = Path(relative)
    if rel_path.is_absolute():
        msg = f"absolute path not allowed: {relative!r}"
        raise ValueError(msg)
    root_resolved = root.resolve()
    candidate = (root / rel_path).resolve()
    if not candidate.is_relative_to(root_resolved):
        msg = f"path escapes suite root: {relative!r}"
        raise ValueError(msg)
    return candidate


def _check_invariant_hook(
    suite_dir: Path,
    hook_spec: str,
    issues: list[ValidationIssue],
) -> None:
    if ":" not in hook_spec:
        issues.append(
            ValidationIssue(
                code="E_HOOK_SPEC",
                path="gate.invariant_hook",
                message=f"expected '<rel_path>:<function_name>', got {hook_spec!r}",
            )
        )
        return
    rel_path_str, func_name = hook_spec.rsplit(":", 1)
    if not rel_path_str or not func_name or not func_name.isidentifier():
        issues.append(
            ValidationIssue(
                code="E_HOOK_SPEC",
                path="gate.invariant_hook",
                message=f"invalid hook target {hook_spec!r}",
            )
        )
        return
    try:
        hook_path = resolve_contained_path(suite_dir, rel_path_str)
    except ValueError as exc:
        issues.append(
            ValidationIssue(code="E_PATH_ESCAPE", path="gate.invariant_hook", message=str(exc))
        )
        return
    if not hook_path.is_file():
        issues.append(
            ValidationIssue(
                code="E_HOOK_MISSING",
                path=rel_path_str,
                message=f"invariant hook file does not exist: {rel_path_str}",
            )
        )
        return
    try:
        source = hook_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=rel_path_str)
    except (OSError, UnicodeDecodeError, SyntaxError) as exc:
        issues.append(
            ValidationIssue(
                code="E_HOOK_SYNTAX",
                path=rel_path_str,
                message=f"failed to parse invariant hook without executing: {exc}",
            )
        )
        return
    has_func = any(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name
        for node in tree.body
    )
    if not has_func:
        issues.append(
            ValidationIssue(
                code="E_HOOK_FUNC_MISSING",
                path=rel_path_str,
                message=f"function {func_name!r} not defined at top level of {rel_path_str}",
            )
        )


def _contains_repeat_placeholder(value: object) -> bool:
    if isinstance(value, str):
        return "{i}" in value
    if isinstance(value, list):
        return any(_contains_repeat_placeholder(item) for item in value)
    if isinstance(value, dict):
        return any(_contains_repeat_placeholder(v) for v in value.values())
    return False


def _validate_adapter_block(
    adapter_registry: AdapterRegistry,
    kind: str,
    path: str,
    block: AdapterConfigBlock,
    issues: list[ValidationIssue],
) -> None:
    try:
        adapter_registry.validate_block(kind, block)
    except UnknownAdapterError as exc:
        issues.append(ValidationIssue(code="E_UNKNOWN_ADAPTER", path=path, message=str(exc)))
    except AdapterConfigError as exc:
        issues.append(ValidationIssue(code="E_ADAPTER_CONFIG_INVALID", path=path, message=str(exc)))


def _validate_scenarios(
    suite_dir: Path,
    scenarios_rel: str,
    task_ids: list[str],
    registry: SchemaRegistry,
    issues: list[ValidationIssue],
    *,
    has_invariant_hook: bool = False,
) -> None:
    try:
        scenarios_dir = resolve_contained_path(suite_dir, scenarios_rel)
    except ValueError as exc:
        issues.append(
            ValidationIssue(code="E_PATH_ESCAPE", path="gate.scenarios_dir", message=str(exc))
        )
        return
    if not scenarios_dir.is_dir():
        issues.append(
            ValidationIssue(
                code="E_MISSING_SCENARIOS_DIR",
                path=scenarios_rel,
                message=f"scenarios directory not found: {scenarios_rel}",
            )
        )
        return

    scenario_files: dict[str, Path] = {}
    for entry in sorted(scenarios_dir.glob("*.json"), key=lambda p: natural_sort_key(p.stem)):
        try:
            resolved = resolve_contained_path(suite_dir, f"{scenarios_rel}/{entry.name}")
        except ValueError as exc:
            issues.append(
                ValidationIssue(
                    code="E_PATH_ESCAPE",
                    path=f"{scenarios_rel}/{entry.name}",
                    message=str(exc),
                )
            )
            continue
        if resolved.is_file():
            scenario_files[entry.stem] = resolved

    task_set = set(task_ids)
    scenario_set = set(scenario_files.keys())
    for missing in sorted(task_set - scenario_set, key=natural_sort_key):
        issues.append(
            ValidationIssue(
                code="E_PAIRING_MISMATCH",
                path=f"{scenarios_rel}/{missing}.json",
                message=f"task {missing!r} has no matching scenario file",
            )
        )
    for extra in sorted(scenario_set - task_set, key=natural_sort_key):
        issues.append(
            ValidationIssue(
                code="E_PAIRING_MISMATCH",
                path=f"{scenarios_rel}/{extra}.json",
                message=f"scenario file {extra!r} has no matching task prompt",
            )
        )

    earlier_scenario_ids: set[str] = set()
    all_seen_ids: set[str] = set()

    for task_id in task_ids:
        scenario_path = scenario_files.get(task_id)
        if scenario_path is None:
            continue
        rel_display = f"{scenarios_rel}/{scenario_path.name}"
        try:
            scenario_file: ScenarioFileSpec = registry.load_file("scenario", scenario_path)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, SchemaValidationError) as exc:
            issues.append(
                ValidationIssue(code="E_SCHEMA_INVALID", path=rel_display, message=str(exc))
            )
            continue

        if scenario_file.task_id != task_id:
            issues.append(
                ValidationIssue(
                    code="E_TASK_ID_MISMATCH",
                    path=rel_display,
                    message=(
                        f"scenario task_id {scenario_file.task_id!r} "
                        f"does not match filename stem {task_id!r}"
                    ),
                )
            )

        raw_scenario_doc = json.loads(scenario_path.read_text(encoding="utf-8"))
        raw_scenarios = raw_scenario_doc.get("scenarios", [])
        current_task_ids: set[str] = set()
        for sc_idx, scenario in enumerate(scenario_file.scenarios):
            full_id = f"{task_id}:{scenario.name}"
            if full_id in all_seen_ids:
                issues.append(
                    ValidationIssue(
                        code="E_DUPLICATE_SCENARIO_ID",
                        path=rel_display,
                        message=f"duplicate scenario ID: {full_id}",
                    )
                )
            else:
                all_seen_ids.add(full_id)
                current_task_ids.add(full_id)

            for target in scenario.supersedes:
                if target not in earlier_scenario_ids:
                    issues.append(
                        ValidationIssue(
                            code="E_INVALID_SUPERSEDES",
                            path=rel_display,
                            message=(
                                f"scenario {full_id!r} supersedes {target!r}, "
                                "which does not exist in a strictly earlier task"
                            ),
                        )
                    )

            if scenario.run_hook and not has_invariant_hook:
                issues.append(
                    ValidationIssue(
                        code="E_HOOK_NOT_CONFIGURED",
                        path=rel_display,
                        message=(
                            f"scenario {full_id!r} sets run_hook=true, "
                            "but gate.invariant_hook is not configured"
                        ),
                    )
                )

            raw_steps = (
                raw_scenarios[sc_idx].get("steps", [])
                if sc_idx < len(raw_scenarios)
                else []
            )
            for step_idx, step in enumerate(scenario.steps):
                raw_step = raw_steps[step_idx] if step_idx < len(raw_steps) else {}
                if "repeat" not in raw_step and (
                    _contains_repeat_placeholder(step.request)
                    or (step.has_expect_data and _contains_repeat_placeholder(step.expect_data))
                ):
                    issues.append(
                        ValidationIssue(
                            code="E_REPEAT_PLACEHOLDER",
                            path=rel_display,
                            message=(
                                f"scenario {full_id!r} step {step_idx} uses '{{i}}' "
                                "without repeat set"
                            ),
                        )
                    )

        earlier_scenario_ids.update(current_task_ids)


def validate_suite(
    suite_dir: Path,
    registry: SchemaRegistry | None = None,
    adapter_registry: AdapterRegistry | None = None,
) -> SuiteValidationResult:
    """Validate a Suite Pack directory without executing agent or hook code."""
    reg = registry if registry is not None else SchemaRegistry()
    issues: list[ValidationIssue] = []

    if not suite_dir.is_dir():
        issues.append(
            ValidationIssue(
                code="E_SUITE_DIR_MISSING",
                path=".",
                message=f"suite directory does not exist: {suite_dir}",
            )
        )
        return SuiteValidationResult(
            valid=False,
            suite_id=None,
            task_ids=(),
            issues=tuple(issues),
            suite=None,
        )

    try:
        manifest_path = resolve_contained_path(suite_dir, "suite.json")
    except ValueError as exc:
        issues.append(ValidationIssue(code="E_PATH_ESCAPE", path="suite.json", message=str(exc)))
        return SuiteValidationResult(
            valid=False,
            suite_id=None,
            task_ids=(),
            issues=tuple(issues),
            suite=None,
        )

    if not manifest_path.is_file():
        issues.append(
            ValidationIssue(
                code="E_MISSING_MANIFEST",
                path="suite.json",
                message="suite.json not found in suite directory",
            )
        )
        return SuiteValidationResult(
            valid=False,
            suite_id=None,
            task_ids=(),
            issues=tuple(issues),
            suite=None,
        )

    try:
        suite: SuiteSpec = reg.load_file("suite", manifest_path)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, SchemaValidationError) as exc:
        issues.append(ValidationIssue(code="E_SCHEMA_INVALID", path="suite.json", message=str(exc)))
        return SuiteValidationResult(
            valid=False,
            suite_id=None,
            task_ids=(),
            issues=tuple(issues),
            suite=None,
        )

    if suite.standing_brief is not None:
        try:
            brief_path = resolve_contained_path(suite_dir, suite.standing_brief)
            if not brief_path.is_file():
                issues.append(
                    ValidationIssue(
                        code="E_MISSING_STANDING_BRIEF",
                        path=suite.standing_brief,
                        message=f"standing_brief file not found: {suite.standing_brief}",
                    )
                )
        except ValueError as exc:
            issues.append(
                ValidationIssue(code="E_PATH_ESCAPE", path="standing_brief", message=str(exc))
            )

    task_ids: list[str] = []
    try:
        tasks_dir = resolve_contained_path(suite_dir, suite.tasks_dir)
    except ValueError as exc:
        issues.append(ValidationIssue(code="E_PATH_ESCAPE", path="tasks.dir", message=str(exc)))
        tasks_dir = None

    if tasks_dir is not None:
        if not tasks_dir.is_dir():
            issues.append(
                ValidationIssue(
                    code="E_MISSING_TASKS_DIR",
                    path=suite.tasks_dir,
                    message=f"tasks directory not found: {suite.tasks_dir}",
                )
            )
        else:
            task_files = sorted(tasks_dir.glob("*.md"), key=lambda p: natural_sort_key(p.stem))
            for task_file in task_files:
                rel = f"{suite.tasks_dir}/{task_file.name}"
                try:
                    resolved = resolve_contained_path(suite_dir, rel)
                except ValueError as exc:
                    issues.append(ValidationIssue(code="E_PATH_ESCAPE", path=rel, message=str(exc)))
                    continue
                if not resolved.is_file():
                    continue
                if not _TASK_STEM_RE.match(task_file.stem):
                    issues.append(
                        ValidationIssue(
                            code="E_INVALID_TASK_ID",
                            path=rel,
                            message=f"invalid task stem {task_file.stem!r}",
                        )
                    )
                    continue
                task_ids.append(task_file.stem)
            if not task_ids:
                issues.append(
                    ValidationIssue(
                        code="E_NO_TASKS",
                        path=suite.tasks_dir,
                        message=f"no valid task markdown files found in {suite.tasks_dir}",
                    )
                )

    if adapter_registry is not None:
        _validate_adapter_block(
            adapter_registry,
            "smoke_check",
            "smoke_check",
            suite.smoke_check,
            issues,
        )
        _validate_adapter_block(
            adapter_registry,
            "gate",
            "gate",
            suite.gate,
            issues,
        )
        for idx, metric_block in enumerate(suite.metrics):
            _validate_adapter_block(
                adapter_registry,
                "metrics",
                f"metrics[{idx}]",
                metric_block,
                issues,
            )

    invariant_hook = suite.gate.config.get("invariant_hook")
    has_invariant_hook = isinstance(invariant_hook, str) and bool(invariant_hook.strip())

    scenarios_rel = suite.gate.config.get("scenarios_dir")
    if isinstance(scenarios_rel, str):
        _validate_scenarios(
            suite_dir,
            scenarios_rel,
            task_ids,
            reg,
            issues,
            has_invariant_hook=has_invariant_hook,
        )

    if isinstance(invariant_hook, str):
        _check_invariant_hook(suite_dir, invariant_hook, issues)

    return SuiteValidationResult(
        valid=not issues,
        suite_id=suite.suite_id,
        task_ids=tuple(task_ids),
        issues=tuple(issues),
        suite=suite,
    )
