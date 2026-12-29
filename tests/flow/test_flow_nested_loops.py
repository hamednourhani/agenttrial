"""Nested loops: a stage that does not pass sends its own loop back to its start.

The flow of every test here is longer than the loops in it:

    intake                                   (before the loops)
    loop A: agent, judge, loop C: bugfix, gate, docs
    metrics                                  (after the loops)

so a fail inside the inner loop C, and the stages before and after it, can all be seen.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from agenttrial.flow import compile_flow
from flow_support import Harness, entry, loop_bundle, read_json
from stub_environment import StubView

FOLDERS = {
    "intake": "intake",
    "agent": "src",
    "judge": "feedback/judge",
    "bugfix": "patch",
    "gate": "feedback/gate",
    "docs": "docs",
    "metrics": "metrics",
    "fix": "fix",
    "build": "build",
    "review": "feedback/review",
}


class Halt(BaseException):
    pass


def nested_bundle(a_tries: int = 3, c_tries: int = 3) -> dict[str, Any]:
    b = loop_bundle()
    b["stages"] = {n: b["stages"]["agent"] | {"name": n} for n in FOLDERS}
    for n in FOLDERS:
        b["stages"][n]["spec"] = {**b["stages"]["agent"]["spec"], "run": {"command": ["stub", n]}}
    inner = {
        "loop": {
            "max_tries": c_tries,
            "stages": [
                entry("bugfix", ["src", "feedback"], ["patch"]),
                entry("gate", ["src", "patch", "scenarios"], ["feedback/gate"]),
            ],
        }
    }
    outer = {
        "loop": {
            "max_tries": a_tries,
            "stages": [
                entry("agent", ["task.md", "prompts", "intake", "feedback"], ["src"]),
                entry("judge", ["src"], ["feedback/judge"]),
                inner,
                entry("docs", ["src", "patch"], ["docs"]),
            ],
        }
    }
    task = [entry("intake", ["task.md"], ["intake"]), outer, entry("metrics", ["src"], ["metrics"])]
    b["flows"]["default"]["spec"]["task"] = task
    return b


def deep_bundle(a_tries: int, b_tries: int, c_tries: int) -> dict[str, Any]:
    """Three loops inside each other: A holds B holds C, with a stage before and after each."""
    b = nested_bundle()
    innermost = {
        "loop": {
            "max_tries": c_tries,
            "stages": [
                entry("build", ["src", "fix"], ["build"]),
                entry("gate", ["src", "build", "scenarios"], ["feedback/gate"]),
            ],
        }
    }
    middle = {
        "loop": {
            "max_tries": b_tries,
            "stages": [
                entry("fix", ["src", "feedback"], ["fix"]),
                innermost,
                entry("review", ["src", "build"], ["feedback/review"]),
            ],
        }
    }
    outer = {
        "loop": {
            "max_tries": a_tries,
            "stages": [
                entry("agent", ["task.md", "prompts", "intake", "feedback"], ["src"]),
                middle,
                entry("docs", ["src"], ["docs"]),
            ],
        }
    }
    task = [entry("intake", ["task.md"], ["intake"]), outer, entry("metrics", ["src"], ["metrics"])]
    b["flows"]["default"]["spec"]["task"] = task
    return b


def scripted(script: dict[str, list[str]]) -> dict[str, Any]:
    """Every stage writes a file and answers from its script; the last answer repeats."""
    calls: Counter[tuple[str, str]] = Counter()

    def make(name: str) -> Any:
        def behave(v: StubView) -> dict[str, Any]:
            calls[(v.unit, name)] += 1
            answers = script.get(name, ["pass"])
            status = answers[min(calls[(v.unit, name)], len(answers)) - 1]
            body = "" if status == "pass" else f"{name} failed"
            v.write(f"{FOLDERS[name]}/out.md", body)
            return {"status": status, "summary": f"{name} {status}"}

        return behave

    return {n: make(n) for n in FOLDERS}


def run_unit(h: Harness, unit: str = "task_01") -> list[tuple[str, int, str]]:
    summary = h.run()
    return [(r["stage"], r["try"], r["status"]) for r in summary.stages(unit)]


def counts(rows: list[tuple[str, int, str]]) -> dict[str, int]:
    return dict(Counter(stage for stage, _, _ in rows))


def test_a_fail_in_the_inner_loop_repeats_only_the_inner_loop(tmp_path: Path) -> None:
    script = {"gate": ["fail", "fail", "pass"]}
    h = Harness(tmp_path, compile_flow(nested_bundle()), scripted(script))
    rows = run_unit(h)
    assert counts(rows) == {
        "intake": 1, "agent": 1, "judge": 1, "bugfix": 3, "gate": 3, "docs": 1, "metrics": 1,
    }  # fmt: skip
    order = [stage for stage, _, _ in rows]
    assert order == [
        *["intake", "agent", "judge", "bugfix", "gate", "bugfix", "gate", "bugfix", "gate"],
        *["docs", "metrics"],
    ]
    assert [t for s, t, _ in rows if s == "bugfix"] == [1, 2, 3]
    summary = h.run(resume=True)  # nothing left to do: the run is finished and stays so
    assert summary.tasks_done == ["task_01", "task_02"] and summary.decisions()["task_01"] == 1


def test_a_stage_after_a_failed_stage_does_not_run_in_that_try(tmp_path: Path) -> None:
    script = {"judge": ["fail", "pass"]}
    h = Harness(tmp_path, compile_flow(nested_bundle()), scripted(script))
    rows = run_unit(h)
    first_try = [stage for stage, _, _ in rows][:5]
    assert first_try == ["intake", "agent", "judge", "agent", "judge"]  # no bugfix or gate yet
    assert counts(rows) == {
        "intake": 1, "agent": 2, "judge": 2, "bugfix": 1, "gate": 1, "docs": 1, "metrics": 1,
    }  # fmt: skip


def test_an_inner_loop_that_runs_out_fails_the_outer_try_and_starts_fresh(tmp_path: Path) -> None:
    script = {"gate": ["fail", "fail", "pass"]}  # inner limit 2: it passes in the second outer try
    h = Harness(tmp_path, compile_flow(nested_bundle(a_tries=3, c_tries=2)), scripted(script))
    rows = run_unit(h)
    assert counts(rows) == {
        "intake": 1, "agent": 2, "judge": 2, "bugfix": 3, "gate": 3, "docs": 1, "metrics": 1,
    }  # fmt: skip
    assert [t for s, t, _ in rows if s == "bugfix"] == [1, 2, 3]  # folders never collide
    assert [t for s, t, _ in rows if s == "agent"] == [1, 2]
    order = [stage for stage, _, _ in rows]
    assert order[3:9] == ["bugfix", "gate", "bugfix", "gate", "agent", "judge"]  # docs skipped
    state = read_json(h.run_dir / "state.yaml")["spec"]
    assert state["tasks_done"] == ["task_01", "task_02"] and "docs" not in order[3:9]


def test_when_every_loop_runs_out_the_task_stalls_and_later_stages_never_run(
    tmp_path: Path,
) -> None:
    script = {"gate": ["fail"]}
    h = Harness(tmp_path, compile_flow(nested_bundle(a_tries=2, c_tries=2)), scripted(script))
    summary = h.run()
    rows = [(r["stage"], r["try"]) for r in summary.stages("task_01")]
    assert counts([(s, t, "") for s, t in rows]) == {
        "intake": 1, "agent": 2, "judge": 2, "bugfix": 4, "gate": 4,
    }  # fmt: skip
    assert [t for s, t in rows if s == "bugfix"] == [1, 2, 3, 4]
    assert summary.stalled == {"unit": "task_01", "reason": "max_tries"}
    assert {r["stage"] for r in summary.stages()} == {"intake", "agent", "judge", "bugfix", "gate"}
    assert summary.tasks_done == []
    tries = [r for r in summary.records if r["event"] == "try" and r["unit"] == "task_01"]
    assert [(r["loop"], r["try"]) for r in tries] == [
        ("loop-1", 1), ("loop-2", 1), ("loop-2", 2), ("loop-1", 2), ("loop-2", 1), ("loop-2", 2),
    ]  # fmt: skip


def test_a_crash_inside_the_inner_loop_resumes_without_repeating_finished_stages(
    tmp_path: Path,
) -> None:
    script = {"gate": ["fail", "pass"]}
    behaviors = scripted(script)
    gate, state = behaviors["gate"], {"halt": True}

    def crashing_gate(v: StubView) -> dict[str, Any]:
        if v.unit == "task_01" and v.env["AGENTTRIAL_TRY"] == "2" and state["halt"]:
            raise Halt
        return gate(v)

    b = nested_bundle()
    b["stages"]["gate"]["spec"]["retry"] = {"max_attempts": 2}
    h = Harness(tmp_path, compile_flow(b), {**behaviors, "gate": crashing_gate})
    try:
        h.run()
    except Halt:
        pass
    saved = read_json(h.run_dir / "state.yaml")["spec"]
    assert saved["tries"] == {"loop-1": 1, "loop-2": 2}
    assert saved["stages"]["gate"]["status"] == "running"
    state["halt"] = False
    summary = h.run(resume=True)
    rows = [(r["stage"], r["try"]) for r in summary.stages("task_01")]
    assert [s for s, _ in rows].count("agent") == 1 and [s for s, _ in rows].count("bugfix") == 2
    assert summary.tasks_done == ["task_01", "task_02"]


def test_an_arm_that_turns_off_a_stage_inside_a_loop_does_not_fail_the_loop(
    tmp_path: Path,
) -> None:
    b = nested_bundle()
    treatment = {
        "kind": "Treatment",
        "version": "v6",
        "name": "off",
        "spec": {"stages": {"judge": {"enabled": False}, "docs": {"enabled": False}}},
    }
    b["arms"]["off"] = {"treatment": treatment}
    h = Harness(tmp_path, compile_flow(b, "off"), scripted({}))
    summary = h.run()
    status = {r["stage"]: r["status"] for r in summary.stages("task_01")}
    assert status["judge"] == "skipped" and status["docs"] == "skipped"
    assert status["gate"] == "pass" and summary.stalled is None
    assert summary.tasks_done == ["task_01", "task_02"]


def test_three_loops_inside_each_other_each_go_back_to_their_own_start(tmp_path: Path) -> None:
    script = {"build": ["fail", "pass"], "gate": ["fail", "pass"], "review": ["fail", "pass"]}
    h = Harness(tmp_path, compile_flow(deep_bundle(3, 3, 3)), scripted(script))
    summary = h.run()
    rows = [(r["stage"], r["try"], r["status"]) for r in summary.stages("task_01")]
    assert [s for s, _, _ in rows] == [
        *["intake", "agent", "fix", "build", "build", "gate", "build", "gate", "review"],
        *["fix", "build", "gate", "review", "docs", "metrics"],
    ]
    assert counts(rows) == {
        "intake": 1, "agent": 1, "fix": 2, "build": 4, "gate": 3, "review": 2, "docs": 1,
        "metrics": 1,
    }  # fmt: skip
    tries = [(r["loop"], r["try"]) for r in summary.records if r["event"] == "try"]
    assert tries[:7] == [  # the innermost loop starts again from 1 whenever its parent does
        ("loop-1", 1), ("loop-2", 1), ("loop-3", 1), ("loop-3", 2), ("loop-3", 3),
        ("loop-2", 2), ("loop-3", 1),
    ]  # fmt: skip
    assert summary.stalled is None and summary.tasks_done == ["task_01", "task_02"]


def test_three_loops_that_all_run_out_stall_the_task_after_every_combination(
    tmp_path: Path,
) -> None:
    h = Harness(tmp_path, compile_flow(deep_bundle(2, 2, 2)), scripted({"gate": ["fail"]}))
    summary = h.run()
    rows = [(r["stage"], r["try"], r["status"]) for r in summary.stages("task_01")]
    assert counts(rows) == {
        "intake": 1, "agent": 2, "fix": 4, "build": 8, "gate": 8,
    }  # fmt: skip
    assert [t for s, t, _ in rows if s == "gate"] == list(range(1, 9))
    assert summary.stalled == {"unit": "task_01", "reason": "max_tries"}
    assert {r["stage"] for r in summary.stages()} == {"intake", "agent", "fix", "build", "gate"}


def test_a_loop_without_max_tries_gets_the_default_and_each_loop_keeps_its_own(
    tmp_path: Path,
) -> None:
    from agenttrial.flow.contract import DEFAULT_MAX_TRIES

    b = nested_bundle(a_tries=5, c_tries=2)
    loops = b["flows"]["default"]["spec"]["task"][1]["loop"]
    del loops["max_tries"]  # the outer loop leaves it out
    flow = compile_flow(b)
    assert [flow.loops[i].max_tries for i in ("loop-1", "loop-2")] == [DEFAULT_MAX_TRIES, 2]
    h = Harness(tmp_path, flow, scripted({"gate": ["fail"]}))
    summary = h.run()
    outer = [r["try"] for r in summary.records if r["event"] == "try" and r["loop"] == "loop-1"]
    assert outer == list(range(1, DEFAULT_MAX_TRIES + 1))
    assert summary.stalled == {"unit": "task_01", "reason": "max_tries"}
