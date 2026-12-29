"""REPORT.md for one run: what happened, verbatim. No labels, no averaging across arms."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from agenttrial.flowio.blueprint import AGENT_STAGE, GATE_STAGE

logger = logging.getLogger(__name__)


def _load(path: Path) -> dict[str, Any]:
    """A damaged or missing file is reported (log and the report text), never read as empty."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        logger.warning("cannot read %s (%s)", path.name, type(exc).__name__)
        return {"unreadable": path.name}
    return raw if isinstance(raw, dict) else {"unreadable": path.name}


def _attempts(unit_dir: Path, stage: str) -> list[tuple[int, int, dict[str, Any]]]:
    rows = []
    for path in sorted((unit_dir / stage).glob("**/attempt-*/result/result.json")):
        rnd = (
            int(path.parent.parent.parent.name.split("-")[1])
            if "round-" in path.parent.parent.parent.name
            else 0
        )
        rows.append((rnd, int(path.parent.parent.name.split("-")[1]), _load(path)))
    return sorted(rows, key=lambda r: (r[0], r[1]))


def task_rows(run_dir: Path) -> list[dict[str, Any]]:
    """One row per task: rounds, final gate status, tokens, cost, regressions, first pass round."""
    out: list[dict[str, Any]] = []
    base = run_dir / "results" / "tasks"
    for unit_dir in sorted(base.glob("*")) if base.is_dir() else []:
        gates = _attempts(unit_dir, GATE_STAGE)
        usage = [r[2].get("usage") or {} for r in _attempts(unit_dir, AGENT_STAGE)]
        regress = set()
        for _, _, res in gates:
            regress.update((res.get("details") or {}).get("regression_ids", []))
        cost = [u["cost"] for u in usage if "cost" in u]
        last = gates[-1][2] if gates else {}
        first_pass = next(
            (i for i, (_, _, r) in enumerate(gates, 1) if r.get("status") == "pass"), None
        )
        out.append(
            {
                "task": unit_dir.name,
                "rounds": len(gates),
                "final_gate": last.get("status", "not run"),
                "summary": last.get("summary", ""),
                "first_pass_round": first_pass,
                "tokens_in": sum(int(u.get("tokens_in", 0)) for u in usage),
                "tokens_out": sum(int(u.get("tokens_out", 0)) for u in usage),
                "cost": round(sum(cost), 6) if len(cost) == len(usage) and usage else None,
                "regression_ids": sorted(regress),
            }
        )
    return out


def render_report(exp_name: str, arm: str, run_id: str, run_dir: Path) -> str:
    raw = _load(run_dir / "state.yaml")
    state = raw.get("spec", {})
    rows = task_rows(run_dir)
    done = [t for t in state.get("tasks_done", []) if t not in ("setup", "finish")]
    lines = [f"# Report: {exp_name} / {arm} / {run_id}", ""]
    if "unreadable" in raw:
        lines.append(
            "WARNING: the run state could not be read; the numbers below may be incomplete"
        )
    lines.append(f"Tasks finished: {len(done)}")
    lines.append(
        f"Stalled: {bool(state.get('stalled'))}  Stop reason: {state.get('stop_reason') or '-'}"
    )
    lines += [
        "",
        "| task | rounds | gate | first pass | in | out | cost USD | regressions |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        cost = "n/a" if r["cost"] is None else f"{r['cost']:.4f}"
        reg = ", ".join(r["regression_ids"]) or "-"
        lines.append(
            f"| {r['task']} | {r['rounds']} | {r['final_gate']} | {r['first_pass_round'] or '-'} "
            f"| {r['tokens_in']} | {r['tokens_out']} | {cost} | {reg} |"
        )
    total_in, total_out = sum(r["tokens_in"] for r in rows), sum(r["tokens_out"] for r in rows)
    costs = [r["cost"] for r in rows]
    total_cost = "n/a" if not rows or any(c is None for c in costs) else f"{sum(costs):.4f}"
    lines += [
        "",
        f"Totals: tokens in {total_in}, tokens out {total_out}, cost USD {total_cost}",
        "",
    ]
    lines.append("Cost is n/a when the price is unknown. One run is one sample.")
    return "\n".join(lines) + "\n"
