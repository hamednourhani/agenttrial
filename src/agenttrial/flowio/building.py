"""`agenttrial build`: make an experiment ready to run, and say what was done.

Steps, in order: read the suite and its blueprint, check them together, freeze the snapshot,
create the arm, prepare the environments (for a container: build or find the image), check
this machine. Nothing is created until the suite and blueprint have been checked together.
Repeating the command on identical inputs continues where it stopped and changes nothing else.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from agenttrial.flow import CompileError, Problem, compile_flow, preflight, render_plan
from agenttrial.flow.environment import PrepareStep
from agenttrial.flow.model import CompiledFlow, EnvDef
from agenttrial.flowio.armgen import ensure_arm
from agenttrial.flowio.bundle import SNAPSHOT_BLUEPRINT, LoadError, read_arm, read_bundle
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
    ("arm", "create the arm"),
    ("prepare", "prepare the environments"),
    ("machine", "check this machine"),
)


@dataclass(frozen=True)
class BuildRequest:
    runs_root: Path
    experiment_id: str
    suite: Path
    blueprint: Path
    arm: str
    treatment: Path | None = None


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
        f"--arm {req.arm}"
        if built
        else ""
    )
    return BuildOutcome(exit_code, built, results, plan, nxt)


def _read(req: BuildRequest, state: dict[str, object]) -> str:
    check_id("experiment id", req.experiment_id)
    check_id("arm", req.arm)
    bundle = read_bundle(req.suite, req.blueprint)
    state["bundle"] = bundle
    suite, blueprint = bundle.get("suite") or {}, bundle.get("blueprint") or {}
    return f"suite '{suite.get('name')}', blueprint '{blueprint.get('name')}'"


def _check(req: BuildRequest, state: dict[str, object]) -> str:
    bundle = state["bundle"]
    assert isinstance(bundle, dict)
    source = req.treatment or req.suite / "treatments" / req.arm
    if req.treatment is None and not source.is_dir():
        why = (
            f"arm '{req.arm}' does not exist; give --treatment <folder> or put the arm in the "
            "suite's treatments/ folder"
        )
        raise _Stop(2, why, [])
    if not (source / "treatment.yaml").is_file():
        why = f"'{source.name}' has no treatment.yaml: a treatment folder holds that file"
        raise _Stop(2, why, [])
    bundle["arms"] = {req.arm: read_arm(source, req.arm)}
    flow = compile_flow(bundle, req.arm)
    return f"{len(flow.tasks)} tasks, {len(flow.stages)} stages, arm '{req.arm}' applies"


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


def _arm(req: BuildRequest, state: dict[str, object]) -> str:
    exp = state["exp"]
    assert isinstance(exp, Experiment)
    done = ensure_arm(exp, req.arm, req.treatment)
    return f"arm '{req.arm}' {done}"


def _prepare(req: BuildRequest, state: dict[str, object]) -> str:
    exp = state["exp"]
    assert isinstance(exp, Experiment)
    _, prov = open_experiment(exp.root)
    flow = compile_flow(assemble_bundle(exp, prov, req.arm), req.arm)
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
    problems = preflight(flow, default_registry(exp.snapshot / SNAPSHOT_BLUEPRINT))
    if problems:
        raise _Stop(
            _machine_code(problems), f"{len(problems)} problem(s)", [str(p) for p in problems]
        )
    return "container engine, images, keys and tools are ready"


_STEP: dict[str, Callable[[BuildRequest, dict[str, object]], str]] = {
    "read": _read,
    "check": _check,
    "freeze": _freeze,
    "arm": _arm,
    "prepare": _prepare,
    "machine": _machine,
}
