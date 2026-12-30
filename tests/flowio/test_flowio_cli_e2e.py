"""The whole command line on a small suite whose stages run on the host (no Docker, no network)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agenttrial.flowio.cli import main
from agenttrial.flowio.locks import LockHeld, RunLock
from flowio_support import build, built, make_suite, run, stage, treatment_folder


def test_validate_and_inspect_a_good_and_a_broken_suite(tmp_path: Path) -> None:
    suite, blueprint = make_suite(tmp_path)
    assert main(["validate", str(suite), "--blueprint", str(blueprint)]) == 0
    assert main(["inspect", str(suite), "--blueprint", str(blueprint)]) == 0
    assert main(["validate", str(suite)]) == 3  # the suite needs its blueprint named
    (suite / "tasks" / "task_02.md").unlink()
    assert main(["validate", str(suite), "--blueprint", str(blueprint)]) == 3


def test_a_full_run_exports_code_reports_and_reads_as_done(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runs, _, _ = built(tmp_path)
    assert run(runs) == 0
    assert sorted(p.name for p in (runs / "e/code/a/run-01").iterdir()) == [
        "task_01.txt",
        "task_02.txt",
        "task_03.txt",
    ]
    capsys.readouterr()
    assert main(["--json", "status", "--runs-root", str(runs), "--experiment", "e"]) == 0
    assert json.loads(capsys.readouterr().out)["runs"][0]["state"] == "finished"
    assert main(["report", "--runs-root", str(runs), "--experiment", "e"]) == 0
    report = (runs / "e/runs/a/run-01/REPORT.md").read_text(encoding="utf-8")
    assert "| task_01 | 1 | pass | 1 | 10 | 5 |" in report
    assert "regression" not in report


def test_a_run_prints_a_progress_line_for_every_stage_and_every_finished_task(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runs, _, _ = built(tmp_path)
    capsys.readouterr()
    assert run(runs) == 0
    lines = capsys.readouterr().err.splitlines()
    assert sum(1 for line in lines if " task_02 " in line and " finished " not in line) >= 1
    assert [line.split(" ", 1)[1] for line in lines if line.endswith(" finished so far)")] == [
        "task_01 finished (1 finished so far)",
        "task_02 finished (2 finished so far)",
        "task_03 finished (3 finished so far)",
    ]


def test_a_secret_in_a_stage_summary_is_not_shown_in_the_progress_lines(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    suite, blueprint = make_suite(tmp_path, tasks=1)
    agent = suite / "files/scripts/agent.py"
    leaky = agent.read_text(encoding="utf-8").replace(
        '"summary": "turn"', '"summary": "sk-" + "abcdefghij1234567890"'
    )
    assert leaky != agent.read_text(encoding="utf-8")
    agent.write_text(leaky, encoding="utf-8")
    runs = tmp_path / "runs"
    assert build(runs, suite, blueprint) == 0
    capsys.readouterr()
    assert run(runs) == 0
    err = capsys.readouterr().err
    assert "task_01 agent" in err
    assert "sk-abcdefghij" not in err


def test_status_says_where_the_run_is_and_how_many_tasks_the_flow_has(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runs, _, _ = built(tmp_path)
    argv = ["status", "--runs-root", str(runs), "--experiment", "e"]
    assert run(runs, "--tasks", "task_01..task_02") == 0
    capsys.readouterr()
    assert main(argv) == 0
    assert capsys.readouterr().out.strip() == "a:run-01 partial, 2 of 3 tasks done"
    assert run(runs) == 0
    capsys.readouterr()
    assert main(argv) == 0
    assert capsys.readouterr().out.strip() == "a:run-01 finished, 3 of 3 tasks done"


def test_status_names_the_task_and_the_tries_of_a_stalled_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    suite, blueprint = make_suite(tmp_path, tasks=2)
    agent_file = blueprint / "stages" / "agent.yaml"
    agent_file.write_text(stage("agent", "agent.py", {"TRIES_NEEDED": "9"}), encoding="utf-8")
    runs = tmp_path / "runs"
    assert build(runs, suite, blueprint) == 0
    assert run(runs) == 6
    capsys.readouterr()
    assert main(["status", "--runs-root", str(runs), "--experiment", "e"]) == 0
    assert capsys.readouterr().out.strip() == (
        "a:run-01 stalled task_01 (loop-1 try 3), 0 of 2 tasks done"
    )


def test_tasks_range_stops_early_and_the_next_call_continues(tmp_path: Path) -> None:
    runs, _, _ = built(tmp_path)
    assert run(runs, "--tasks", "task_01..task_02") == 0
    assert not (runs / "e/code/a/run-01/task_03.txt").exists()
    assert run(runs) == 0
    assert (runs / "e/code/a/run-01/task_03.txt").is_file()


def test_a_task_that_never_passes_stalls_with_exit_6_and_resumes(tmp_path: Path) -> None:
    suite, blueprint = make_suite(tmp_path, tasks=1)
    agent_file = blueprint / "stages" / "agent.yaml"
    agent_file.write_text(stage("agent", "agent.py", {"TRIES_NEEDED": "9"}), encoding="utf-8")
    runs = tmp_path / "runs"
    assert build(runs, suite, blueprint) == 0
    assert run(runs) == 6
    assert main(["status", "--runs-root", str(runs), "--experiment", "e"]) == 0


def test_a_treatment_never_changes_after_the_arm_exists(tmp_path: Path) -> None:
    runs, suite, blueprint = built(tmp_path)
    assert run(runs, "--tasks", "task_01") == 0
    other = treatment_folder(tmp_path / "other", "a", "something else")
    assert run(runs, treatment=other) == 5  # a frozen arm never takes another folder
    same = tmp_path / "treat-a"
    assert run(runs, treatment=same) == 0  # the same folder is no change
    assert run(runs, treatment=None) == 0  # and later runs need no folder at all


def test_the_same_build_again_changes_nothing_and_a_changed_suite_is_refused(
    tmp_path: Path,
) -> None:
    runs, suite, blueprint = built(tmp_path)
    assert run(runs, "--tasks", "task_01") == 0
    assert build(runs, suite, blueprint) == 0  # same inputs: nothing to do
    assert run(runs) == 0  # and the run continues
    (suite / "tasks" / "task_01.md").write_text("changed", encoding="utf-8")
    assert build(runs, suite, blueprint) == 5
    assert not (runs / "e/arms/b").exists()


def test_a_changed_blueprint_is_refused_like_a_changed_suite(tmp_path: Path) -> None:
    runs, suite, blueprint = built(tmp_path)
    (blueprint / "stages" / "gate.yaml").write_text(stage("gate", "gate.py", {"X": "1"}))
    assert build(runs, suite, blueprint) == 5


def test_a_range_that_is_already_finished_runs_nothing_more(tmp_path: Path) -> None:
    runs, _, _ = built(tmp_path)
    assert run(runs, "--tasks", "task_01..task_02") == 0
    assert run(runs, "--tasks", "task_01..task_02") == 5
    assert not (runs / "e/code/a/run-01/task_03.txt").exists()
    assert run(runs, "--tasks", "task_02..task_01") == 2


def test_a_bad_treatment_folder_makes_no_arm(tmp_path: Path) -> None:
    runs, _, _ = built(tmp_path)
    empty = tmp_path / "empty"
    empty.mkdir()
    assert run(runs, treatment=empty) == 2
    assert not (runs / "e/arms/a").exists()  # an arm is made only once it has been checked


def test_an_arm_that_exists_nowhere_is_refused_with_the_way_to_make_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runs, _, _ = built(tmp_path)
    capsys.readouterr()
    assert run(runs, arm="x", treatment=None) == 2
    assert "--treatment" in capsys.readouterr().out


def test_the_suite_can_ship_its_arms_in_treatments(tmp_path: Path) -> None:
    suite, blueprint = make_suite(tmp_path)
    treatment_folder(suite / "treatments" / "shipped", "shipped")
    runs = tmp_path / "runs"
    assert build(runs, suite, blueprint) == 0
    assert run(runs, "--tasks", "task_01", arm="shipped", treatment=None) == 0
    assert (runs / "e/arms/shipped/treatment.yaml").is_file()


def test_a_fork_cannot_land_on_an_existingrun(tmp_path: Path) -> None:
    runs, _, _ = built(tmp_path)
    assert run(runs, "--tasks", "task_01") == 0
    assert run(runs, "--fork-from", "a:run-01@task_01") == 5


def test_status_tells_partial_from_finished(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runs, _, _ = built(tmp_path)
    assert run(runs, "--tasks", "task_01") == 0
    argv = ["--json", "status", "--runs-root", str(runs), "--experiment", "e"]
    capsys.readouterr()
    assert main(argv) == 0
    assert json.loads(capsys.readouterr().out)["runs"][0]["state"] == "partial"
    assert run(runs) == 0
    capsys.readouterr()
    assert main(argv) == 0
    assert json.loads(capsys.readouterr().out)["runs"][0]["state"] == "finished"


def test_a_suite_that_does_not_compile_never_becomes_an_experiment(tmp_path: Path) -> None:
    suite, blueprint = make_suite(tmp_path)
    (blueprint / "stages" / "gate.yaml").unlink()
    runs = tmp_path / "runs"
    assert build(runs, suite, blueprint) == 3
    assert not (runs / "e").exists()


def test_a_run_that_is_already_running_is_refused_with_the_lock(tmp_path: Path) -> None:
    runs, _, _ = built(tmp_path)
    assert run(runs, "--tasks", "task_01") == 0
    with RunLock(runs / "e", "a", "run-01"):
        assert RunLock.is_held(runs / "e", "a", "run-01")
        with pytest.raises(LockHeld), RunLock(runs / "e", "a", "run-01"):
            pass
        assert run(runs) == 5


def test_fork_starts_from_another_runs_finished_task(tmp_path: Path) -> None:
    runs, _, _ = built(tmp_path)
    assert run(runs) == 0
    code = run(runs, "--fork-from", "a:run-01@task_01", "--run-id", "run-02")
    assert code == 0
    assert (runs / "e/code/a/run-02/task_03.txt").is_file()


def test_a_fork_from_another_experiment_needs_the_same_suite_and_blueprint(
    tmp_path: Path,
) -> None:
    runs, suite, blueprint = built(tmp_path)
    assert run(runs) == 0
    assert build(runs, suite, blueprint, exp="same") == 0
    assert run(runs, "--fork-from", "e/a:run-01@task_01", exp="same") == 0
    (suite / "tasks" / "task_01.md").write_text("another suite", encoding="utf-8")
    assert build(runs, suite, blueprint, exp="other") == 0
    assert run(runs, "--fork-from", "e/a:run-01@task_01", exp="other") == 5


def test_an_experiment_from_the_0x_line_is_recognized_named_and_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    old = tmp_path / "runs" / "old" / "snapshot"
    old.mkdir(parents=True)
    provenance = {"schema_version": "1", "runner": {"name": "agenttrial", "version": "0.7.0"}}
    (old / "provenance.json").write_text(json.dumps(provenance), encoding="utf-8")
    argv = ["status", "--runs-root", str(tmp_path / "runs"), "--experiment", "old"]
    assert main(argv) == 5
    out = capsys.readouterr().out
    assert "0.7.0" in out and "cannot read" in out


def test_an_arm_is_frozen_only_when_something_is_about_to_run(tmp_path: Path) -> None:
    runs, _, _ = built(tmp_path)
    folder = treatment_folder(tmp_path / "late", "late")
    # the fork source has no finished task: the run cannot start, so no arm is made
    assert run(runs, "--run-id", "r2", "--fork-from", "ghost:run-01@task_01", arm="late",
               treatment=folder) != 0  # fmt: skip
    assert not (runs / "e/arms/late").exists()
    other = treatment_folder(tmp_path / "late2", "late", "a corrected folder")
    assert run(runs, "--tasks", "task_01", arm="late", treatment=other) == 0  # a new folder works
    assert (runs / "e/arms/late/treatment.yaml").read_text(encoding="utf-8") == (
        other / "treatment.yaml"
    ).read_text(encoding="utf-8")


def test_a_plan_that_is_not_confirmed_leaves_no_arm(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs, _, _ = built(tmp_path)
    folder = treatment_folder(tmp_path / "t", "a")
    monkeypatch.setattr("sys.stdin", __import__("io").StringIO("n\n"))
    argv = ["run", "--runs-root", str(runs), "--experiment", "e", "--arm", "a"]
    assert main([*argv, "--treatment", str(folder)]) == 2
    assert not (runs / "e/arms/a").exists()
