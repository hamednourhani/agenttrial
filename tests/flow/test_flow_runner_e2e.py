"""End to end: a whole flow runs with stub stages, and the four runner rules hold."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

from flow_support import Harness, bundle, doc, entry, flow_for, read_json, stage, statuses
from stub_environment import StubView


def _all_run_text(root: Path) -> str:
    return "\n".join(
        p.read_text(encoding="utf-8", errors="replace")
        for p in root.rglob("*")
        if p.is_file() and ".git" not in p.parts
    )


def test_two_tasks_run_end_to_end(tmp_path: Path) -> None:
    h = Harness(tmp_path, flow_for("plain"))
    summary = h.run()
    assert summary.tasks_done == ["task_01", "task_02"]
    for unit in ("task_01", "task_02"):
        assert statuses(summary, unit) == {
            "agent": "pass",
            "build-check": "pass",
            "acceptance": "pass",
            "report": "pass",
        }
    assert [c[0] for c in h.stub.calls[:4]] == ["agent", "build-check", "acceptance", "report"]
    assert len(h.plans) == 1
    # the workspace is shared and carries over; the second task text replaced the first
    assert (h.workspace / "task.md").read_text(encoding="utf-8") == "Task two: add totals."
    assert "Task two" in (h.workspace / "src/main.go").read_text(encoding="utf-8")
    assert (h.workspace / "report/report.md").read_text(
        encoding="utf-8"
    ) == "build-check: pass\nacceptance: pass"
    assert not (h.workspace / ".git").exists()


def test_results_are_kept_per_attempt_and_state_is_complete(tmp_path: Path) -> None:
    h = Harness(tmp_path, flow_for("plain"))
    h.run()
    attempt = h.run_dir / "results/tasks/task_01/acceptance/attempt-1"
    assert read_json(attempt / "result/result.json")["summary"] == "1 of 1 scenarios"
    assert read_json(attempt / "outcome.json")["kind"] == "exited"
    state = read_json(h.run_dir / "state.yaml")
    assert state["kind"] == "FlowState" and state["spec"]["tasks_done"] == ["task_01", "task_02"]
    assert state["spec"]["position"] is None and not (h.run_dir / "state.tmp").exists()
    assert state["spec"]["frozen_hash"] == h.flow.hash
    assert (h.run_dir / "plan.txt").is_file() and (h.run_dir / "frozen.json").is_file()


def test_suite_data_is_never_in_git_and_snapshots_track_only_write_folders(tmp_path: Path) -> None:
    h = Harness(tmp_path, flow_for("plain"))
    h.run()
    runner = h.runner()
    tracked = runner.snap.tracked_files()
    assert "src/main.go" in tracked and "report/report.md" in tracked
    assert not any(
        t.startswith(("scenarios", "prompts", "scripts")) or t == "task.md" for t in tracked
    )


def test_a_stage_cannot_read_or_write_outside_its_lists(tmp_path: Path) -> None:
    def snoop(v: StubView) -> dict[str, Any]:
        return {"status": "pass", "summary": v.read("scenarios/t1.json")}

    def scribble(v: StubView) -> dict[str, Any]:
        v.write("build/x.txt", "x")
        return {"status": "pass", "summary": "should not get here"}

    def escape(v: StubView) -> dict[str, Any]:
        v.write("../outside.txt", "x")
        return {"status": "pass", "summary": "should not get here"}

    for behavior, text in (
        (snoop, "may not read"),
        (scribble, "may not write"),
        (escape, "may not write"),
    ):
        sub = tmp_path / behavior.__name__
        sub.mkdir()
        h = Harness(sub, flow_for("plain"), {"agent": behavior})
        first = h.run().stages("task_01")[0]
        assert (
            first["status"] == "error" and first["check"] == "RT_CRASH" and text in first["summary"]
        )
    assert not (tmp_path / "outside.txt").exists()


def test_a_stage_gets_only_the_results_the_flow_lists(tmp_path: Path) -> None:
    def peek(v: StubView) -> dict[str, Any]:
        return {"status": "pass", "summary": v.result_of("agent")["summary"]}

    h = Harness(tmp_path, flow_for("plain"), {"build-check": peek})
    row = h.run().stages("task_01")[1]
    assert row["status"] == "error" and "does not receive the result of 'agent'" in row["summary"]


def test_the_runner_is_blind_and_records_everything_verbatim(tmp_path: Path) -> None:
    def lose(v: StubView) -> dict[str, Any]:
        return {
            "status": "fail",
            "summary": "0 of 1 scenarios",
            "details": {"failed": ["t1"]},
            "usage": {"tokens_in": 10, "cost": 0.5},
        }

    h = Harness(tmp_path, flow_for("plain"), {"acceptance": lose})
    summary = h.run()
    rows = {r["stage"]: r for r in summary.stages("task_01")}
    assert (
        rows["acceptance"]["status"] == "fail"
        and rows["acceptance"]["summary"] == "0 of 1 scenarios"
    )
    assert rows["acceptance"]["usage"] == {"tokens_in": 10, "cost": 0.5}
    assert rows["agent"]["usage"] == "not reported"
    assert rows["report"]["status"] == "pass"  # later stages still ran
    assert (h.workspace / "report/report.md").read_text(
        encoding="utf-8"
    ) == "build-check: pass\nacceptance: fail"
    assert [r["attempt"] for r in summary.stages("task_01")] == [
        1,
        1,
        1,
        1,
    ]  # a fail is never retried


def test_a_stage_that_is_turned_off_is_recorded_as_skipped_with_a_reason(tmp_path: Path) -> None:
    h = Harness(tmp_path, flow_for("off"))
    summary = h.run()
    row = next(r for r in summary.stages("task_01") if r["stage"] == "build-check")
    assert (
        row["status"] == "skipped"
        and row["check"] == "RT_SKIPPED"
        and "turned off" in row["summary"]
    )
    assert ("build-check", "task_01", 1) not in h.stub.calls
    assert statuses(summary, "task_01")["report"] == "pass"
    assert "(off)" in h.plans[0]


def test_bad_results_are_infrastructure_errors_not_task_failures(tmp_path: Path) -> None:
    cases = {
        "RT_RESULT_MISSING": lambda v: None,
        "RT_RESULT_INVALID": lambda v: v.write_result_text("{not json"),
        "RT_CRASH": lambda v: 1 / 0,
    }
    for check, behavior in cases.items():
        sub = tmp_path / check
        sub.mkdir()
        row = Harness(sub, flow_for("plain"), {"agent": behavior}).run().stages("task_01")[0]
        assert (row["status"], row["check"]) == ("error", check)
    bad_results = (
        {"status": "done", "summary": "x"},
        {"status": "pass"},
        {"status": "pass", "summary": "x", "score": 1},
        {"status": "pass", "summary": "x", "usage": 5},
    )
    for i, bad in enumerate(bad_results):
        sub = tmp_path / f"bad{i}"
        sub.mkdir()
        row = (
            Harness(sub, flow_for("plain"), {"agent": lambda v, b=bad: b})
            .run()
            .stages("task_01")[0]
        )
        assert (row["status"], row["check"]) == ("error", "RT_RESULT_INVALID")


def test_a_missing_declared_input_stops_the_stage_from_running(tmp_path: Path) -> None:
    def add_wipe(b: dict[str, Any]) -> None:
        b["flows"]["default"]["spec"]["task"].insert(1, entry("wipe", [], ["src"]))
        wipe = stage("wipe", environment=None, unenforced=["read", "write"])
        wipe["spec"]["run"]["command"] = [
            sys.executable,
            "-c",
            "import shutil; shutil.rmtree('src')",
        ]
        b["stages"]["wipe"] = wipe

    h = Harness(tmp_path, flow_for("plain", add_wipe))
    rows = {r["stage"]: r for r in h.run().stages("task_01")}
    assert rows["wipe"]["status"] == "error" and rows["wipe"]["check"] == "RT_RESULT_MISSING"
    assert (
        rows["build-check"]["status"] == "error"
        and rows["build-check"]["check"] == "RT_INPUT_MISSING"
    )
    assert ("build-check", "task_01", 1) not in h.stub.calls
    assert rows["wipe"]["unenforced"] == ["read", "write"]


def test_a_real_host_stage_runs_and_its_result_is_recorded(tmp_path: Path) -> None:
    script = (
        "import json, os, pathlib; pathlib.Path('report/host.txt').write_text('hi');"
        "p = pathlib.Path(os.environ['AGENTTRIAL_RESULT_DIR']) / 'result.json';"
        "p.write_text(json.dumps({'status': 'pass', 'summary': os.environ['GREETING']}))"
    )

    def host_report(b: dict[str, Any]) -> None:
        s = stage(
            "report",
            environment=None,
            unenforced=["read", "write"],
            env={"GREETING": "hello"},
        )
        s["spec"]["run"]["command"] = [sys.executable, "-c", script]
        b["stages"]["report"] = s

    h = Harness(tmp_path, flow_for("plain", host_report))
    summary = h.run()
    row = summary.stages("task_02")[-1]
    assert (row["stage"], row["status"], row["summary"]) == ("report", "pass", "hello")
    assert (h.workspace / "report/host.txt").read_text(encoding="utf-8") == "hi"
    assert row["unenforced"] == ["read", "write"]


def test_a_host_stage_over_its_time_is_an_error_with_the_timeout_check(tmp_path: Path) -> None:
    def slow(b: dict[str, Any]) -> None:
        s = stage("report", environment=None, unenforced=["read", "write"], timeout_seconds=1)
        s["spec"]["run"]["command"] = [sys.executable, "-c", "import time; time.sleep(30)"]
        b["stages"]["report"] = s

    row = Harness(tmp_path, flow_for("plain", slow)).run().stages("task_01")[-1]
    assert (row["status"], row["check"], row["cause"]) == ("error", "RT_TIMEOUT", "timeout")


def test_secrets_and_local_paths_are_scrubbed_and_findings_carry_no_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    secret = "tok-" + "abcdef123456"
    monkeypatch.setenv("API_TOKEN", secret)
    local = "/" + "ho" + "me/someone/project/file.go"

    def leaky(v: StubView) -> dict[str, Any]:
        v.write("src/main.go", f"key = {v.env['API_TOKEN']}\n")
        return {
            "status": "pass",
            "summary": f"used {v.env['API_TOKEN']} at {local}",
            "details": {"p": local},
        }

    def with_pass_env(b: dict[str, Any]) -> None:
        b["stages"]["agent"]["spec"]["run"]["pass_env"] = ["API_TOKEN"]

    h = Harness(
        tmp_path, flow_for("plain", with_pass_env), {"agent": leaky}, environ={"X_VALUE": secret}
    )
    summary = h.run()
    row = summary.stages("task_01")[0]
    assert secret not in row["summary"] and local not in row["summary"] and row["findings"] >= 2
    assert secret not in _all_run_text(h.run_dir) and "someone" not in _all_run_text(h.run_dir)
    kinds = {(f["kind"], f["label"]) for f in summary.findings}
    # found by value, at the end, without the runner knowing which variable it came from
    assert ("secret", "shell-value") in kinds and ("local_path", "pattern") in kinds
    assert all("value" not in f and f["check"] == "RT_SCRUB" for f in summary.findings)
    assert any(
        f["where"] == "src/main.go" for f in summary.findings
    )  # the stage's own file is scanned


def test_a_planted_canary_is_found_when_it_leaks(tmp_path: Path) -> None:
    def leak(v: StubView) -> dict[str, Any]:
        return {"status": "pass", "summary": "saw " + v.read("notes/secret.txt").strip()}

    h = Harness(tmp_path, flow_for("with-canary"), {"agent": leak})
    summary = h.run()
    row = summary.stages("task_01")[0]
    assert "CANARY-" not in row["summary"] and "[canary:canary-1]" in row["summary"]
    assert ("canary", "canary-1") in {(f["kind"], f["label"]) for f in summary.findings}
    assert "notes" in h.plans[0]
    # no other stage lists the folder, so the canary is out of their reach
    assert not any(t.startswith("notes") for t in h.runner().snap.tracked_files())


def test_an_arm_that_brings_a_file_and_widens_a_read_lets_that_stage_see_it(
    tmp_path: Path,
) -> None:
    def acceptance(v: StubView) -> dict[str, Any]:
        return {"status": "pass", "summary": v.read("rubric/rubric.md")}

    h = Harness(tmp_path, flow_for("with-rubric"), {"acceptance": acceptance})
    summary = h.run()
    assert [r["stage"] for r in summary.stages("task_01")] == [
        "agent",
        "build-check",
        "acceptance",
        "report",
    ]
    assert summary.stages("task_01")[2]["summary"] == "Be fair."


def test_setup_and_finish_phases_run_once(tmp_path: Path) -> None:
    def phases(b: dict[str, Any]) -> None:
        spec = b["flows"]["default"]["spec"]
        spec["setup"] = [entry("prepare", [], ["cache"])]
        spec["finish"] = [entry("summary", ["report"], ["final"], ["report"])]
        b["stages"]["prepare"], b["stages"]["summary"] = stage("prepare"), stage("summary")

    behaviors = {
        "prepare": lambda v: (v.write("cache/ok", "1"), {"status": "pass", "summary": "ready"})[1],
        "summary": lambda v: (
            v.write("final/x", v.result_of("report")["summary"]),
            {"status": "pass", "summary": "done"},
        )[1],
    }
    h = Harness(tmp_path, flow_for("plain", phases), behaviors)
    summary = h.run()
    assert summary.tasks_done == ["setup", "task_01", "task_02", "finish"]
    assert [c[0] for c in h.stub.calls].count("prepare") == 1
    assert (h.workspace / "final/x").read_text(encoding="utf-8") == "report written"
    assert doc("x", "y", "z", {})  # builders stay importable
    assert bundle()["suite"]["name"] == "orders-go"


def test_the_final_step_hides_secrets_it_was_never_told_about(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shaped = "sk-" + "proj" + "A1b2C3d4E5f6G7h8"  # looks like a key, is in no variable
    in_shell = "plain" + "value" + "1234567890"  # long value of the runner's own shell
    monkeypatch.setenv("SOME_SETTING", in_shell)

    def leaky(v: StubView) -> dict[str, Any]:
        v.write("src/main.go", f"// {shaped}\n")
        (v._call.workspace / "build" / "blob.bin").write_bytes(b"\xff\xfe\x00 not text")
        return {"status": "pass", "summary": f"saw {shaped} and {in_shell}", "details": {}}

    h = Harness(tmp_path, flow_for("plain"), {"agent": leaky}, environ={"SOME_SETTING": in_shell})
    summary = h.run()
    text = _all_run_text(h.run_dir)
    assert shaped not in text and in_shell not in text
    kinds = {(f["kind"], f["label"]) for f in summary.findings}
    assert ("secret", "key-prefix") in kinds and ("secret", "shell-value") in kinds
    # the stage's own workspace file is looked at, not rewritten
    assert any(f["where"] == "src/main.go" for f in summary.findings)
    assert shaped in (h.workspace / "src/main.go").read_text(encoding="utf-8")
    # what cannot be read as text is said, not skipped silently
    assert any(f["kind"] == "not_scanned" for f in summary.findings)


def test_a_short_value_is_hidden_when_its_variable_name_says_it_is_a_secret(
    tmp_path: Path,
) -> None:
    short_secret, short_setting = "abc123", "abc456"  # both short: only the name tells them apart

    def leaky(v: StubView) -> dict[str, Any]:
        v.write("src/main.go", "// ok\n")
        return {"status": "pass", "summary": f"saw {short_secret} and {short_setting}"}

    env = {"SERVICE_API_KEY": short_secret, "SOME_SETTING": short_setting}
    h = Harness(tmp_path, flow_for("plain"), {"agent": leaky}, environ=env)
    h.run()
    text = _all_run_text(h.run_dir)
    assert short_secret not in text  # hidden: SERVICE_API_KEY names a secret
    assert short_setting in text  # kept: too short and too common to guess at


def test_the_final_step_leaves_the_runners_own_hashes_alone(tmp_path: Path) -> None:
    h = Harness(tmp_path, flow_for("plain"))
    h.run()
    h2 = Harness(tmp_path, flow_for("plain"))  # a resume would fail if a hash had been hidden
    assert "[secret]" not in _all_run_text(h.run_dir) and h2.run_dir == h.run_dir
