"""REPORT.md for one run: what happened, verbatim. No labels, no averaging across arms.

Built from record.jsonl only. It knows no stage by name: loops are marked in the record
(`try`, `decided`), and every number a stage reports under `usage` is summed by its own key
name (the report does not know what the keys mean).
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


def _num(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def task_rows(run_dir: Path) -> list[dict[str, Any]]:
    """One row per unit that ran stages: tries, how its last loop stage ended, usage by key."""
    rows, _ = _records(run_dir)
    stages = [r for r in rows if r.get("event") == "stage"]
    events = [r for r in rows if r.get("event") in ("try", "decided")]
    units = list(dict.fromkeys(r["unit"] for r in stages))
    out: list[dict[str, Any]] = []
    for unit in units:
        mine = [r for r in stages if r["unit"] == unit]
        in_loop = [r for r in mine if r.get("loop")]
        tries = [r for r in events if r["unit"] == unit and r["event"] == "try" and r["top"]]
        passed = [r for r in events if r["unit"] == unit and r["event"] == "decided" and r["top"]]
        usage: dict[str, float] = {}
        for r in mine:
            if isinstance(r.get("usage"), dict):
                for key, val in r["usage"].items():
                    if _num(val):
                        usage[key] = usage.get(key, 0) + val
        first_pass = passed[0]["try"] if passed else None
        out.append(
            {
                "task": unit,
                "tries": len(tries),
                "final": in_loop[-1]["status"] if in_loop else "-",
                "summary": in_loop[-1]["summary"] if in_loop else "",
                "first_pass_try": first_pass,
                "usage": usage,
            }
        )
    return out


def _fmt(value: float | None) -> str:
    if value is None:
        return "-"
    return str(int(value)) if float(value).is_integer() else f"{value:.4f}"


def render_report(exp_name: str, arm: str, run_id: str, run_dir: Path) -> str:
    raw = _load(run_dir / "state.yaml")
    state = raw.get("spec", {})
    rows = task_rows(run_dir)
    _, complete = _records(run_dir)
    done = [t for t in state.get("tasks_done", []) if t not in ("setup", "finish")]
    keys = sorted({k for r in rows for k in r["usage"]})
    lines = [f"# Report: {exp_name} / {arm} / {run_id}", ""]
    if "unreadable" in raw or not complete:
        lines.append("WARNING: a run file could not be read; the numbers below may be incomplete")
    lines.append(f"Tasks finished: {len(done)}")
    lines.append(
        f"Stalled: {bool(state.get('stalled'))}  Stop reason: {state.get('stop_reason') or '-'}"
    )
    head = ["unit", "tries", "last loop stage ended", "first pass", *keys]
    lines += ["", "| " + " | ".join(head) + " |", "| " + " | ".join("---" for _ in head) + " |"]
    for r in rows:
        cells = [r["task"], r["tries"], r["final"], r["first_pass_try"] or "-"]
        cells += [_fmt(r["usage"].get(k)) for k in keys]
        lines.append("| " + " | ".join(str(c) for c in cells) + " |")
    if keys:
        totals = ", ".join(f"{k} {_fmt(sum(r['usage'].get(k, 0) for r in rows))}" for k in keys)
        lines += ["", f"Totals: {totals}"]
    else:
        lines += ["", "Totals: no stage reported usage"]
    lines += [
        "",
        "Usage is what the stages reported about themselves, summed by key name; '-' means no "
        "stage reported that key for the unit. Per-stage details are in results/record.jsonl. "
        "One run is one sample.",
    ]
    return "\n".join(lines) + "\n"
