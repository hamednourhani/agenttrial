"""The container environment: one container per stage attempt, only the listed folders mounted.

It lives in flowio, not in the core, because it names a container engine (INV-03).
Capabilities: it enforces read and write. `network` and `limits` are its own `run` keys.
What is mounted is decided by the runner from the flow's lists, never by the environment file
(ADR-0015, ADR-0017).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import uuid
from collections.abc import Mapping, Sequence
from typing import Any

from agenttrial.flow.environment import Capabilities, Outcome, StageCall
from agenttrial.flow.model import EnvDef, StageDef
from agenttrial.flow.paths import covers, norm
from agenttrial.flow.process import (
    check_process_run,
    parse_process_run,
    secret_values,
    unset_names,
)

_KNOWN = ("image", "engine", "env", "engine_args", "limits", "build", "how_to_get", "tmp_exec")
# Options that would widen what a stage may touch. The flow lists access; the environment cannot.
_FORBIDDEN_ARGS = (
    "-v",
    "--volume",
    "--mount",
    "--privileged",
    "--network",
    "--net",
    "--cap-add",
    "--device",
    "--pid",
    "--ipc",
    "--user",
    "-u",
    "--security-opt",
    "--userns",
)


def _engine(spec: dict[str, Any]) -> str:
    return str(spec.get("engine", "docker"))


def mount_modes(call: StageCall) -> dict[str, str]:
    """Workspace path -> 'ro' or 'rw'. A path that is written is writable, even if also read."""
    modes = {norm(p): "ro" for p in call.read}
    for p in call.write:
        modes[norm(p)] = "rw"
    keep = {}
    for path, mode in modes.items():
        inside_rw = any(q != path and modes[q] == "rw" and covers(q, path) for q in modes)
        if not (mode == "ro" and inside_rw):
            keep[path] = mode
    return dict(sorted(keep.items()))


def build_command(call: StageCall, name: str, uid: int, gid: int) -> list[str]:
    spec: dict[str, Any] = dict(call.settings)
    run = parse_process_run(call.run)
    network = str(call.run.get("network") or "none")
    cmd = [
        _engine(spec),
        "run",
        "--rm",
        "--name",
        name,
        "--network",
        network,
        "--user",
        f"{uid}:{gid}",
        "--workdir",
        "/workspace",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--read-only",
        "--tmpfs",
        "/tmp:exec" if spec.get("tmp_exec") is True else "/tmp",
        "-e",
        "HOME=/tmp",
    ]
    limits = {**spec.get("limits", {}), **dict(call.run.get("limits", {}))}
    if "cpus" in limits:
        cmd += ["--cpus", str(limits["cpus"])]
    if "memory" in limits:
        cmd += ["--memory", str(limits["memory"])]
    for rel, mode in mount_modes(call).items():
        cmd += ["-v", f"{(call.workspace / rel).resolve()}:/workspace/{rel}:{mode}"]
    cmd += ["-v", f"{call.result_dir.resolve()}:/result"]
    for stage, folder in sorted(call.results.items()):
        cmd += ["-v", f"{folder.resolve()}:/results/{stage}:ro"]
    env = {**{str(k): str(v) for k, v in spec.get("env", {}).items()}, **run.env, **call.facts}
    for key, value in sorted(env.items()):
        cmd += ["-e", f"{key}={value}"]
    for key in run.pass_env:  # by name only: the value never appears on a command line
        cmd += ["-e", key]
    cmd += [str(a) for a in spec.get("engine_args", [])]
    return [*cmd, str(spec["image"]), *run.command]


class ContainerEnvironment:
    type_name = "container"

    def check_run(self, run: Mapping[str, Any]) -> list[str]:
        out = check_process_run(run, ("network", "limits"))
        if "network" in run and not isinstance(run["network"], str):
            out.append("run.network: must be text")
        if "limits" in run and (
            not isinstance(run["limits"], dict) or set(run["limits"]) - {"cpus", "memory"}
        ):
            out.append("run.limits: may only hold cpus and memory")
        return out

    def secrets(self, run: Mapping[str, Any], host: Mapping[str, str]) -> dict[str, str]:
        return secret_values(run, host)

    def describe(self, run: Mapping[str, Any]) -> tuple[str, list[str]]:
        network = str(run.get("network") or "none")
        names = parse_process_run(run).pass_env
        notes = [f"network is '{network}'"] if network != "none" else []
        if names:
            notes.append(f"receives {', '.join(names)} from the host environment")
        return (f"net:{network}  " + (",".join(names) or "-")), notes

    def requirements(
        self, uses: Sequence[tuple[StageDef, EnvDef]], host: Mapping[str, str]
    ) -> list[str]:
        problems: list[str] = []
        for stage, _ in uses:
            problems += [
                f"stage '{stage.name}' takes {n} from the host, but it is not set"
                for n in unset_names(stage.run, host)
            ]
        checked_engines: dict[str, bool] = {}
        seen: set[str] = set()
        for stage, env in uses:
            if env.name in seen:
                continue
            seen.add(env.name)
            spec = {"type": "container", **env.spec}
            problems += [
                f"environment '{env.name}': unknown setting '{k}'"
                for k in env.spec
                if k not in _KNOWN
            ]
            if "image" not in spec:
                problems.append(f"environment '{env.name}': 'image' is required")
                continue
            problems += [
                f"environment '{env.name}': engine_args may not use '{a}' (the flow sets access)"
                for a in map(str, spec.get("engine_args", []))
                if a.split("=")[0] in _FORBIDDEN_ARGS
            ]
            if "build" in spec:
                problems.append(
                    f"environment '{env.name}': building from the suite is not supported yet; "
                    "build the image first"
                )
            engine = _engine(spec)
            if engine not in checked_engines:
                checked_engines[engine] = self._engine_ready(engine, problems)
            if checked_engines[engine] and not self._has_image(engine, str(spec["image"])):
                how = spec.get("how_to_get") or "build or pull it before the run"
                problems.append(
                    f"environment '{env.name}': image '{spec['image']}' is not available locally "
                    f"(stage '{stage.name}'). To get it: {how}"
                )
        return problems

    @staticmethod
    def _engine_ready(engine: str, problems: list[str]) -> bool:
        if shutil.which(engine) is None:
            problems.append(f"the container engine '{engine}' was not found on this machine")
            return False
        done = subprocess.run([engine, "info"], capture_output=True, text=True, check=False)
        if done.returncode != 0:
            problems.append(f"the container engine '{engine}' is not running or not reachable")
            return False
        return True

    @staticmethod
    def _has_image(engine: str, image: str) -> bool:
        done = subprocess.run([engine, "image", "inspect", image], capture_output=True, check=False)
        return done.returncode == 0

    def capabilities(self) -> Capabilities:
        return Capabilities(frozenset({"read", "write"}))

    def run(self, call: StageCall) -> Outcome:
        name = f"agenttrial-{uuid.uuid4().hex[:12]}"
        spec = dict(call.settings)
        limits: Any = spec.get("limits", {})
        limit = call.timeout_seconds or limits.get("timeout_seconds")
        cmd = build_command(call, name, os.getuid(), os.getgid())
        env = {
            k: v
            for k, v in os.environ.items()
            if k in ("PATH", "HOME", "DOCKER_HOST", "DOCKER_CONFIG")
        }
        env.update(secret_values(call.run, call.host))
        try:
            done = subprocess.run(
                cmd, capture_output=True, text=True, env=env, timeout=limit, check=False
            )
        except subprocess.TimeoutExpired as exc:
            subprocess.run([_engine(spec), "rm", "-f", name], capture_output=True, check=False)
            return Outcome("timeout", None, _text(exc.stdout) + _text(exc.stderr))
        except OSError as exc:
            return Outcome("crashed", None, f"could not start the engine: {exc}")
        return Outcome("exited", done.returncode, done.stdout + done.stderr)


def _text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    return value if isinstance(value, str) else value.decode("utf-8", "replace")


__all__ = ["ContainerEnvironment", "build_command", "mount_modes"]
