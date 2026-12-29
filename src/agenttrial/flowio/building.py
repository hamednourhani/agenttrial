"""`agenttrial build`: make an experiment ready to run, and say what was done.

Steps, in order: read the suite and its blueprint, check them together, freeze the snapshot,
prepare every environment the flow can use (for a container: build or find the image), check
this machine. An experiment is built once; arms are made later, by `run`. Nothing is created
until the suite and blueprint have been checked together. Repeating the command on identical
inputs continues where it stopped and changes nothing else.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from agenttrial.flow import CompileError, Problem, compile_flow, preflight, render_plan
from agenttrial.flow.environment import PrepareStep
from agenttrial.flow.model import CompiledFlow, EnvDef
from agenttrial.flow.process import NOT_SET
from agenttrial.flowio.bundle import SNAPSHOT_BLUEPRINT, LoadError, read_bundle
from agenttrial.flowio.experiment import (
    Experiment,
    ExperimentError,
    assemble_bundle,
    check_id,
    create_experiment,
    open_experiment,
    suite_matches,
)
from agenttrial.flowio.registry import default_registry

STEPS = (
    ("read", "read the suite and its blueprint"),
    ("check", "check the suite against its blueprint"),
    ("freeze", "freeze the snapshot"),
    ("prepare", "prepare the environments of every stage"),
    ("machine", "check this machine"),
)


@dataclass(frozen=True)
class BuildRequest:
    runs_root: Path
    experiment_id: str
    suite: Path
    blueprint: Path


@dataclass
class StepResult:
    key: str
    title: str
    status: str  # ok | failed | skipped
    detail: str = ""
    problems: list[str] = field(default_factory=list)


@dataclass
class BuildOutcome:
    exit_code: int
    built: bool
    steps: list[StepResult]
    plan: str = ""
    next_command: str = ""


class _Stop(Exception):
    def __init__(self, exit_code: int, detail: str, problems: list[str]) -> None:
        super().__init__(detail)
        self.exit_code, self.detail, self.problems = exit_code, detail, problems


def _machine_code(problems: list[Problem]) -> int:
    codes = {p.code for p in problems}
    return 7 if codes & {"REQUIREMENT", "ENV_TYPE_MISSING", "GIT_MISSING"} else 3


def build(req: BuildRequest, say: Callable[[StepResult], None] | None = None) -> BuildOutcome:
    """Run every step; stop at the first that fails and mark the rest skipped."""
    results: list[StepResult] = []
    todo = list(STEPS)
    state: dict[str, object] = {}

    def finish(status: str, detail: str = "", problems: list[str] | None = None) -> None:
        key, title = todo.pop(0)
        r = StepResult(key, title, status, detail, problems or [])
        results.append(r)
        if say:
            say(r)

    exit_code = 0
    try:
        for key, _ in list(STEPS):
            detail = _STEP[key](req, state)
            finish("ok", detail)
    except _Stop as stop:
        exit_code = stop.exit_code
        finish("failed", stop.detail, stop.problems)
        while todo:
            finish("skipped")
    except (ExperimentError, LoadError, CompileError) as exc:
        exit_code = exc.exit_code if isinstance(exc, ExperimentError) else 3
        problems = (
            [str(p) for p in exc.problems] if isinstance(exc, (LoadError, CompileError)) else []
        )
        finish("failed", str(exc) if not problems else f"{len(problems)} problem(s)", problems)
        while todo:
            finish("skipped")
    built = exit_code == 0
    flow = state.get("flow")
    plan = render_plan(flow, default_registry()) if built and isinstance(flow, CompiledFlow) else ""
    nxt = (
        f"agenttrial run --runs-root {req.runs_root} --experiment {req.experiment_id} "
        f"--arm {_first_arm(req, state)}"
        if built
        else ""
    )
    return BuildOutcome(exit_code, built, results, plan, nxt)


def _first_arm(req: BuildRequest, state: dict[str, object]) -> str:
    """An arm the suite ships, if any; else a placeholder with the --treatment flag."""
    exp = state.get("exp")
    shipped = (
        sorted(p.name for p in (exp.snapshot / "treatments").iterdir() if p.is_dir())
        if isinstance(exp, Experiment) and (exp.snapshot / "treatments").is_dir()
        else []
    )
    return shipped[0] if shipped else "<arm> --treatment <arm folder>"


def _read(req: BuildRequest, state: dict[str, object]) -> str:
    check_id("experiment id", req.experiment_id)
    bundle = read_bundle(req.suite, req.blueprint)
    state["bundle"] = bundle
    suite, blueprint = bundle.get("suite") or {}, bundle.get("blueprint") or {}
    return f"suite '{suite.get('name')}', blueprint '{blueprint.get('name')}'"


def _check(req: BuildRequest, state: dict[str, object]) -> str:
    bundle = state["bundle"]
    assert isinstance(bundle, dict)
    flow = compile_flow(bundle, None)
    return f"{len(flow.tasks)} tasks, {len(flow.stages)} stages"


def _freeze(req: BuildRequest, state: dict[str, object]) -> str:
    root = req.runs_root / req.experiment_id
    if root.exists():
        exp, prov = open_experiment(root)
        if not suite_matches(req.suite, req.blueprint, prov):
            why = (
                "this experiment was built from a different suite or blueprint; "
                "use a new --experiment"
            )
            raise _Stop(5, why, [])
        state["exp"] = exp
        return f"experiment '{req.experiment_id}' already frozen, unchanged"
    state["exp"] = create_experiment(root, req.suite, req.blueprint)
    return f"experiment '{req.experiment_id}' created"


def _prepare(req: BuildRequest, state: dict[str, object]) -> str:
    exp = state["exp"]
    assert isinstance(exp, Experiment)
    _, prov = open_experiment(exp.root)
    flow = compile_flow(assemble_bundle(exp, prov, None), None)
    state["flow"] = flow
    registry = default_registry(exp.snapshot / SNAPSHOT_BLUEPRINT)
    used: dict[str, list[EnvDef]] = {}
    for name in sorted({s.environment for s in flow.stages.values()}):
        env = flow.environments[name]
        used.setdefault(env.type, []).append(env)
    steps: list[PrepareStep] = []
    for type_name, envs in used.items():
        if type_name in registry:
            steps += registry[type_name].prepare(envs, exp.snapshot / SNAPSHOT_BLUEPRINT)
    failed = [f"{s.environment}: {s.message}" for s in steps if not s.ok]
    if failed:
        raise _Stop(
            7, f"{len(failed)} of {len(steps)} environment(s) could not be prepared", failed
        )
    return "; ".join(f"{s.environment}: {s.message}" for s in steps) or "nothing to prepare"


def _machine(req: BuildRequest, state: dict[str, object]) -> str:
    flow = state["flow"]
    assert isinstance(flow, CompiledFlow)
    exp = state["exp"]
    assert isinstance(exp, Experiment)
    # Keys a stage takes from the shell are checked by `run`, per arm: an arm may drop them.
    problems = [
        p
        for p in preflight(flow, default_registry(exp.snapshot / SNAPSHOT_BLUEPRINT))
        if NOT_SET not in p.message
    ]
    if problems:
        raise _Stop(
            _machine_code(problems), f"{len(problems)} problem(s)", [str(p) for p in problems]
        )
    return "container engine, images and tools are ready (keys are checked when an arm runs)"


_STEP: dict[str, Callable[[BuildRequest, dict[str, object]], str]] = {
    "read": _read,
    "check": _check,
    "freeze": _freeze,
    "prepare": _prepare,
    "machine": _machine,
}
