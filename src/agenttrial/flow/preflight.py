"""Everything that can be checked about this machine before any stage runs or money is spent."""

from __future__ import annotations

import shutil
from collections.abc import Mapping

from agenttrial.flow.environment import Registry
from agenttrial.flow.errors import Problem, Problems
from agenttrial.flow.model import CompiledFlow

PREFLIGHT_CHECKS: dict[str, str] = {
    "ENV_TYPE_MISSING": "a component exists for every environment type a stage uses",
    "UNENFORCED": "scopes the environment cannot enforce are listed in the stage's `unenforced`",
    "REQUIREMENT": "every component's own requirements are met",
    "PASS_ENV_UNSET": "every variable a stage takes from the host is set",
    "GIT_MISSING": "git is installed (the runner keeps its snapshots in it)",
}


def preflight(flow: CompiledFlow, registry: Registry, environ: Mapping[str, str]) -> list[Problem]:
    """All problems at once, each saying how to fix it."""
    p = Problems()
    if shutil.which("git") is None:
        p.add(
            "GIT_MISSING", "git was not found; install git (the runner keeps its snapshots in it)"
        )
    by_type: dict[str, list[str]] = {}
    for e in flow.entries:
        stage = flow.stages[e.stage]
        env = flow.environments[stage.environment]
        component = registry.get(env.type)
        if component is None:
            p.add(
                "ENV_TYPE_MISSING",
                f"stage '{e.stage}' needs an environment of type '{env.type}', "
                f"which this installation does not provide (available: {sorted(registry)})",
            )
            continue
        if e.enabled:
            by_type.setdefault(env.type, []).append(e.stage)
            needed = {
                s for s, used in (("read", e.read), ("write", e.write), ("network", True)) if used
            }
            missing = sorted(needed - component.capabilities().enforces - set(stage.unenforced))
            if missing:
                p.add(
                    "UNENFORCED",
                    f"stage '{e.stage}' runs in '{stage.environment}', which cannot enforce "
                    f"{missing}; use an environment that can, or add `unenforced: {missing}`",
                )
            for name in stage.pass_env:
                if name not in environ:
                    p.add(
                        "PASS_ENV_UNSET",
                        f"stage '{e.stage}' takes {name} from the host, but it is not set",
                    )
    for type_name, names in by_type.items():
        uses = [(flow.stages[n], flow.environments[flow.stages[n].environment]) for n in names]
        for problem in registry[type_name].requirements(uses):
            p.add("REQUIREMENT", problem)
    return p.items
