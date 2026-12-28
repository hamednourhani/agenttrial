"""Language-neutral ``command`` SmokeCheck: run a build command, pass when it exits 0.

The command is a list (no shell unless the suite author writes ``["sh", "-c", ...]``). The
literal ``{out}`` in any argument is replaced with a fresh temporary directory outside the
workspace, so build outputs never enter the agent's workspace, its diff stats, or its export.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from agenttrial.contracts.types import SmokeResult

COMMAND_SMOKE_CONFIG_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "additionalProperties": False,
    "required": ["type", "command"],
    "properties": {
        "type": {"const": "command"},
        "command": {"type": "array", "minItems": 1, "items": {"type": "string", "minLength": 1}},
        "timeout_seconds": {"type": "integer", "minimum": 1},
        "env_passthrough": {"type": "array", "items": {"type": "string", "minLength": 1}},
    },
}

_MAX_SUMMARY_BYTES = 512
_DEFAULT_TIMEOUT_SECONDS = 120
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


def _allowlisted_env(extra: list[str]) -> dict[str, str]:
    """Only toolchain variables reach the build; provider keys are never passed."""
    return {name: os.environ[name] for name in (*_BASE_ENV_NAMES, *extra) if name in os.environ}


def _tail(text: str, workspace: Path) -> str:
    cleaned = text.replace(str(workspace.resolve()), ".").strip()
    encoded = cleaned.encode("utf-8")
    if len(encoded) <= _MAX_SUMMARY_BYTES:
        return cleaned
    return "..." + encoded[-(_MAX_SUMMARY_BYTES - 3) :].decode("utf-8", errors="ignore")


class CommandSmokeCheck:
    """Run the configured build command in the workspace after each agent turn."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self._defaults = dict(config) if config is not None else {}

    def check(self, workspace_path: Path, config: Any) -> SmokeResult:
        merged = {**self._defaults, **(dict(config) if isinstance(config, dict) else {})}
        command = [str(arg) for arg in merged["command"]]
        timeout = int(merged.get("timeout_seconds", _DEFAULT_TIMEOUT_SECONDS))
        extra_env = [str(name) for name in merged.get("env_passthrough", [])]
        start_ns = time.monotonic_ns()

        def elapsed_ms() -> int:
            return int((time.monotonic_ns() - start_ns) / 1_000_000)

        with tempfile.TemporaryDirectory(prefix="agenttrial-build-") as out_dir:
            argv = [arg.replace("{out}", out_dir) for arg in command]
            try:
                proc = subprocess.run(
                    argv,
                    cwd=str(workspace_path.resolve()),
                    env=_allowlisted_env(extra_env),
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                return SmokeResult(False, "timeout", f"build exceeded {timeout}s", elapsed_ms())
            except OSError as exc:
                summary = _tail(f"cannot start build command: {exc}", workspace_path)
                return SmokeResult(False, "boot_runtime", summary, elapsed_ms())
        if proc.returncode == 0:
            return SmokeResult(True, "ok", "", elapsed_ms())
        output = (proc.stderr or "") + (proc.stdout or "")
        summary = _tail(f"build failed (exit {proc.returncode}): {output}", workspace_path)
        return SmokeResult(False, "boot_syntax", summary, elapsed_ms())
