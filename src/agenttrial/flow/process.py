"""The `run` block of a process-style environment: a command, fixed variables, host secrets.

The runner never imports this. The host environment and the container environment use it to
check and read the `run` block of a stage, which is theirs to define (ADR-0023).
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from agenttrial.flow.paths import ENV_NAME_RE


@dataclass(frozen=True)
class ProcessRun:
    command: tuple[str, ...]
    env: dict[str, str]
    pass_env: tuple[str, ...]


def check_process_run(run: Mapping[str, Any], extra: Sequence[str] = ()) -> list[str]:
    """Problems with a `run` block (empty when fine). `extra` names keys the caller also takes."""
    out = [
        f"run: unknown key '{k}'" for k in run if k not in ("command", "env", "pass_env", *extra)
    ]
    cmd = run.get("command")
    if not isinstance(cmd, list) or not cmd or not all(isinstance(x, str) for x in cmd):
        out.append("run.command: must be a non-empty list of text arguments (never a shell string)")
    env = run.get("env", {})
    if not isinstance(env, dict):
        out.append("run.env: must be a mapping")
    else:
        out += [
            f"run.env: '{k}' must be an UPPER_CASE name with a text value"
            for k, v in env.items()
            if not ENV_NAME_RE.match(str(k)) or not isinstance(v, str)
        ]
    names = run.get("pass_env", [])
    if not isinstance(names, list) or not all(
        isinstance(n, str) and ENV_NAME_RE.match(n) for n in names
    ):
        out.append("run.pass_env: must be a list of UPPER_CASE variable names")
    return out


def parse_process_run(run: Mapping[str, Any]) -> ProcessRun:
    return ProcessRun(
        tuple(run["command"]), dict(run.get("env", {})), tuple(run.get("pass_env", ()))
    )


NOT_SET = "from the host, but it is not set"


def unset_message(stage: str, name: str) -> str:
    """The one wording for "a stage takes this variable from the shell and it is not set"."""
    return f"stage '{stage}' takes {name} {NOT_SET}"


def unset_names(run: Mapping[str, Any]) -> list[str]:
    """Names the stage takes from the shell that are not set there."""
    return [n for n in run.get("pass_env", ()) if n not in os.environ]
