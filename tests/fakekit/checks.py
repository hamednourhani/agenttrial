"""Fakes for the ``SmokeCheck``, ``Gate`` and ``Metrics`` protocols (tuned to ``minimal-v1``)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from agenttrial.contracts import Failure, GateResult, MetricsResult, SmokeResult

_PACKAGE_FILE = ("app", "__init__.py")
_TASK_MARKERS = {"task_01": "legacy_ping", "task_02": "adjust_qty"}


class FakeSmoke:
    """Passes when ``app/__init__.py`` exists, unless a custom function is given."""

    def __init__(self, fn: Callable[[Path], SmokeResult] | None = None) -> None:
        self._fn = fn

    def check(self, workspace_path: Path, config: Any) -> SmokeResult:
        _ = config
        if self._fn is not None:
            return self._fn(workspace_path)
        ok = workspace_path.joinpath(*_PACKAGE_FILE).is_file()
        return SmokeResult(
            passed=ok,
            kind="ok" if ok else "boot_runtime",
            summary="" if ok else "missing app/__init__.py",
            wall_time_ms=1,
        )


def failure(
    kind: Any,
    task_id: str,
    scenario: str,
    expected: str,
    step: int | None,
    *,
    actual: str = "missing",
) -> Failure:
    """Build a gate ``Failure`` record (``step`` is the 0-based step, ``None`` for non-step)."""
    return Failure(
        kind=kind,
        task_id=task_id,
        scenario=scenario,
        step_index=step,
        expected=expected,
        actual=actual,
    )


class FakeGate:
    """Passes a task when its marker text appears in ``app/__init__.py``.

    A custom function ``(workspace_path, task_id) -> GateResult`` overrides the default rule.
    """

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
        init_file = workspace_path.joinpath(*_PACKAGE_FILE)
        if not init_file.is_file():
            return gate_result(
                task_id, "boot", (failure("boot_runtime", task_id, "boot", "module app", None),)
            )
        marker = _TASK_MARKERS.get(task_id, "legacy_ping")
        if marker in init_file.read_text(encoding="utf-8"):
            return gate_result(task_id, "contract", ())
        return gate_result(
            task_id,
            "contract",
            (failure("step_mismatch", task_id, "contract", marker, 0),),
        )


def gate_result(task_id: str, scenario: str, failures: tuple[Failure, ...]) -> GateResult:
    """A one-scenario ``GateResult``: passes exactly when there are no failures."""
    passed = not failures
    scenario_id = f"{task_id}:{scenario}"
    return GateResult(
        passed=passed,
        active_total=1,
        active_passed=1 if passed else 0,
        failures=failures,
        passed_ids=(scenario_id,) if passed else (),
        failed_ids=() if passed else (scenario_id,),
        superseded_ids=(),
        wall_time_ms=1,
    )


class FakeMetrics:
    """Reports ``available`` unless the workspace is missing; can be told to be unavailable
    or to raise, to exercise the engine's handling of misbehaving collectors."""

    def __init__(
        self,
        name: str = "fake",
        *,
        available: bool = True,
        raise_exc: bool = False,
    ) -> None:
        self._name = name
        self._available = available
        self._raise_exc = raise_exc

    def collect(self, workspace_path: Path, base_commit: str | None, config: Any) -> MetricsResult:
        _ = (base_commit, config)
        if self._raise_exc:
            msg = f"{self._name} boom"
            raise RuntimeError(msg)
        available = self._available and workspace_path.is_dir()
        return MetricsResult(
            collector=self._name,
            available=available,
            values={"files": 1} if available else {},
            error=None if available else "unavailable",
        )
