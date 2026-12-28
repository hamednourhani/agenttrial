"""End-to-end CLI, golden --json, status, guide, and deterministic REPORT.md tests."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

import pytest

from agenttrial.cli import main
from agenttrial.core import EventLogger, IterationFinishedEvent, PathScrubber, RunLock
from agenttrial.core.schemas import canonical_agent_config_sha256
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
        "smoke_check": ["command", "python_callable"],
        "gate": ["command", "python_subprocess"],
        "metrics": ["baseline_git", "python_ast"],
    }

    assert main(["schemas", "--json"]) == 0
    sch_out = json.loads(capsys.readouterr().out)
    assert sch_out == {
        "provenance": ["1"],
        "run-log": ["1", "2"],
        "scenario": ["1"],
        "suite": ["1"],
        "treatment": ["1", "2", "3", "4", "5"],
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


def test_cli_ux_progress_next_actions_pending_collapse_and_permissions(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    import stat

    from agenttrial.report import render_report_text

    runs_root = tmp_path / "custom runs"
    caplog.set_level("INFO", logger="agenttrial")

    # Successful partial run (task_01 only -> task_02 remains pending).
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
            "ux-demo",
            "--tasks",
            "task_01",
        ]
    )
    assert rc == 0
    cap_ok = capsys.readouterr()
    assert "gate PASS 3/3 (1 iter," in caplog.text
    assert "next='agenttrial report ux-demo --runs-root " in cap_ok.err
    assert "resume=" not in cap_ok.err

    # Stalled mutant run -> stderr suggests resume including --runs-root.
    mut_payload = json.loads(STUB_SCRIPT.read_text(encoding="utf-8"))
    t1_code = mut_payload["tasks"][0]["files"]["app/__init__.py"]
    mut_payload["tasks"][0]["files"]["app/__init__.py"] = t1_code.replace(
        '"status": "ok"',
        '"status": "broken"',
        1,
    )
    mut_script = tmp_path / "mut.json"
    mut_script.write_text(json.dumps(mut_payload), encoding="utf-8")
    rc_stall = main(
        [
            "run",
            "--runs-root",
            str(runs_root),
            "--suite",
            str(EXAMPLE_DIR),
            "--arm",
            "mutant",
            "--agent",
            "stub",
            "--stub-script",
            str(mut_script),
            "--experiment-id",
            "ux-stall",
            "--tasks",
            "task_01",
            "--max-iters",
            "1",
        ]
    )
    assert rc_stall == 6
    cap_stall = capsys.readouterr()
    assert "resume='agenttrial run --experiment-id ux-stall --arm mutant --runs-root " in (
        cap_stall.err
    )

    # status --json and text include --runs-root, next_task, tokens, and cost_usd.
    assert main(["status", "ux-demo", "--runs-root", str(runs_root), "--json"]) == 0
    st_json = json.loads(capsys.readouterr().out)
    arm_st = st_json["arms"][0]
    assert arm_st["next_task"] == "task_02"
    assert arm_st["input_tokens"] >= 0
    assert arm_st["output_tokens"] >= 0
    assert "cost_usd" in arm_st
    assert "--runs-root" in arm_st["next_action"]

    assert main(["status", "ux-demo", "--runs-root", str(runs_root)]) == 0
    st_text = capsys.readouterr().out
    assert "passed=1/2" in st_text
    assert "next_task=task_02" in st_text
    assert "tokens=" in st_text
    assert "cost=" in st_text
    assert "--runs-root" in st_text

    # Generate REPORT.md and verify non-restrictive permissions (0644 / 0755).
    assert main(["report", "ux-demo", "--runs-root", str(runs_root)]) == 0
    capsys.readouterr()
    exp_dir = runs_root / "ux-demo"
    assert stat.S_IMODE((exp_dir / "REPORT.md").stat().st_mode) == 0o644
    assert stat.S_IMODE((exp_dir / "snapshot").stat().st_mode) == 0o755
    assert stat.S_IMODE((exp_dir / "snapshot" / "provenance.json").stat().st_mode) == 0o644
    assert (
        stat.S_IMODE((exp_dir / "treatments" / "baseline" / "treatment.json").stat().st_mode)
        == 0o644
    )

    # render_report_text collapses contiguous pending tasks and formats comma-separated tokens.
    sample_data = {
        "experiment_id": "collapse-demo",
        "suite_id": "demo",
        "arms": [
            {
                "arm": "guided",
                "run_id": "run-01",
                "passed": 2,
                "total_tasks": 5,
                "inherited": 0,
                "input_tokens": 123456,
                "cached_tokens": 100000,
                "output_tokens": 4567,
                "cost_usd": 0.025,
                "forked_from": None,
            }
        ],
        "tasks": [
            {
                "arm": "guided",
                "run_id": "run-01",
                "task_id": "task_01",
                "status": "passed",
                "iterations": 1,
                "cost_usd": 0.01,
                "regression_task_ids": [],
            },
            {
                "arm": "guided",
                "run_id": "run-01",
                "task_id": "task_02",
                "status": "passed",
                "iterations": 2,
                "cost_usd": 0.015,
                "regression_task_ids": ["task_01"],
            },
            {
                "arm": "guided",
                "run_id": "run-01",
                "task_id": "task_03",
                "status": "pending",
                "iterations": 0,
                "cost_usd": None,
                "regression_task_ids": [],
            },
            {
                "arm": "guided",
                "run_id": "run-01",
                "task_id": "task_04",
                "status": "pending",
                "iterations": 0,
                "cost_usd": None,
                "regression_task_ids": [],
            },
            {
                "arm": "guided",
                "run_id": "run-01",
                "task_id": "task_05",
                "status": "pending",
                "iterations": 0,
                "cost_usd": None,
                "regression_task_ids": [],
            },
        ],
    }
    rendered = render_report_text(sample_data)
    assert "tokens=123,456/100,000/4,567 (in/cached/out)" in rendered
    assert "regressions=task_01" in rendered
    assert "... (3 pending: task_03..task_05)" in rendered
    assert "task_04: pending" not in rendered


def test_stub_arm_can_resume_and_extend_without_stub_script(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    runs_root = tmp_path / "runs"

    # Create stub arm running only task_01.
    rc1 = main(
        [
            "run",
            "--runs-root",
            str(runs_root),
            "--suite",
            str(EXAMPLE_DIR),
            "--arm",
            "stub-arm",
            "--agent",
            "stub",
            "--stub-script",
            str(STUB_SCRIPT),
            "--experiment-id",
            "stub-resume",
            "--tasks",
            "task_01",
        ]
    )
    assert rc1 == 0
    capsys.readouterr()

    snap_script = runs_root / "stub-resume" / "treatments" / "stub-arm" / "stub_script.json"
    assert snap_script.is_file()

    # Resume/extend without passing --stub-script -> completes task_02 cleanly!
    rc2 = main(
        [
            "run",
            "--runs-root",
            str(runs_root),
            "--experiment-id",
            "stub-resume",
            "--arm",
            "stub-arm",
        ]
    )
    assert rc2 == 0
    capsys.readouterr()

    assert main(["status", "stub-resume", "--runs-root", str(runs_root), "--json"]) == 0
    st = json.loads(capsys.readouterr().out)
    assert st["arms"][0]["passed"] == 2
    assert st["arms"][0]["pending"] == 0


def test_bad_context_fails_before_creating_experiment_dir_without_traceback(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    runs_root = tmp_path / "runs"
    missing_ctx = tmp_path / "does_not_exist.md"

    rc = main(
        [
            "run",
            "--runs-root",
            str(runs_root),
            "--suite",
            str(EXAMPLE_DIR),
            "--arm",
            "a",
            "--agent",
            "stub",
            "--stub-script",
            str(STUB_SCRIPT),
            "--context",
            str(missing_ctx),
            "--experiment-id",
            "bad-ctx-exp",
        ]
    )
    assert rc == 2
    err = capsys.readouterr().err
    assert "Traceback" not in err
    assert not (runs_root / "bad-ctx-exp").exists()

    # Binary context file also rolls back cleanly.
    bin_ctx = tmp_path / "binary.bin"
    bin_ctx.write_bytes(b"\xff\xfe\x00\x80")
    rc_bin = main(
        [
            "run",
            "--runs-root",
            str(runs_root),
            "--suite",
            str(EXAMPLE_DIR),
            "--arm",
            "a",
            "--agent",
            "stub",
            "--stub-script",
            str(STUB_SCRIPT),
            "--context",
            str(bin_ctx),
            "--experiment-id",
            "bad-ctx-exp",
        ]
    )
    assert rc_bin == 2
    assert "Traceback" not in capsys.readouterr().err
    assert not (runs_root / "bad-ctx-exp").exists()

    # Retrying with the same experiment_id and valid context succeeds immediately.
    good_ctx = tmp_path / "good.md"
    good_ctx.write_text("# Valid context\n", encoding="utf-8")
    rc_ok = main(
        [
            "run",
            "--runs-root",
            str(runs_root),
            "--suite",
            str(EXAMPLE_DIR),
            "--arm",
            "a",
            "--agent",
            "stub",
            "--stub-script",
            str(STUB_SCRIPT),
            "--context",
            str(good_ctx),
            "--experiment-id",
            "bad-ctx-exp",
            "--tasks",
            "task_01",
        ]
    )
    assert rc_ok == 0


def test_custom_base_url_persisted_and_reused_on_resume_and_key_redacted(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import http.server
    import threading

    seen_paths: list[str] = []
    api_key = "sk-" + "live-secret-value-abcdef123456"
    monkeypatch.setenv("TEST_CUSTOM_KEY", api_key)

    class _Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            self.rfile.read(length)
            seen_paths.append(self.path)
            body = json.dumps(
                {"error": {"message": f"Incorrect API key provided: {api_key}"}}
            ).encode("utf-8")
            self.send_response(401)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        runs_root = tmp_path / "runs"
        custom_url = f"http://127.0.0.1:{port}/custom/v2?ignored=1"

        rc1 = main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--suite",
                str(EXAMPLE_DIR),
                "--arm",
                "api-arm",
                "--agent",
                "direct_api",
                "--base-url",
                custom_url,
                "--api-key-env",
                "TEST_CUSTOM_KEY",
                "--model",
                "demo-model",
                "--experiment-id",
                "custom-url-exp",
                "--tasks",
                "task_01",
            ]
        )
        assert rc1 == 7
        capsys.readouterr()

        treatment = json.loads(
            (runs_root / "custom-url-exp" / "treatments" / "api-arm" / "treatment.json").read_text(
                encoding="utf-8"
            )
        )
        assert treatment["agent_config"]["base_url"] == f"http://127.0.0.1:{port}/custom/v2"
        assert "ignored=1" not in treatment["agent_config"]["base_url"]

        # Resume must hit the exact same custom /custom/v2/chat/completions path!
        rc2 = main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--experiment-id",
                "custom-url-exp",
                "--arm",
                "api-arm",
            ]
        )
        assert rc2 == 7
        capsys.readouterr()

        assert seen_paths == [
            "/custom/v2/chat/completions",
            "/custom/v2/chat/completions",
        ]

        # Secret key must not appear in ANY file inside the experiment directory.
        exp_dir = runs_root / "custom-url-exp"
        for f in exp_dir.rglob("*"):
            if f.is_file():
                text = f.read_text(encoding="utf-8", errors="ignore")
                assert api_key not in text, f"API key leaked into {f.relative_to(exp_dir)}"
    finally:
        server.shutdown()
        server.server_close()


def test_status_partial_run_json_error_shape_and_report_enhancements(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    runs_root = tmp_path / "runs"

    # Run only task_01 -> status must say state="partial" (not "passed").
    assert (
        main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--suite",
                str(EXAMPLE_DIR),
                "--arm",
                "a",
                "--agent",
                "stub",
                "--stub-script",
                str(STUB_SCRIPT),
                "--experiment-id",
                "partial-exp",
                "--tasks",
                "task_01",
            ]
        )
        == 0
    )
    capsys.readouterr()

    assert main(["status", "partial-exp", "--runs-root", str(runs_root), "--json"]) == 0
    st = json.loads(capsys.readouterr().out)
    assert st["arms"][0]["state"] == "partial"
    assert st["arms"][0]["passed"] == 1
    assert st["arms"][0]["pending"] == 1

    # Existing experiment -> E_ALREADY_EXISTS (exit 5).
    assert (
        main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--suite",
                str(EXAMPLE_DIR),
                "--arm",
                "a",
                "--agent",
                "stub",
                "--stub-script",
                str(STUB_SCRIPT),
                "--experiment-id",
                "partial-exp",
                "--json",
            ]
        )
        == 5
    )
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "E_ALREADY_EXISTS"

    # Stall with --json emits E_STALLED inside error block alongside outcome fields.
    mut_payload = json.loads(STUB_SCRIPT.read_text(encoding="utf-8"))
    t1_code = mut_payload["tasks"][0]["files"]["app/__init__.py"]
    mut_payload["tasks"][0]["files"]["app/__init__.py"] = t1_code.replace(
        '"status": "ok"',
        '"status": "broken"',
        1,
    )
    mut_script = tmp_path / "mut_stall.json"
    mut_script.write_text(json.dumps(mut_payload), encoding="utf-8")
    assert (
        main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--suite",
                str(EXAMPLE_DIR),
                "--arm",
                "m",
                "--agent",
                "stub",
                "--stub-script",
                str(mut_script),
                "--experiment-id",
                "stall-json-exp",
                "--tasks",
                "task_01",
                "--max-iters",
                "1",
                "--json",
            ]
        )
        == 6
    )
    stall_out = json.loads(capsys.readouterr().out)
    assert stall_out["ok"] is False
    assert stall_out["exit_code"] == 6
    assert stall_out["error"]["code"] == "E_STALLED"

    # REPORT.md includes initial limits and served model mismatch note when present.
    sample = {
        "experiment_id": "rep-enh",
        "suite_id": "demo",
        "suite_sha256": "a" * 64,
        "suite_git_commit": None,
        "suite_git_dirty": None,
        "runner_version": "0.1.0",
        "runner_git_commit": None,
        "initial_limits": {
            "max_iters": 5,
            "max_task_tokens": 8000000,
            "auto_smoke_retries": 3,
            "step_cap": 60,
        },
        "arms": [
            {
                "arm": "a",
                "run_id": "run-01",
                "agent": "direct_api",
                "model": "req-model",
                "served_models": ["srv-model"],
                "passed": 1,
                "inherited": 0,
                "total_tasks": 3,
                "input_tokens": 100,
                "cached_tokens": 50,
                "output_tokens": 20,
                "cost_usd": 0.01,
                "wall_time_ms": 1000,
                "mttr_episodes": [],
                "forked_from": None,
            }
        ],
        "tasks": [
            {
                "arm": "a",
                "run_id": "run-01",
                "task_id": "task_01",
                "status": "passed",
                "iterations": 1,
                "input_tokens": 100,
                "cached_tokens": 50,
                "output_tokens": 20,
                "cost_usd": 0.01,
                "wall_time_ms": 1000,
                "regression_task_ids": [],
            },
            {
                "arm": "a",
                "run_id": "run-01",
                "task_id": "task_02",
                "status": "pending",
                "iterations": 0,
                "input_tokens": 0,
                "cached_tokens": 0,
                "output_tokens": 0,
                "cost_usd": None,
                "wall_time_ms": 0,
                "regression_task_ids": [],
            },
            {
                "arm": "a",
                "run_id": "run-01",
                "task_id": "task_03",
                "status": "pending",
                "iterations": 0,
                "input_tokens": 0,
                "cached_tokens": 0,
                "output_tokens": 0,
                "cost_usd": None,
                "wall_time_ms": 0,
                "regression_task_ids": [],
            },
        ],
        "notes": [],
    }
    md = render_report_markdown(sample)
    assert "**Initial limits:**" in md
    assert "req-model (served: srv-model)" in md
    assert "`task_02..task_03` | `pending (2)`" in md


def test_cli_resume_with_max_response_tokens_override(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from agenttrial.adapters import StubAgent
    from agenttrial.contracts import AgentRequest, AgentResult
    from agenttrial.contracts.defaults import (
        DEFAULT_MAX_ITERS,
        DEFAULT_MAX_RESPONSE_TOKENS,
        DEFAULT_MAX_TASK_TOKENS,
        DEFAULT_PROVIDER_RETRIES,
        DEFAULT_REQUEST_TIMEOUT_SECONDS,
    )
    from agenttrial.core import ExperimentNoteEvent, SchemaRegistry

    runs_root = tmp_path / "runs"
    exp_id = "resp-cap-resume"

    # Initial run executes task_01 only with default operational limits.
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
                "--tasks",
                "task_01..task_01",
                "--experiment-id",
                exp_id,
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()

    # Invalid --max-response-tokens < 1 exits 2 / E_BAD_USAGE.
    assert (
        main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--experiment-id",
                exp_id,
                "--arm",
                "baseline",
                "--max-response-tokens",
                "0",
                "--json",
            ]
        )
        == 2
    )
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "E_BAD_USAGE"

    new_max_iters = DEFAULT_MAX_ITERS + 5
    new_max_task_tokens = DEFAULT_MAX_TASK_TOKENS + 10_000_000
    new_max_resp = DEFAULT_MAX_RESPONSE_TOKENS * 2
    new_timeout = DEFAULT_REQUEST_TIMEOUT_SECONDS + 120.0
    new_retries = DEFAULT_PROVIDER_RETRIES + 3

    # Spy on StubAgent.run_turn to confirm the resumed turn receives new_max_resp.
    seen_caps: list[int] = []
    orig_run_turn = StubAgent.run_turn

    def _spy_run_turn(self: StubAgent, request: AgentRequest) -> AgentResult:
        seen_caps.append(request.max_response_tokens)
        return orig_run_turn(self, request)

    monkeypatch.setattr(StubAgent, "run_turn", _spy_run_turn)

    # Resume with raised limits succeeds and records all changes in one limits_changed note.
    assert (
        main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--experiment-id",
                exp_id,
                "--arm",
                "baseline",
                "--max-iters",
                str(new_max_iters),
                "--max-task-tokens",
                str(new_max_task_tokens),
                "--max-response-tokens",
                str(new_max_resp),
                "--request-timeout",
                str(new_timeout),
                "--provider-retries",
                str(new_retries),
                "--json",
            ]
        )
        == 0
    )
    res_out = json.loads(capsys.readouterr().out)
    assert res_out["ok"] is True
    assert res_out["tasks_passed"] == 2
    assert seen_caps == [new_max_resp]

    # Run log validates strictly against run-log/v1 and contains limits_changed note.
    schemas = SchemaRegistry()
    raw_lines = (runs_root / exp_id / "run-log.jsonl").read_text(encoding="utf-8").splitlines()
    events = [schemas.load("run-log", json.loads(line)) for line in raw_lines if line.strip()]
    notes = [
        e
        for e in events
        if isinstance(e, ExperimentNoteEvent) and e.note_kind == "limits_changed"
    ]
    assert len(notes) == 1
    assert notes[0].task_id == "task_02"
    assert notes[0].details == {
        "max_iters": {"old": DEFAULT_MAX_ITERS, "new": new_max_iters},
        "max_task_tokens": {"old": DEFAULT_MAX_TASK_TOKENS, "new": new_max_task_tokens},
        "max_response_tokens": {"old": DEFAULT_MAX_RESPONSE_TOKENS, "new": new_max_resp},
        "request_timeout": {"old": DEFAULT_REQUEST_TIMEOUT_SECONDS, "new": new_timeout},
        "provider_retries": {"old": DEFAULT_PROVIDER_RETRIES, "new": new_retries},
    }

    # Report surfaces the limits_changed note.
    assert main(["report", exp_id, "--runs-root", str(runs_root), "--json"]) == 0
    report_json = json.loads(capsys.readouterr().out)
    assert any(
        n["note_kind"] == "limits_changed" and "max_response_tokens" in n["message"]
        for n in report_json["notes"]
    )
    report_md = (runs_root / exp_id / "REPORT.md").read_text(encoding="utf-8")
    assert "max_response_tokens" in report_md

    # Frozen treatment flag (--temperature) is still rejected with E_TREATMENT_FROZEN.
    assert (
        main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--experiment-id",
                exp_id,
                "--arm",
                "baseline",
                "--temperature",
                "0.5",
                "--json",
            ]
        )
        == 2
    )
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "E_TREATMENT_FROZEN"


def test_cli_request_timeout_and_provider_retries_flags(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from agenttrial.adapters import DirectApiAgent
    from agenttrial.cli import _build_default_registry
    from agenttrial.contracts import TreatmentSpec

    runs_root = tmp_path / "runs"
    exp_id = "op-flags-exp"

    # Initial run (task_01 only).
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
                "--tasks",
                "task_01..task_01",
                "--experiment-id",
                exp_id,
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()

    # Invalid bounds exit 2 / E_BAD_USAGE.
    assert (
        main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--experiment-id",
                exp_id,
                "--arm",
                "baseline",
                "--request-timeout",
                "0",
                "--json",
            ]
        )
        == 2
    )
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "E_BAD_USAGE"

    assert (
        main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--experiment-id",
                exp_id,
                "--arm",
                "baseline",
                "--provider-retries",
                "-1",
                "--json",
            ]
        )
        == 2
    )
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "E_BAD_USAGE"

    # Registry wires timeout and retry overrides onto DirectApiAgent.
    reg = _build_default_registry(
        base_url="https://api.example.com/v1",
        request_timeout=240.0,
        provider_retries=5,
    )
    agent_config = {
        "provider": "openai-compatible",
        "base_url_label": "api.example.com",
        "base_url_sha256": "0" * 64,
        "api_key_env": "TEST_API_KEY",
        "temperature": 0.0,
    }
    spec = TreatmentSpec(
        experiment_id=exp_id,
        arm="baseline",
        agent="direct_api",
        model="example-model",
        max_response_tokens=8192,
        session_mode="cold_per_task",
        feedback_formatter_version="core_feedback/v1",
        context=(),
        context_skipped=(),
        metrics_collectors=("baseline_git",),
        forked_from=None,
        agent_config=agent_config,
        agent_config_version="1",
        agent_config_sha256=canonical_agent_config_sha256(agent_config),
    )
    agent = reg.create_agent("direct_api", spec, "dummy-key")
    assert isinstance(agent, DirectApiAgent)
    assert agent._timeout == 240.0
    assert agent._max_retries == 5

    # Resume with both operational flags succeeds (not E_TREATMENT_FROZEN).
    assert (
        main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--experiment-id",
                exp_id,
                "--arm",
                "baseline",
                "--request-timeout",
                "240",
                "--provider-retries",
                "5",
                "--json",
            ]
        )
        == 0
    )
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["tasks_passed"] == 2


def test_report_mttr_includes_attempt_numbers_across_resume(tmp_path: Path) -> None:
    """Multi-attempt regression episode renders `a<N>` in REPORT.md and JSON."""
    from agenttrial.core import EventLogger, PathScrubber, SchemaRegistry, Snapshotter
    from agenttrial.core.snapshot import SuiteResolver
    from agenttrial.report import (
        build_report_data,
        compute_mttr_episodes,
        render_report_markdown,
    )

    exp_dir = tmp_path / "mttr-attempts"
    exp_dir.mkdir(parents=True)
    resolved = SuiteResolver().resolve(EXAMPLE_DIR)
    Snapshotter().create_snapshot(
        resolved,
        exp_dir,
        "mttr-attempts",
        runner_version="0.3.0",
        runner_git_commit=None,
    )
    scrubber = PathScrubber(runs_root=tmp_path)
    logger = EventLogger(exp_dir / "run-log.jsonl", scrubber, SchemaRegistry())

    def _iter_event(
        *,
        attempt: int,
        iteration: int,
        regressions: list[str],
        gate_passed: bool,
        cost: float,
    ) -> dict[str, Any]:
        return {
            "schema_version": "2",
            "event": "iteration_finished",
            "experiment_id": "mttr-attempts",
            "arm": "guided",
            "run_id": "run-01",
            "task_id": "task_02",
            "attempt": attempt,
            "iteration": iteration,
            "timestamp": "2026-12-25T12:00:00Z",
            "agent_stop_reason": "completed" if gate_passed else "step_cap",
            "provider_retries": 0,
            "backoff_ms": 0,
            "smoke_retries": 0,
            "smoke_passed_final": True,
            "smoke_kind": "ok",
            "smoke_summary": "",
            "gate_passed": gate_passed,
            "active_passed": 2 if gate_passed else 1,
            "active_total": 2,
            "failed_ids": [] if gate_passed else ["task_01:health_check"],
            "failures": [],
            "feedback_truncated": None,
            "regression_task_ids": regressions,
            "failure_class": None if gate_passed else "regression",
            "diff_stats": {"files_changed": 1, "lines_added": 5, "lines_deleted": 0},
            "input_tokens": 100,
            "cached_tokens": 0,
            "output_tokens": 50,
            "reasoning_tokens": None,
            "served_model": None,
            "cost_usd": cost,
            "tool_calls": 1,
            "wall_time_ms": 1000,
            "error": None,
            "extensions": {},
        }

    # Attempt 1 iter 1 regresses and stalls; Attempt 2 iter 1 resolves it.
    logger.append(
        _iter_event(
            attempt=1,
            iteration=1,
            regressions=["task_01"],
            gate_passed=False,
            cost=0.10,
        )
    )
    logger.append(
        _iter_event(
            attempt=2,
            iteration=1,
            regressions=[],
            gate_passed=True,
            cost=0.20,
        )
    )

    events = logger.read_events()
    iters = [e for e in events if isinstance(e, IterationFinishedEvent)]
    episodes = compute_mttr_episodes(iters)
    assert len(episodes) == 1
    assert episodes[0]["start_task_id"] == "task_02"
    assert episodes[0]["start_attempt"] == 1
    assert episodes[0]["start_iteration"] == 1
    assert episodes[0]["end_task_id"] == "task_02"
    assert episodes[0]["end_attempt"] == 2
    assert episodes[0]["end_iteration"] == 1
    assert episodes[0]["iterations"] == 2
    assert episodes[0]["resolved"] is True

    data = build_report_data(exp_dir)
    md = render_report_markdown(data)
    assert "| `guided/run-01` | `task_02 a1 i1` | `task_02 a2 i1` | True | 2 |" in md


def test_resume_same_non_default_http_limits_emits_no_phantom_diff(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Starting and resuming with identical custom timeout/retries logs zero phantom diffs."""
    from agenttrial.core import ExperimentNoteEvent, SchemaRegistry, TaskStartedEvent

    runs_root = tmp_path / "runs"
    exp_id = "http-limits-exact"
    raw_stub = json.loads(STUB_SCRIPT.read_text(encoding="utf-8"))
    raw_stub["tasks"][1]["fail_iterations"] = 1
    script_path = tmp_path / "stall_once.json"
    script_path.write_text(json.dumps(raw_stub), encoding="utf-8")

    # Start with non-default request_timeout=300 and provider_retries=7; stalls on task_02.
    assert (
        main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--suite",
                str(EXAMPLE_DIR),
                "--experiment-id",
                exp_id,
                "--arm",
                "baseline",
                "--agent",
                "stub",
                "--stub-script",
                str(script_path),
                "--max-iters",
                "1",
                "--request-timeout",
                "300",
                "--provider-retries",
                "7",
                "--json",
            ]
        )
        == 6
    )
    capsys.readouterr()

    # Resume raising ONLY --max-iters while keeping identical timeout and retries.
    assert (
        main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--experiment-id",
                exp_id,
                "--arm",
                "baseline",
                "--max-iters",
                "3",
                "--request-timeout",
                "300",
                "--provider-retries",
                "7",
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()

    schemas = SchemaRegistry()
    lines = (runs_root / exp_id / "run-log.jsonl").read_text(encoding="utf-8").splitlines()
    events = [schemas.load("run-log", json.loads(line)) for line in lines if line.strip()]
    started = [e for e in events if isinstance(e, TaskStartedEvent)]
    assert all(e.request_timeout == 300.0 and e.provider_retries == 7 for e in started)

    notes = [
        e
        for e in events
        if isinstance(e, ExperimentNoteEvent) and e.note_kind == "limits_changed"
    ]
    assert len(notes) == 1
    assert notes[0].details == {"max_iters": {"old": 1, "new": 3}}
    assert "request_timeout" not in notes[0].details
    assert "provider_retries" not in notes[0].details


def test_arm_description_scrubbing_freeze_and_reporting(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """--arm-description is saved in treatment/v2, scrubbed, frozen, and shown in reports."""
    runs_root = tmp_path / "runs"
    exp_id = "arm-desc-demo"
    raw_desc = f"Guided | checklist from {tmp_path}/secret_dir\nline two"

    assert (
        main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--suite",
                str(EXAMPLE_DIR),
                "--experiment-id",
                exp_id,
                "--arm",
                "guided",
                "--arm-description",
                raw_desc,
                "--agent",
                "stub",
                "--stub-script",
                str(STUB_SCRIPT),
                "--tasks",
                "task_01",
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()

    treatment_raw = json.loads(
        (runs_root / exp_id / "treatments" / "guided" / "treatment.json").read_text(
            encoding="utf-8"
        )
    )
    assert treatment_raw["schema_version"] == "5"
    assert "reasoning_effort" not in treatment_raw["agent_config"]
    assert str(tmp_path) not in treatment_raw["description"]
    assert "Guided | checklist" in treatment_raw["description"]

    # Passing --arm-description on resume is rejected as E_TREATMENT_FROZEN.
    assert (
        main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--experiment-id",
                exp_id,
                "--arm",
                "guided",
                "--arm-description",
                "Changed description",
                "--json",
            ]
        )
        == 2
    )
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "E_TREATMENT_FROZEN"

    # Status and report JSON + Markdown surface the description safely (pipes escaped).
    assert main(["status", exp_id, "--runs-root", str(runs_root), "--json"]) == 0
    st = json.loads(capsys.readouterr().out)
    assert st["arms"][0]["description"] == treatment_raw["description"]

    assert main(["report", exp_id, "--runs-root", str(runs_root), "--json"]) == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["arms"][0]["description"] == treatment_raw["description"]
    md = (runs_root / exp_id / "REPORT.md").read_text(encoding="utf-8")
    assert r"Guided \| checklist" in md
    assert "\nline two" not in md


def test_mixed_v1_and_v2_experiment_backward_and_forward_compatibility(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Legacy v1 arm coexists with v2 arm & resume; future v3 file fails fast with upgrade hint."""
    runs_root = tmp_path / "runs"
    exp_id = "mixed-compat"

    # 1. Create an experiment using current v2 runner, then rewrite arm-v1 artifacts to genuine v1.
    assert (
        main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--suite",
                str(EXAMPLE_DIR),
                "--experiment-id",
                exp_id,
                "--arm",
                "arm-v1",
                "--agent",
                "stub",
                "--stub-script",
                str(STUB_SCRIPT),
                "--tasks",
                "task_01",
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()

    exp_dir = runs_root / exp_id
    t1_path = exp_dir / "treatments" / "arm-v1" / "treatment.json"
    current = json.loads(t1_path.read_text(encoding="utf-8"))
    config = current["agent_config"]
    # Rewrite the saved treatment as a genuine treatment/v1 document (all agent settings
    # at the top level, no description or reasoning_effort).
    t1_raw = {
        key: current[key]
        for key in (
            "experiment_id",
            "arm",
            "agent",
            "model",
            "max_response_tokens",
            "session_mode",
            "feedback_formatter_version",
            "context",
            "context_skipped",
            "metrics_collectors",
            "forked_from",
        )
    }
    t1_raw.update(
        {
            "schema_version": "1",
            "provider": None,
            "base_url_label": None,
            "base_url_sha256": None,
            "api_key_env": None,
            "temperature": config.get("temperature"),
            "prompt_template_version": None,
            "prompt_sha256": None,
            "tool_set_version": None,
            "tool_schema_sha256": None,
            "stub_script_sha256": config.get("stub_script_sha256"),
            "pricing": None,
        }
    )
    t1_path.write_text(json.dumps(t1_raw, indent=2) + "\n", encoding="utf-8")

    log_path = exp_dir / "run-log.jsonl"
    v1_lines: list[str] = []
    for line in log_path.read_text(encoding="utf-8").splitlines():
        ev = json.loads(line)
        ev["schema_version"] = "1"
        if ev["event"] == "task_started":
            ev["limits"].pop("request_timeout", None)
            ev["limits"].pop("provider_retries", None)
        v1_lines.append(json.dumps(ev, separators=(",", ":")))
    log_path.write_text("\n".join(v1_lines) + "\n", encoding="utf-8")

    # 2. Resume arm-v1 with custom HTTP timeout/retries: v2 lines appended, ZERO phantom diff.
    assert (
        main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--experiment-id",
                exp_id,
                "--arm",
                "arm-v1",
                "--request-timeout",
                "300",
                "--provider-retries",
                "7",
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()

    # 3. Add a brand-new v2 arm ("arm-v2") with --arm-description in the exact same experiment.
    assert (
        main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--experiment-id",
                exp_id,
                "--arm",
                "arm-v2",
                "--arm-description",
                "New v2 sibling arm",
                "--agent",
                "stub",
                "--stub-script",
                str(STUB_SCRIPT),
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()

    # Confirm genuine mixed v1 + v2 persistence on disk.
    raw_events = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    versions = {ev["schema_version"] for ev in raw_events}
    assert versions == {"1", "2"}
    assert not any(
        ev["event"] == "experiment_note" and ev["note_kind"] == "limits_changed"
        for ev in raw_events
    )
    assert json.loads(t1_path.read_text(encoding="utf-8"))["schema_version"] == "1"
    t2_path = exp_dir / "treatments" / "arm-v2" / "treatment.json"
    assert json.loads(t2_path.read_text(encoding="utf-8"))["schema_version"] == "5"

    # Status and report work seamlessly on mixed v1+v2 experiment.
    assert main(["status", exp_id, "--runs-root", str(runs_root), "--json"]) == 0
    st = json.loads(capsys.readouterr().out)
    by_arm = {item["arm"]: item for item in st["arms"]}
    assert by_arm["arm-v1"]["description"] is None
    assert by_arm["arm-v2"]["description"] == "New v2 sibling arm"
    assert by_arm["arm-v1"]["passed"] == 2
    assert by_arm["arm-v2"]["passed"] == 2

    assert main(["report", exp_id, "--runs-root", str(runs_root), "--json"]) == 0
    rep = json.loads(capsys.readouterr().out)
    assert len(rep["arms"]) == 2
    md = (exp_dir / "REPORT.md").read_text(encoding="utf-8")
    assert "New v2 sibling arm" in md

    # 4. Forward-compatibility check: inject a future v6 sibling treatment and confirm fail-fast.
    future_dir = exp_dir / "treatments" / "arm-future"
    future_dir.mkdir(parents=True)
    future_t = json.loads(t2_path.read_text(encoding="utf-8"))
    future_t["arm"] = "arm-future"
    future_t["schema_version"] = "6"
    (future_dir / "treatment.json").write_text(json.dumps(future_t), encoding="utf-8")

    log_before = log_path.read_text(encoding="utf-8")
    for cmd in (
        ["status", exp_id, "--runs-root", str(runs_root), "--json"],
        ["report", exp_id, "--runs-root", str(runs_root), "--json"],
        [
            "run",
            "--runs-root",
            str(runs_root),
            "--experiment-id",
            exp_id,
            "--arm",
            "arm-new",
            "--agent",
            "stub",
            "--stub-script",
            str(STUB_SCRIPT),
            "--json",
        ],
    ):
        assert main(cmd) == 3
        err_payload = json.loads(capsys.readouterr().out)
        assert err_payload["error"]["code"] == "E_VALIDATION_FAILED"
        assert "upgrade agenttrial" in err_payload["error"]["message"].lower()
        assert "Upgrade agenttrial" in err_payload["error"]["hint"]
    assert log_path.read_text(encoding="utf-8") == log_before

    # Remove the future treatment and append a future v3 line to run-log.jsonl: fails, no change.
    (future_dir / "treatment.json").unlink()
    future_dir.rmdir()
    v3_event = dict(raw_events[-1])
    v3_event["schema_version"] = "3"
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(v3_event, separators=(",", ":")) + "\n")
    log_with_v3 = log_path.read_text(encoding="utf-8")

    assert (
        main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--experiment-id",
                exp_id,
                "--arm",
                "arm-new",
                "--agent",
                "stub",
                "--stub-script",
                str(STUB_SCRIPT),
                "--json",
            ]
        )
        == 3
    )
    err_payload = json.loads(capsys.readouterr().out)
    assert err_payload["error"]["code"] == "E_VALIDATION_FAILED"
    assert "upgrade agenttrial" in err_payload["error"]["message"].lower()
    assert "Upgrade agenttrial" in err_payload["error"]["hint"]
    assert log_path.read_text(encoding="utf-8") == log_with_v3


def test_reasoning_effort_cli_persists_freezes_and_reports(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """--reasoning-effort persists in treatment/v3, surfaces in reports, and is frozen on resume."""
    runs_root = tmp_path / "runs"
    exp_id = "effort-demo"

    # Empty or whitespace-only values are rejected with exit 2.
    assert (
        main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--suite",
                str(EXAMPLE_DIR),
                "--experiment-id",
                exp_id,
                "--arm",
                "low-arm",
                "--reasoning-effort",
                "   ",
                "--agent",
                "stub",
                "--stub-script",
                str(STUB_SCRIPT),
                "--tasks",
                "task_01",
                "--json",
            ]
        )
        == 2
    )
    capsys.readouterr()

    assert (
        main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--suite",
                str(EXAMPLE_DIR),
                "--experiment-id",
                exp_id,
                "--arm",
                "low-arm",
                "--reasoning-effort",
                "low",
                "--agent",
                "stub",
                "--stub-script",
                str(STUB_SCRIPT),
                "--tasks",
                "task_01",
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()

    treatment_raw = json.loads(
        (runs_root / exp_id / "treatments" / "low-arm" / "treatment.json").read_text(
            encoding="utf-8"
        )
    )
    assert treatment_raw["schema_version"] == "5"
    assert treatment_raw["agent_config"]["reasoning_effort"] == "low"

    # Passing --reasoning-effort on resume is rejected as E_TREATMENT_FROZEN.
    assert (
        main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--experiment-id",
                exp_id,
                "--arm",
                "low-arm",
                "--reasoning-effort",
                "high",
                "--json",
            ]
        )
        == 2
    )
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "E_TREATMENT_FROZEN"

    # Report JSON and Markdown surface reasoning_effort.
    assert main(["report", exp_id, "--runs-root", str(runs_root), "--json"]) == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["arms"][0]["reasoning_effort"] == "low"
    md = (runs_root / exp_id / "REPORT.md").read_text(encoding="utf-8")
    assert "reasoning_effort=low" in md


def test_cli_cross_experiment_fork_and_standalone_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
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
                "--experiment-id",
                "src-exp",
                "--arm",
                "base",
                "--agent",
                "stub",
                "--stub-script",
                str(STUB_SCRIPT),
                "--tasks",
                "task_01",
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()

    # Cross-experiment fork via CLI creates dst-exp without --suite.
    assert (
        main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--experiment-id",
                "dst-exp",
                "--arm",
                "child",
                "--fork-from",
                "src-exp/base:run-01@task_01",
                "--agent",
                "stub",
                "--stub-script",
                str(STUB_SCRIPT),
                "--json",
            ]
        )
        == 0
    )
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["tasks_passed"] == 2

    # Remove source experiment completely; dst-exp must remain readable by report & status.
    shutil.rmtree(runs_root / "src-exp")

    assert main(["status", "dst-exp", "--runs-root", str(runs_root), "--json"]) == 0
    status_data = json.loads(capsys.readouterr().out)
    assert status_data["arms"][0]["passed"] == 1
    assert status_data["arms"][0]["inherited"] == 1

    assert main(["report", "dst-exp", "--runs-root", str(runs_root), "--json"]) == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["arms"][0]["forked_from"]["experiment_id"] == "src-exp"
    assert rep["arms"][0]["forked_from"]["arm"] == "base"
    md = (runs_root / "dst-exp" / "REPORT.md").read_text(encoding="utf-8")
    assert "Forked from src-exp/base at task_01" in md

    # Missing source experiment exits 4 (E_NOT_FOUND) and does not leave a partial dir.
    assert (
        main(
            [
                "run",
                "--runs-root",
                str(runs_root),
                "--experiment-id",
                "missing-dst",
                "--arm",
                "child",
                "--fork-from",
                "nope-exp/base:run-01@task_01",
                "--agent",
                "stub",
                "--stub-script",
                str(STUB_SCRIPT),
                "--json",
            ]
        )
        == 4
    )
    err = json.loads(capsys.readouterr().out)
    assert err["error"]["code"] == "E_NOT_FOUND"
    assert not (runs_root / "missing-dst").exists()
