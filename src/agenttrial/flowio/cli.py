"""The `agenttrial` command: validate, inspect, run, status, report, migrate-suite.

Also runs as `python -m agenttrial.flowio`. Exit codes: 0 ok, 1 unexpected error, 2 usage,
3 invalid suite, 4 not found, 5 conflict, 6 stalled, 7 infrastructure error.
"""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import logging
import sys
from pathlib import Path
from typing import Any

from agenttrial.flow import render_plan
from agenttrial.flowio.armgen import ArmFlags
from agenttrial.flowio.bundle import validate_suite
from agenttrial.flowio.experiment import ExperimentError, open_experiment
from agenttrial.flowio.migrate import MigrateError, migrate_suite
from agenttrial.flowio.report import render_report
from agenttrial.flowio.running import RunRequest, execute, run_status


def _emit(args: argparse.Namespace, doc: dict[str, Any], text: str) -> None:
    sys.stdout.write((json.dumps(doc, indent=2, sort_keys=True) if args.json else text) + "\n")


def _validate(args: argparse.Namespace) -> int:
    flow, problems = validate_suite(Path(args.suite), args.arm)
    rows = [{"code": p.code, "message": p.message} for p in problems]
    ok = not problems
    text = "valid" if ok else "\n".join(str(p) for p in problems)
    _emit(args, {"ok": ok, "problems": rows}, text)
    return 0 if ok else 3


def _inspect(args: argparse.Namespace) -> int:
    flow, problems = validate_suite(Path(args.suite), args.arm)
    if flow is None:
        return _validate(args)
    _emit(
        args,
        {"ok": True, "hash": flow.hash, "tasks": [t.id for t in flow.tasks]},
        render_plan(flow),
    )
    return 0


def _flags(args: argparse.Namespace) -> ArmFlags:
    return ArmFlags(
        description=args.description,
        agent=args.agent,
        model=args.model,
        base_url=args.base_url,
        api_key_env=args.api_key_env,
        temperature=args.temperature,
        reasoning_effort=args.reasoning_effort,
        contexts=[Path(c) for c in args.context],
        stub_script=Path(args.stub_script) if args.stub_script else None,
        price_input_uncached=args.price_input_uncached,
        price_input_cached=args.price_input_cached,
        price_output=args.price_output,
    )


def _confirm(args: argparse.Namespace) -> Any:
    def ask(plan: str) -> bool:
        sys.stderr.write(plan + "\n")
        if args.yes:
            return True
        sys.stderr.write("Run with this plan? [y/N] ")
        sys.stderr.flush()
        return sys.stdin.readline().strip().lower() in ("y", "yes")

    return ask


def _run(args: argparse.Namespace) -> int:
    req = RunRequest(
        runs_root=Path(args.runs_root),
        experiment_id=args.experiment,
        arm=args.arm,
        suite=Path(args.suite) if args.suite else None,
        run_id=args.run_id,
        flags=_flags(args),
        tasks=args.tasks,
        fork_from=args.fork_from,
        confirm=_confirm(args),
        max_iters=args.max_rounds,
        max_task_tokens=args.max_task_tokens,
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


def _migrate(args: argparse.Namespace) -> int:
    try:
        notes = migrate_suite(Path(args.old), Path(args.blueprint), Path(args.out), args.name)
    except MigrateError as exc:
        _emit(args, {"ok": False, "error": str(exc)}, str(exc))
        return 2
    _emit(args, {"ok": True, "out": args.out, "notes": notes}, "\n".join(["migrated", *notes]))
    return 0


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
    text = "\n".join(
        f"{r['arm']}:{r['run_id']} {r['state']} {len(r['tasks_done'])} unit(s)" for r in runs
    )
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
        s.add_argument("--arm")
        s.set_defaults(fn=fn)
    for name, fn in (("status", _status), ("report", _report)):
        s = sub.add_parser(name)
        s.add_argument("--runs-root", required=True)
        s.add_argument("--experiment", required=True)
        s.set_defaults(fn=fn)
    m = sub.add_parser("migrate-suite")
    m.add_argument("old")
    m.add_argument("--blueprint", required=True)
    m.add_argument("--out", required=True)
    m.add_argument("--name", required=True)
    m.set_defaults(fn=_migrate)
    r = sub.add_parser("run")
    r.add_argument("--runs-root", required=True)
    r.add_argument("--experiment", required=True)
    r.add_argument("--suite")
    r.add_argument("--arm", required=True)
    r.add_argument("--run-id", default="run-01")
    r.add_argument("--tasks")
    r.add_argument("--fork-from")
    r.add_argument("--yes", action="store_true")
    r.add_argument("--description")
    r.add_argument("--agent", default="direct_api")
    r.add_argument("--model")
    r.add_argument("--base-url")
    r.add_argument("--api-key-env")
    r.add_argument("--temperature")
    r.add_argument("--reasoning-effort")
    r.add_argument("--context", action="append", default=[])
    r.add_argument("--stub-script")
    r.add_argument("--price-input-uncached", type=float)
    r.add_argument("--price-input-cached", type=float)
    r.add_argument("--price-output", type=float)
    r.add_argument("--max-rounds", "--max-iters", dest="max_rounds", type=_non_negative)
    r.add_argument("--max-task-tokens", type=_non_negative)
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
