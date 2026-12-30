"""The `agenttrial` command: validate, inspect, build, run, status, report.

Also runs as `python -m agenttrial.flowio`. Exit codes: 0 ok, 1 unexpected error, 2 usage,
3 invalid suite, 4 not found, 5 conflict, 6 stalled, 7 infrastructure error.
"""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import logging
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from agenttrial.flow import render_plan
from agenttrial.flowio.building import BuildRequest, StepResult, build
from agenttrial.flowio.bundle import validate_suite
from agenttrial.flowio.experiment import ExperimentError, open_experiment
from agenttrial.flowio.registry import default_registry
from agenttrial.flowio.report import render_report
from agenttrial.flowio.running import RunRequest, execute, run_status


def _emit(args: argparse.Namespace, doc: dict[str, Any], text: str) -> None:
    sys.stdout.write((json.dumps(doc, indent=2, sort_keys=True) if args.json else text) + "\n")


def _blueprint(args: argparse.Namespace) -> Path | None:
    return Path(args.blueprint) if args.blueprint else None


def _say(r: StepResult) -> None:
    """One line per step on standard error, then the problems under it."""
    mark = {"ok": "ok", "failed": "FAILED", "skipped": "skipped"}[r.status]
    sys.stderr.write(f"[{mark}] {r.title}" + (f": {r.detail}" if r.detail else "") + "\n")
    for problem in r.problems:
        sys.stderr.write(f"        - {problem}\n")


def _build(args: argparse.Namespace) -> int:
    req = BuildRequest(
        runs_root=Path(args.runs_root),
        experiment_id=args.experiment,
        suite=Path(args.suite),
        blueprint=Path(args.blueprint),
    )
    out = build(req, None if args.json else _say)
    steps = [
        {"step": r.key, "status": r.status, "detail": r.detail, "problems": r.problems}
        for r in out.steps
    ]
    if out.built:
        text = (
            f"\n{out.plan}\n\nbuilt: ready to run.\nNext: {out.next_command}\n"
            "(an arm is made the first time it runs: give --treatment <folder>, or use an arm "
            "the suite ships; add --yes to skip the confirmation question)"
        )
    else:
        text = (
            "\nNOT built. Fix the problems above, then run the same command again: it "
            "continues where it stopped."
        )
    _emit(args, {"built": out.built, "steps": steps, "next": out.next_command}, text)
    return out.exit_code


def _validate(args: argparse.Namespace) -> int:
    flow, problems = validate_suite(Path(args.suite), args.arm, _blueprint(args))
    rows = [{"code": p.code, "message": p.message} for p in problems]
    ok = not problems
    text = "valid" if ok else "\n".join(str(p) for p in problems)
    _emit(args, {"ok": ok, "problems": rows}, text)
    return 0 if ok else 3


def _inspect(args: argparse.Namespace) -> int:
    flow, problems = validate_suite(Path(args.suite), args.arm, _blueprint(args))
    if flow is None:
        return _validate(args)
    _emit(
        args,
        {"ok": True, "hash": flow.hash, "tasks": [t.id for t in flow.tasks]},
        render_plan(flow, default_registry()),
    )
    return 0


def _confirm(args: argparse.Namespace) -> Any:
    def ask(plan: str) -> bool:
        sys.stderr.write(plan + "\n")
        if args.yes:
            return True
        sys.stderr.write("Run with this plan? [y/N] ")
        sys.stderr.flush()
        return sys.stdin.readline().strip().lower() in ("y", "yes")

    return ask


def _show_progress() -> Callable[[], None]:
    """Print the runner's progress lines on standard error; returns the function that stops it."""
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))
    log = logging.getLogger("agenttrial.flow")
    previous = log.level
    log.addHandler(handler)
    log.setLevel(logging.INFO)

    def stop() -> None:
        log.removeHandler(handler)
        log.setLevel(previous)

    return stop


def _run(args: argparse.Namespace) -> int:
    stop = _show_progress()
    try:
        return _run_shown(args)
    finally:
        stop()


def _run_shown(args: argparse.Namespace) -> int:
    req = RunRequest(
        runs_root=Path(args.runs_root),
        experiment_id=args.experiment,
        arm=args.arm,
        treatment=Path(args.treatment) if args.treatment else None,
        run_id=args.run_id,
        tasks=args.tasks,
        fork_from=args.fork_from,
        confirm=_confirm(args),
        max_iters=args.max_tries,
    )
    out = execute(req)
    doc: dict[str, Any] = {
        "outcome": out.outcome,
        "experiment": out.experiment_id,
        "arm": out.arm,
        "run_id": out.run_id,
        "tasks_done": out.tasks_done,
        "exit_code": out.exit_code,
    }
    if out.error:
        doc["error"] = out.error
    text = f"{out.outcome}: {out.tasks_done} task(s) finished"
    if out.error:
        text += f"\n{out.error['code']}: {out.error['message']}"
    _emit(args, doc, text)
    return out.exit_code


def _status_line(r: dict[str, Any]) -> str:
    """`stub:run-01 running task_03 (loop-1 try 2), 2 of 23 tasks done`."""
    done = len([u for u in r["tasks_done"] if u not in ("setup", "finish")])
    where = ""
    if r["task"]:
        tries = ", ".join(f"{loop} try {n}" for loop, n in r["tries"].items())
        where = f" {r['task']}" + (f" ({tries})" if tries else "")
    return f"{r['arm']}:{r['run_id']} {r['state']}{where}, {done} of {r['tasks_total']} tasks done"


def _status(args: argparse.Namespace) -> int:
    try:
        exp, prov = open_experiment(Path(args.runs_root) / args.experiment)
    except ExperimentError as exc:
        _emit(args, {"error": str(exc)}, str(exc))
        return exc.exit_code
    runs = [
        {"arm": arm, "run_id": run_id, **run_status(exp, prov, arm, run_id)}
        for arm in exp.arms()
        for run_id in exp.runs(arm)
    ]
    text = "\n".join(_status_line(r) for r in runs)
    _emit(args, {"experiment": args.experiment, "runs": runs}, text or "no runs")
    return 0


def _report(args: argparse.Namespace) -> int:
    try:
        exp, _ = open_experiment(Path(args.runs_root) / args.experiment)
    except ExperimentError as exc:
        _emit(args, {"error": str(exc)}, str(exc))
        return exc.exit_code
    written = []
    for arm in exp.arms():
        for run_id in exp.runs(arm):
            md = render_report(args.experiment, arm, run_id, exp.run_dir(arm, run_id))
            target = exp.run_dir(arm, run_id) / "REPORT.md"
            target.write_text(md, encoding="utf-8")
            written.append(str(target.relative_to(exp.root)))
    _emit(args, {"reports": written}, "\n".join(written) or "no runs")
    return 0


def _non_negative(text: str) -> int:
    value = int(text)
    if value < 1:
        why = "must be 1 or more"
        raise argparse.ArgumentTypeError(why)
    return value


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="agenttrial")
    p.add_argument("--json", action="store_true")
    shown = f"agenttrial {importlib.metadata.version('agenttrial')}"
    p.add_argument("--version", action="version", version=shown)
    sub = p.add_subparsers(dest="command", required=True)
    for name, fn in (("validate", _validate), ("inspect", _inspect)):
        s = sub.add_parser(name)
        s.add_argument("suite")
        s.add_argument("--blueprint", help="the blueprint folder the suite runs on")
        s.add_argument("--arm")
        s.set_defaults(fn=fn)
    b = sub.add_parser("build", help="get an experiment ready to run (before `run`)")
    b.add_argument("--suite", required=True)
    b.add_argument("--blueprint", required=True, help="the root folder of one blueprint")
    b.add_argument("--runs-root", required=True)
    b.add_argument("--experiment", required=True)
    b.set_defaults(fn=_build)
    for name, fn in (("status", _status), ("report", _report)):
        s = sub.add_parser(name)
        s.add_argument("--runs-root", required=True)
        s.add_argument("--experiment", required=True)
        s.set_defaults(fn=fn)
    r = sub.add_parser("run")
    r.add_argument("--runs-root", required=True)
    r.add_argument("--experiment", required=True)
    r.add_argument("--arm", required=True)
    r.add_argument("--treatment")
    r.add_argument("--run-id", default="run-01")
    r.add_argument("--tasks")
    r.add_argument("--fork-from")
    r.add_argument("--yes", action="store_true")
    r.add_argument("--max-tries", "--max-iters", dest="max_tries", type=_non_negative)
    r.set_defaults(fn=_run)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.fn(args))
    except (OSError, ValueError, KeyError) as exc:
        message = f"unexpected error ({type(exc).__name__}): {exc}"
        logging.getLogger(__name__).exception(message)
        sys.stderr.write(message + "\n")
        return 1
