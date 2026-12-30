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
from pathlib import Path
from typing import Any

from agenttrial.flow.environment import Capabilities, Outcome, PrepareStep, StageCall
from agenttrial.flow.model import EnvDef, StageDef
from agenttrial.flow.paths import covers, norm
from agenttrial.flow.process import (
    check_process_run,
    parse_process_run,
    unset_message,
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


def _check_build(env_name: str, spec: dict[str, Any]) -> list[str]:
    """Problems with an environment's `build` setting (a Dockerfile inside the blueprint)."""
    build = spec.get("build")
    if build is None:
        return []
    where = f"environment '{env_name}': build"
    if not isinstance(build, dict) or not isinstance(build.get("dockerfile"), str):
        return [f"{where} must be a mapping with a 'dockerfile' path inside the blueprint"]
    problems = [
        f"{where}: unknown setting '{k}'" for k in build if k not in ("dockerfile", "network")
    ]
    if build["dockerfile"].startswith("/") or ".." in Path(build["dockerfile"]).parts:
        problems.append(f"{where}.dockerfile must be a path inside the blueprint")
    return problems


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


def _bind(source: Path, target: str, readonly: bool) -> list[str]:
    """One mount in the engine's key=value form, which keeps a `:` in a folder path intact.

    A comma (or a quote) in the host path would split the option, so it is refused.
    """
    host = str(source.resolve())
    if "," in host or '"' in host:
        why = f"the folder path '{host}' has a comma or a quote; use a path without them"
        raise ValueError(why)
    return [
        "--mount",
        f"type=bind,source={host},target={target}" + (",readonly" if readonly else ""),
    ]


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
        cmd += _bind(call.workspace / rel, f"/workspace/{rel}", mode == "ro")
    cmd += _bind(call.result_dir, "/result", False)
    for stage, folder in sorted(call.results.items()):
        cmd += _bind(folder, f"/results/{stage}", True)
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

    def describe(self, run: Mapping[str, Any]) -> tuple[str, list[str]]:
        network = str(run.get("network") or "none")
        names = parse_process_run(run).pass_env
        notes = [f"network is '{network}'"] if network != "none" else []
        if names:
            notes.append(f"receives {', '.join(names)} from the host environment")
        return (f"net:{network}  " + (",".join(names) or "-")), notes

    def prepare(self, uses: Sequence[EnvDef], source: Path) -> list[PrepareStep]:
        """Build the image from the blueprint when the environment says how, else check it."""
        steps: list[PrepareStep] = []
        for env in uses:
            spec = {"type": "container", **env.spec}
            image, engine = str(spec.get("image", "")), _engine(spec)
            bad = self._engine_problem(engine)
            if bad:
                steps.append(PrepareStep(env.name, False, bad))
            elif "build" in spec:
                steps.append(self._build_image(env.name, engine, image, spec["build"], source))
            elif self._has_image(engine, image):
                steps.append(PrepareStep(env.name, True, f"image {image} is present"))
            else:
                how = spec.get("how_to_get") or "build or pull it before the run"
                steps.append(
                    PrepareStep(env.name, False, f"image {image} is missing. To get it: {how}")
                )
        return steps

    @staticmethod
    def _build_image(
        name: str, engine: str, image: str, build: dict[str, Any], source: Path
    ) -> PrepareStep:
        dockerfile = source / str(build["dockerfile"])
        if not dockerfile.is_file():
            return PrepareStep(
                name, False, f"the Dockerfile '{build['dockerfile']}' is not in the blueprint"
            )
        cmd = [engine, "build", "-q", "-f", str(dockerfile), "-t", image]
        if "network" in build:
            cmd += ["--network", str(build["network"])]
        cmd.append(str(source))
        try:
            done = subprocess.run(cmd, capture_output=True, text=True, timeout=3600, check=False)
        except subprocess.TimeoutExpired:
            return PrepareStep(
                name, False, f"building {image} took more than an hour and was stopped"
            )
        except OSError as exc:
            return PrepareStep(name, False, f"could not start the engine: {exc}")
        if done.returncode != 0:
            tail = " | ".join((done.stderr or done.stdout).strip().splitlines()[-3:])
            return PrepareStep(name, False, f"building {image} failed: {tail}")
        return PrepareStep(name, True, f"built {image}")

    def requirements(self, uses: Sequence[tuple[StageDef, EnvDef]]) -> list[str]:
        problems: list[str] = []
        for stage, _ in uses:
            problems += [unset_message(stage.name, n) for n in unset_names(stage.run)]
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
            problems += _check_build(env.name, spec)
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
    def _engine_problem(engine: str) -> str | None:
        if shutil.which(engine) is None:
            return f"the container engine '{engine}' was not found on this machine"
        done = subprocess.run([engine, "info"], capture_output=True, text=True, check=False)
        if done.returncode != 0:
            return f"the container engine '{engine}' is not running or not reachable"
        return None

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
        try:
            cmd = build_command(call, name, os.getuid(), os.getgid())
        except ValueError as exc:  # a folder path the engine cannot mount: a typed result
            return Outcome("crashed", None, str(exc))
        # The engine client inherits the shell, so `-e NAME` (no value) lets it fetch the value.
        try:
            done = subprocess.run(cmd, capture_output=True, text=True, timeout=limit, check=False)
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
