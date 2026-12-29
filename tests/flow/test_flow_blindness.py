"""The runner is blind to what stages are and do (ADR-0023). These tests enforce it mechanically.

They do not hunt for words. They compare what the runner touches with a short, reviewed list
(`agenttrial.flow.contract` and `CORE_KEYS` below). A name that is not on a list fails until
someone adds it with a reason, so a leak cannot pass by using a word nobody thought of.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

from agenttrial.flow import CompileError, check_runs, compile_flow, preflight
from agenttrial.flow import contract as C
from agenttrial.flow.host import HostEnvironment
from flow_support import Harness, bundle, doc, flow_for, loop_behaviors, loop_bundle, stage
from stub_environment import StubEnvironment, StubView

ROOT = Path(__file__).resolve().parents[2]
FLOW = ROOT / "src/agenttrial/flow"
SCHEMAS = ROOT / "schemas"
# Environment components and pure data are allowed to know their own `run` keys; the core is not.
NOT_CORE = {"host", "process", "contract", "__init__"}
CORE = sorted(p for p in FLOW.glob("*.py") if p.stem not in NOT_CORE)

# Every string the core uses as a key, read or write, in suite, flow, stage, treatment, result,
# state and record documents. Nothing here is stage-owned: those names live in a stage's `run`
# block or in its `details` and `usage`, which the core never opens.
CORE_KEYS = {
    # the envelope every file has
    "kind", "version", "name", "spec", "title", "type",
    # suite, flow, entries, loops
    "flow", "suite", "blueprint", "needs", "task_file", "tasks", "task", "id", "file", "files",
    "from", "to",
    "canaries", "label", "path", "phase", "stage", "stages", "read", "write", "results",
    "loop", "max_rounds", "decides", "limits", "task_timeout_seconds", "limit",
    # stage file
    "environment", "run", "timeout_seconds", "retry", "max_attempts", "when", "unenforced",
    # treatment
    "treatment", "arm", "arms", "enabled", "results_add", "add_stages", "before", "after",
    # what a stage returns: only `status` and `summary` are read, the others are carried
    "status", "summary", "details", "usage",
    # the compiled form and the frozen document
    "entries", "envs", "loops", "host",
    # the state file and the record
    "attempts", "base_commit", "frozen_hash", "last_commit", "position", "round", "stalled",
    "stop_reason", "task_elapsed_seconds", "tasks_done", "event", "reason", "unit",
}  # fmt: skip


def _keys_used(path: Path) -> set[str]:
    found: set[str] = set()
    for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if (
            isinstance(n, ast.Subscript)
            and isinstance(n.slice, ast.Constant)
            and isinstance(n.slice.value, str)
        ):
            found.add(n.slice.value)
        elif (
            isinstance(n, ast.Call)
            and isinstance(n.func, ast.Attribute)
            and n.func.attr in {"get", "pop", "setdefault"}
            and n.args
            and isinstance(n.args[0], ast.Constant)
            and isinstance(n.args[0].value, str)
        ):
            found.add(n.args[0].value)
    return found


@pytest.mark.parametrize("module", CORE, ids=lambda p: p.stem)
def test_the_core_uses_only_keys_on_the_reviewed_list(module: Path) -> None:
    unknown = _keys_used(module) - CORE_KEYS
    assert not unknown, (
        f"{module.name} reads or writes {sorted(unknown)}. Is it stage-owned? Then the core must "
        "not touch it (put it in the stage's `run` block). If the runner truly needs it, add it "
        "to CORE_KEYS and agenttrial.flow.contract with a reason, in a reviewed change."
    )


def _parents(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    return {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}


@pytest.mark.parametrize("module", CORE, ids=lambda p: p.stem)
def test_the_core_only_passes_a_run_block_along_and_never_opens_it(module: Path) -> None:
    tree = ast.parse(module.read_text(encoding="utf-8"))
    up = _parents(tree)
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Attribute) and node.attr == "run"):
            continue
        parent = up[node]
        called = isinstance(parent, ast.Call) and parent.func is node  # environment.run(call)
        handed_on = isinstance(parent, ast.Call | ast.keyword | ast.Dict)  # an argument or a value
        assert called or handed_on, (
            f"{module.name}:{node.lineno}: a stage's `run` block may only be handed on, "
            f"not opened ({ast.unparse(parent)})"
        )


def test_the_core_sets_only_the_variables_listed_as_facts() -> None:
    used: set[str] = set()
    for module in CORE:
        for n in ast.walk(ast.parse(module.read_text(encoding="utf-8"))):
            if (
                isinstance(n, ast.Constant)
                and isinstance(n.value, str)
                and "AGENTTRIAL_" in n.value
            ):
                used.add(n.value)
    assert used == set(C.FACTS), f"variables set for every stage: {used ^ set(C.FACTS)}"
    host = (FLOW / "host.py").read_text(encoding="utf-8")
    for name in C.ENVIRONMENT_FACTS:
        assert name in host


def _schema(name: str) -> dict[str, Any]:
    return yaml.safe_load((SCHEMAS / f"{name}.schema.yaml").read_text(encoding="utf-8"))


def test_the_schemas_hold_exactly_the_names_in_the_contract() -> None:
    blueprint_spec = _schema("blueprint")["properties"]["spec"]["properties"]
    assert set(blueprint_spec) == set(C.BLUEPRINT_FILE)
    stage_spec = _schema("stage")["properties"]["spec"]["properties"]
    assert set(stage_spec) == set(C.STAGE_FILE)
    assert "properties" not in stage_spec["run"], "the `run` block is opaque to the schema too"
    change = _schema("treatment")["properties"]["spec"]["properties"]["stages"]
    assert set(change["additionalProperties"]["properties"]) == set(C.TREATMENT_STAGE)
    limits = _schema("flow")["properties"]["spec"]["properties"]["limits"]["properties"]
    assert set(limits) == set(C.FLOW_LIMITS)
    result = _schema("stage-result")["properties"]
    assert set(result) == {*C.STAGE_RESULT_READ, *C.STAGE_RESULT_OPAQUE}
    for opaque in C.STAGE_RESULT_OPAQUE:
        assert "properties" not in result[opaque], f"`{opaque}` must stay free-form"


def test_every_name_in_the_contract_has_a_reason() -> None:
    for table in (
        C.STAGE_FILE,
        C.BLUEPRINT_FILE,
        C.TREATMENT_STAGE,
        C.STAGE_RESULT_READ,
        C.FLOW_LIMITS,
        C.FACTS,
    ):
        assert all(isinstance(why, str) and len(why) > 8 for why in table.values())


# ---- behavior: what the runner does with things it does not understand -----------------------


def _record(summary: Any) -> list[tuple[Any, ...]]:
    return [
        (r["event"], r.get("round"), r.get("attempt"), r.get("status"), r.get("check"))
        for r in summary.records
        if r["event"] in ("stage", "stop", "decided")
    ]


def _renamed(b: dict[str, Any], mapping: dict[str, str]) -> dict[str, Any]:
    """The same suite with every stage called something else (and the env names changed too)."""
    out = {**b, "stages": {}}
    for old, new in mapping.items():
        s = dict(b["stages"][old])
        s["name"] = new
        out["stages"][new] = s

    def walk(items: list[Any]) -> list[Any]:
        res = []
        for e in items:
            if "loop" in e:
                loop = dict(e["loop"])
                loop["decides"] = mapping[loop["decides"]]
                loop["stages"] = walk(loop["stages"])
                res.append({"loop": loop})
            else:
                e = dict(e, stage=mapping[e["stage"]])
                if "results" in e:
                    e["results"] = [mapping[r] for r in e["results"]]
                res.append(e)
        return res

    flows = {}
    for name, f in b["flows"].items():
        spec = dict(f["spec"])
        spec["task"] = walk(spec["task"])
        flows[name] = {**f, "spec": spec}
    out["flows"] = flows
    return out


def test_renaming_every_stage_changes_nothing_the_runner_does(tmp_path: Path) -> None:
    mapping = {"agent": "s1", "gate": "s2", "metrics": "s3"}
    plain = loop_bundle(max_rounds=3)
    renamed = _renamed(plain, mapping)
    behaviors = loop_behaviors(2)

    def run(where: Path, b: dict[str, Any], names: dict[str, str]) -> Any:
        flow = compile_flow(b)
        return Harness(where, flow, {names[k]: v for k, v in behaviors.items()}).run()

    first = run(tmp_path / "a", plain, {k: k for k in mapping})
    second = run(tmp_path / "b", renamed, mapping)
    assert _record(first) == _record(second)
    assert first.decisions() == second.decisions() and first.tasks_done == second.tasks_done


def test_whatever_a_stage_reports_in_usage_and_details_is_stored_and_never_acted_on(
    tmp_path: Path,
) -> None:
    odd_usage = {"mana": 7, "tokens_in": 10**15, "cost": 10**9, "steps": 10**9}
    odd_details = {"check": "NOT_A_RUNNER_CHECK", "decides": True, "anything": [1, {"x": None}]}

    def agent(v: StubView) -> dict[str, Any]:
        v.write("src/main.go", "x")
        return {"status": "pass", "summary": "ok", "details": odd_details, "usage": odd_usage}

    h = Harness(tmp_path, compile_flow(loop_bundle(3)), {**loop_behaviors(2), "agent": agent})
    summary = h.run()
    assert summary.stalled is None and summary.decisions() == {"task_01": 2, "task_02": 2}
    rows = [r for r in summary.stages("task_01") if r["stage"] == "agent"]
    assert [r["usage"] for r in rows] == [odd_usage, odd_usage]
    assert all(r["check"] is None for r in rows)  # a stage's own "check" never becomes the runner's
    stored = h.run_dir / "results/tasks/task_01/agent/round-1/attempt-1/result/result.json"
    assert '"mana": 7' in stored.read_text(encoding="utf-8")


def test_a_run_block_with_keys_nobody_knows_compiles_and_only_its_environment_objects() -> None:
    def odd(b: dict[str, Any]) -> None:
        b["stages"]["agent"]["spec"]["run"]["zzz"] = {"deep": [1, 2]}

    flow = flow_for("plain", odd)  # the runner and the compiler do not care
    assert flow.stages["agent"].run["zzz"] == {"deep": [1, 2]}
    assert check_runs(flow, {"stub": StubEnvironment({})}) == []  # this environment accepts it

    def on_the_host(b: dict[str, Any]) -> None:
        s = stage("agent", environment=None)
        s["spec"]["run"].update({"command": [sys.executable, "-c", "pass"], "zzz": 1})
        b["stages"]["agent"] = s

    flow = flow_for("plain", on_the_host)
    found = check_runs(flow, {"host": HostEnvironment(), "stub": StubEnvironment({})})
    assert [p.code for p in found] == ["RUN_INVALID"]
    assert "unknown key 'zzz'" in found[0].message
    registry = {"host": HostEnvironment(), "stub": StubEnvironment({})}
    assert "RUN_INVALID" in {p.code for p in preflight(flow, registry)}


def test_the_host_environment_refuses_a_shell_string_as_a_command() -> None:
    def shell(b: dict[str, Any]) -> None:
        s = stage("agent", environment=None)
        s["spec"]["run"]["command"] = "go build ./..."
        b["stages"]["agent"] = s

    flow = flow_for("plain", shell)
    problems = check_runs(flow, {"host": HostEnvironment(), "stub": StubEnvironment({})})
    assert any("never a shell string" in p.message for p in problems)


def test_a_treatment_changes_a_run_block_by_deep_merge_and_can_drop_a_secret() -> None:
    b = bundle()
    b["stages"]["agent"]["spec"]["run"].update(
        {"env": {"KEEP": "1", "MODEL": "a"}, "pass_env": ["API_TOKEN"], "nested": {"a": 1, "b": 2}}
    )
    b["arms"]["tweak"] = {
        "treatment": doc(
            "Treatment",
            "v6",
            "tweak",
            {
                "stages": {
                    "agent": {"run": {"env": {"MODEL": "b"}, "pass_env": [], "nested": {"b": 3}}}
                }
            },
        )
    }
    run = compile_flow(b, "tweak").stages["agent"].run
    assert run["env"] == {"KEEP": "1", "MODEL": "b"}  # mappings merge, the key is replaced
    assert run["pass_env"] == []  # a list is replaced: the arm takes no secret
    assert run["nested"] == {"a": 1, "b": 3}
    assert compile_flow(b, None).stages["agent"].run["pass_env"] == ["API_TOKEN"]  # no arm: as is


def test_the_stage_file_has_no_other_place_for_run_settings() -> None:
    for key in ("command", "env", "pass_env", "network", "limits"):
        b = bundle()
        b["stages"]["agent"]["spec"][key] = {} if key in ("env", "limits") else "x"
        with pytest.raises(CompileError):
            compile_flow(b)
    b = bundle()
    b["arms"]["model-b"]["treatment"]["spec"]["stages"]["agent"] = {"env": {"MODEL": "b"}}
    with pytest.raises(CompileError):
        compile_flow(b, "model-b")
    b = bundle()
    b["flows"]["default"]["spec"]["limits"]["task_tokens"] = 5
    with pytest.raises(CompileError):
        compile_flow(b)


def test_a_stage_that_runs_in_no_registered_environment_is_a_preflight_problem() -> None:
    flow = flow_for("plain")
    problems = preflight(flow, {"host": HostEnvironment()})
    assert "ENV_TYPE_MISSING" in {p.code for p in problems}
