"""The container environment against a real engine: mounts, network, secrets, time limits."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

import flow_support
from agenttrial.flow import StageCall, compile_flow
from agenttrial.flow.model import EnvDef, StageDef
from agenttrial.flowio.container import ContainerEnvironment, build_command, mount_modes

IMAGE = "python:3.12-slim"


@pytest.fixture(scope="module", autouse=True)
def image() -> str:
    have = subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True, check=False)
    if have.returncode != 0:
        subprocess.run(["docker", "pull", "-q", IMAGE], check=True, capture_output=True)
    return IMAGE


def _call(tmp: Path, **kw: Any) -> StageCall:
    ws = tmp / "ws"
    for d in ("a", "b", "c"):
        (ws / d).mkdir(parents=True, exist_ok=True)
    (tmp / "res").mkdir(exist_ok=True)
    base: dict[str, Any] = {
        "stage": "s",
        "unit": "u",
        "attempt": 1,
        "command": ("python", "-c", "pass"),
        "env": {"K": "v"},
        "workspace": ws,
        "read": ("a",),
        "write": ("b",),
        "result_dir": tmp / "res",
        "results": {},
        "timeout_seconds": 20,
        "network": "none",
        "settings": {"image": IMAGE},
    }
    base.update(kw)
    return StageCall(**base)


def test_mounts_are_exactly_the_listed_folders(tmp_path: Path) -> None:
    call = _call(tmp_path, read=("a", "b/x"), write=("b",))
    assert mount_modes(call) == {
        "a": "ro",
        "b": "rw",
    }  # a read inside a written folder adds nothing
    cmd = build_command(call, "n", 1000, 1000)
    mounts = [cmd[i + 1] for i, c in enumerate(cmd) if c == "-v"]
    assert any(m.endswith("/workspace/a:ro") for m in mounts) and not any(
        "/workspace/c" in m for m in mounts
    )
    assert "--network" in cmd and cmd[cmd.index("--network") + 1] == "none"


def test_a_temp_folder_can_run_programs_only_when_the_environment_says_so(tmp_path: Path) -> None:
    plain = build_command(_call(tmp_path), "n", 1, 1)
    assert plain[plain.index("--tmpfs") + 1] == "/tmp"
    opted = build_command(_call(tmp_path, settings={"image": IMAGE, "tmp_exec": True}), "n", 1, 1)
    assert opted[opted.index("--tmpfs") + 1] == "/tmp:exec"


def test_secret_values_never_appear_in_the_command_line(tmp_path: Path) -> None:
    call = _call(
        tmp_path, env={"API_TOKEN": "tok-" + "123456", "MODE": "x"}, secrets=("API_TOKEN",)
    )
    cmd = build_command(call, "n", 1, 1)
    assert "tok-123456" not in " ".join(cmd) and "API_TOKEN" in cmd and "MODE=x" in cmd


def test_a_real_container_sees_only_its_folders_and_cannot_use_the_network(tmp_path: Path) -> None:
    script = "\n".join(
        [
            "import json, os, socket",
            "seen = sorted(os.listdir('/workspace'))",
            "try:",
            "    open('/workspace/a/x', 'w'); wrote_ro = True",
            "except OSError:",
            "    wrote_ro = False",
            "token = os.environ.get('API_TOKEN', '')",
            "open('/workspace/b/out.txt', 'w').write(os.environ['K'] + token)",
            "try:",
            "    socket.create_connection(('1.1.1.1', 53), timeout=2); net = True",
            "except OSError:",
            "    net = False",
            "d = {'seen': seen, 'wrote_ro': wrote_ro, 'net': net}",
            "json.dump({'status': 'pass', 'summary': 'ok', 'details': d},",
            "          open('/result/result.json', 'w'))",
        ]
    )
    call = _call(
        tmp_path,
        command=("python", "-c", script),
        env={"K": "v", "API_TOKEN": "s3cret"},
        secrets=("API_TOKEN",),
    )
    out = ContainerEnvironment().run(call)
    assert out.kind == "exited" and out.exit_code == 0, out.log
    details = json.loads((tmp_path / "res/result.json").read_text())["details"]
    assert details == {"seen": ["a", "b"], "wrote_ro": False, "net": False}
    assert (
        tmp_path / "ws/b/out.txt"
    ).read_text() == "vs3cret"  # the secret reached the container by name


def test_a_container_over_its_time_is_stopped(tmp_path: Path) -> None:
    call = _call(
        tmp_path, command=("python", "-c", "import time; time.sleep(60)"), timeout_seconds=2
    )
    assert ContainerEnvironment().run(call).kind == "timeout"
    left = subprocess.run(
        ["docker", "ps", "-q", "--filter", "name=agenttrial-"], capture_output=True, text=True
    )
    assert left.stdout.strip() == ""


def test_requirements_list_a_missing_image_and_an_unknown_engine() -> None:
    from agenttrial.flow.model import EnvDef, StageDef

    s = StageDef("s", ("x",), "e")
    comp = ContainerEnvironment()
    assert comp.requirements([(s, EnvDef("e", "container", {"image": IMAGE}))]) == []
    missing = comp.requirements([(s, EnvDef("e", "container", {"image": "no-such-image:never"}))])
    assert len(missing) == 1 and "not available locally" in missing[0]
    odd = comp.requirements(
        [(s, EnvDef("e", "container", {"engine": "no-such-engine", "image": "x", "bogus": 1}))]
    )
    assert any("was not found" in p for p in odd) and any(
        "unknown setting 'bogus'" in p for p in odd
    )


def test_a_flow_runs_a_stage_in_a_container_end_to_end(tmp_path: Path) -> None:
    b = flow_support.bundle()
    b["environments"]["py"] = {
        "kind": "Environment",
        "version": "v1",
        "name": "py",
        "spec": {"type": "container", "image": IMAGE},
    }
    code = (
        "import json; open('/workspace/src/main.go','w').write('hi');"
        "json.dump({'status':'pass','summary':'in a container'}, open('/result/result.json','w'))"
    )
    s = flow_support.stage("agent", environment="py")
    s["spec"]["run"]["command"] = ["python", "-c", code]
    b["stages"]["agent"] = s
    b["flows"]["default"]["spec"]["task"] = [flow_support.entry("agent", ["task.md"], ["src"])]
    flow = compile_flow(b)
    h = flow_support.Harness(tmp_path, flow, registry_extra={"container": ContainerEnvironment()})
    summary = h.run()
    assert [r["summary"] for r in summary.stages("task_01")] == ["in a container"]
    assert (h.workspace / "src/main.go").read_text() == "hi"


def test_engine_args_cannot_widen_access_and_stage_limits_win(tmp_path: Path) -> None:
    env = EnvDef("e", "container", {"image": IMAGE, "engine_args": ["--privileged", "-v=/:/x"]})
    stage = StageDef("s", ("true",), "e")
    problems = ContainerEnvironment().requirements([(stage, env)])
    assert sum("engine_args may not use" in p for p in problems) == 2
    call = _call(tmp_path, settings={"image": IMAGE, "limits": {"cpus": 1}}, limits={"cpus": 2})
    cmd = build_command(call, "n", 1, 1)
    assert cmd[cmd.index("--cpus") + 1] == "2"
