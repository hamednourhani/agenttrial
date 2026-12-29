"""Phase 2: loops with a deciding stage, rounds, feedback, stalls, token brake and resume."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from agenttrial.flow import CompileError, StubView, compile_flow
from flow_support import Harness, loop_behaviors, loop_bundle, read_json


def _run(tmp: Path, pass_on: Any = 2, **kwargs: Any) -> tuple[Harness, Any]:
    flow = compile_flow(loop_bundle(kwargs.pop("max_rounds", 3), kwargs.pop("tokens", None)))
    behaviors = loop_behaviors(pass_on)
    behaviors.update(kwargs.pop("behaviors", {}))
    h = Harness(tmp, flow, behaviors, **kwargs)
    return h, h.run()


def test_the_loop_repeats_until_the_deciding_stage_passes(tmp_path: Path) -> None:
    h, summary = _run(tmp_path, pass_on=2)
    task = summary.stages("task_01")
    assert [
        (r["stage"], r["round"], r["status"]) for r in task if r["stage"] in ("agent", "gate")
    ] == [
        ("agent", 1, "pass"),
        ("gate", 1, "fail"),
        ("agent", 2, "pass"),
        ("gate", 2, "pass"),
    ]
    assert summary.decisions() == {"task_01": 2, "task_02": 2}
    assert summary.tasks_done == ["task_01", "task_02"] and summary.stalled is None
    assert [r["stage"] for r in task][-1] == "metrics"  # stages after the loop run once
    assert (
        h.run_dir / "results/tasks/task_01/agent/round-2/attempt-1/result/result.json"
    ).is_file()


def test_feedback_written_by_the_gate_reaches_the_agent_next_round(tmp_path: Path) -> None:
    h, _ = _run(tmp_path, pass_on=2)
    assert (h.workspace / "src/main.go").read_text(
        encoding="utf-8"
    ) == "round 2 saw: failed in round 1\n"


def test_a_loop_that_never_passes_stalls_and_stops_the_run(tmp_path: Path) -> None:
    h, summary = _run(tmp_path, pass_on=99, max_rounds=2)
    assert summary.stalled == {"unit": "task_01", "reason": "max_rounds"}
    assert summary.tasks_done == [] and summary.stops() == {"task_01": "max_rounds"}
    assert [r["check"] for r in summary.records if r["event"] == "stop"] == ["RT_LOOP_STALLED"]
    assert {r["unit"] for r in summary.stages()} == {"task_01"}  # the next task never started
    assert "metrics" not in {r["stage"] for r in summary.stages()}
    assert read_json(h.run_dir / "state.yaml")["spec"]["stalled"] is True


def test_resume_restarts_a_stalled_task_from_where_it_began(tmp_path: Path) -> None:
    passing = {"on": 99}

    def gate(v: StubView) -> dict[str, Any]:
        ok = int(v.env["AGENTTRIAL_ROUND"]) >= passing["on"]
        v.write("feedback/feedback.md", "" if ok else "no")
        return {"status": "pass" if ok else "fail", "summary": "gate"}

    h, first = _run(tmp_path, max_rounds=2, behaviors={"gate": gate})
    assert first.stalled is not None
    (h.workspace / "src/stale.go").write_text("left over from the stalled try", encoding="utf-8")
    passing["on"] = 1
    again = h.run(resume=True)
    assert again.stalled is None and again.tasks_done == ["task_01", "task_02"]
    assert not (h.workspace / "src/stale.go").exists()  # tracked folders went back to the start
    assert again.decisions() == {"task_01": 1, "task_02": 1}
    assert len(h.plans) == 1
    kept = list((h.run_dir / "results" / "stalled").glob("task_01-*"))
    assert kept, "the stalled try's results are moved aside, not deleted"


def test_an_error_inside_a_loop_stops_the_run_as_an_infrastructure_stop(tmp_path: Path) -> None:
    def broken(v: StubView) -> dict[str, Any]:
        raise RuntimeError

    _, summary = _run(tmp_path, behaviors={"agent": broken})
    assert summary.stalled == {"unit": "task_01", "reason": "stage_error"}
    assert summary.stops() == {"task_01": "stage_error"}
    assert [r["check"] for r in summary.records if r["event"] == "stop"] == ["RT_LOOP_STAGE_ERROR"]


def test_the_token_brake_ends_the_task_and_remaining_stages_are_skipped(tmp_path: Path) -> None:
    def hungry(v: StubView) -> dict[str, Any]:
        left = int(v.env["AGENTTRIAL_TOKENS_LEFT"])
        v.write("src/main.go", "x")
        return {
            "status": "pass",
            "summary": f"left {left}",
            "usage": {"tokens_in": 500, "tokens_out": 100},
        }

    _, summary = _run(tmp_path, pass_on=99, tokens=1000, behaviors={"agent": hungry})
    assert summary.stalled == {"unit": "task_01", "reason": "token_cap"}
    agents = [
        r for r in summary.stages("task_01") if r["stage"] == "agent" and r["status"] == "pass"
    ]
    assert [r["summary"] for r in agents] == ["left 1000", "left 400"]
    skipped = [r for r in summary.stages("task_01") if r["status"] == "skipped"]
    assert skipped and {r["check"] for r in skipped} == {"RT_BRAKE_TOKEN_CAP"}


def test_the_time_brake_inside_a_loop_stalls_the_task(tmp_path: Path) -> None:
    now = [0.0]

    def slow(v: StubView) -> dict[str, Any]:
        now[0] += 700
        v.write("src/main.go", "x")
        return {"status": "pass", "summary": "slow"}

    _, summary = _run(tmp_path, pass_on=99, behaviors={"agent": slow}, clock=lambda: now[0])
    assert summary.stalled == {"unit": "task_01", "reason": "task_timeout"}


def test_stages_see_the_unit_round_and_attempt(tmp_path: Path) -> None:
    seen: list[tuple[str, str, str]] = []

    def agent(v: StubView) -> dict[str, Any]:
        seen.append(
            (v.env["AGENTTRIAL_UNIT"], v.env["AGENTTRIAL_ROUND"], v.env["AGENTTRIAL_ATTEMPT"])
        )
        return {"status": "pass", "summary": "ok"}

    _run(tmp_path, pass_on=2, behaviors={"agent": agent})
    assert seen[:2] == [("task_01", "1", "1"), ("task_01", "2", "1")]


def test_a_crash_in_the_middle_of_a_round_resumes_inside_that_round(tmp_path: Path) -> None:
    class Halt(BaseException):
        pass

    state = {"halt": True}

    def gate(v: StubView) -> dict[str, Any]:
        rnd = int(v.env["AGENTTRIAL_ROUND"])
        if rnd == 2 and state["halt"]:
            raise Halt
        v.write("feedback/feedback.md", "" if rnd >= 2 else "no")
        return {"status": "pass" if rnd >= 2 else "fail", "summary": f"gate {rnd}"}

    b = loop_bundle(3)
    b["stages"]["gate"]["spec"]["retry"] = {"max_attempts": 2}  # an interrupted attempt counts
    h = Harness(tmp_path, compile_flow(b), {**loop_behaviors(2), "gate": gate})
    with pytest.raises(Halt):
        h.run()
    st = read_json(h.run_dir / "state.yaml")["spec"]
    assert st["round"] == 2 and st["stages"]["gate"]["status"] == "running"
    state["halt"] = False
    summary = h.run(resume=True)
    assert summary.tasks_done == ["task_01", "task_02"]
    agents_task1 = [r for r in summary.stages("task_01") if r["stage"] == "agent"]
    assert [r["round"] for r in agents_task1] == [1, 2]  # the agent of round 2 did not run again


def test_loop_shape_and_decider_are_checked_at_compile_time() -> None:
    b = loop_bundle()
    b["flows"]["default"]["spec"]["task"][0]["loop"]["decides"] = "metrics"
    with pytest.raises(CompileError) as caught:
        compile_flow(b)
    assert {p.code for p in caught.value.problems} == {"LOOP_DECIDER"}
    b = loop_bundle()
    b["flows"]["default"]["spec"]["setup"] = [b["flows"]["default"]["spec"]["task"][0]]
    with pytest.raises(CompileError) as caught:
        compile_flow(b)
    assert {p.code for p in caught.value.problems} == {"SHAPE"}
    b = loop_bundle()
    b["arms"]["off"] = {
        "treatment": {
            "kind": "Treatment",
            "version": "v6",
            "name": "off",
            "spec": {"stages": {"gate": {"enabled": False}}},
        }
    }
    with pytest.raises(CompileError) as caught:
        compile_flow(b, "off")
    assert "turned off" in str(caught.value)


def test_an_arm_can_change_the_loop_stages_and_the_hash_follows(tmp_path: Path) -> None:
    b = loop_bundle()
    b["arms"]["more"] = {
        "treatment": {
            "kind": "Treatment",
            "version": "v6",
            "name": "more",
            "spec": {"stages": {"agent": {"env": {"MODEL": "b"}}}},
        }
    }
    assert compile_flow(b).hash != compile_flow(b, "more").hash
