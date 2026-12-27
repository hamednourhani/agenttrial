"""Integration tests for ExperimentEngine using StubAgent and stub adapters.

Covers the happy path, turn-result edge cases, delete-suite/delete-context resume,
--fork-from, and all 13 rows of docs/reference/observability.md#5-no-silent-degradation-table.
"""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from agenttrial.adapters import StubAgent, compute_stub_script_sha256
from agenttrial.contracts import (
    DiffStats,
    Failure,
    GateResult,
    MetricsResult,
    SmokeResult,
    TaskLimits,
    TreatmentSpec,
)
from agenttrial.core import (
    AdapterRegistry,
    EventLogger,
    ExperimentEngine,
    ExperimentNoteEvent,
    IterationFinishedEvent,
    LockHeldError,
    PathScrubber,
    RunConfig,
    RunLock,
    RunOutcome,
    SchemaRegistry,
    TaskFinishedEvent,
    TreatmentFrozenError,
    TreatmentInput,
    derive_failure_class,
    load_treatment,
)
from agenttrial.core.engine import ForkError

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE_DIR = REPO_ROOT / "examples" / "minimal-v1"
STUB_SCRIPT = EXAMPLE_DIR / "stub_script.json"


class _FakeWorkspace:
    def __init__(self) -> None:
        self._counter = 0
        self._commits: dict[Path, list[tuple[str, dict[str, bytes]]]] = {}
        self._head: dict[Path, str] = {}

    def _snapshot(self, path: Path) -> dict[str, bytes]:
        if not path.exists():
            return {}
        return {
            p.relative_to(path).as_posix(): p.read_bytes()
            for p in sorted(path.rglob("*"))
            if p.is_file()
        }

    def _new_sha(self) -> str:
        self._counter += 1
        return f"{self._counter:040x}"

    def prepare(self, path: Path, base_commit: str | None = None) -> None:
        path.mkdir(parents=True, exist_ok=True)
        sha = base_commit or self._new_sha()
        self._commits[path] = [(sha, self._snapshot(path))]
        self._head[path] = sha

    def init_from_commit(self, source_path: Path, commit: str, dest_path: Path) -> None:
        dest_path.mkdir(parents=True, exist_ok=True)
        history = self._commits.get(source_path, [])
        files: dict[str, bytes] = {}
        for sha, snap in history:
            if sha == commit:
                files = dict(snap)
                break
        for rel, content in files.items():
            target = dest_path / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        self._commits[dest_path] = list(history)
        self._head[dest_path] = commit

    def current_commit(self, path: Path) -> str:
        return self._head[path]

    def commit_task(self, path: Path, task_id: str) -> str:
        _ = task_id
        sha = self._new_sha()
        self._commits.setdefault(path, []).append((sha, self._snapshot(path)))
        self._head[path] = sha
        return sha

    def reset_to_commit(self, path: Path, commit: str) -> None:
        for item in list(path.iterdir()):
            if item.is_dir():
                shutil.rmtree(item)
            else:
                item.unlink()
        for sha, snap in self._commits.get(path, []):
            if sha == commit:
                for rel, content in snap.items():
                    target = path / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(content)
                break
        self._head[path] = commit

    def diff_stats(self, path: Path, base_commit: str) -> DiffStats:
        current = self._snapshot(path)
        base: dict[str, bytes] = {}
        for sha, snap in self._commits.get(path, []):
            if sha == base_commit:
                base = snap
                break
        changed = sum(1 for k in set(current) | set(base) if current.get(k) != base.get(k))
        return DiffStats(files_changed=changed, lines_added=changed * 2, lines_deleted=0)

    def export_clean(self, path: Path, dest_path: Path) -> None:
        if dest_path.exists():
            shutil.rmtree(dest_path)
        dest_path.mkdir(parents=True, exist_ok=True)
        for rel, content in self._snapshot(path).items():
            target = dest_path / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)


class _FakeSmoke:
    def __init__(self, fn: Callable[[Path], SmokeResult] | None = None) -> None:
        self._fn = fn

    def check(self, workspace_path: Path, config: Any) -> SmokeResult:
        _ = config
        if self._fn is not None:
            return self._fn(workspace_path)
        ok = (workspace_path / "app" / "__init__.py").is_file()
        return SmokeResult(
            passed=ok,
            kind="ok" if ok else "boot_runtime",
            summary="" if ok else "missing app/__init__.py",
            wall_time_ms=1,
        )


class _FakeGate:
    def __init__(self, fn: Callable[[Path, str], GateResult] | None = None) -> None:
        self._fn = fn

    def evaluate(
        self,
        snapshot_path: Path,
        workspace_path: Path,
        task_id: str,
        config: Any,
    ) -> GateResult:
        _ = (snapshot_path, config)
        if self._fn is not None:
            return self._fn(workspace_path, task_id)
        init_file = workspace_path / "app" / "__init__.py"
        if not init_file.is_file():
            return GateResult(
                passed=False,
                active_total=1,
                active_passed=0,
                failures=(
                    Failure(
                        kind="boot_runtime",
                        task_id=task_id,
                        scenario="boot",
                        step_index=None,
                        expected="module app",
                        actual="missing",
                    ),
                ),
                passed_ids=(),
                failed_ids=(f"{task_id}:boot",),
                superseded_ids=(),
                wall_time_ms=1,
            )
        text = init_file.read_text(encoding="utf-8")
        marker = "adjust_qty" if task_id == "task_02" else "legacy_ping"
        passed = marker in text
        return GateResult(
            passed=passed,
            active_total=1,
            active_passed=1 if passed else 0,
            failures=(
                ()
                if passed
                else (
                    Failure(
                        kind="step_mismatch",
                        task_id=task_id,
                        scenario="contract",
                        step_index=0,
                        expected=marker,
                        actual="missing",
                    ),
                )
            ),
            passed_ids=(f"{task_id}:contract",) if passed else (),
            failed_ids=() if passed else (f"{task_id}:contract",),
            superseded_ids=(),
            wall_time_ms=1,
        )


class _FakeMetrics:
    def __init__(
        self,
        name: str,
        *,
        available: bool = True,
        raise_exc: bool = False,
    ) -> None:
        self._name = name
        self._available = available
        self._raise_exc = raise_exc

    def collect(self, workspace_path: Path, base_commit: str | None, config: Any) -> MetricsResult:
        _ = (workspace_path, base_commit, config)
        if self._raise_exc:
            msg = f"{self._name} boom"
            raise RuntimeError(msg)
        return MetricsResult(
            collector=self._name,
            available=self._available,
            values={"files": 1} if self._available else {},
            error=None if self._available else "unavailable",
        )


def _make_registry(
    script_path: Path,
    workspace: _FakeWorkspace | None = None,
    *,
    smoke_fn: Callable[[Path], SmokeResult] | None = None,
    gate_fn: Callable[[Path, str], GateResult] | None = None,
    ast_available: bool = True,
    ast_raise: bool = False,
) -> AdapterRegistry:
    ws = workspace or _FakeWorkspace()
    reg = AdapterRegistry()
    reg.register_workspace("local_git", lambda: ws)
    reg.register_agent(
        "stub",
        lambda _treatment, _key: StubAgent(script_path),
    )
    reg.register_smoke_check("python_callable", lambda _cfg: _FakeSmoke(smoke_fn))
    reg.register_gate("python_subprocess", lambda _cfg: _FakeGate(gate_fn))
    reg.register_metrics("baseline_git", lambda _cfg: _FakeMetrics("baseline_git"))
    reg.register_metrics(
        "python_ast",
        lambda _cfg: _FakeMetrics("python_ast", available=ast_available, raise_exc=ast_raise),
    )
    return reg


def _read_events(runs_root: Path, exp_id: str) -> list[Any]:
    log_path = runs_root / exp_id / "run-log.jsonl"
    return EventLogger(log_path, PathScrubber()).read_events()


def _write_script(tmp_path: Path, tasks: list[dict[str, Any]]) -> Path:
    path = tmp_path / "stub.json"
    path.write_text(json.dumps({"schema_version": "1", "tasks": tasks}), encoding="utf-8")
    return path


def _copy_example_suite(dest: Path) -> Path:
    shutil.copytree(EXAMPLE_DIR, dest)
    return dest


def test_derive_failure_class_precedence() -> None:
    assert derive_failure_class((), "task_02") is None
    assert (
        derive_failure_class(
            (
                Failure("step_mismatch", "task_01", "a", 0, "1", "2"),
                Failure("timeout", "task_02", "b", None, "fast", "slow"),
            ),
            "task_02",
        )
        == "timeout"
    )
    assert (
        derive_failure_class(
            (
                Failure("step_mismatch", "task_01", "a", 0, "1", "2"),
                Failure("boot_syntax", "task_02", "b", None, "ok", "err"),
            ),
            "task_02",
        )
        == "boot_syntax"
    )
    assert (
        derive_failure_class(
            (Failure("crash", "task_02", "b", None, "ok", "err"),),
            "task_02",
        )
        == "boot_runtime"
    )
    assert (
        derive_failure_class(
            (Failure("step_mismatch", "task_01", "a", 0, "1", "2"),),
            "task_02",
        )
        == "regression"
    )
    assert (
        derive_failure_class(
            (Failure("invariant", "task_02", "a", None, "[]", "[x]"),),
            "task_02",
        )
        == "semantic"
    )


def test_happy_path_minimal_v1_end_to_end(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    stream = io.StringIO()
    engine = ExperimentEngine(_make_registry(STUB_SCRIPT))
    summary = engine.run(
        RunConfig(
            runs_root=runs_root,
            experiment_id="happy-exp",
            arm="baseline",
            suite_dir=EXAMPLE_DIR,
            treatment_input=TreatmentInput(
                agent="stub",
                model=None,
                stub_script_sha256=compute_stub_script_sha256(STUB_SCRIPT),
            ),
            console_stream=stream,
        )
    )
    assert summary.outcome == RunOutcome.PASSED
    assert summary.tasks_passed == 2
    exported = runs_root / "happy-exp" / "code" / "baseline" / "run-01" / "app" / "__init__.py"
    assert exported.is_file()

    events = _read_events(runs_root, "happy-exp")
    finished = [e for e in events if isinstance(e, TaskFinishedEvent)]
    assert [e.task_id for e in finished] == ["task_01", "task_02"]
    assert all(e.passed for e in finished)


def test_no_silent_degradation_retries_infra_overflow_model_pricing_metrics(
    tmp_path: Path,
) -> None:
    # Covers rows 1-6 of observability.md#5.
    runs_root = tmp_path / "runs"
    script_infra = _write_script(
        tmp_path,
        [
            {
                "task_id": "task_01",
                "files": {"app/__init__.py": "legacy_ping"},
                "provider_retries": 2,
                "backoff_ms": 1200,
                "served_model": "alt-model",
                "infra_error_at": 1,
            }
        ],
    )
    stream = io.StringIO()
    engine = ExperimentEngine(_make_registry(script_infra))
    res = engine.run(
        RunConfig(
            runs_root=runs_root,
            experiment_id="infra-exp",
            arm="arm-a",
            suite_dir=EXAMPLE_DIR,
            treatment_input=TreatmentInput(agent="stub", model="req-model", pricing=None),
            console_stream=stream,
        )
    )
    out = stream.getvalue()
    assert res.outcome == RunOutcome.INFRA_ERROR
    assert "pricing unknown" in out
    assert "provider retried 2 time(s)" in out
    assert "served_model 'alt-model' differs from requested model 'req-model'" in out
    assert "infra_error (exit 7)" in out
    assert "Resume: agenttrial run --experiment-id infra-exp --arm arm-a" in out

    events = _read_events(runs_root, "infra-exp")
    it = next(e for e in events if isinstance(e, IterationFinishedEvent))
    assert it.gate_passed is None
    assert it.failure_class is None
    assert it.provider_retries == 2
    assert it.backoff_ms == 1200
    assert it.served_model == "alt-model"

    # Context overflow + unavailable/raising metrics collector.
    script_ovf = _write_script(
        tmp_path,
        [
            {
                "task_id": "task_01",
                "files": {},
                "stall": "context_overflow",
            }
        ],
    )
    ovf_stream = io.StringIO()
    ovf_engine = ExperimentEngine(_make_registry(script_ovf, ast_raise=True))
    ovf_res = ovf_engine.run(
        RunConfig(
            runs_root=runs_root,
            experiment_id="ovf-exp",
            arm="arm-a",
            suite_dir=EXAMPLE_DIR,
            treatment_input=TreatmentInput(agent="stub", model=None),
            console_stream=ovf_stream,
        )
    )
    ovf_out = ovf_stream.getvalue()
    assert ovf_res.outcome == RunOutcome.STALLED
    assert ovf_res.stop_reason == "context_overflow"
    assert "context_overflow (exit 6)" in ovf_out
    assert "metrics collector python_ast failed" in ovf_out
    tf = next(e for e in _read_events(runs_root, "ovf-exp") if isinstance(e, TaskFinishedEvent))
    assert tf.metrics["python_ast"].available is False


def test_no_silent_degradation_truncation_timeout_context_skip_and_dirty(tmp_path: Path) -> None:
    # Covers rows 7-10 of observability.md#5.
    suite_dir = _copy_example_suite(tmp_path / "dirty_suite")
    subprocess.run(["git", "init", str(suite_dir)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(suite_dir), "config", "user.name", "agenttrial"], check=True)
    subprocess.run(
        ["git", "-C", str(suite_dir), "config", "user.email", "agenttrial@local"],
        check=True,
    )
    subprocess.run(["git", "-C", str(suite_dir), "add", "."], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(suite_dir), "commit", "-m", "init"],
        check=True,
        capture_output=True,
    )
    (suite_dir / "dirty.txt").write_text("dirty\n", encoding="utf-8")

    ctx_dir = tmp_path / "ctx"
    (ctx_dir / ".hidden").mkdir(parents=True)
    (ctx_dir / ".hidden" / "skip.md").write_text("skip", encoding="utf-8")
    (ctx_dir / "rules.md").write_text("# Rules\n", encoding="utf-8")

    def _many_failures(_ws: Path, task_id: str) -> GateResult:
        failures = tuple(
            Failure(
                kind="timeout" if i == 0 else "step_mismatch",
                task_id=task_id,
                scenario=f"s{i:02d}",
                step_index=None if i == 0 else 0,
                expected="ok",
                actual="fail",
            )
            for i in range(20)
        )
        return GateResult(
            passed=False,
            active_total=20,
            active_passed=0,
            failures=failures,
            passed_ids=(),
            failed_ids=tuple(f"{task_id}:s{i:02d}" for i in range(20)),
            superseded_ids=(),
            wall_time_ms=10,
        )

    runs_root = tmp_path / "runs"
    stream = io.StringIO()
    engine = ExperimentEngine(_make_registry(STUB_SCRIPT, gate_fn=_many_failures))
    engine.run(
        RunConfig(
            runs_root=runs_root,
            experiment_id="deg-exp",
            arm="guided",
            suite_dir=suite_dir,
            limits=TaskLimits(
                max_iters=1,
                max_task_tokens=100000,
                auto_smoke_retries=0,
                step_cap=5,
            ),
            treatment_input=TreatmentInput(agent="stub", context_paths=(ctx_dir,)),
            console_stream=stream,
        )
    )
    out = stream.getvalue()
    assert "source suite git tree is dirty" in out
    assert "skipped --context entries: ctx/.hidden" in out
    assert "gate feedback truncated: showing 15 of 20 failures" in out
    assert "gate timeout failure(s)" in out

    treatment: TreatmentSpec = load_treatment(runs_root / "deg-exp", "guided", SchemaRegistry())
    assert [s.label for s in treatment.context_skipped] == ["ctx/.hidden"]
    it = next(
        e for e in _read_events(runs_root, "deg-exp") if isinstance(e, IterationFinishedEvent)
    )
    assert it.feedback_truncated is not None
    assert it.feedback_truncated.shown == 15
    assert it.feedback_truncated.total == 20
    assert it.smoke_kind == "skipped"


def test_no_silent_degradation_lock_held_and_runner_error(tmp_path: Path) -> None:
    # Covers rows 12-13 of observability.md#5.
    runs_root = tmp_path / "runs"
    engine = ExperimentEngine(_make_registry(STUB_SCRIPT))
    engine.run(
        RunConfig(
            runs_root=runs_root,
            experiment_id="lock-exp",
            arm="a",
            suite_dir=EXAMPLE_DIR,
            tasks_spec="task_01",
            treatment_input=TreatmentInput(agent="stub"),
        )
    )
    exp_dir = runs_root / "lock-exp"
    with RunLock(exp_dir, "a", "run-01") as held:
        held.write_state("agent_turn", task_id="task_02", attempt=1, iteration=1)
        with pytest.raises(LockHeldError, match="a/run-01"):
            engine.run(
                RunConfig(
                    runs_root=runs_root,
                    experiment_id="lock-exp",
                    arm="a",
                )
            )

    def _boom(_ws: Path, _task_id: str) -> GateResult:
        msg = f"kaboom at {tmp_path}/secret.py"
        raise RuntimeError(msg)

    err_stream = io.StringIO()
    err_engine = ExperimentEngine(_make_registry(STUB_SCRIPT, gate_fn=_boom))
    with pytest.raises(RuntimeError, match="kaboom"):
        err_engine.run(
            RunConfig(
                runs_root=runs_root,
                experiment_id="err-exp",
                arm="a",
                suite_dir=EXAMPLE_DIR,
                treatment_input=TreatmentInput(agent="stub"),
                console_stream=err_stream,
            )
        )
    log_text = (runs_root / "err-exp" / ".logs" / "a" / "run-01.log").read_text(encoding="utf-8")
    assert "Traceback" in log_text
    assert str(tmp_path) not in log_text
    notes = [e for e in _read_events(runs_root, "err-exp") if isinstance(e, ExperimentNoteEvent)]
    assert any(n.note_kind == "runner_error" for n in notes)


def test_delete_source_suite_and_context_then_resume_with_notes_and_frozen_guard(
    tmp_path: Path,
) -> None:
    # Covers row 11 of observability.md#5 + delete-suite + delete-context + frozen guard.
    suite_dir = _copy_example_suite(tmp_path / "live_suite")
    ctx_file = tmp_path / "AGENTS.md"
    ctx_file.write_text("# Live Context\n", encoding="utf-8")
    runs_root = tmp_path / "runs"

    # First run fails on task_01 because fail_iterations=5 with max_iters=1.
    script_fail = _write_script(
        tmp_path,
        [{"task_id": "task_01", "files": {"app/__init__.py": "legacy_ping"}, "fail_iterations": 5}],
    )
    ws = _FakeWorkspace()
    engine1 = ExperimentEngine(_make_registry(script_fail, ws))
    res1 = engine1.run(
        RunConfig(
            runs_root=runs_root,
            experiment_id="resume-exp",
            arm="guided",
            suite_dir=suite_dir,
            limits=TaskLimits(
                max_iters=1,
                max_task_tokens=100000,
                auto_smoke_retries=1,
                step_cap=5,
            ),
            treatment_input=TreatmentInput(agent="stub", context_paths=(ctx_file,)),
        )
    )
    assert res1.outcome == RunOutcome.STALLED

    # Delete BOTH the source suite and the live --context file.
    shutil.rmtree(suite_dir)
    ctx_file.unlink()

    # Supplying any treatment input on resume must be rejected outright.
    with pytest.raises(TreatmentFrozenError):
        engine1.run(
            RunConfig(
                runs_root=runs_root,
                experiment_id="resume-exp",
                arm="guided",
                treatment_input=TreatmentInput(agent="stub"),
            )
        )

    # Resume with updated limits & runner version -> succeeds from snapshot + frozen context.
    from agenttrial.contracts.defaults import get_package_version

    engine2 = ExperimentEngine(_make_registry(STUB_SCRIPT, ws))
    res2 = engine2.run(
        RunConfig(
            runs_root=runs_root,
            experiment_id="resume-exp",
            arm="guided",
            limits=TaskLimits(
                max_iters=3,
                max_task_tokens=200000,
                auto_smoke_retries=2,
                step_cap=5,
            ),
            runner_version=f"{get_package_version()}+next",
        )
    )
    assert res2.outcome == RunOutcome.PASSED
    assert res2.tasks_passed == 2

    notes = [e for e in _read_events(runs_root, "resume-exp") if isinstance(e, ExperimentNoteEvent)]
    kinds = {n.note_kind for n in notes}
    assert {"task_resumed", "limits_changed", "runner_changed"}.issubset(kinds)


def test_smoke_retries_and_step_cap_partial_pass(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    script = _write_script(
        tmp_path,
        [
            {
                "task_id": "task_01",
                "files": {"app/__init__.py": "legacy_ping"},
                "smoke_fail_turns": 1,
                "stall": "step_cap",
            }
        ],
    )
    engine = ExperimentEngine(_make_registry(script))
    res = engine.run(
        RunConfig(
            runs_root=runs_root,
            experiment_id="edge-exp",
            arm="a",
            suite_dir=EXAMPLE_DIR,
            tasks_spec="task_01",
            limits=TaskLimits(
                max_iters=1,
                max_task_tokens=100000,
                auto_smoke_retries=2,
                step_cap=5,
            ),
            treatment_input=TreatmentInput(agent="stub"),
        )
    )
    # Smoke fails with allow_retries=False on step_cap; gate still runs on partial work.
    assert res.outcome == RunOutcome.STALLED
    assert res.stop_reason == "step_cap"

    script_ok = _write_script(
        tmp_path,
        [
            {
                "task_id": "task_01",
                "files": {"app/__init__.py": "legacy_ping"},
                "smoke_fail_turns": 1,
            }
        ],
    )
    engine_ok = ExperimentEngine(_make_registry(script_ok))
    res_ok = engine_ok.run(
        RunConfig(
            runs_root=runs_root,
            experiment_id="smoke-retry-exp",
            arm="a",
            suite_dir=EXAMPLE_DIR,
            tasks_spec="task_01",
            limits=TaskLimits(
                max_iters=1,
                max_task_tokens=100000,
                auto_smoke_retries=2,
                step_cap=5,
            ),
            treatment_input=TreatmentInput(agent="stub"),
        )
    )
    assert res_ok.outcome == RunOutcome.PASSED
    it = next(
        e
        for e in _read_events(runs_root, "smoke-retry-exp")
        if isinstance(e, IterationFinishedEvent)
    )
    assert it.smoke_retries == 1
    assert it.smoke_passed_final is True


def test_fork_from_inherits_prefix_and_runs_remaining_tasks(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    ws = _FakeWorkspace()
    engine = ExperimentEngine(_make_registry(STUB_SCRIPT, ws))
    res_src = engine.run(
        RunConfig(
            runs_root=runs_root,
            experiment_id="fork-exp",
            arm="ctrl",
            suite_dir=EXAMPLE_DIR,
            tasks_spec="task_01",
            treatment_input=TreatmentInput(agent="stub"),
        )
    )
    assert res_src.outcome == RunOutcome.PASSED

    res_fork = engine.run(
        RunConfig(
            runs_root=runs_root,
            experiment_id="fork-exp",
            arm="branch",
            fork_from="ctrl:run-01@task_01",
            treatment_input=TreatmentInput(agent="stub"),
        )
    )
    assert res_fork.outcome == RunOutcome.PASSED
    assert res_fork.tasks_passed == 2

    events = _read_events(runs_root, "fork-exp")
    branch_finished = [
        e for e in events if isinstance(e, TaskFinishedEvent) and e.arm == "branch"
    ]
    assert [e.task_id for e in branch_finished] == ["task_02"]
    notes = [
        e for e in events if isinstance(e, ExperimentNoteEvent) and e.note_kind == "arm_forked"
    ]
    assert len(notes) == 1


def test_cross_experiment_fork_clones_snapshot_and_stays_standalone(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    engine = ExperimentEngine(_make_registry(STUB_SCRIPT))
    res_src = engine.run(
        RunConfig(
            runs_root=runs_root,
            experiment_id="base-exp",
            arm="ctrl",
            suite_dir=EXAMPLE_DIR,
            tasks_spec="task_01",
            treatment_input=TreatmentInput(agent="stub"),
        )
    )
    assert res_src.outcome == RunOutcome.PASSED

    # Cross-experiment fork creates follow-exp without --suite by cloning source snapshot.
    res_fork = engine.run(
        RunConfig(
            runs_root=runs_root,
            experiment_id="follow-exp",
            arm="branch-a",
            fork_from="base-exp/ctrl:run-01@task_01",
            treatment_input=TreatmentInput(agent="stub"),
        )
    )
    assert res_fork.outcome == RunOutcome.PASSED
    assert res_fork.tasks_passed == 2

    # Second cross-experiment arm into existing follow-exp verifies matching suite SHA.
    res_fork_b = engine.run(
        RunConfig(
            runs_root=runs_root,
            experiment_id="follow-exp",
            arm="branch-b",
            fork_from="base-exp/ctrl:run-01@task_01",
            treatment_input=TreatmentInput(agent="stub"),
        )
    )
    assert res_fork_b.outcome == RunOutcome.PASSED

    src_prov = json.loads(
        (runs_root / "base-exp" / "snapshot" / "provenance.json").read_text(encoding="utf-8")
    )
    dst_prov = json.loads(
        (runs_root / "follow-exp" / "snapshot" / "provenance.json").read_text(encoding="utf-8")
    )
    assert dst_prov["experiment_id"] == "follow-exp"
    assert dst_prov["suite"]["sha256"] == src_prov["suite"]["sha256"]

    treatment_raw = json.loads(
        (runs_root / "follow-exp" / "treatments" / "branch-a" / "treatment.json").read_text(
            encoding="utf-8"
        )
    )
    assert treatment_raw["schema_version"] == "4"
    assert treatment_raw["forked_from"]["experiment_id"] == "base-exp"
    assert treatment_raw["forked_from"]["arm"] == "ctrl"
    assert treatment_raw["forked_from"]["inherited_task_ids"] == ["task_01"]

    events = _read_events(runs_root, "follow-exp")
    branch_finished = [
        e for e in events if isinstance(e, TaskFinishedEvent) and e.arm == "branch-a"
    ]
    assert [e.task_id for e in branch_finished] == ["task_02"]
    notes = [
        e for e in events if isinstance(e, ExperimentNoteEvent) and e.note_kind == "arm_forked"
    ]
    assert notes[0].details["source_experiment_id"] == "base-exp"
    assert "base-exp/ctrl" in notes[0].message

    # Missing source experiment rolls back newly created target dir cleanly.
    with pytest.raises(ForkError, match="does not exist"):
        engine.run(
            RunConfig(
                runs_root=runs_root,
                experiment_id="bad-exp",
                arm="a",
                fork_from="missing-exp/ctrl:run-01@task_01",
                treatment_input=TreatmentInput(agent="stub"),
            )
        )
    assert not (runs_root / "bad-exp").exists()

    # Missing source workspace fails cleanly and rolls back target dir.
    shutil.rmtree(runs_root / "base-exp" / ".workspaces")
    with pytest.raises(ForkError, match="restore its git bundle"):
        engine.run(
            RunConfig(
                runs_root=runs_root,
                experiment_id="no-ws-exp",
                arm="a",
                fork_from="base-exp/ctrl:run-01@task_01",
                treatment_input=TreatmentInput(agent="stub"),
            )
        )
    assert not (runs_root / "no-ws-exp").exists()


def test_heartbeat_logs_debug_with_full_context(tmp_path: Path) -> None:
    class _SlowStubAgent:
        def __init__(self, script_path: Path) -> None:
            self._inner = StubAgent(script_path)

        def run_turn(self, request: Any) -> Any:
            time.sleep(0.09)
            return self._inner.run_turn(request)

    runs_root = tmp_path / "runs"
    reg = _make_registry(STUB_SCRIPT)
    reg.register_agent("stub", lambda _treatment, _key: _SlowStubAgent(STUB_SCRIPT))
    console = io.StringIO()
    engine = ExperimentEngine(reg)
    res = engine.run(
        RunConfig(
            runs_root=runs_root,
            experiment_id="hb-exp",
            arm="a",
            suite_dir=EXAMPLE_DIR,
            tasks_spec="task_01",
            treatment_input=TreatmentInput(agent="stub"),
            heartbeat_seconds=0.02,
            console_stream=console,
        )
    )
    assert res.outcome == RunOutcome.PASSED
    assert "agent turn " not in console.getvalue()

    op_log = (runs_root / "hb-exp" / ".logs" / "a" / "run-01.log").read_text(encoding="utf-8")
    hb_lines = [line for line in op_log.splitlines() if "agent turn " in line and "elapsed" in line]
    assert hb_lines, f"Expected DEBUG heartbeat in operator log, got:\n{op_log}"
    for line in hb_lines:
        assert " DEBUG " in line
        assert "hb-exp a/run-01 task_01 a1 i1" in line
        assert "- -/-" not in line


def test_engine_log_http_writes_context_for_every_task_and_scrubs_secrets(tmp_path: Path) -> None:
    import httpx

    from agenttrial.adapters import DirectApiAgent

    ctx_file = tmp_path / "roadmap.md"
    ctx_file.write_text("Planned phases overview.\n", encoding="utf-8")

    def _mock_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "mock-model",
                "choices": [{"message": {"role": "assistant", "content": "ok"}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
            headers={"x-request-id": "req-int-1"},
        )

    client = httpx.Client(transport=httpx.MockTransport(_mock_handler))
    runs_root = tmp_path / "runs"
    reg = _make_registry(STUB_SCRIPT)
    api_key = "super-secret-integration-key"
    reg.register_smoke_check(
        "python_callable",
        lambda _cfg: _FakeSmoke(lambda _ws: SmokeResult(True, "ok", "", 1)),
    )
    reg.register_gate(
        "python_subprocess",
        lambda _cfg: _FakeGate(
            lambda _ws, tid: GateResult(
                passed=True,
                active_total=1,
                active_passed=1,
                failures=(),
                passed_ids=(f"{tid}:ok",),
                failed_ids=(),
                superseded_ids=(),
                wall_time_ms=1,
            )
        ),
    )
    reg.register_agent(
        "direct_api",
        lambda treatment, key: DirectApiAgent(
            treatment,
            key,
            base_url="https://api.example.com/v1",
            http_client=client,
            sleep_fn=lambda _: None,
            log_http=True,
        ),
    )

    try:
        engine = ExperimentEngine(reg)
        res = engine.run(
            RunConfig(
                runs_root=runs_root,
                experiment_id="http-log-exp",
                arm="ctx-arm",
                suite_dir=EXAMPLE_DIR,
                treatment_input=TreatmentInput(
                    agent="direct_api",
                    model="mock-model",
                    base_url="https://api.example.com/v1",
                    base_url_label="api.example.com",
                    api_key_env="TEST_KEY",
                    context_paths=(ctx_file,),
                ),
                api_key=api_key,
                log_http=True,
                console_stream=io.StringIO(),
            )
        )
    finally:
        client.close()

    assert res.outcome == RunOutcome.PASSED
    assert res.tasks_passed == 2

    http_log_path = runs_root / "http-log-exp" / ".logs" / "ctx-arm" / "run-01.http.jsonl"
    assert http_log_path.is_file()
    raw = http_log_path.read_text(encoding="utf-8")
    assert api_key not in raw
    assert str(runs_root) not in raw

    entries = [json.loads(line) for line in raw.splitlines()]
    assert [e["task_id"] for e in entries] == ["task_01", "task_02"]
    for entry in entries:
        assert entry["status"] == 200
        assert entry["request_id"] == "req-int-1"
        assert "## Context: roadmap.md" in entry["request"]["messages"][0]["content"]
        assert "Planned phases overview." in entry["request"]["messages"][0]["content"]

    op_log = (runs_root / "http-log-exp" / ".logs" / "ctx-arm" / "run-01.log").read_text(
        encoding="utf-8"
    )
    assert "http wire logging enabled" in op_log
    assert "Planned phases overview." not in op_log
