"""End-to-end CLI, golden --json, status, guide, and deterministic REPORT.md tests."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from agenttrial.cli import main
from agenttrial.core import EventLogger, IterationFinishedEvent, PathScrubber, RunLock
from agenttrial.report import (
    build_report_data,
    compute_mttr_episodes,
    render_report_markdown,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE_DIR = REPO_ROOT / "examples" / "minimal-v1"
STUB_SCRIPT = EXAMPLE_DIR / "stub_script.json"
_GENERIC_LOCAL_PATH_RE = re.compile(r"/(?:home|Users)/[A-Za-z0-9._-]+")


def test_offline_quickstart_end_to_end_and_byte_identical_report(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    runs_root = tmp_path / "runs"

    assert main(["validate", str(EXAMPLE_DIR), "--json"]) == 0
    val_out = json.loads(capsys.readouterr().out)
    assert val_out == {
        "valid": True,
        "suite_id": "minimal-v1",
        "task_count": 2,
        "errors": [],
    }

    assert main(["inspect", str(EXAMPLE_DIR), "--json"]) == 0
    ins_out = json.loads(capsys.readouterr().out)
    assert ins_out["suite_id"] == "minimal-v1"
    assert ins_out["tasks"] == ["task_01", "task_02"]
    assert ins_out["adapters"] == {
        "smoke_check": "python_callable",
        "gate": "python_subprocess",
        "metrics": ["baseline_git", "python_ast"],
    }

    assert main(["adapters", "--json"]) == 0
    adp_out = json.loads(capsys.readouterr().out)
    assert adp_out == {
        "workspace": ["local_git"],
        "agent": ["direct_api", "stub"],
        "smoke_check": ["python_callable"],
        "gate": ["python_subprocess"],
        "metrics": ["baseline_git", "python_ast"],
    }

    assert main(["schemas", "--json"]) == 0
    sch_out = json.loads(capsys.readouterr().out)
    assert sch_out == {
        "provenance": ["1"],
        "run-log": ["1"],
        "scenario": ["1"],
        "suite": ["1"],
        "treatment": ["1"],
    }

    assert main(["schemas", "show", "suite"]) == 0
    suite_schema = json.loads(capsys.readouterr().out)
    assert suite_schema["title"] == "agenttrial suite manifest (v1)"

    for topic in ("using", "suites", "analysis"):
        assert main(["guide", topic]) == 0
        guide_text = capsys.readouterr().out
        assert len(guide_text) > 50

    rc = main(
        [
            "run",
            "--runs-root",
            str(runs_root),
            "--suite",
            str(EXAMPLE_DIR),
            "--arm",
            "baseline",
            "--agent",
            "stub",
            "--stub-script",
            str(STUB_SCRIPT),
            "--experiment-id",
            "quickstart-demo",
            "--json",
        ]
    )
    assert rc == 0
    run_captured = capsys.readouterr()
    run_out = json.loads(run_captured.out)
    assert run_out == {
        "ok": True,
        "experiment_id": "quickstart-demo",
        "arm": "baseline",
        "run_id": "run-01",
        "outcome": "passed",
        "tasks_passed": 2,
        "exit_code": 0,
    }
    assert "quickstart-demo" in run_captured.err

    assert main(["status", "quickstart-demo", "--runs-root", str(runs_root), "--json"]) == 0
    status_out = json.loads(capsys.readouterr().out)
    assert status_out["experiment_id"] == "quickstart-demo"
    assert status_out["arms"][0]["state"] == "passed"
    assert status_out["arms"][0]["passed"] == 2

    # Human README.md must remain completely untouched by report generation.
    exp_dir = runs_root / "quickstart-demo"
    readme_path = exp_dir / "README.md"
    readme_path.write_text("# Human Notes\nDo not touch.\n", encoding="utf-8")

    assert main(["report", "quickstart-demo", "--runs-root", str(runs_root), "--json"]) == 0
    report_json = json.loads(capsys.readouterr().out)
    assert report_json["experiment_id"] == "quickstart-demo"
    assert report_json["arms"][0]["passed"] == 2
    first_bytes = (exp_dir / "REPORT.md").read_bytes()
    assert readme_path.read_text(encoding="utf-8") == "# Human Notes\nDo not touch.\n"
    assert str(tmp_path) not in first_bytes.decode("utf-8")
    assert _GENERIC_LOCAL_PATH_RE.search(first_bytes.decode("utf-8")) is None

    # Regenerating produces byte-identical REPORT.md.
    assert main(["report", "quickstart-demo", "--runs-root", str(runs_root)]) == 0
    capsys.readouterr()
    assert (exp_dir / "REPORT.md").read_bytes() == first_bytes

    # Resume with any treatment flag must be rejected with exit 2 / E_TREATMENT_FROZEN.
    rc_frozen = main(
        [
            "run",
            "--runs-root",
            str(runs_root),
            "--experiment-id",
            "quickstart-demo",
            "--arm",
            "baseline",
            "--model",
            "other-model",
            "--json",
        ]
    )
    assert rc_frozen == 2
    err_out = json.loads(capsys.readouterr().out)
    assert err_out["ok"] is False
    assert err_out["exit_code"] == 2
    assert err_out["error"]["code"] == "E_TREATMENT_FROZEN"


def test_cli_validation_guards_and_runs_root_env_precedence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Invalid ID.
    assert (
        main(
            [
                "run",
                "--suite",
                str(EXAMPLE_DIR),
                "--arm",
                "INVALID ARM",
                "--agent",
                "stub",
                "--stub-script",
                str(STUB_SCRIPT),
                "--experiment-id",
                "ok-exp",
                "--json",
            ]
        )
        == 2
    )
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "E_BAD_USAGE"

    # --base-url without --api-key-env.
    assert (
        main(
            [
                "run",
                "--runs-root",
                str(tmp_path / "r"),
                "--suite",
                str(EXAMPLE_DIR),
                "--arm",
                "a",
                "--agent",
                "direct_api",
                "--base-url",
                "https://api.example.com/v1",
                "--model",
                "m",
                "--experiment-id",
                "e1",
                "--json",
            ]
        )
        == 2
    )
    assert "api-key-env" in json.loads(capsys.readouterr().out)["error"]["message"]

    # direct_api without --model.
    assert (
        main(
            [
                "run",
                "--runs-root",
                str(tmp_path / "r"),
                "--suite",
                str(EXAMPLE_DIR),
                "--arm",
                "a",
                "--agent",
                "direct_api",
                "--experiment-id",
                "e2",
                "--json",
            ]
        )
        == 2
    )
    assert "--model" in json.loads(capsys.readouterr().out)["error"]["message"]

    # stub without --stub-script.
    assert (
        main(
            [
                "run",
                "--runs-root",
                str(tmp_path / "r"),
                "--suite",
                str(EXAMPLE_DIR),
                "--arm",
                "a",
                "--agent",
                "stub",
                "--experiment-id",
                "e3",
                "--json",
            ]
        )
        == 2
    )
    assert "--stub-script" in json.loads(capsys.readouterr().out)["error"]["message"]

    # Missing experiment -> exit 4 / E_NOT_FOUND.
    env_root = tmp_path / "env_runs"
    monkeypatch.setenv("AGENTTRIAL_RUNS_ROOT", str(env_root))
    assert main(["status", "missing-exp", "--json"]) == 4
    not_found = json.loads(capsys.readouterr().out)
    assert not_found["error"]["code"] == "E_NOT_FOUND"
    assert str(env_root) in not_found["error"]["message"]

    # Invalid suite -> exit 3 / E_VALIDATION_FAILED.
    bad_suite = tmp_path / "bad_suite"
    bad_suite.mkdir()
    assert main(["inspect", str(bad_suite), "--json"]) == 3
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "E_VALIDATION_FAILED"


def test_status_running_vs_stale_and_lock_held_error(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    runs_root = tmp_path / "runs"
    assert (
        main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--suite",
                str(EXAMPLE_DIR),
                "--arm",
                "baseline",
                "--agent",
                "stub",
                "--stub-script",
                str(STUB_SCRIPT),
                "--experiment-id",
                "lock-status",
            ]
        )
        == 0
    )
    capsys.readouterr()

    exp_dir = runs_root / "lock-status"
    lock = RunLock(exp_dir, "baseline", "run-01")
    with lock:
        lock.write_state("agent_turn", task_id="task_02", attempt=1, iteration=1)
        assert main(["status", "lock-status", "--runs-root", str(runs_root), "--json"]) == 0
        running = json.loads(capsys.readouterr().out)
        assert running["arms"][0]["state"] == "running"

        assert (
            main(
                [
                    "run",
                    "--runs-root",
                    str(runs_root),
                    "--experiment-id",
                    "lock-status",
                    "--arm",
                    "baseline",
                    "--json",
                ]
            )
            == 5
        )
        assert json.loads(capsys.readouterr().out)["error"]["code"] == "E_LOCK_HELD"

    # After release, state file still says agent_turn -> stale!
    assert main(["status", "lock-status", "--runs-root", str(runs_root), "--json"]) == 0
    stale = json.loads(capsys.readouterr().out)
    assert stale["arms"][0]["state"] == "stale"


def test_report_sums_crashed_attempt_iterations_and_computes_mttr(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    assert (
        main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--suite",
                str(EXAMPLE_DIR),
                "--arm",
                "baseline",
                "--agent",
                "stub",
                "--stub-script",
                str(STUB_SCRIPT),
                "--experiment-id",
                "mttr-exp",
                "--tasks",
                "task_01",
            ]
        )
        == 0
    )

    exp_dir = runs_root / "mttr-exp"
    logger = EventLogger(exp_dir / "run-log.jsonl", PathScrubber())
    # Append two orphan iteration_finished events simulating a crash during MTTR.
    base_iter = {
        "schema_version": "1",
        "event": "iteration_finished",
        "experiment_id": "mttr-exp",
        "arm": "baseline",
        "run_id": "run-01",
        "task_id": "task_02",
        "attempt": 1,
        "timestamp": "2026-12-24T12:00:00Z",
        "agent_stop_reason": "completed",
        "provider_retries": 0,
        "backoff_ms": 0,
        "smoke_retries": 0,
        "smoke_passed_final": True,
        "smoke_kind": "ok",
        "smoke_summary": "",
        "active_passed": 1,
        "active_total": 2,
        "failed_ids": [],
        "failures": [],
        "feedback_truncated": None,
        "diff_stats": {"files_changed": 1, "lines_added": 2, "lines_deleted": 0},
        "cached_tokens": 0,
        "reasoning_tokens": None,
        "served_model": None,
        "tool_calls": 1,
        "error": None,
        "extensions": {},
    }
    logger.append(
        {
            **base_iter,
            "iteration": 1,
            "gate_passed": False,
            "regression_task_ids": ["task_01"],
            "failure_class": "regression",
            "input_tokens": 100,
            "output_tokens": 50,
            "cost_usd": 0.25,
            "wall_time_ms": 1000,
        }
    )
    logger.append(
        {
            **base_iter,
            "iteration": 2,
            "gate_passed": True,
            "regression_task_ids": [],
            "failure_class": None,
            "input_tokens": 200,
            "output_tokens": 100,
            "cost_usd": 0.50,
            "wall_time_ms": 2000,
        }
    )

    events = logger.read_events()
    iters = [e for e in events if isinstance(e, IterationFinishedEvent)]
    episodes = compute_mttr_episodes(iters)
    assert len(episodes) == 1
    assert episodes[0]["resolved"] is True
    assert episodes[0]["iterations"] == 2
    assert episodes[0]["tokens"] == 450
    assert episodes[0]["cost_usd"] == pytest.approx(0.75)
    assert episodes[0]["wall_time_ms"] == 3000

    data = build_report_data(exp_dir)
    # task_02 has orphan iterations -> status incomplete, tokens still summed into arm totals!
    t2 = next(t for t in data["tasks"] if t["task_id"] == "task_02")
    assert t2["status"] == "incomplete"
    assert t2["input_tokens"] == 300
    assert t2["cost_usd"] == pytest.approx(0.75)
    md = render_report_markdown(data)
    assert "Regression Episodes (MTTR)" in md
