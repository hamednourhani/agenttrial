"""Deterministic, honest report generator for ``agenttrial report``.

Reads only ``snapshot/provenance.json``, ``snapshot/suite.json``,
``treatments/*/treatment.json``, and ``run-log.jsonl`` (never ``.workspaces/`` or
``.logs/``). Contains no generation timestamps and no local paths so regenerating
from an unchanged log produces byte-identical ``REPORT.md`` output.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from agenttrial.contracts.types import TreatmentSpec
from agenttrial.core import (
    EventLogger,
    ExperimentNoteEvent,
    IterationFinishedEvent,
    PathScrubber,
    ProvenanceSpec,
    SchemaRegistry,
    SuiteSpec,
    TaskFinishedEvent,
    TaskStartedEvent,
    load_treatment,
    natural_sort_key,
)


def _format_cost(cost: float | None) -> str:
    return "n/a" if cost is None else f"${cost:.4f}"


def _sanitize_md_cell(text: str) -> str:
    collapsed = " ".join(text.split())
    return collapsed.replace("|", "\\|")


def compute_mttr_episodes(
    iterations: Sequence[IterationFinishedEvent],
) -> list[dict[str, Any]]:
    """Compute per-episode MTTR metrics for one ``(arm, run_id)`` stream.

    Each episode starts at the first iteration containing non-empty
    ``regression_task_ids`` and ends at the first subsequent iteration with
    zero regressions (or remains open with ``resolved=False``).
    """
    ordered = sorted(
        iterations,
        key=lambda e: (natural_sort_key(e.task_id), e.attempt, e.iteration),
    )
    episodes: list[dict[str, Any]] = []
    active: list[IterationFinishedEvent] | None = None
    regressed_ids: set[str] = set()

    for ev in ordered:
        has_reg = bool(ev.regression_task_ids)
        if active is None and has_reg:
            active = [ev]
            regressed_ids = set(ev.regression_task_ids)
        elif active is not None:
            active.append(ev)
            regressed_ids.update(ev.regression_task_ids)
            if not has_reg:
                costs = [item.cost_usd for item in active]
                total_cost = None if any(c is None for c in costs) else float(
                    sum(c for c in costs if c is not None)
                )
                episodes.append(
                    {
                        "start_task_id": active[0].task_id,
                        "start_attempt": active[0].attempt,
                        "start_iteration": active[0].iteration,
                        "end_task_id": ev.task_id,
                        "end_attempt": ev.attempt,
                        "end_iteration": ev.iteration,
                        "resolved": True,
                        "iterations": len(active),
                        "tokens": sum(item.input_tokens + item.output_tokens for item in active),
                        "cost_usd": total_cost,
                        "wall_time_ms": sum(item.wall_time_ms for item in active),
                        "regression_task_ids": sorted(regressed_ids, key=natural_sort_key),
                    }
                )
                active = None
                regressed_ids = set()

    if active is not None:
        costs = [item.cost_usd for item in active]
        total_cost = None if any(c is None for c in costs) else float(
            sum(c for c in costs if c is not None)
        )
        episodes.append(
            {
                "start_task_id": active[0].task_id,
                "start_attempt": active[0].attempt,
                "start_iteration": active[0].iteration,
                "end_task_id": active[-1].task_id,
                "end_attempt": active[-1].attempt,
                "end_iteration": active[-1].iteration,
                "resolved": False,
                "iterations": len(active),
                "tokens": sum(item.input_tokens + item.output_tokens for item in active),
                "cost_usd": total_cost,
                "wall_time_ms": sum(item.wall_time_ms for item in active),
                "regression_task_ids": sorted(regressed_ids, key=natural_sort_key),
            }
        )

    return episodes


def _snapshot_task_ids(experiment_dir: Path, suite: SuiteSpec) -> list[str]:
    tasks_dir = experiment_dir / "snapshot" / suite.tasks_dir
    if not tasks_dir.is_dir():
        return []
    return sorted((p.stem for p in tasks_dir.glob("*.md") if p.is_file()), key=natural_sort_key)


def _load_treatments(experiment_dir: Path, registry: SchemaRegistry) -> dict[str, TreatmentSpec]:
    treatments_dir = experiment_dir / "treatments"
    found: dict[str, TreatmentSpec] = {}
    if not treatments_dir.is_dir():
        return found
    for arm_dir in sorted(p for p in treatments_dir.iterdir() if p.is_dir()):
        if (arm_dir / "treatment.json").is_file():
            found[arm_dir.name] = load_treatment(experiment_dir, arm_dir.name, registry)
    return found


def build_report_data(
    experiment_dir: Path,
    registry: SchemaRegistry | None = None,
) -> dict[str, Any]:
    """Build deterministic JSON-serializable report data for ``experiment_dir``."""
    reg = registry if registry is not None else SchemaRegistry()
    provenance: ProvenanceSpec = reg.load_file(
        "provenance",
        experiment_dir / "snapshot" / "provenance.json",
    )
    suite: SuiteSpec = reg.load_file("suite", experiment_dir / "snapshot" / "suite.json")
    all_task_ids = _snapshot_task_ids(experiment_dir, suite)
    treatments = _load_treatments(experiment_dir, reg)

    events = EventLogger(experiment_dir / "run-log.jsonl", PathScrubber(), reg).read_events()

    iters_by_key: dict[tuple[str, str], list[IterationFinishedEvent]] = {}
    finished_by_key: dict[tuple[str, str], dict[str, TaskFinishedEvent]] = {}
    notes_list: list[dict[str, Any]] = []
    seen_replicates: set[tuple[str, str]] = set()
    initial_limits: dict[str, int | float] | None = None

    for event in events:
        key = (event.arm, event.run_id)
        if isinstance(event, TaskStartedEvent):
            seen_replicates.add(key)
            if initial_limits is None:
                initial_limits = {
                    "max_iters": event.limits.max_iters,
                    "max_task_tokens": event.limits.max_task_tokens,
                    "auto_smoke_retries": event.limits.auto_smoke_retries,
                    "step_cap": event.limits.step_cap,
                }
                if event.request_timeout is not None:
                    initial_limits["request_timeout"] = event.request_timeout
                if event.provider_retries is not None:
                    initial_limits["provider_retries"] = event.provider_retries
        elif isinstance(event, IterationFinishedEvent):
            seen_replicates.add(key)
            iters_by_key.setdefault(key, []).append(event)
        elif isinstance(event, TaskFinishedEvent):
            seen_replicates.add(key)
            finished_by_key.setdefault(key, {})[event.task_id] = event
        elif isinstance(event, ExperimentNoteEvent):
            seen_replicates.add(key)
            notes_list.append(
                {
                    "arm": event.arm,
                    "run_id": event.run_id,
                    "task_id": event.task_id,
                    "note_kind": event.note_kind,
                    "message": event.message,
                }
            )

    for arm in sorted(treatments.keys()):
        if not any(k[0] == arm for k in seen_replicates):
            seen_replicates.add((arm, "run-01"))

    arms_out: list[dict[str, Any]] = []
    tasks_out: list[dict[str, Any]] = []

    for arm, run_id in sorted(seen_replicates):
        treatment = treatments.get(arm)
        rep_iters = iters_by_key.get((arm, run_id), [])
        rep_finished = finished_by_key.get((arm, run_id), {})
        inherited = (
            set(treatment.forked_from.inherited_task_ids)
            if treatment is not None and treatment.forked_from is not None
            else set()
        )

        total_in = sum(e.input_tokens for e in rep_iters)
        total_cached = sum(e.cached_tokens for e in rep_iters)
        total_out = sum(e.output_tokens for e in rep_iters)
        total_wall = sum(e.wall_time_ms for e in rep_iters)
        costs = [e.cost_usd for e in rep_iters]
        total_cost = (
            None
            if not costs or any(c is None for c in costs)
            else float(sum(c for c in costs if c is not None))
        )
        mttr_episodes = compute_mttr_episodes(rep_iters)

        passed_count = 0
        for task_id in all_task_ids:
            tf = rep_finished.get(task_id)
            t_iters = [e for e in rep_iters if e.task_id == task_id]
            t_in = sum(e.input_tokens for e in t_iters)
            t_cached = sum(e.cached_tokens for e in t_iters)
            t_out = sum(e.output_tokens for e in t_iters)
            t_wall = sum(e.wall_time_ms for e in t_iters)
            t_costs = [e.cost_usd for e in t_iters]
            t_cost = (
                None
                if not t_costs or any(c is None for c in t_costs)
                else float(sum(c for c in t_costs if c is not None))
            )

            if tf is not None:
                status = "passed" if tf.passed else tf.stop_reason
                if tf.passed:
                    passed_count += 1
                iterations_count = len(t_iters)
                regressions = list(tf.regression_task_ids)
                stop_reason: str | None = tf.stop_reason
            elif task_id in inherited:
                status = "inherited"
                iterations_count = 0
                regressions = []
                stop_reason = None
            elif t_iters:
                status = "incomplete"
                iterations_count = len(t_iters)
                regressions = sorted(
                    {r for e in t_iters for r in e.regression_task_ids},
                    key=natural_sort_key,
                )
                stop_reason = None
            else:
                status = "pending"
                iterations_count = 0
                regressions = []
                stop_reason = None

            tasks_out.append(
                {
                    "arm": arm,
                    "run_id": run_id,
                    "task_id": task_id,
                    "status": status,
                    "stop_reason": stop_reason,
                    "iterations": iterations_count,
                    "input_tokens": t_in,
                    "cached_tokens": t_cached,
                    "output_tokens": t_out,
                    "cost_usd": t_cost,
                    "wall_time_ms": t_wall,
                    "regression_task_ids": regressions,
                }
            )

        forked_info = (
            None
            if treatment is None or treatment.forked_from is None
            else {
                "experiment_id": treatment.forked_from.experiment_id,
                "arm": treatment.forked_from.arm,
                "run_id": treatment.forked_from.run_id,
                "task_id": treatment.forked_from.task_id,
                "inherited_task_ids": list(treatment.forked_from.inherited_task_ids),
            }
        )

        served_models = sorted(
            {e.served_model for e in rep_iters if e.served_model is not None}
        )

        arms_out.append(
            {
                "arm": arm,
                "run_id": run_id,
                "description": treatment.description if treatment is not None else None,
                "reasoning_effort": (
                    treatment.agent_config.get("reasoning_effort")
                    if treatment is not None
                    else None
                ),
                "agent": treatment.agent if treatment is not None else "unknown",
                "model": treatment.model if treatment is not None else None,
                "served_models": served_models,
                "passed": passed_count,
                "inherited": len(inherited),
                "total_tasks": len(all_task_ids),
                "input_tokens": total_in,
                "cached_tokens": total_cached,
                "output_tokens": total_out,
                "cost_usd": total_cost,
                "wall_time_ms": total_wall,
                "mttr_episodes": mttr_episodes,
                "forked_from": forked_info,
            }
        )

    return {
        "experiment_id": provenance.experiment_id,
        "suite_id": provenance.suite.suite_id,
        "suite_sha256": provenance.suite.sha256,
        "suite_git_commit": provenance.suite.git_commit,
        "suite_git_dirty": provenance.suite.git_dirty,
        "runner_version": provenance.runner.version,
        "runner_git_commit": provenance.runner.git_commit,
        "initial_limits": initial_limits,
        "arms": arms_out,
        "tasks": tasks_out,
        "notes": notes_list,
    }


def render_report_markdown(data: dict[str, Any]) -> str:
    """Render deterministic ``REPORT.md`` with no timestamps or local paths."""
    lines = [
        f"# Experiment Report: `{data['experiment_id']}`",
        "",
        "## Provenance",
        "",
        f"- **Suite:** `{data['suite_id']}` (sha256: `{data['suite_sha256']}`)",
        f"- **Suite git commit:** `{data['suite_git_commit']}` "
        f"(dirty: `{data['suite_git_dirty']}`)",
        f"- **Runner:** `agenttrial` `{data['runner_version']}` (`{data['runner_git_commit']}`)",
    ]
    if data.get("initial_limits"):
        lim = data["initial_limits"]
        lim_parts = [
            f"`max_iters={lim['max_iters']}`",
            f"`max_task_tokens={lim['max_task_tokens']}`",
            f"`auto_smoke_retries={lim['auto_smoke_retries']}`",
            f"`step_cap={lim['step_cap']}`",
        ]
        if lim.get("request_timeout") is not None:
            lim_parts.append(f"`request_timeout={lim['request_timeout']}`")
        if lim.get("provider_retries") is not None:
            lim_parts.append(f"`provider_retries={lim['provider_retries']}`")
        lines.append(f"- **Initial limits:** {', '.join(lim_parts)}")
    lines.extend(
        [
            "",
            "## Arms",
            "",
            "| Arm / Run | Agent | Model | Passed | Inherited | Tokens (in/cached/out) "
            "| Cost | Wall (ms) | Notes |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )

    for arm in data["arms"]:
        note_parts: list[str] = []
        if arm.get("description"):
            note_parts.append(_sanitize_md_cell(str(arm["description"])))
        if arm.get("reasoning_effort"):
            note_parts.append(
                f"reasoning_effort={_sanitize_md_cell(str(arm['reasoning_effort']))}"
            )
        if arm["forked_from"] is not None:
            src = arm["forked_from"]
            src_label = (
                f"{src['experiment_id']}/{src['arm']}"
                if src.get("experiment_id")
                else src["arm"]
            )
            note_parts.append(f"Forked from {src_label} at {src['task_id']}")
        arm_note = "; ".join(note_parts) if note_parts else "-"
        model_str = arm["model"] if arm["model"] is not None else "n/a"
        served = arm.get("served_models") or []
        mismatched = [m for m in served if m != arm["model"]]
        if mismatched:
            model_str = f"{model_str} (served: {', '.join(served)})"
        lines.append(
            f"| `{arm['arm']}/{arm['run_id']}` | `{arm['agent']}` | `{model_str}` "
            f"| {arm['passed']}/{arm['total_tasks']} | {arm['inherited']} "
            f"| {arm['input_tokens']}/{arm['cached_tokens']}/{arm['output_tokens']} "
            f"| {_format_cost(arm['cost_usd'])} | {arm['wall_time_ms']} | {arm_note} |"
        )

    lines.extend(
        [
            "",
            "## Tasks",
            "",
            "| Arm / Run | Task | Status | Iters | Tokens (in/cached/out) "
            "| Cost | Wall (ms) | Regressions |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    pending_buf: list[tuple[str, str, str]] = []

    def _flush_md_pending(buf: list[tuple[str, str, str]]) -> None:
        if not buf:
            return
        arm_lbl, run_lbl = buf[0][0], buf[0][1]
        if len(buf) == 1:
            lines.append(
                f"| `{arm_lbl}/{run_lbl}` | `{buf[0][2]}` | `pending` | 0 | 0/0/0 | n/a | 0 | - |"
            )
        else:
            lines.append(
                f"| `{arm_lbl}/{run_lbl}` | `{buf[0][2]}..{buf[-1][2]}` "
                f"| `pending ({len(buf)})` | 0 | 0/0/0 | n/a | 0 | - |"
            )
        buf.clear()

    for task in data["tasks"]:
        arm_lbl, run_lbl = str(task["arm"]), str(task["run_id"])
        if task["status"] == "pending":
            if pending_buf and (pending_buf[0][0], pending_buf[0][1]) != (arm_lbl, run_lbl):
                _flush_md_pending(pending_buf)
            pending_buf.append((arm_lbl, run_lbl, str(task["task_id"])))
            continue
        _flush_md_pending(pending_buf)
        regs = ", ".join(task["regression_task_ids"]) if task["regression_task_ids"] else "-"
        lines.append(
            f"| `{task['arm']}/{task['run_id']}` | `{task['task_id']}` | `{task['status']}` "
            f"| {task['iterations']} "
            f"| {task['input_tokens']}/{task['cached_tokens']}/{task['output_tokens']} "
            f"| {_format_cost(task['cost_usd'])} | {task['wall_time_ms']} | {regs} |"
        )
    _flush_md_pending(pending_buf)

    mttr_rows = [
        (arm["arm"], arm["run_id"], ep)
        for arm in data["arms"]
        for ep in arm["mttr_episodes"]
    ]
    if mttr_rows:
        lines.extend(
            [
                "",
                "## Regression Episodes (MTTR)",
                "",
                "| Arm / Run | Start | End | Resolved | Iters | Tokens | Cost | Wall (ms) |",
                "| --- | --- | --- | --- | --- | --- | --- | --- |",
            ]
        )
        for arm_name, run_id, ep in mttr_rows:
            lines.append(
                f"| `{arm_name}/{run_id}` "
                f"| `{ep['start_task_id']} a{ep['start_attempt']} i{ep['start_iteration']}` "
                f"| `{ep['end_task_id']} a{ep['end_attempt']} i{ep['end_iteration']}` "
                f"| {ep['resolved']} | {ep['iterations']} | {ep['tokens']} "
                f"| {_format_cost(ep['cost_usd'])} | {ep['wall_time_ms']} |"
            )

    if data["notes"]:
        lines.extend(["", "## Notes", ""])
        for note in data["notes"]:
            task_label = note["task_id"] or "-"
            lines.append(
                f"- `{note['arm']}/{note['run_id']}` `{task_label}` "
                f"**{note['note_kind']}**: {note['message']}"
            )

    lines.append("")
    return "\n".join(lines)


def render_report_text(data: dict[str, Any]) -> str:
    """Render concise plain-text report summary for terminal ``stdout``."""
    lines = [
        f"Experiment: {data['experiment_id']} (suite={data['suite_id']})",
    ]
    tasks_by_arm: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for task in data["tasks"]:
        key = (str(task["arm"]), str(task["run_id"]))
        tasks_by_arm.setdefault(key, []).append(task)

    for arm in data["arms"]:
        fork_suffix = ""
        if arm["forked_from"] is not None:
            src = arm["forked_from"]
            src_label = (
                f"{src['experiment_id']}/{src['arm']}"
                if src.get("experiment_id")
                else src["arm"]
            )
            fork_suffix = f" [Forked from {src_label} at {src['task_id']}]"
        desc_suffix = f" - {arm['description']}" if arm.get("description") else ""
        lines.append(
            f"  {arm['arm']}/{arm['run_id']}: "
            f"passed={arm['passed']}/{arm['total_tasks']} "
            f"inherited={arm['inherited']} "
            f"tokens={arm['input_tokens']:,}/{arm['cached_tokens']:,}/{arm['output_tokens']:,} "
            f"(in/cached/out) "
            f"cost={_format_cost(arm['cost_usd'])}{fork_suffix}{desc_suffix}"
        )
        arm_tasks = tasks_by_arm.get((str(arm["arm"]), str(arm["run_id"])), [])
        pending_buf: list[str] = []

        def _flush_pending(arm_label: str, run_label: str, buf: list[str]) -> None:
            if not buf:
                return
            if len(buf) == 1:
                lines.append(f"    {arm_label}/{run_label}: ... (1 pending: {buf[0]})")
            else:
                lines.append(
                    f"    {arm_label}/{run_label}: ... ({len(buf)} pending: {buf[0]}..{buf[-1]})"
                )
            buf.clear()

        for task in arm_tasks:
            if task["status"] == "pending":
                pending_buf.append(str(task["task_id"]))
                continue
            _flush_pending(str(arm["arm"]), str(arm["run_id"]), pending_buf)
            reg_ids = task.get("regression_task_ids") or []
            reg_suffix = f", regressions={','.join(reg_ids)}" if reg_ids else ""
            lines.append(
                f"    {task['arm']}/{task['run_id']} {task['task_id']}: "
                f"{task['status']} (iters={task['iterations']}, "
                f"cost={_format_cost(task['cost_usd'])}{reg_suffix})"
            )
        _flush_pending(str(arm["arm"]), str(arm["run_id"]), pending_buf)
    return "\n".join(lines)


def write_report_markdown(experiment_dir: Path, data: dict[str, Any]) -> Path:
    """Atomically write ``REPORT.md`` inside ``experiment_dir`` (never touches ``README.md``)."""
    content = render_report_markdown(data)
    report_path = experiment_dir / "REPORT.md"
    fd, tmp_name = tempfile.mkstemp(dir=experiment_dir, prefix=".REPORT.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp_name, 0o644)
        os.replace(tmp_name, report_path)
    except OSError:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
    return report_path
