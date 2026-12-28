"""Language-neutral ``command`` Gate: drive a program over stdin/stdout with scenario steps.

The suite names a program (``command``, optionally preceded by a ``build_command``). For every
active scenario the gate starts a fresh process, writes one JSON request per line to its stdin,
and reads one JSON response line from its stdout. Responses use the same envelope as the Python
gates (``{"ok": true, "data": ...}`` or ``{"ok": false, "error": {"code": ...}}``) and are
compared with the same rules, so one scenario file works for any language. The literal ``{out}``
in any argument is a temporary directory outside the workspace for build outputs.
"""

from __future__ import annotations

import json
import os
import re
import selectors
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from agenttrial.contracts.types import Failure, FailureKind, GateResult

COMMAND_GATE_CONFIG_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "additionalProperties": False,
    "required": ["type", "command", "scenarios_dir"],
    "properties": {
        "type": {"const": "command"},
        "command": {"type": "array", "minItems": 1, "items": {"type": "string", "minLength": 1}},
        "build_command": {
            "type": "array",
            "minItems": 1,
            "items": {"type": "string", "minLength": 1},
        },
        "scenarios_dir": {"type": "string", "minLength": 1},
        "timeout_seconds": {"type": "integer", "minimum": 1},
        "step_timeout_seconds": {"type": "integer", "minimum": 1},
        "env_passthrough": {"type": "array", "items": {"type": "string", "minLength": 1}},
    },
}

_NATURAL_CHUNK_RE = re.compile(r"(\d+)")
_MAX_FIELD_BYTES = 512
_DEFAULT_TIMEOUT_SECONDS = 120
_DEFAULT_STEP_TIMEOUT_SECONDS = 10
_BASE_ENV_NAMES = (
    "PATH",
    "HOME",
    "LANG",
    "TMPDIR",
    "JAVA_HOME",
    "GOPATH",
    "GOCACHE",
    "GOFLAGS",
    "GOTOOLCHAIN",
    "GRADLE_USER_HOME",
)


def _natural_sort_key(text: str) -> tuple[tuple[int, int | str], ...]:
    key: list[tuple[int, int | str]] = []
    for part in _NATURAL_CHUNK_RE.split(text):
        if part:
            key.append((0, int(part)) if part.isdigit() else (1, part))
    return tuple(key)


def _cap(text: str) -> str:
    encoded = text.encode("utf-8")
    if len(encoded) <= _MAX_FIELD_BYTES:
        return text
    return encoded[: _MAX_FIELD_BYTES - 3].decode("utf-8", errors="ignore") + "..."


def _allowlisted_env(extra: list[str]) -> dict[str, str]:
    return {name: os.environ[name] for name in (*_BASE_ENV_NAMES, *extra) if name in os.environ}


def _substitute(value: Any, idx: int) -> Any:
    if isinstance(value, str):
        return value.replace("{i}", str(idx))
    if isinstance(value, list):
        return [_substitute(item, idx) for item in value]
    if isinstance(value, dict):
        return {k: _substitute(v, idx) for k, v in value.items()}
    return value


def _equal_strict(actual: Any, expected: Any) -> bool:
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or set(actual) != set(expected):
            return False
        return all(_equal_strict(actual[k], expected[k]) for k in expected)
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            return False
        return all(_equal_strict(a, e) for a, e in zip(actual, expected, strict=True))
    return type(actual) is type(expected) and actual == expected


def _collect_active_scenarios(
    scenarios_dir: Path, current_task_id: str
) -> tuple[list[dict[str, Any]], list[str]]:
    if not scenarios_dir.is_dir():
        return [], []
    files = sorted(scenarios_dir.glob("*.json"), key=lambda p: _natural_sort_key(p.stem))
    cutoff = _natural_sort_key(current_task_id)
    entries: list[dict[str, Any]] = []
    superseded: set[str] = set()
    for file_path in files:
        if _natural_sort_key(file_path.stem) > cutoff:
            continue
        raw = json.loads(file_path.read_text(encoding="utf-8"))
        task_id = str(raw["task_id"])
        for sc in raw["scenarios"]:
            superseded.update(str(t) for t in sc.get("supersedes", []))
            entries.append(
                {
                    "id": f"{task_id}:{sc['name']}",
                    "task_id": task_id,
                    "name": str(sc["name"]),
                    "steps": list(sc["steps"]),
                    "max_duration_ms": sc.get("max_duration_ms"),
                }
            )
    active = [entry for entry in entries if entry["id"] not in superseded]
    return active, sorted(superseded, key=_natural_sort_key)


class _Session:
    """One running program instance speaking JSON lines."""

    def __init__(self, argv: list[str], cwd: Path, env: dict[str, str]) -> None:
        self._stderr = tempfile.TemporaryFile()
        self._proc = subprocess.Popen(
            argv,
            cwd=str(cwd),
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self._stderr,
        )
        self._buffer = b""
        assert self._proc.stdout is not None
        self._selector = selectors.DefaultSelector()
        self._selector.register(self._proc.stdout, selectors.EVENT_READ)

    def exchange(self, request: dict[str, Any], timeout: float) -> tuple[str, Any]:
        """Send one request; returns a ``(state, payload)`` pair.

        States: ``ok`` (parsed reply), ``bad_json``, ``timeout``, or ``exited`` (exit code).
        """
        assert self._proc.stdin is not None
        line = json.dumps(request, separators=(",", ":")) + "\n"
        try:
            self._proc.stdin.write(line.encode("utf-8"))
            self._proc.stdin.flush()
        except (BrokenPipeError, OSError):
            return "exited", self._proc.poll()
        deadline = time.monotonic() + timeout
        while b"\n" not in self._buffer:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not self._selector.select(remaining):
                return "timeout", None
            assert self._proc.stdout is not None
            chunk = os.read(self._proc.stdout.fileno(), 65536)
            if not chunk:
                return "exited", self._exit_code()
            self._buffer += chunk
        raw, _, self._buffer = self._buffer.partition(b"\n")
        try:
            return "ok", json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return "bad_json", raw.decode("utf-8", errors="replace")

    def _exit_code(self) -> int | None:
        try:
            return self._proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            return None

    def stderr_tail(self) -> str:
        self._stderr.seek(0)
        return self._stderr.read()[-300:].decode("utf-8", errors="replace").strip()

    def close(self) -> None:
        try:
            if self._proc.stdin is not None:
                self._proc.stdin.close()
        except OSError:
            pass
        try:
            self._proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._proc.wait()
        self._selector.close()
        if self._proc.stdout is not None:
            self._proc.stdout.close()
        self._stderr.close()


def _failure(
    kind: FailureKind, sc: dict[str, Any], step: int | None, expected: str, actual: str
) -> Failure:
    return Failure(
        kind=kind,
        task_id=str(sc["task_id"]),
        scenario=str(sc["name"]),
        step_index=step,
        expected=_cap(expected),
        actual=_cap(actual),
    )


def _expand_steps(sc: dict[str, Any]) -> list[dict[str, Any]]:
    expanded: list[dict[str, Any]] = []
    for raw in sc["steps"]:
        for i in range(int(raw.get("repeat", 1))):
            expanded.append(
                {
                    "request": _substitute(raw["request"], i),
                    "expect_ok": raw["expect_ok"],
                    "has_data": "expect_data" in raw,
                    "expect_data": _substitute(raw.get("expect_data"), i),
                    "expect_error_code": raw.get("expect_error_code"),
                    "strict_int_fields": raw.get("expect_strict_int_fields", []),
                }
            )
    return expanded


def _check_step(sc: dict[str, Any], idx: int, step: dict[str, Any], resp: Any) -> Failure | None:
    if not isinstance(resp, dict) or type(resp.get("ok")) is not bool:
        return _failure("bad_response", sc, idx, "object with strict bool 'ok'", repr(resp))
    ok = resp["ok"]
    err = resp.get("error")
    if not ok and not (isinstance(err, dict) and isinstance(err.get("code"), str) and err["code"]):
        return _failure(
            "bad_response", sc, idx, "error object with non-empty string code", repr(resp)
        )
    if ok != step["expect_ok"]:
        return _failure("step_mismatch", sc, idx, f"ok={step['expect_ok']}", repr(resp))
    if step["has_data"] and not _equal_strict(resp.get("data"), step["expect_data"]):
        expected = json.dumps(step["expect_data"], sort_keys=True)
        return _failure("step_mismatch", sc, idx, expected, repr(resp.get("data")))
    if step["expect_error_code"] is not None:
        code = err.get("code") if isinstance(err, dict) else None
        if code != step["expect_error_code"]:
            expected = f"error.code={step['expect_error_code']}"
            return _failure("step_mismatch", sc, idx, expected, f"error.code={code!r}")
    for name in step["strict_int_fields"]:
        data = resp.get("data")
        value = data.get(name) if isinstance(data, dict) else None
        if type(value) is not int:
            actual = f"{name}: {type(value).__name__}({value!r})"
            return _failure("step_mismatch", sc, idx, f"{name}: strict int", actual)
    return None


class CommandGate:
    """Cumulative black-box gate for any language that can read and write JSON lines."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self._defaults = dict(config) if config is not None else {}

    def evaluate(
        self,
        snapshot_path: Path,
        workspace_path: Path,
        task_id: str,
        config: Any,
    ) -> GateResult:
        merged = {**self._defaults, **(dict(config) if isinstance(config, dict) else {})}
        active, superseded_ids = _collect_active_scenarios(
            snapshot_path / str(merged["scenarios_dir"]), task_id
        )
        start_ns = time.monotonic_ns()

        def result(
            failures: list[Failure], passed_ids: list[str], failed_ids: list[str]
        ) -> GateResult:
            return GateResult(
                passed=bool(active) and not failures,
                active_total=len(active),
                active_passed=len(passed_ids),
                failures=tuple(failures),
                passed_ids=tuple(passed_ids),
                failed_ids=tuple(failed_ids),
                superseded_ids=tuple(superseded_ids),
                wall_time_ms=int((time.monotonic_ns() - start_ns) / 1_000_000),
            )

        if not active:
            return result([], [], [])
        timeout = int(merged.get("timeout_seconds", _DEFAULT_TIMEOUT_SECONDS))
        step_timeout = float(merged.get("step_timeout_seconds", _DEFAULT_STEP_TIMEOUT_SECONDS))
        env = _allowlisted_env([str(n) for n in merged.get("env_passthrough", [])])
        workspace = workspace_path.resolve()
        with tempfile.TemporaryDirectory(prefix="agenttrial-gate-") as out_dir:

            def expand(argv: list[str]) -> list[str]:
                return [arg.replace("{out}", out_dir) for arg in argv]

            build = merged.get("build_command")
            if build is not None:
                boot = self._build(expand([str(a) for a in build]), workspace, env, timeout)
                if boot is not None:
                    kind, text = boot
                    failures = [_failure(kind, sc, None, "program builds", text) for sc in active]
                    return result(failures, [], [str(sc["id"]) for sc in active])
            argv = expand([str(a) for a in merged["command"]])
            deadline = time.monotonic() + timeout
            failures: list[Failure] = []
            passed_ids: list[str] = []
            failed_ids: list[str] = []
            for sc in active:
                found = self._run_scenario(sc, argv, workspace, env, step_timeout, deadline)
                if found is None:
                    passed_ids.append(str(sc["id"]))
                else:
                    failures.append(found)
                    failed_ids.append(str(sc["id"]))
        return result(failures, passed_ids, failed_ids)

    @staticmethod
    def _build(
        argv: list[str], workspace: Path, env: dict[str, str], timeout: int
    ) -> tuple[FailureKind, str] | None:
        try:
            proc = subprocess.run(
                argv,
                cwd=str(workspace),
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return "timeout", f"build exceeded {timeout}s"
        except OSError as exc:
            return "boot_runtime", f"cannot start build command: {exc}"
        if proc.returncode == 0:
            return None
        text = ((proc.stderr or "") + (proc.stdout or "")).replace(str(workspace), ".")
        return "boot_syntax", f"build failed (exit {proc.returncode}): {text.strip()[-300:]}"

    @staticmethod
    def _run_scenario(
        sc: dict[str, Any],
        argv: list[str],
        workspace: Path,
        env: dict[str, str],
        step_timeout: float,
        deadline: float,
    ) -> Failure | None:
        if time.monotonic() >= deadline:
            return _failure(
                "timeout", sc, None, "gate finishes in time", "gate time budget used up"
            )
        try:
            session = _Session(argv, workspace, env)
        except OSError as exc:
            return _failure("boot_runtime", sc, None, "program starts", f"cannot start: {exc}")
        start_ns = time.monotonic_ns()
        try:
            for idx, step in enumerate(_expand_steps(sc)):
                state, payload = session.exchange(step["request"], step_timeout)
                if state == "timeout":
                    return _failure(
                        "timeout", sc, idx, f"reply within {step_timeout:g}s", "no reply"
                    )
                if state == "exited":
                    tail = session.stderr_tail()
                    actual = f"program exited (code {payload}) before replying: {tail}"
                    return _failure("boot_runtime", sc, idx, "one JSON reply per request", actual)
                if state == "bad_json":
                    return _failure(
                        "bad_response", sc, idx, "one JSON object per line", str(payload)
                    )
                found = _check_step(sc, idx, step, payload)
                if found is not None:
                    return found
        finally:
            session.close()
        elapsed_ms = int((time.monotonic_ns() - start_ns) / 1_000_000)
        budget = sc.get("max_duration_ms")
        if budget is not None and elapsed_ms > int(budget):
            return _failure("perf_budget", sc, None, f"<= {int(budget)}ms", f"{elapsed_ms}ms")
        return None
