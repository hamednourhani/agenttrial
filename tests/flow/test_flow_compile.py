"""Compile-time checks (RFC-0004 3.9): each check code has a case that proves it fires."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from agenttrial.flow import CHECKS, CompileError, compile_flow
from flow_support import bundle, flow_for

Mutate = Callable[[dict[str, Any]], None]


def _task(b: dict[str, Any]) -> list[dict[str, Any]]:
    return b["flows"]["default"]["spec"]["task"]


def _treat(b: dict[str, Any], arm: str) -> dict[str, Any]:
    return b["arms"][arm]["treatment"]["spec"]


def _unknown_stage(b: dict[str, Any]) -> None:
    _task(b).append({"stage": "ghost", "read": [], "write": []})


def _twice(b: dict[str, Any]) -> None:
    _task(b).append(dict(_task(b)[0]))


def _name_mismatch(b: dict[str, Any]) -> None:
    b["stages"]["agent"]["name"] = "author"


def _flow_unknown(b: dict[str, Any]) -> None:
    b["blueprint"]["spec"]["flow"] = "nowhere"


def _blueprint_missing(b: dict[str, Any]) -> None:
    del b["blueprint"]


def _blueprint_mismatch(b: dict[str, Any]) -> None:
    b["suite"]["spec"]["blueprint"] = "another-blueprint"


def _needs_missing(b: dict[str, Any]) -> None:
    b["blueprint"]["spec"]["needs"]["ledger"] = "the opening balances"


def _env_unknown(b: dict[str, Any]) -> None:
    b["stages"]["agent"]["spec"]["environment"] = "nowhere"


def _file_missing(b: dict[str, Any]) -> None:
    b["suite"]["spec"]["files"].append({"from": "files/nope", "to": "nope"})


def _data_overlap(b: dict[str, Any]) -> None:
    b["suite"]["spec"]["files"].append({"from": "files/run-all.sh", "to": "scripts"})


def _read_unprovided(b: dict[str, Any]) -> None:
    _task(b)[2]["read"][1] = "scenarioz"


def _write_overlaps(b: dict[str, Any]) -> None:
    _task(b)[0]["write"].append("scenarios")


def _results_later(b: dict[str, Any]) -> None:
    _task(b)[1]["results"] = ["report"]


def _shape(b: dict[str, Any]) -> None:
    _task(b)[0].pop("write")


def _arm_stage_unknown(b: dict[str, Any]) -> None:
    _treat(b, "model-b")["stages"]["ghost"] = {"enabled": False}


def _arm_insert(b: dict[str, Any]) -> None:
    _treat(b, "with-judge")["add_stages"][0]["before"] = "nowhere"


def _arm_exists(b: dict[str, Any]) -> None:
    _treat(b, "with-judge")["add_stages"][0]["stage"] = "agent"


def _loop_decider(b: dict[str, Any]) -> None:
    _task(b)[:] = [
        {"loop": {"max_rounds": 2, "decides": "ghost", "stages": [_task(b)[0], _task(b)[1]]}},
        *_task(b)[2:],
    ]


def _arm_stage_missing(b: dict[str, Any]) -> None:
    b["arms"]["with-judge"]["stages"].clear()


CASES: dict[str, tuple[Mutate, str | None]] = {
    "SHAPE": (_shape, None),
    "NAME_MISMATCH": (_name_mismatch, None),
    "BLUEPRINT_MISSING": (_blueprint_missing, None),
    "BLUEPRINT_MISMATCH": (_blueprint_mismatch, None),
    "NEEDS_MISSING": (_needs_missing, None),
    "FLOW_UNKNOWN": (_flow_unknown, None),
    "STAGE_UNKNOWN": (_unknown_stage, None),
    "STAGE_TWICE": (_twice, None),
    "ENV_UNKNOWN": (_env_unknown, None),
    "FILE_MISSING": (_file_missing, None),
    "DATA_OVERLAP": (_data_overlap, None),
    "READ_UNPROVIDED": (_read_unprovided, None),
    "WRITE_OVERLAPS_SUITE": (_write_overlaps, None),
    "RESULTS_NOT_EARLIER": (_results_later, None),
    "ARM_UNKNOWN": (lambda b: None, "no-such-arm"),
    "ARM_STAGE_UNKNOWN": (_arm_stage_unknown, "model-b"),
    "ARM_INSERT_POINT": (_arm_insert, "with-judge"),
    "ARM_STAGE_EXISTS": (_arm_exists, "with-judge"),
    "ARM_STAGE_MISSING": (_arm_stage_missing, "with-judge"),
    "LOOP_DECIDER": (_loop_decider, None),
}


def test_every_compile_check_has_a_case() -> None:
    assert set(CASES) == set(CHECKS)


@pytest.mark.parametrize("code", sorted(CASES))
def test_each_check_fires_with_its_code(code: str) -> None:
    mutate, arm = CASES[code]
    b = bundle()
    mutate(b)
    with pytest.raises(CompileError) as caught:
        compile_flow(b, arm)
    assert code in {p.code for p in caught.value.problems}


@pytest.mark.parametrize("bad", ["../secret", ".git", ".", "/etc", "a/../b", ".hidden/x"])
def test_unsafe_paths_are_refused(bad: str) -> None:
    b = bundle()
    _task(b)[0]["read"].append(bad)
    with pytest.raises(CompileError) as caught:
        compile_flow(b)
    assert any(p.code == "SHAPE" and bad in p.message for p in caught.value.problems)


def test_all_problems_come_back_at_once() -> None:
    b = bundle()
    _shape(b)
    b["blueprint"]["spec"]["flow"] = "BAD NAME"
    b["stages"]["report"]["spec"]["retry"] = {"max_attempts": 0}
    with pytest.raises(CompileError) as caught:
        compile_flow(b)
    assert len(caught.value.problems) >= 3


def test_shape_rules_from_the_schemas() -> None:
    def stage_with_access(b: dict[str, Any]) -> None:
        b["stages"]["agent"]["spec"]["read"] = ["scenarios"]

    def model_on_treatment(b: dict[str, Any]) -> None:
        _treat(b, "model-b")["model"] = "x"

    def retry_on_fail(b: dict[str, Any]) -> None:
        b["stages"]["agent"]["spec"]["retry"] = {"max_attempts": 2, "when": ["fail"]}

    def reserved_task(b: dict[str, Any]) -> None:
        b["suite"]["spec"]["tasks"][0]["id"] = "setup"

    for mutate, arm in (
        (stage_with_access, None),
        (model_on_treatment, "model-b"),
        (retry_on_fail, None),
        (reserved_task, None),
    ):
        b = bundle()
        mutate(b)
        with pytest.raises(CompileError) as caught:
            compile_flow(b, arm)
        assert {p.code for p in caught.value.problems} == {"SHAPE"}


def test_a_flow_entry_needs_both_lists() -> None:
    for key in ("read", "write"):
        b = bundle()
        _task(b)[0].pop(key)
        with pytest.raises(CompileError):
            compile_flow(b)


def test_every_example_arm_compiles_and_hashes_differ() -> None:
    hashes = {
        arm: flow_for(arm).hash
        for arm in (None, "plain", "model-b", "off", "with-judge", "with-canary")
    }
    assert len(set(hashes.values())) == len(hashes)
    assert flow_for("plain").hash == flow_for("plain").hash


def test_arm_changes_show_up_in_the_compiled_flow() -> None:
    judge = flow_for("with-judge")
    names = [e.stage for e in judge.entries]
    assert names.index("judge") == names.index("acceptance") - 1
    assert "judge" in next(e for e in judge.entries if e.stage == "report").read
    assert judge.files["rubric/rubric.md"] == "Be fair."
    assert flow_for("model-b").stages["agent"].run["env"] == {"MODEL": "b"}
    assert flow_for("off").entries[1].enabled is False
    canary = flow_for("with-canary")
    assert canary.canaries == (("canary-1", "notes/secret.txt"),)
    assert "notes" in next(e for e in canary.entries if e.stage == "agent").read


def test_the_frozen_form_carries_access_and_environment_changes() -> None:
    plain, canary = flow_for("plain"), flow_for("with-canary")
    assert plain.frozen["entries"] != canary.frozen["entries"]
    assert "stubs" in plain.frozen["environments"]


def test_tracked_paths_are_the_union_of_write_folders() -> None:
    assert flow_for().tracked_paths() == ["build", "out", "report", "src"]


def test_a_task_id_used_twice_is_refused() -> None:
    b = bundle()
    tasks = b["suite"]["spec"]["tasks"]
    tasks.append(dict(tasks[0]))
    with pytest.raises(CompileError) as caught:
        compile_flow(b, None)
    assert any("used twice" in p.message for p in caught.value.problems)


def test_the_flow_and_the_task_file_come_from_the_blueprint_not_the_suite() -> None:
    b = bundle()
    b["blueprint"]["spec"]["task_file"] = "current-task.md"
    _task(b)[0]["read"][0] = "current-task.md"
    flow = compile_flow(b)
    assert flow.task_file == "current-task.md"
    b["suite"]["spec"]["flow"] = "default"  # a suite may not say how it runs
    with pytest.raises(CompileError) as caught:
        compile_flow(b)
    assert any(p.code == "SHAPE" and "flow" in p.message for p in caught.value.problems)


def test_a_missing_need_names_the_need_and_the_reason_and_how_to_fix_it() -> None:
    b = bundle()
    b["blueprint"]["spec"]["needs"]["ledger"] = "the opening balances"
    with pytest.raises(CompileError) as caught:
        compile_flow(b)
    text = " ".join(p.message for p in caught.value.problems)
    assert "needs 'ledger'" in text and "the opening balances" in text and "to: ledger" in text


def test_a_need_is_met_by_a_folder_or_a_file_under_it() -> None:
    b = bundle()
    b["blueprint"]["spec"]["needs"] = {"scripts": "the runner script", "scenarios": "checks"}
    assert compile_flow(b).hash  # files/run-all.sh lands in scripts/, files/scenarios in scenarios/


def test_a_blueprint_with_a_bad_shape_is_refused_with_every_problem() -> None:
    b = bundle()
    b["blueprint"]["spec"] = {"flow": "BAD", "task_file": "../x", "needs": {"..": ""}}
    with pytest.raises(CompileError) as caught:
        compile_flow(b)
    assert len([p for p in caught.value.problems if p.code == "SHAPE"]) >= 3
