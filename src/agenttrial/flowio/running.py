"""One `run` invocation: create or open the experiment, make the arm, run, export, exit code."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agenttrial.flow import (
    CompiledFlow,
    CompileError,
    FlowError,
    FlowRunner,
    ForkSpec,
    FrozenMismatch,
    NotConfirmed,
    PreflightError,
    RunOptions,
    RunSummary,
    compile_flow,
)
from agenttrial.flow.state import StateStore
from agenttrial.flowio.armgen import ensure_arm
from agenttrial.flowio.bundle import SNAPSHOT_BLUEPRINT, LoadError, read_arm
from agenttrial.flowio.experiment import (
    Experiment,
    ExperimentError,
    assemble_bundle,
    check_id,
    open_experiment,
)
from agenttrial.flowio.locks import LockHeld, RunLock
from agenttrial.flowio.registry import default_registry

_FORK_RE = re.compile(
    r"^(?:(?P<exp>[^/:@]+)/)?(?P<arm>[^/:@]+)(?::(?P<run>[^/:@]+))?(?:@(?P<task>[^/:@]+))?$"
)


@dataclass
class RunRequest:
    runs_root: Path
    experiment_id: str
    arm: str | None = None
    treatment: Path | None = None
    run_id: str = "run-01"
    tasks: str | None = None
    fork_from: str | None = None
    confirm: Callable[[str], bool] = lambda plan: True
    max_iters: int | None = None


@dataclass
class RunOutcome:
    exit_code: int
    outcome: str
    experiment_id: str
    arm: str
    run_id: str
    tasks_done: int = 0
    error: dict[str, str] | None = None
    summary: RunSummary | None = None


def _fail(req: RunRequest, code: int, err: str, message: str) -> RunOutcome:
    return RunOutcome(
        code,
        "failed",
        req.experiment_id,
        req.arm or "",
        req.run_id,
        0,
        {"code": err, "message": message},
    )


def _parse_range(spec: str | None, flow: CompiledFlow, done: list[str]) -> str | None:
    if not spec:
        return None
    first, _, last = spec.partition("..")
    ids = [t.id for t in flow.tasks]
    last = last or first
    for task in (first, last):
        if task not in ids:
            why = f"unknown task '{task}' in --tasks"
            raise ExperimentError(why, 4)
    if ids.index(first) > ids.index(last):
        why = f"--tasks '{spec}' is backwards; give the earlier task first"
        raise ExperimentError(why, 2)
    if last in done:
        why = f"nothing to do: '{last}' is already finished; run without --tasks to continue"
        raise ExperimentError(why, 5)
    pending = [t for t in ids if t not in done]
    if pending and ids.index(first) > ids.index(pending[0]):
        why = f"--tasks must start at the next unfinished task ('{pending[0]}') or earlier"
        raise ExperimentError(why, 2)
    return last


def _git_head_for(source_git: Path, task: str) -> str:
    done = subprocess.run(
        ["git", f"--git-dir={source_git}", "log", "--format=%H", f"--grep=^end of {task}$"],
        capture_output=True,
        text=True,
        check=False,
    )
    lines = done.stdout.split()
    if not lines:
        why = f"no finished task '{task}' in the source run"
        raise ExperimentError(why, 4)
    return lines[0]


def _fork_spec(req: RunRequest, exp: Experiment) -> ForkSpec:
    m = _FORK_RE.match(req.fork_from or "")
    if not m:
        why = "bad --fork-from; use [<exp>/]<arm>[:<run_id>][@<task_id>]"
        raise ExperimentError(why, 2)
    src_exp = Experiment(req.runs_root / (m["exp"] or req.experiment_id))
    if m["exp"] and m["exp"] != req.experiment_id:
        _same_snapshot(src_exp, exp)
    run_id = m["run"] or "run-01"
    src_run = src_exp.run_dir(m["arm"], run_id)
    state_path = src_run / "state.yaml"
    if not state_path.is_file():
        why = f"fork source '{m['arm']}:{run_id}' has no run state"
        raise ExperimentError(why, 4)
    if RunLock.is_held(src_exp.root, m["arm"], run_id):
        why = "the fork source is still running (lock held)"
        raise ExperimentError(why, 5)
    done = _read_done(src_run)
    task = m["task"] or next((t for t in reversed(done) if t not in ("setup", "finish")), "")
    if task not in done:
        why = f"task '{task}' is not finished in the fork source"
        raise ExperimentError(why, 4)
    inherited = tuple(done[: done.index(task) + 1])
    return ForkSpec(src_run / "git", _git_head_for(src_run / "git", task), inherited)


def _same_snapshot(source: Experiment, exp: Experiment) -> None:
    """A fork across experiments needs the same frozen suite and blueprint on both sides."""
    if not source.provenance_path.is_file():
        why = "the fork source experiment was not found"
        raise ExperimentError(why, 4)
    open_experiment(source.root)  # refuses a source whose snapshot was changed
    if _prov(source)["files"] != _prov(exp)["files"]:
        why = (
            "the fork source was built from a different suite or blueprint; build this "
            "experiment from the same ones to fork from it"
        )
        raise ExperimentError(why, 5)


def _prov(exp: Experiment) -> dict[str, Any]:
    return json.loads(exp.provenance_path.read_text(encoding="utf-8"))["spec"]


def _options(req: RunRequest, until: str | None, fork: ForkSpec | None) -> RunOptions:
    return RunOptions(req.max_iters, until, fork)


def _export_code(exp: Experiment, arm: str, run_id: str) -> None:
    src = exp.workspace(arm, run_id) / "code"
    if src.is_dir():
        dest = exp.code_dir(arm, run_id)
        shutil.rmtree(dest, ignore_errors=True)
        shutil.copytree(
            src,
            dest,
            symlinks=True,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache"),
        )


def _exit_for(summary: RunSummary) -> tuple[int, str, dict[str, str] | None]:
    if summary.stalled is None:
        return 0, "done", None
    reason = summary.stalled["reason"]
    if reason == "stage_error":
        msg = "a stage ended in error inside the loop (infrastructure); the run can be resumed"
        return 7, "infra_error", {"code": "E_INFRA_ERROR", "message": msg}
    msg = f"the task stalled ({reason}); the run can be resumed"
    return 6, "stalled", {"code": "E_STALLED", "message": msg}


def _problems(req: RunRequest, exc: PreflightError | CompileError | LoadError) -> RunOutcome:
    codes = {p.code for p in exc.problems}
    if codes & {"REQUIREMENT", "ENV_TYPE_MISSING", "GIT_MISSING"}:
        code = 7  # the machine, not the suite, is the problem
    else:
        code = 3
    return _fail(req, code, "E_VALIDATION_FAILED", "; ".join(str(p) for p in exc.problems))


def execute(req: RunRequest) -> RunOutcome:
    try:
        return _execute(req)
    except ExperimentError as exc:
        names = {2: "E_BAD_USAGE", 4: "E_NOT_FOUND", 5: "E_ALREADY_EXISTS", 7: "E_INFRA_ERROR"}
        return _fail(req, exc.exit_code, names.get(exc.exit_code, "E_INTERNAL"), str(exc))
    except (PreflightError, CompileError, LoadError) as exc:
        return _problems(req, exc)
    except (FrozenMismatch, LockHeld) as exc:
        return _fail(
            req, 5, "E_LOCK_HELD" if isinstance(exc, LockHeld) else "E_TREATMENT_FROZEN", str(exc)
        )
    except NotConfirmed as exc:
        return _fail(req, 2, "E_BAD_USAGE", str(exc))
    except FlowError as exc:
        return _fail(req, 7, "E_INFRA_ERROR", str(exc))


def _open_built(req: RunRequest, root: Path) -> tuple[Experiment, dict[str, Any]]:
    """Open an experiment that `build` made; `run` never creates one."""
    if not (root / "provenance.yaml").is_file() and not (root / "snapshot").exists():
        why = (
            f"no built experiment '{req.experiment_id}' in this runs folder; build it first with "
            "agenttrial build --suite <suite> --blueprint <blueprint folder> --runs-root "
            f"<runs folder> --experiment {req.experiment_id}"
        )
        raise ExperimentError(why, 4)
    return open_experiment(root)


def _confirm_then_freeze(
    confirm: Callable[[str], bool], freeze: Callable[[], None] | None
) -> Callable[[str], bool]:
    """Freeze a new arm the moment its plan is confirmed, after every check has passed."""

    def confirmed(plan: str) -> bool:
        ok = confirm(plan)
        if ok and freeze is not None:
            freeze()
        return ok

    return confirmed


def _arm_bundle(
    req: RunRequest, exp: Experiment, prov: dict[str, Any]
) -> tuple[dict[str, Any], Callable[[], None] | None]:
    """The bundle for this arm, and what freezes the arm's folder (None when it is frozen).

    The folder comes from `--treatment` or from the arms the suite ships. A new arm is checked
    here but only frozen later, when the plan is confirmed: an arm exists only if something is
    about to run. A frozen arm given the same folder is fine; another folder is refused.
    """
    assert req.arm is not None
    arm = req.arm
    if exp.arm_dir(arm).is_dir():
        if req.treatment is not None:
            ensure_arm(exp, arm, req.treatment)  # same folder: fine; another: exit 5
        return assemble_bundle(exp, prov, arm), None
    shipped = exp.snapshot / "treatments" / arm
    source = req.treatment or (shipped if shipped.is_dir() else None)
    if source is None:
        why = (
            f"arm '{arm}' does not exist in experiment '{req.experiment_id}'; give "
            "--treatment <folder> (a folder with a treatment.yaml), or use an arm the suite ships"
        )
        raise ExperimentError(why, 2)
    if not (source / "treatment.yaml").is_file():
        why = f"'{source.name}' has no treatment.yaml: a treatment folder holds that file"
        raise ExperimentError(why, 2)
    bundle = assemble_bundle(exp, prov, None)
    bundle["arms"] = {arm: read_arm(source, arm)}
    compile_flow(bundle, arm)  # a bad arm is refused before anything is made
    return bundle, lambda: _freeze_arm(exp, arm, req.treatment)


def _freeze_arm(exp: Experiment, arm: str, treatment: Path | None) -> None:
    ensure_arm(exp, arm, treatment)


def _read_done(run_dir: Path) -> list[str]:
    return list(StateStore(run_dir / "state.yaml").load().tasks_done)


def _execute(req: RunRequest) -> RunOutcome:
    check_id("experiment id", req.experiment_id)
    check_id("arm", req.arm or "x")
    check_id("run id", req.run_id)
    if not req.arm:
        why = "--arm is required"
        raise ExperimentError(why, 2)
    exp, prov = _open_built(req, req.runs_root / req.experiment_id)
    bundle, freeze = _arm_bundle(req, exp, prov)
    run_dir, workspace = exp.run_dir(req.arm, req.run_id), exp.workspace(req.arm, req.run_id)
    with RunLock(exp.root, req.arm, req.run_id):
        flow = compile_flow(bundle, req.arm)
        resume = (run_dir / "state.yaml").is_file()
        if resume and req.fork_from:
            why = f"run '{req.run_id}' already exists; use a new --run-id to fork"
            raise ExperimentError(why, 5)
        fork = _fork_spec(req, exp) if req.fork_from else None
        until = _parse_range(req.tasks, flow, _read_done(run_dir) if resume else [])
        runner = FlowRunner(
            flow,
            run_dir,
            workspace,
            default_registry(exp.snapshot / SNAPSHOT_BLUEPRINT),
            _confirm_then_freeze(req.confirm, freeze),
            options=_options(req, until, fork),
        )
        summary = runner.run(resume=resume)
    _export_code(exp, req.arm, req.run_id)
    code, outcome, error = _exit_for(summary)
    n = len([t for t in summary.tasks_done if t not in ("setup", "finish")])
    return RunOutcome(code, outcome, req.experiment_id, req.arm, req.run_id, n, error, summary)


def run_status(exp: Experiment, prov: dict[str, Any], arm: str, run_id: str) -> dict[str, Any]:
    """One run's state for `status`: created, partial, running, interrupted, stalled, finished.

    Also where the run is: the task it works on (running, interrupted or stalled), its tries per
    loop, and how many tasks the flow has.
    """
    run_dir = exp.run_dir(arm, run_id)
    done = _read_done(run_dir) if (run_dir / "state.yaml").is_file() else []
    state = (
        StateStore(run_dir / "state.yaml").load()
        if done or (run_dir / "state.yaml").is_file()
        else None
    )
    flow = compile_flow(assemble_bundle(exp, prov, arm), arm)
    if RunLock.is_held(exp.root, arm, run_id):
        label = "running"
    elif state is None:
        label = "created"
    elif state.stalled:
        label = "stalled"
    else:
        every = [t.id for t in flow.tasks] + (["finish"] if flow.phase("finish") else [])
        every += ["setup"] if flow.phase("setup") else []
        finished = all(u in done for u in every)
        label = "finished" if finished else "interrupted" if state.position else "partial"
    here = label in ("running", "interrupted", "stalled") and state is not None and state.task
    return {
        "state": label,
        "tasks_done": done,
        "tasks_total": len(flow.tasks),
        "task": state.task if here and state is not None else None,
        "tries": dict(state.tries) if here and state is not None else {},
    }
