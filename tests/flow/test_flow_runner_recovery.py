"""Retries, brakes, resume, confirmation, freeze and preflight, end to end."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from agenttrial.flow import FlowError, FrozenMismatch, NotConfirmed, PreflightError
from flow_support import Harness, flow_for, read_json, statuses
from stub_environment import StubTimeout, StubView


def _retry(stage: str, attempts: int, when: list[str] | None = None) -> Any:
    def mutate(b: dict[str, Any]) -> None:
        retry: dict[str, Any] = {"max_attempts": attempts}
        if when is not None:
            retry["when"] = when
        b["stages"][stage]["spec"]["retry"] = retry

    return mutate


def test_a_timeout_is_retried_from_a_clean_copy_of_the_stage_folders(tmp_path: Path) -> None:
    seen: list[bool] = []

    def flaky(v: StubView) -> dict[str, Any]:
        if v.unit == "task_01":
            seen.append(v.exists("out/junk.txt"))
            if v.attempt == 1:
                v.write("out/junk.txt", "half done")
                raise StubTimeout
        return {"status": "pass", "summary": f"attempt {v.attempt}"}

    h = Harness(
        tmp_path, flow_for("plain", _retry("acceptance", 2, ["timeout"])), {"acceptance": flaky}
    )
    summary = h.run()
    rows = [r for r in summary.stages("task_01") if r["stage"] == "acceptance"]
    assert [(r["attempt"], r["status"], r["check"]) for r in rows] == [
        (1, "error", "RT_TIMEOUT"),
        (2, "pass", None),
    ]
    assert seen == [False, False]  # the retry started from the pre-attempt copy
    assert (h.run_dir / "results/tasks/task_01/acceptance/attempt-1/result/result.json").is_file()
    assert (h.run_dir / "results/tasks/task_01/acceptance/attempt-2/result/result.json").is_file()
    assert not (h.workspace / "out/junk.txt").exists()


def test_retries_stop_at_the_limit_and_the_last_error_is_recorded(tmp_path: Path) -> None:
    def always(v: StubView) -> dict[str, Any]:
        raise StubTimeout

    h = Harness(tmp_path, flow_for("plain", _retry("acceptance", 3)), {"acceptance": always})
    rows = [r for r in h.run().stages("task_01") if r["stage"] == "acceptance"]
    assert [r["attempt"] for r in rows] == [1, 2, 3] and {r["status"] for r in rows} == {"error"}


def test_retry_only_applies_to_the_outcomes_it_names(tmp_path: Path) -> None:
    def boom(v: StubView) -> dict[str, Any]:
        raise RuntimeError("bang")

    h = Harness(
        tmp_path, flow_for("plain", _retry("acceptance", 3, ["timeout"])), {"acceptance": boom}
    )
    assert len([r for r in h.run().stages("task_01") if r["stage"] == "acceptance"]) == 1


def test_the_task_time_brake_skips_the_rest_and_records_why(tmp_path: Path) -> None:
    now = [0.0]

    def slow_agent(v: StubView) -> dict[str, Any]:
        now[0] += 700
        return {"status": "pass", "summary": "slow"}

    h = Harness(tmp_path, flow_for("plain"), {"agent": slow_agent}, clock=lambda: now[0])
    summary = h.run()
    assert statuses(summary, "task_01") == {
        "agent": "pass",
        "build-check": "skipped",
        "acceptance": "skipped",
        "report": "skipped",
    }
    skipped = [r for r in summary.stages("task_01") if r["status"] == "skipped"]
    assert {r["check"] for r in skipped} == {"RT_BRAKE_TASK_TIMEOUT"}
    assert summary.stops() == {
        "task_01": "task_timeout",
        "task_02": "task_timeout",
    }  # next task starts fresh
    assert summary.tasks_done == ["task_01", "task_02"]


def _halting(flag: dict[str, bool]) -> Any:
    class Halt(BaseException):
        """Stands for the runner process dying (kill, power cut)."""

    def acceptance(v: StubView) -> dict[str, Any]:
        v.write("out/partial.txt", "partial")
        if v.unit == "task_02" and flag["halt"]:
            raise Halt
        return {"status": "pass", "summary": f"ok on attempt {v.attempt}"}

    return Halt, acceptance


def test_resume_continues_a_halted_run_and_discards_partial_edits(tmp_path: Path) -> None:
    flag = {"halt": True}
    halt, acceptance = _halting(flag)
    h = Harness(tmp_path, flow_for("plain", _retry("acceptance", 2)), {"acceptance": acceptance})
    with pytest.raises(halt):
        h.run()
    state = read_json(h.run_dir / "state.yaml")["spec"]
    assert state["task"] == "task_02" and state["tasks_done"] == ["task_01"]
    assert state["stages"]["acceptance"] == {
        "attempts": 1,
        "runs": 1,
        "status": "running",
    }  # counted when it STARTED
    flag["halt"] = False
    summary = h.run(resume=True)
    assert summary.tasks_done == ["task_01", "task_02"]
    assert [c for c in h.stub.calls if c[1] == "task_01" and c[0] == "agent"] == [
        ("agent", "task_01", 1)
    ]  # not re-run
    final = [r for r in summary.stages("task_02") if r["stage"] == "acceptance"]
    assert final[-1]["attempt"] == 2 and final[-1]["summary"] == "ok on attempt 2"
    assert len(h.plans) == 1  # same frozen plan: not asked again


def test_an_interrupted_attempt_counts_so_nothing_is_retried_forever(tmp_path: Path) -> None:
    flag = {"halt": True}
    halt, acceptance = _halting(flag)
    h = Harness(tmp_path, flow_for("plain"), {"acceptance": acceptance})  # no retry: one attempt
    with pytest.raises(halt):
        h.run()
    flag["halt"] = False
    summary = h.run(resume=True)
    row = [r for r in summary.stages("task_02") if r["stage"] == "acceptance"][-1]
    assert (row["status"], row["check"]) == ("error", "RT_ATTEMPTS_EXHAUSTED")
    assert statuses(summary, "task_02")["report"] == "pass"


def test_a_changed_flow_cannot_resume(tmp_path: Path) -> None:
    flag = {"halt": True}
    halt, acceptance = _halting(flag)
    h = Harness(tmp_path, flow_for("plain"), {"acceptance": acceptance})
    with pytest.raises(halt):
        h.run()
    other = Harness(tmp_path, flow_for("model-b"), {"acceptance": acceptance})
    with pytest.raises(FrozenMismatch, match="RT_FROZEN_MISMATCH"):
        other.run(resume=True)


def test_a_finished_run_folder_is_not_reused_for_a_new_run(tmp_path: Path) -> None:
    h = Harness(tmp_path, flow_for("plain"))
    h.run()
    with pytest.raises(FlowError, match="already has a state"):
        h.run()
    with pytest.raises(FlowError, match="nothing to resume"):
        Harness(tmp_path / "fresh", flow_for("plain")).run(resume=True)


def test_nothing_runs_until_the_plan_is_confirmed(tmp_path: Path) -> None:
    shown: list[str] = []
    h = Harness(tmp_path, flow_for("plain"), confirm=lambda plan: shown.append(plan) or False)
    with pytest.raises(NotConfirmed, match="RT_NOT_CONFIRMED"):
        h.run()
    assert shown and "PLAN" in shown[0] and h.stub.calls == []
    assert not h.workspace.exists() and not (h.run_dir / "state.yaml").exists()


def test_preflight_lists_every_problem_before_anything_runs(tmp_path: Path) -> None:
    def broken(b: dict[str, Any]) -> None:
        b["environments"]["boxed"] = {
            "kind": "Environment",
            "version": "v1",
            "name": "boxed",
            "spec": {"type": "container"},
        }
        b["stages"]["build-check"]["spec"]["environment"] = "boxed"
        b["stages"]["agent"]["spec"]["run"]["pass_env"] = ["API_TOKEN"]
        b["stages"]["report"]["spec"].pop("environment")  # the host cannot enforce its folders

    h = Harness(tmp_path, flow_for("plain", broken))
    with pytest.raises(PreflightError) as caught:
        h.run()
    codes = {p.code for p in caught.value.problems}
    assert {"ENV_TYPE_MISSING", "REQUIREMENT", "UNENFORCED"} <= codes
    assert any("takes API_TOKEN from the host" in p.message for p in caught.value.problems)
    assert h.stub.calls == [] and not h.run_dir.exists()
