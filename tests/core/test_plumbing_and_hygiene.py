"""Unit tests for Step 3a core plumbing, observability, locking, and path privacy."""

from __future__ import annotations

import io
import json
import logging
import subprocess
from pathlib import Path
from typing import Any

import pytest

from agenttrial.contracts import Failure, GateResult, SmokeResult
from agenttrial.core import (
    AdapterConfigBlock,
    AdapterConfigError,
    AdapterRegistry,
    DirtySuiteError,
    EventLogger,
    ExperimentExistsError,
    ExperimentNoteEvent,
    FeedbackFormatter,
    FeedbackTruncated,
    LockHeldError,
    PathScrubber,
    RunLock,
    SchemaValidationError,
    SnapshotIncompleteError,
    SnapshotIntegrityError,
    Snapshotter,
    SuiteResolver,
    UnknownAdapterError,
    clear_log_context,
    configure_logging,
    is_lock_held,
    read_run_state,
    set_log_context,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE_DIR = REPO_ROOT / "examples" / "minimal-v1"

# Constructed to keep repo-wide local-path hygiene test clean.
_FAKE_UNIX_HOME = "/" + "home" + "/alice"
_FAKE_WIN_HOME = "C:" + "\\" + "Users" + "\\bob"


def _init_git_suite(suite_dir: Path, *, dirty: bool) -> None:
    (suite_dir / "tasks").mkdir(parents=True)
    (suite_dir / "scenarios").mkdir(parents=True)
    (suite_dir / "reference").mkdir(parents=True)
    (suite_dir / "tests").mkdir(parents=True)
    (suite_dir / "reference" / "solution.py").write_text("# excluded\n", encoding="utf-8")
    (suite_dir / "tests" / "test_self.py").write_text("# excluded\n", encoding="utf-8")
    (suite_dir / "tasks" / "task_01.md").write_text("# Task 1\n", encoding="utf-8")
    (suite_dir / "scenarios" / "task_01.json").write_text(
        json.dumps(
            {
                "schema_version": "1",
                "task_id": "task_01",
                "scenarios": [
                    {
                        "name": "ping",
                        "steps": [{"request": {"op": "ping"}, "expect_ok": True}],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    (suite_dir / "suite.json").write_text(
        json.dumps(
            {
                "schema_version": "1",
                "suite_id": "git-suite",
                "title": "Git suite",
                "tasks": {"dir": "tasks", "order": "natural"},
                "smoke_check": {"type": "python_callable", "package_name": "app"},
                "gate": {
                    "type": "python_subprocess",
                    "package_name": "app",
                    "scenarios_dir": "scenarios",
                },
                "metrics": [{"type": "baseline_git"}],
            }
        ),
        encoding="utf-8",
    )
    subprocess.run(["git", "init", str(suite_dir)], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(suite_dir), "config", "user.name", "agenttrial"],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(suite_dir), "config", "user.email", "agenttrial@local"],
        check=True,
        capture_output=True,
    )
    subprocess.run(["git", "-C", str(suite_dir), "add", "."], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(suite_dir), "commit", "-m", "init"],
        check=True,
        capture_output=True,
    )
    if dirty:
        (suite_dir / "scratch.txt").write_text("untracked\n", encoding="utf-8")


def test_snapshotter_atomic_create_excludes_non_runtime_and_verifies_sha(tmp_path: Path) -> None:
    suite_dir = tmp_path / "suite"
    _init_git_suite(suite_dir, dirty=False)
    runs_root = tmp_path / "runs"

    resolver = SuiteResolver()
    resolved = resolver.resolve(suite_dir, require_clean=True)
    assert resolved.git_commit is not None
    assert resolved.git_dirty is False

    snapshotter = Snapshotter()
    exp_dir = snapshotter.create_experiment_dir(runs_root, "demo-exp")
    assert ".workspaces/" in (exp_dir / ".gitignore").read_text(encoding="utf-8")
    assert ".locks/" in (exp_dir / ".gitignore").read_text(encoding="utf-8")
    assert ".logs/" in (exp_dir / ".gitignore").read_text(encoding="utf-8")

    with pytest.raises(ExperimentExistsError):
        snapshotter.create_experiment_dir(runs_root, "demo-exp")

    prov = snapshotter.create_snapshot(
        resolved,
        exp_dir,
        "demo-exp",
        runner_version="0.1.0",
        runner_git_commit=None,
    )
    assert prov.suite.suite_id == "git-suite"
    assert (exp_dir / "snapshot" / "suite.json").is_file()
    assert (exp_dir / "snapshot" / "tasks" / "task_01.md").is_file()
    assert (exp_dir / "snapshot" / "scenarios" / "task_01.json").is_file()
    assert not (exp_dir / "snapshot" / "reference").exists()
    assert not (exp_dir / "snapshot" / "tests").exists()

    verified = snapshotter.verify_snapshot(exp_dir)
    assert verified.suite.sha256 == prov.suite.sha256

    # Tampering triggers SnapshotIntegrityError.
    task_copy = exp_dir / "snapshot" / "tasks" / "task_01.md"
    task_copy.write_text("# Tampered\n", encoding="utf-8")
    with pytest.raises(SnapshotIntegrityError):
        snapshotter.verify_snapshot(exp_dir)

    # Removing provenance.json triggers SnapshotIncompleteError.
    (exp_dir / "snapshot" / "provenance.json").unlink()
    with pytest.raises(SnapshotIncompleteError):
        snapshotter.verify_snapshot(exp_dir)


def test_suite_resolver_detects_dirty_tree_and_enforces_require_clean(tmp_path: Path) -> None:
    suite_dir = tmp_path / "dirty-suite"
    _init_git_suite(suite_dir, dirty=True)
    resolver = SuiteResolver()

    resolved = resolver.resolve(suite_dir, require_clean=False)
    assert resolved.git_dirty is True

    with pytest.raises(DirtySuiteError):
        resolver.resolve(suite_dir, require_clean=True)


def test_path_scrubber_handles_symlinks_fallbacks_and_placeholders(tmp_path: Path) -> None:
    real_ws = tmp_path / "real_workspace"
    real_ws.mkdir()
    link_ws = tmp_path / "link_workspace"
    link_ws.symlink_to(real_ws)

    scrubber = PathScrubber(workspace_root=link_ws, runs_root=tmp_path)
    text = (
        f"ws={real_ws}/app.py link={link_ws}/app.py "
        f"unix={_FAKE_UNIX_HOME}/repo win={_FAKE_WIN_HOME}\\repo keep=<HOME>/x"
    )
    scrubbed = scrubber.scrub(text)
    assert str(real_ws) not in scrubbed
    assert str(link_ws) not in scrubbed
    assert _FAKE_UNIX_HOME not in scrubbed
    assert _FAKE_WIN_HOME not in scrubbed
    assert "ws=<WORKSPACE>/app.py" in scrubbed
    assert "link=<WORKSPACE>/app.py" in scrubbed
    assert "unix=<HOME>/repo" in scrubbed
    assert "win=<HOME>\\repo" in scrubbed
    assert "keep=<HOME>/x" in scrubbed
    assert scrubber.hit_count >= 4


def test_configure_logging_scrubs_messages_and_tracebacks(tmp_path: Path) -> None:
    exp_dir = tmp_path / "exp"
    ws_dir = tmp_path / "ws"
    ws_dir.mkdir()
    scrubber = PathScrubber(workspace_root=ws_dir, runs_root=tmp_path)
    stream = io.StringIO()

    set_log_context(
        experiment_id="my-exp",
        arm="guided",
        run_id="run-01",
        task_id="task_01",
        attempt=2,
        iteration=1,
    )
    handle = configure_logging(
        exp_dir,
        "guided",
        "run-01",
        scrubber,
        console_level=logging.INFO,
        stream=stream,
        logger_name="agenttrial.test_obs",
    )
    def _raise_secret_error() -> None:
        msg = f"boom at {_FAKE_UNIX_HOME}/secret.py"
        raise ValueError(msg)

    try:
        handle.logger.debug("debug detail %s", ws_dir / "hidden.py")
        handle.logger.info("info detail %s", ws_dir / "shown.py")
        try:
            _raise_secret_error()
        except ValueError:
            handle.logger.exception("caught failure")
    finally:
        handle.close()
        clear_log_context()

    console_text = stream.getvalue()
    file_text = handle.log_path.read_text(encoding="utf-8")

    assert "debug detail" not in console_text
    assert "debug detail" in file_text
    assert "my-exp guided/run-01 task_01 a2 i1" in console_text
    assert "<WORKSPACE>/shown.py" in console_text
    assert "<WORKSPACE>/hidden.py" in file_text
    assert _FAKE_UNIX_HOME not in console_text
    assert _FAKE_UNIX_HOME not in file_text
    assert "<HOME>/secret.py" in console_text
    assert "<HOME>/secret.py" in file_text


def test_run_lock_collision_and_atomic_state_file(tmp_path: Path) -> None:
    exp_dir = tmp_path / "exp"
    lock_a = RunLock(exp_dir, "guided", "run-01")
    lock_b = RunLock(exp_dir, "guided", "run-01")

    assert not is_lock_held(lock_a.lock_path)
    with lock_a:
        assert is_lock_held(lock_a.lock_path)
        state = lock_a.write_state("agent_turn", task_id="task_01", attempt=1, iteration=2)
        assert state.stage == "agent_turn"
        with pytest.raises(LockHeldError, match="guided/run-01"):
            lock_b.acquire()
        loaded = read_run_state(lock_a.state_path)
        assert loaded is not None
        assert loaded.task_id == "task_01"
        assert str(tmp_path) not in lock_a.state_path.read_text(encoding="utf-8")

    assert not is_lock_held(lock_a.lock_path)


def test_feedback_formatter_caps_failures_and_field_bytes(tmp_path: Path) -> None:
    scrubber = PathScrubber(workspace_root=tmp_path)
    formatter = FeedbackFormatter(scrubber, max_failures=15, max_field_bytes=64)
    long_actual = f"error at {tmp_path}/file.py: " + ("x" * 200)
    failures = tuple(
        Failure(
            kind="step_mismatch",
            task_id="task_01",
            scenario=f"sc_{idx:02d}",
            step_index=0,
            expected="ok",
            actual=long_actual,
        )
        for idx in range(20)
    )

    text, capped, truncated = formatter.format_failures(failures)
    assert len(capped) == 15
    assert truncated == FeedbackTruncated(shown=15, total=20)
    assert "showing 15 of 20 failures" in text
    assert str(tmp_path) not in text
    assert len(capped[0].actual.encode("utf-8")) <= 64
    assert capped[0].actual.endswith("...")


def test_event_logger_scrubs_validates_and_round_trips(tmp_path: Path) -> None:
    log_path = tmp_path / "run-log.jsonl"
    scrubber = PathScrubber(workspace_root=tmp_path)
    event_logger = EventLogger(log_path, scrubber)

    event_logger.append(
        {
            "schema_version": "1",
            "event": "experiment_note",
            "experiment_id": "demo",
            "arm": "guided",
            "run_id": "run-01",
            "task_id": None,
            "timestamp": "2026-12-24T12:00:00Z",
            "note_kind": "free",
            "message": f"saw path {tmp_path}/foo.py",
        }
    )
    raw = log_path.read_text(encoding="utf-8")
    assert len(raw.splitlines()) == 1
    assert str(tmp_path) not in raw
    assert "<WORKSPACE>/foo.py" in raw

    events = event_logger.read_events()
    assert len(events) == 1
    assert isinstance(events[0], ExperimentNoteEvent)
    assert events[0].message == "saw path <WORKSPACE>/foo.py"

    with pytest.raises(SchemaValidationError):
        event_logger.append({"schema_version": "1", "event": "not_real"})


def test_adapter_registry_validates_config_and_rejects_unknown() -> None:
    class _StubSmoke:
        def check(self, workspace_path: Path, config: Any) -> SmokeResult:
            return SmokeResult(passed=True, kind="ok", summary="", wall_time_ms=1)

    class _StubGate:
        def evaluate(
            self,
            snapshot_path: Path,
            workspace_path: Path,
            task_id: str,
            config: Any,
        ) -> GateResult:
            return GateResult(
                passed=True,
                active_total=1,
                active_passed=1,
                failures=(),
                passed_ids=(f"{task_id}:ok",),
                failed_ids=(),
                superseded_ids=(),
                wall_time_ms=1,
            )

    registry = AdapterRegistry()
    registry.register_smoke_check(
        "stub_smoke",
        lambda _cfg: _StubSmoke(),
        config_schema={
            "type": "object",
            "required": ["type", "package_name"],
            "properties": {
                "type": {"const": "stub_smoke"},
                "package_name": {"type": "string", "minLength": 1},
            },
            "additionalProperties": False,
        },
    )
    registry.register_gate("stub_gate", lambda _cfg: _StubGate())

    assert registry.list_adapters()["smoke_check"] == ["stub_smoke"]
    assert registry.list_adapters()["gate"] == ["stub_gate"]

    smoke = registry.create_smoke_check(
        AdapterConfigBlock(type="stub_smoke", config={"package_name": "app"})
    )
    assert smoke.check(EXAMPLE_DIR, {}).passed

    with pytest.raises(AdapterConfigError, match="package_name"):
        registry.create_smoke_check(AdapterConfigBlock(type="stub_smoke", config={}))

    with pytest.raises(UnknownAdapterError):
        registry.create_gate(AdapterConfigBlock(type="missing_gate", config={}))


def test_path_scrubber_redacts_secrets_and_bearer_tokens() -> None:
    secret = "my-custom-provider-token-999"
    sk_token = "sk-" + "proj-1234567890abcdef"
    scrubber = PathScrubber(secrets=(secret,))
    raw = (
        f"401 Unauthorized: key={secret} "
        "header='Bearer abcdefghijklmnop' "
        f"hint='{sk_token}'"
    )
    scrubbed = scrubber.scrub(raw)
    assert secret not in scrubbed
    assert "abcdefghijklmnop" not in scrubbed
    assert sk_token not in scrubbed
    assert "Bearer <SECRET>" in scrubbed
    assert scrubbed.count("<SECRET>") == 3


def test_configure_logging_log_http_writes_scrubbed_jsonl_separately(tmp_path: Path) -> None:
    exp_dir = tmp_path / "exp"
    ws_root = exp_dir / ".workspaces" / "a" / "run-01"
    secret = "test-api-key-value-12345"
    sk_token = "sk-" + "proj-abcdef123456"
    scrubber = PathScrubber(
        workspace_root=ws_root,
        runs_root=tmp_path,
        secrets=(secret,),
    )

    console_off = io.StringIO()
    h_off = configure_logging(exp_dir, "a", "run-01", scrubber, stream=console_off, log_http=False)
    try:
        assert h_off.http_log_path is None
        assert not (exp_dir / ".logs" / "a" / "run-01.http.jsonl").exists()
    finally:
        h_off.close()

    console_on = io.StringIO()
    h_on = configure_logging(exp_dir, "a", "run-01", scrubber, stream=console_on, log_http=True)
    try:
        assert h_on.http_log_path == exp_dir / ".logs" / "a" / "run-01.http.jsonl"
        assert h_on.http_logger is not None
        h_on.http_logger.debug(
            "http_exchange",
            extra={
                "http_payload": {
                    "task_id": "task_01",
                    "status": 200,
                    "request": {
                        "messages": [
                            {
                                "role": "system",
                                "content": f"root={ws_root} home={_FAKE_UNIX_HOME}",
                            }
                        ]
                    },
                    "response": {
                        "error": f"bad key={secret} Bearer abcdefghijklmnop {sk_token}",
                    },
                }
            },
        )
    finally:
        h_on.close()

    http_log_text = (exp_dir / ".logs" / "a" / "run-01.http.jsonl").read_text(encoding="utf-8")
    lines = http_log_text.splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["task_id"] == "task_01"
    assert entry["status"] == 200
    assert str(ws_root) not in http_log_text
    assert _FAKE_UNIX_HOME not in http_log_text
    assert secret not in http_log_text
    assert "abcdefghijklmnop" not in http_log_text
    assert sk_token not in http_log_text
    assert "<WORKSPACE>" in entry["request"]["messages"][0]["content"]
    assert "<HOME>" in entry["request"]["messages"][0]["content"]
    assert "Bearer <SECRET>" in entry["response"]["error"]

    # Must not leak into the main operator log or stderr console.
    op_log_text = (exp_dir / ".logs" / "a" / "run-01.log").read_text(encoding="utf-8")
    assert "http_exchange" not in op_log_text
    assert "task_01" not in op_log_text
    assert "http_exchange" not in console_on.getvalue()
