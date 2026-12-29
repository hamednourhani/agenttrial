"""The host environment: runs a command on this machine. It cannot enforce any scope."""

from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from agenttrial.flow.environment import Capabilities, Outcome, PrepareStep, StageCall
from agenttrial.flow.model import EnvDef, StageDef
from agenttrial.flow.process import check_process_run, parse_process_run, unset_names

_KEEP = ("PATH", "LANG", "LC_ALL", "TMPDIR")


class HostEnvironment:
    """Working folder is the workspace; the result and results folders come in as variables."""

    type_name = "host"

    def __init__(self, blueprint: Path | None = None) -> None:
        # the frozen copy of the blueprint, so a host stage can run its programs
        self.blueprint = blueprint

    def prepare(self, uses: Sequence[EnvDef], source: Path) -> list[PrepareStep]:
        return [
            PrepareStep(e.name, True, "runs directly on this machine; nothing to prepare")
            for e in uses
        ]

    def check_run(self, run: Mapping[str, Any]) -> list[str]:
        return check_process_run(run)

    def requirements(self, uses: Sequence[tuple[StageDef, EnvDef]]) -> list[str]:
        out = []
        for s, _ in uses:
            first = parse_process_run(s.run).command[0]
            if "/" not in first and shutil.which(first) is None:  # paths are the workspace's
                out.append(f"stage '{s.name}': command '{first}' was not found on this machine")
            out += [
                f"stage '{s.name}' takes {n} from the host, but it is not set"
                for n in unset_names(s.run)
            ]
        return out

    def describe(self, run: Mapping[str, Any]) -> tuple[str, list[str]]:
        names = parse_process_run(run).pass_env
        note = [
            "runs directly on this machine: its folder lists and network are NOT enforced, "
            "it can reach whatever this user can; use a container environment to enforce them"
        ]
        if names:
            note.append(f"receives {', '.join(names)} from the host environment")
        return (",".join(names) or "-"), note

    def capabilities(self) -> Capabilities:
        return Capabilities()

    def run(self, call: StageCall) -> Outcome:
        run = parse_process_run(call.run)
        env = {k: os.environ[k] for k in _KEEP if k in os.environ}
        env.update(run.env)
        env.update({n: os.environ[n] for n in run.pass_env if n in os.environ})
        env.update(call.facts)
        if self.blueprint is not None:
            env["AGENTTRIAL_BLUEPRINT"] = str(self.blueprint)
        env["AGENTTRIAL_WORKSPACE"] = str(call.workspace)
        env["AGENTTRIAL_RESULT_DIR"] = str(call.result_dir)
        for stage, path in call.results.items():
            env["AGENTTRIAL_RESULTS_" + stage.upper().replace("-", "_")] = str(path)
        try:
            done = subprocess.run(
                list(run.command),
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
