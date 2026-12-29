"""`agenttrial build`: what it shows, what it creates, and what it refuses (ADR-0024)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from agenttrial.flowio.cli import main
from flowio_support import build, built, doc, make_suite, run, stage

ROOT = Path(__file__).resolve().parents[2]


def _argv(runs: Path, suite: Path, blueprint: Path) -> list[str]:
    return [
        "build",
        "--suite", str(suite),
        "--blueprint", str(blueprint),
        "--runs-root", str(runs),
        "--experiment", "e",
    ]  # fmt: skip


def test_build_shows_every_step_then_the_plan_and_the_next_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    suite, blueprint = make_suite(tmp_path)
    assert main(_argv(tmp_path / "runs", suite, blueprint)) == 0
    out = capsys.readouterr()
    steps = [line for line in out.err.splitlines() if line.startswith("[")]
    assert [line.split("]")[0] for line in steps] == ["[ok"] * 5
    assert "read the suite and its blueprint" in steps[0]
    assert "freeze the snapshot" in steps[2] and "prepare the environments" in steps[3]
    assert "PLAN" in out.out and "built: ready to run." in out.out
    assert "Next: agenttrial run --runs-root" in out.out and "--treatment" in out.out


def test_build_json_lists_the_steps_and_the_next_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    suite, blueprint = make_suite(tmp_path)
    assert main(["--json", *_argv(tmp_path / "runs", suite, blueprint)]) == 0
    doc_out = json.loads(capsys.readouterr().out)
    assert doc_out["built"] is True and "agenttrial run" in doc_out["next"]
    assert [s["step"] for s in doc_out["steps"]] == [
        "read", "check", "freeze", "prepare", "machine",
    ]  # fmt: skip
    assert {s["status"] for s in doc_out["steps"]} == {"ok"}


def test_a_failed_check_says_what_is_wrong_skips_the_rest_and_creates_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    suite, blueprint = make_suite(tmp_path)
    needs = {"ledger": "the opening balances"}
    (blueprint / "blueprint.yaml").write_text(
        doc(
            "Blueprint",
            "v1",
            "tiny-blueprint",
            {"flow": "default", "task_file": "task.md", "needs": needs},
        ),
        encoding="utf-8",
    )
    runs = tmp_path / "runs"
    assert build(runs, suite, blueprint) == 3
    err = capsys.readouterr()
    assert "[FAILED] check the suite against its blueprint" in err.err
    assert "needs 'ledger'" in err.err and "the opening balances" in err.err
    assert "[skipped] freeze the snapshot" in err.err and "[skipped] check this machine" in err.err
    assert "NOT built" in err.out and "run the same command again" in err.out
    assert not (runs / "e").exists()


def test_a_suite_that_still_carries_its_own_flow_is_refused_and_told_where_it_goes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    suite, blueprint = make_suite(tmp_path)
    shutil.copytree(blueprint / "flows", suite / "flows")
    assert build(tmp_path / "runs", suite, blueprint) == 3
    err = capsys.readouterr().err
    assert "SUITE_HAS_FLOW" in err and "belongs to its blueprint" in err


def test_a_folder_that_is_not_a_blueprint_is_named_as_such(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    suite, _ = make_suite(tmp_path)
    plain = tmp_path / "plain"
    plain.mkdir()
    assert build(tmp_path / "runs", suite, plain) == 3
    assert "is not a blueprint folder" in capsys.readouterr().err


def test_a_blueprint_with_another_name_than_the_suite_names_is_refused(tmp_path: Path) -> None:
    suite, blueprint = make_suite(tmp_path)
    needs = {"scripts": "the programs the stages run"}
    (blueprint / "blueprint.yaml").write_text(
        doc(
            "Blueprint", "v1", "other", {"flow": "default", "task_file": "task.md", "needs": needs}
        ),
        encoding="utf-8",
    )
    assert build(tmp_path / "runs", suite, blueprint) == 3


def test_building_twice_is_the_same_and_says_so(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runs, suite, blueprint = built(tmp_path)
    before = (runs / "e" / "provenance.yaml").read_bytes()
    capsys.readouterr()
    assert build(runs, suite, blueprint) == 0
    assert "already frozen, unchanged" in capsys.readouterr().err
    assert (runs / "e" / "provenance.yaml").read_bytes() == before


def test_a_second_arm_is_made_by_run_in_the_same_experiment_without_building_again(
    tmp_path: Path,
) -> None:
    runs, _, _ = built(tmp_path)
    before = (runs / "e" / "provenance.yaml").read_bytes()
    assert run(runs, "--tasks", "task_01", arm="a") == 0
    assert run(runs, "--tasks", "task_01", arm="b") == 0
    assert (runs / "e/arms/a").is_dir() and (runs / "e/arms/b").is_dir()
    assert (runs / "e" / "provenance.yaml").read_bytes() == before  # the snapshot is untouched


def test_run_refuses_an_experiment_that_was_not_built_and_names_the_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(tmp_path / "runs") == 4
    assert "agenttrial build" in capsys.readouterr().out


def test_a_built_experiment_runs_from_its_snapshot_alone(tmp_path: Path) -> None:
    runs, suite, blueprint = built(tmp_path)
    shutil.rmtree(suite)
    shutil.rmtree(blueprint)  # neither folder is needed any more
    assert run(runs, "--tasks", "task_01") == 0
    assert run(runs) == 0
    assert (runs / "e/code/a/run-01/task_03.txt").is_file()


def test_the_snapshot_holds_the_suite_and_a_copy_of_the_whole_blueprint(tmp_path: Path) -> None:
    runs, _, _ = built(tmp_path)
    snap = runs / "e" / "snapshot"
    assert (snap / "suite.yaml").is_file() and (snap / "tasks" / "task_01.md").is_file()
    assert (snap / "blueprint" / "blueprint.yaml").is_file()
    assert (snap / "blueprint" / "flows" / "default.yaml").is_file()
    assert not (snap / "flows").exists()  # how it runs never sits beside the suite's content


def test_a_snapshot_changed_after_the_build_is_refused(tmp_path: Path) -> None:
    runs, _, _ = built(tmp_path)
    gate = runs / "e/snapshot/blueprint/stages/gate.yaml"
    gate.write_text(gate.read_text(encoding="utf-8") + " ", encoding="utf-8")
    assert run(runs) == 5


def test_a_failed_preparation_is_reported_and_a_repeat_continues(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    suite, blueprint = make_suite(tmp_path)
    env = doc(
        "Environment",
        "v1",
        "here",
        {"type": "container", "image": "no-such-image:never", "engine": "no-such-engine"},
    )
    (blueprint / "environments" / "here.yaml").write_text(env, encoding="utf-8")
    runs = tmp_path / "runs"
    assert build(runs, suite, blueprint) == 7
    err = capsys.readouterr()
    assert "[FAILED] prepare the environments" in err.err and "was not found" in err.err
    assert "[skipped] check this machine" in err.err
    assert (runs / "e" / "provenance.yaml").is_file()  # frozen, so a repeat continues
    assert build(runs, suite, blueprint) == 7  # same problem, same answer; nothing is spoiled


def test_the_starter_blueprint_builds_and_runs_end_to_end_with_no_docker_and_no_key(
    tmp_path: Path,
) -> None:
    suite, blueprint = ROOT / "examples" / "starter", ROOT / "blueprints" / "starter"
    runs = tmp_path / "runs"
    argv = ["build", "--suite", str(suite), "--blueprint", str(blueprint)]
    assert main([*argv, "--runs-root", str(runs), "--experiment", "s"]) == 0  # once
    run_argv = ["run", "--runs-root", str(runs), "--experiment", "s", "--yes"]
    assert main([*run_argv, "--arm", "stub"]) == 0
    assert main([*run_argv, "--arm", "wrong"]) == 6  # the loop runs out its rounds: a stall
    assert (runs / "s/code/stub/run-01/answers/task_02.txt").read_text(encoding="utf-8") == "earth"


def test_validate_and_inspect_work_on_the_starter_without_building(
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = [str(ROOT / "examples" / "starter"), "--blueprint", str(ROOT / "blueprints" / "starter")]
    assert main(["validate", *args]) == 0
    assert main(["inspect", *args]) == 0
    assert "NOT enforced" in capsys.readouterr().out  # the host warns about itself


def test_build_needs_no_key_and_each_arm_is_checked_for_its_own_keys_when_it_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TINY_KEY", raising=False)
    suite, blueprint = make_suite(tmp_path)
    agent = json.loads(stage("agent", "agent.py"))
    agent["spec"]["run"]["pass_env"] = ["TINY_KEY"]
    (blueprint / "stages" / "agent.yaml").write_text(json.dumps(agent), encoding="utf-8")
    runs = tmp_path / "runs"
    assert build(runs, suite, blueprint) == 0  # the key is not the experiment's business
    assert run(runs, "--tasks", "task_01", arm="needs-key") == 7  # this arm takes it, and lacks it
    no_key = tmp_path / "no-key"
    no_key.mkdir()
    spec = {"stages": {"agent": {"run": {"pass_env": []}}}}
    (no_key / "treatment.yaml").write_text(doc("Treatment", "v6", "no-key", spec), encoding="utf-8")
    assert run(runs, "--tasks", "task_01", arm="no-key", treatment=no_key) == 0
