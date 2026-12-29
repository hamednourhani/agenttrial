"""One `run` invocation: create or open the experiment, make the arm, run, export, exit code."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from agenttrial.flow import (
    CompiledFlow,
    CompileError,
    FlowError,
    FlowRunner,
    ForkSpec,
    FrozenMismatch,
    HostEnvironment,
    NotConfirmed,
    PreflightError,
    RunOptions,
    RunSummary,
    compile_flow,
)
from agenttrial.flow.state import StateStore
from agenttrial.flowio.armgen import ArmFlags, arm_matches, copy_suite_arm, write_arm
from agenttrial.flowio.blueprint import AGENT_STAGE, KEY_ALIAS
from agenttrial.flowio.bundle import LoadError
from agenttrial.flowio.container import ContainerEnvironment
from agenttrial.flowio.experiment import (
    GITIGNORE,
    Experiment,
    ExperimentError,
    assemble_bundle,
    check_id,
    create_experiment,
    open_experiment,
    suite_matches,
)
from agenttrial.flowio.locks import LockHeld, RunLock

_FORK_RE = re.compile(
    r"^(?:(?P<exp>[^/:@]+)/)?(?P<arm>[^/:@]+)(?::(?P<run>[^/:@]+))?(?:@(?P<task>[^/:@]+))?$"
)


@dataclass
class RunRequest:
    runs_root: Path
    experiment_id: str
    suite: Path | None = None
    arm: str | None = None
    run_id: str = "run-01"
    flags: ArmFlags = field(default_factory=ArmFlags)
    tasks: str | None = None
    fork_from: str | None = None
    confirm: Callable[[str], bool] = lambda plan: True
    max_iters: int | None = None
    max_task_tokens: int | None = None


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


def _registry() -> dict[str, Any]:
    return {"host": HostEnvironment(), "container": ContainerEnvironment()}


def _environ(flow: CompiledFlow) -> dict[str, str]:
    """Only the variables stages ask for. The user's key variable is passed under a fixed name.

    A key already named AGENT_API_KEY in the shell is never used by accident: the alias is built
    from the arm's own `--api-key-env` variable only. The stub agent gets a dummy value.
    """
    wanted = {n for s in flow.stages.values() for n in s.pass_env} - {KEY_ALIAS}
    env = {n: os.environ[n] for n in wanted if n in os.environ}
    agent = flow.stages.get(AGENT_STAGE)
    if agent is not None and agent.env.get("AGENT") == "stub":
        env[KEY_ALIAS] = "unused-by-the-stub-agent"
    elif agent is not None and KEY_ALIAS in agent.pass_env:
        name = agent.env.get("API_KEY_ENV", "")
        if name in os.environ:
            env[KEY_ALIAS] = os.environ[name]
        else:
            why = f"the key variable '{name}' (--api-key-env) is not set in this shell"
            raise ExperimentError(why, 2)
    return env


def _ensure_arm(exp: Experiment, req: RunRequest) -> None:
    arm = req.arm or ""
    if exp.arm_dir(arm).is_dir():
        if req.flags.any_set() and not arm_matches(exp, arm, req.flags):
            why = (
                f"arm '{arm}' is frozen with different treatment flags; to resume it, repeat "
                "the same flags or omit them; to test something else, use a new --arm"
            )
            raise ExperimentError(why, 2)
        return
    if req.flags.any_set():
        write_arm(exp, arm, req.flags)
    elif not copy_suite_arm(exp, arm):
        why = f"arm '{arm}' does not exist; give the treatment flags (or --agent stub)"
        raise ExperimentError(why, 2)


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


def _options(req: RunRequest, until: str | None, fork: ForkSpec | None) -> RunOptions:
    return RunOptions(req.max_iters, req.max_task_tokens, None, until, fork)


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
    if "PASS_ENV_UNSET" in codes:
        code = 2
    elif codes & {"REQUIREMENT", "ENV_TYPE_MISSING", "GIT_MISSING"}:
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


def _open_or_create(req: RunRequest, root: Path) -> tuple[Experiment, dict[str, Any]]:
    """Open the experiment; create it first from --suite. Repeating a command is allowed."""
    if req.suite is not None and not root.exists():
        create_experiment(root, req.suite)
    elif not root.exists() and req.fork_from and "/" in req.fork_from:
        _clone_experiment(req, root)
    exp, prov = open_experiment(root)
    if req.suite is not None and not suite_matches(req.suite, prov):
        why = "the suite folder differs from the one this experiment froze; use a new --experiment"
        raise ExperimentError(why, 5)
    return exp, prov


def _read_done(run_dir: Path) -> list[str]:
    return list(StateStore(run_dir / "state.yaml").load().tasks_done)


def _execute(req: RunRequest) -> RunOutcome:
    check_id("experiment id", req.experiment_id)
    check_id("arm", req.arm or "x")
    check_id("run id", req.run_id)
    if not req.arm:
        why = "--arm is required"
        raise ExperimentError(why, 2)
    exp, prov = _open_or_create(req, req.runs_root / req.experiment_id)
    run_dir, workspace = exp.run_dir(req.arm, req.run_id), exp.workspace(req.arm, req.run_id)
    with RunLock(exp.root, req.arm, req.run_id):
        _ensure_arm(exp, req)
        flow = compile_flow(assemble_bundle(exp, prov, req.arm), req.arm)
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
            _registry(),
            req.confirm,
            environ=_environ(flow),
            options=_options(req, until, fork),
        )
        summary = runner.run(resume=resume)
    _export_code(exp, req.arm, req.run_id)
    code, outcome, error = _exit_for(summary)
    n = len([t for t in summary.tasks_done if t not in ("setup", "finish")])
    return RunOutcome(code, outcome, req.experiment_id, req.arm, req.run_id, n, error, summary)


def _clone_experiment(req: RunRequest, root: Path) -> Experiment:
    """A fork from another experiment starts from a copy of that experiment's frozen snapshot."""
    m = _FORK_RE.match(req.fork_from or "")
    src = req.runs_root / (m["exp"] if m and m["exp"] else "")
    if not (src / "provenance.yaml").is_file():
        why = "the fork source experiment was not found"
        raise ExperimentError(why, 4)
    root.mkdir(parents=True)
    shutil.copytree(src / "snapshot", root / "snapshot")
    shutil.copyfile(src / "provenance.yaml", root / "provenance.yaml")
    (root / ".gitignore").write_text(GITIGNORE, encoding="utf-8")
    return Experiment(root)


def run_status(exp: Experiment, prov: dict[str, Any], arm: str, run_id: str) -> dict[str, Any]:
    """One run's state for `status`: created, partial, running, interrupted, stalled, finished."""
    run_dir = exp.run_dir(arm, run_id)
    done = _read_done(run_dir) if (run_dir / "state.yaml").is_file() else []
    state = (
        StateStore(run_dir / "state.yaml").load()
        if done or (run_dir / "state.yaml").is_file()
        else None
    )
    if RunLock.is_held(exp.root, arm, run_id):
        label = "running"
    elif state is None:
        label = "created"
    elif state.stalled:
        label = "stalled"
    else:
        flow = compile_flow(assemble_bundle(exp, prov, arm), arm)
        every = [t.id for t in flow.tasks] + (["finish"] if flow.phase("finish") else [])
        every += ["setup"] if flow.phase("setup") else []
        finished = all(u in done for u in every)
        label = "finished" if finished else "interrupted" if state.position else "partial"
    return {"state": label, "tasks_done": done}
