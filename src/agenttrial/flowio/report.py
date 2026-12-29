"""REPORT.md for one run: what happened, verbatim. No labels, no averaging across arms.

Built from record.jsonl only. It knows no stage by name: the stage that ends a loop is marked in
the record (`decides`), and usage is summed over every stage that reports it.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def _load(path: Path) -> dict[str, Any]:
    """A damaged or missing file is reported (log and the report text), never read as empty."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        logger.warning("cannot read %s (%s)", path.name, type(exc).__name__)
        return {"unreadable": path.name}
    return raw if isinstance(raw, dict) else {"unreadable": path.name}


def _records(run_dir: Path) -> tuple[list[dict[str, Any]], bool]:
    """The recorded rows, and whether the file could be read in full."""
    path = run_dir / "results" / "record.jsonl"
    if not path.is_file():
        return [], True
    rows: list[dict[str, Any]] = []
    ok = True
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            logger.warning("record.jsonl has a line that is not JSON")
            ok = False
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows, ok


def task_rows(run_dir: Path) -> list[dict[str, Any]]:
    """One row per unit that ran stages: rounds, how the deciding stage ended, tokens, cost."""
    rows, _ = _records(run_dir)
    stages = [r for r in rows if r.get("event") == "stage"]
    units = list(dict.fromkeys(r["unit"] for r in stages))
    out: list[dict[str, Any]] = []
    for unit in units:
        mine = [r for r in stages if r["unit"] == unit]
        deciders = [r for r in mine if r.get("decides")]
        usage = [r["usage"] for r in mine if isinstance(r.get("usage"), dict)]
        cost = [u["cost"] for u in usage if "cost" in u]
        first_pass = next(
            (i for i, r in enumerate(deciders, 1) if r["status"] == "pass"),
            None,
        )
        out.append(
            {
                "task": unit,
                "rounds": len(deciders),
                "final": deciders[-1]["status"] if deciders else "-",
                "summary": deciders[-1]["summary"] if deciders else "",
                "first_pass_round": first_pass,
                "tokens_in": sum(int(u.get("tokens_in", 0)) for u in usage),
                "tokens_out": sum(int(u.get("tokens_out", 0)) for u in usage),
                "reported": bool(usage),
                "cost": round(sum(cost), 6) if usage and len(cost) == len(usage) else None,
            }
        )
    return out


def render_report(exp_name: str, arm: str, run_id: str, run_dir: Path) -> str:
    raw = _load(run_dir / "state.yaml")
    state = raw.get("spec", {})
    rows = task_rows(run_dir)
    _, complete = _records(run_dir)
    done = [t for t in state.get("tasks_done", []) if t not in ("setup", "finish")]
    lines = [f"# Report: {exp_name} / {arm} / {run_id}", ""]
    if "unreadable" in raw or not complete:
        lines.append("WARNING: a run file could not be read; the numbers below may be incomplete")
    lines.append(f"Tasks finished: {len(done)}")
    lines.append(
        f"Stalled: {bool(state.get('stalled'))}  Stop reason: {state.get('stop_reason') or '-'}"
    )
    lines += [
        "",
        "| unit | rounds | deciding stage ended | first pass | in | out | cost USD |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        cost = "-" if not r["reported"] else "n/a" if r["cost"] is None else f"{r['cost']:.4f}"
        lines.append(
            f"| {r['task']} | {r['rounds']} | {r['final']} | {r['first_pass_round'] or '-'} "
            f"| {r['tokens_in']} | {r['tokens_out']} | {cost} |"
        )
    total_in, total_out = sum(r["tokens_in"] for r in rows), sum(r["tokens_out"] for r in rows)
    costs = [r["cost"] for r in rows if r["reported"]]
    total_cost = "n/a" if not costs or None in costs else f"{sum(costs):.4f}"
    lines += [
        "",
        f"Totals: tokens in {total_in}, tokens out {total_out}, cost USD {total_cost}",
        "",
        "Usage is what the stages reported about themselves. Cost is n/a when a stage reported "
        "usage without a cost. Per-stage details are in results/record.jsonl. "
        "One run is one sample.",
    ]
    return "\n".join(lines) + "\n"
