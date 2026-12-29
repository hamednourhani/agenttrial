"""The host environment: runs a command on this machine. It cannot enforce any scope."""

from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Sequence

from agenttrial.flow.environment import Capabilities, Outcome, StageCall
from agenttrial.flow.model import EnvDef, StageDef

_KEEP = ("PATH", "LANG", "LC_ALL", "TMPDIR")


class HostEnvironment:
    """Working folder is the workspace; the result and results folders come in as variables."""

    type_name = "host"

    def requirements(self, uses: Sequence[tuple[StageDef, EnvDef]]) -> list[str]:
        out = []
        for s, _ in uses:
            first = s.command[0]
            if "/" not in first and shutil.which(first) is None:  # paths are the workspace's
                out.append(
                    f"stage '{s.name}': command '{s.command[0]}' was not found on this machine"
                )
        return out

    def capabilities(self) -> Capabilities:
        return Capabilities()

    def run(self, call: StageCall) -> Outcome:
        env = {k: os.environ[k] for k in _KEEP if k in os.environ}
        env.update(call.env)
        env["AGENTTRIAL_WORKSPACE"] = str(call.workspace)
        env["AGENTTRIAL_RESULT_DIR"] = str(call.result_dir)
        for stage, path in call.results.items():
            env["AGENTTRIAL_RESULTS_" + stage.upper().replace("-", "_")] = str(path)
        try:
            done = subprocess.run(
                list(call.command),
                cwd=call.workspace,
                env=env,
                capture_output=True,
                text=True,
                timeout=call.timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            return Outcome("timeout", None, _text(exc.stdout) + _text(exc.stderr))
        except OSError as exc:
            return Outcome("crashed", None, f"could not start: {exc}")
        return Outcome("exited", done.returncode, done.stdout + done.stderr)


def _text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    return value if isinstance(value, str) else value.decode("utf-8", "replace")
