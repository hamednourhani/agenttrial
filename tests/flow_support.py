"""Builders for the flow tests: a small suite bundle that mirrors schemas/examples/orders-go."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from agenttrial.flow import CompiledFlow, FlowRunner, HostEnvironment, RunSummary, compile_flow
from stub_environment import StubEnvironment, StubView


def doc(kind: str, version: str, name: str, spec: dict[str, Any]) -> dict[str, Any]:
    return {"kind": kind, "version": version, "name": name, "spec": spec}


def stage(name: str, *, environment: str | None = "stubs", **extra: Any) -> dict[str, Any]:
    run: dict[str, Any] = {"command": ["stub", name]}
    spec: dict[str, Any] = {"run": run}
    if environment is not None:
        spec["environment"] = environment
    for key in ("env", "pass_env", "network"):
        if key in extra:
            run[key] = extra.pop(key)
    spec.update(extra)
    return doc("Stage", "v1", name, spec)


def entry(
    name: str, read: list[str], write: list[str], results: list[str] | None = None
) -> dict[str, Any]:
    out: dict[str, Any] = {"stage": name, "read": read, "write": write}
    if results:
        out["results"] = results
    return out


def bundle() -> dict[str, Any]:
    flow = doc(
        "Flow",
        "v1",
        "default",
        {
            "task": [
                entry("agent", ["task.md", "prompts"], ["src"]),
                entry("build-check", ["src"], ["build"]),
                entry("acceptance", ["src", "scenarios", "scripts"], ["out"]),
                entry("report", ["src", "scripts"], ["report"], ["build-check", "acceptance"]),
            ],
            "limits": {"task_timeout_seconds": 600},
        },
    )
    suite = doc(
        "Suite",
        "v2",
        "orders-go",
        {
            "blueprint": "stub-blueprint",
            "tasks": [
                {"id": "task_01", "file": "tasks/task_01.md"},
                {"id": "task_02", "file": "tasks/task_02.md"},
            ],
            "files": [
                {"from": "prompts", "to": "prompts"},
                {"from": "files/scenarios", "to": "scenarios"},
                {"from": "files/run-all.sh", "to": "scripts/run-all.sh"},
            ],
        },
    )
    blueprint = doc(
        "Blueprint",
        "v1",
        "stub-blueprint",
        {
            "flow": "default",
            "task_file": "task.md",
            "needs": {"prompts": "the public brief", "scenarios": "the hidden scenarios"},
        },
    )
    names = ("agent", "build-check", "acceptance", "report")
    return {
        "suite": suite,
        "blueprint": blueprint,
        "flows": {"default": flow},
        "stages": {n: stage(n) for n in names},
        "environments": {"stubs": doc("Environment", "v1", "stubs", {"type": "stub"})},
        "files": {
            "tasks/task_01.md": "Task one: read orders.",
            "tasks/task_02.md": "Task two: add totals.",
            "prompts/write.md": "Write the program.",
            "files/scenarios/t1.json": '{"hidden": true}',
            "files/run-all.sh": "echo run",
            "judge-files/rubric.md": "Be fair.",
        },
        "arms": {
            "plain": {"treatment": doc("Treatment", "v6", "plain", {})},
            "model-b": {
                "treatment": doc(
                    "Treatment",
                    "v6",
                    "model-b",
                    {"stages": {"agent": {"run": {"env": {"MODEL": "b"}}}}},
                )
            },
            "off": {
                "treatment": doc(
                    "Treatment", "v6", "off", {"stages": {"build-check": {"enabled": False}}}
                )
            },
            "with-judge": {
                "treatment": doc(
                    "Treatment",
                    "v6",
                    "with-judge",
                    {
                        "files": [{"from": "judge-files", "to": "rubric"}],
                        "add_stages": [
                            {
                                "stage": "judge",
                                "phase": "task",
                                "before": "acceptance",
                                "read": ["task.md", "src", "rubric"],
                                "write": ["judge"],
                            }
                        ],
                        "stages": {"report": {"read_add": ["judge"]}},
                    },
                ),
                "stages": {"judge": stage("judge")},
                "files": {"judge-files/rubric.md": "Be fair."},
            },
            "with-canary": {
                "treatment": doc(
                    "Treatment",
                    "v6",
                    "with-canary",
                    {
                        "canaries": [{"label": "canary-1", "path": "notes/secret.txt"}],
                        "stages": {"agent": {"read_add": ["notes"]}},
                    },
                ),
            },
        },
    }


def default_behaviors() -> dict[str, Callable[[StubView], dict[str, Any] | None]]:
    def agent(v: StubView) -> dict[str, Any]:
        v.write("src/main.go", f"// {v.read('task.md')}\n")
        return {"status": "pass", "summary": "wrote src/main.go"}

    def build_check(v: StubView) -> dict[str, Any]:
        v.write("build/log.txt", v.read("src/main.go"))
        return {"status": "pass", "summary": "builds"}

    def acceptance(v: StubView) -> dict[str, Any]:
        v.write("out/scenarios.json", v.read("scenarios/t1.json"))
        return {"status": "pass", "summary": "1 of 1 scenarios"}

    def report(v: StubView) -> dict[str, Any]:
        lines = [f"{s}: {v.result_of(s)['status']}" for s in ("build-check", "acceptance")]
        v.write("report/report.md", "\n".join(lines))
        return {"status": "pass", "summary": "report written"}

    def judge(v: StubView) -> dict[str, Any]:
        v.write("judge/verdict.md", v.read("rubric/rubric.md"))
        return {"status": "pass", "summary": "judged"}

    return {
        "agent": agent,
        "build-check": build_check,
        "acceptance": acceptance,
        "report": report,
        "judge": judge,
    }


def flow_for(
    arm: str | None = None, mutate: Callable[[dict[str, Any]], None] | None = None
) -> CompiledFlow:
    b = bundle()
    if mutate:
        mutate(b)
    return compile_flow(b, arm)


class Harness:
    """A runner wired to a stub environment (and the host) inside a temp folder."""

    def __init__(
        self,
        tmp: Path,
        flow: CompiledFlow,
        behaviors: Mapping[str, Any] | None = None,
        *,
        confirm: Callable[[str], bool] | None = None,
        environ: Mapping[str, str] | None = None,
        clock: Callable[[], float] | None = None,
        registry_extra: Mapping[str, Any] | None = None,
    ) -> None:
        self.run_dir, self.workspace = tmp / "run-1", tmp / "workspace"
        self.stub = StubEnvironment({**default_behaviors(), **(behaviors or {})})
        self.plans: list[str] = []
        self.flow, self.environ, self.clock = flow, environ or {}, clock
        self.extra = dict(registry_extra or {})
        self.confirm = confirm or (lambda plan: self.plans.append(plan) or True)

    def runner(self) -> FlowRunner:
        kwargs: dict[str, Any] = {"environ": self.environ}
        if self.clock:
            kwargs["clock"] = self.clock
        return FlowRunner(
            self.flow,
            self.run_dir,
            self.workspace,
            {"stub": self.stub, "host": HostEnvironment(), **self.extra},
            self.confirm,
            **kwargs,
        )

    def run(self, *, resume: bool = False) -> RunSummary:
        return self.runner().run(resume=resume)


def statuses(summary: RunSummary, unit: str) -> dict[str, str]:
    return {r["stage"]: r["status"] for r in summary.stages(unit)}


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def loop_bundle(max_rounds: int = 3) -> dict[str, Any]:
    """The suite with the task phase as a loop: agent and gate, then a metrics stage."""
    b = bundle()
    names = ("agent", "gate", "metrics")
    b["stages"] = {n: stage(n) for n in names}
    task = [
        {
            "loop": {
                "max_rounds": max_rounds,
                "decides": "gate",
                "stages": [
                    entry("agent", ["task.md", "prompts", "feedback"], ["src"]),
                    entry("gate", ["src", "scenarios"], ["feedback"]),
                ],
            }
        },
        entry("metrics", ["src"], ["metrics"]),
    ]
    spec = b["flows"]["default"]["spec"]
    spec["task"] = task
    return b


def loop_behaviors(pass_on_round: int | dict[str, int]) -> dict[str, Any]:
    """Agent writes code and reads the feedback; the gate passes from the given round on."""

    def agent(v: StubView) -> dict[str, Any]:
        seen = v.read("feedback/feedback.md") if v.exists("feedback/feedback.md") else ""
        rnd = int(v.env["AGENTTRIAL_ROUND"])
        v.write("src/main.go", f"round {rnd} saw: {seen}\n")
        return {"status": "pass", "summary": f"round {rnd}"}

    def gate(v: StubView) -> dict[str, Any]:
        rnd = int(v.env["AGENTTRIAL_ROUND"])
        limit = pass_on_round if isinstance(pass_on_round, int) else pass_on_round[v.unit]
        ok = rnd >= limit
        v.write("feedback/feedback.md", "" if ok else f"failed in round {rnd}")
        return {"status": "pass" if ok else "fail", "summary": f"gate round {rnd}"}

    def metrics(v: StubView) -> dict[str, Any]:
        v.write("metrics/m.json", "{}")
        return {"status": "pass", "summary": "measured"}

    return {"agent": agent, "gate": gate, "metrics": metrics}
