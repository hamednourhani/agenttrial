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


def _call(
    tmp: Path,
    *,
    command: tuple[str, ...] = ("python", "-c", "pass"),
    env: dict[str, str] | None = None,
    pass_env: tuple[str, ...] = (),
    network: str = "none",
    limits: dict[str, Any] | None = None,
    **kw: Any,
) -> StageCall:
    run: dict[str, Any] = {"command": list(command), "env": env or {"K": "v"}, "network": network}
    if pass_env:
        run["pass_env"] = list(pass_env)
    if limits:
        run["limits"] = limits
    ws = tmp / "ws"
    for d in ("a", "b", "c"):
        (ws / d).mkdir(parents=True, exist_ok=True)
    (tmp / "res").mkdir(exist_ok=True)
    base: dict[str, Any] = {
        "stage": "s",
        "unit": "u",
        "attempt": 1,
        "workspace": ws,
        "read": ("a",),
        "write": ("b",),
        "result_dir": tmp / "res",
        "results": {},
        "timeout_seconds": 20,
        "run": run,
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
    mounts = [cmd[i + 1] for i, c in enumerate(cmd) if c == "--mount"]
    assert any(m.endswith("target=/workspace/a,readonly") for m in mounts) and not any(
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
        tmp_path,
        env={"MODE": "x"},
        pass_env=("API_TOKEN",),
    )
    cmd = build_command(call, "n", 1, 1)
    # the variable goes in by name only: the engine client fetches the value from the shell
    assert "API_TOKEN" in cmd and "MODE=x" in cmd and not any("API_TOKEN=" in a for a in cmd)


def test_a_real_container_sees_only_its_folders_and_cannot_use_the_network(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("API_TOKEN", "s3cret")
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
        env={"K": "v"},
        pass_env=("API_TOKEN",),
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

    s = StageDef("s", "e", {"command": ["x"]})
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
    stage = StageDef("s", "e", {"command": ["true"]})
    problems = ContainerEnvironment().requirements([(stage, env)])
    assert sum("engine_args may not use" in p for p in problems) == 2
    call = _call(tmp_path, settings={"image": IMAGE, "limits": {"cpus": 1}}, limits={"cpus": 2})
    cmd = build_command(call, "n", 1, 1)
    assert cmd[cmd.index("--cpus") + 1] == "2"


def test_the_container_environment_owns_its_run_block_and_checks_it() -> None:
    comp = ContainerEnvironment()
    good = {"command": ["x"], "env": {"A": "b"}, "pass_env": ["K"], "network": "none"}
    assert comp.check_run(good) == []
    bad = comp.check_run({"command": "x y", "network": 5, "limits": {"gpus": 1}, "zzz": 1})
    assert len(bad) == 4  # command, network, limits, unknown key
    # a stage that names a host variable that is not set is stopped before the run
    missing = comp.requirements(
        [(StageDef("s", "e", good), EnvDef("e", "container", {"image": IMAGE}))]
    )
    assert any("takes K from the host" in p for p in missing)


def test_the_container_environment_tells_the_plan_about_its_own_settings() -> None:
    comp = ContainerEnvironment()
    cell, notes = comp.describe({"command": ["x"], "network": "bridge", "pass_env": ["K"]})
    assert "net:bridge" in cell and "K" in cell
    assert notes == ["network is 'bridge'", "receives K from the host environment"]
    assert comp.describe({"command": ["x"]}) == ("net:none  -", [])


def _env_def(**spec: Any) -> EnvDef:
    return EnvDef("box", "container", dict(spec))


def test_prepare_builds_the_image_from_the_blueprint_dockerfile(tmp_path: Path) -> None:
    (tmp_path / "images").mkdir()
    (tmp_path / "images" / "Dockerfile").write_text(f"FROM {IMAGE}\nCOPY note.txt /note.txt\n")
    (tmp_path / "note.txt").write_text("from the blueprint root\n")
    tag = "agenttrial-prepare-test:dev"
    env = _env_def(image=tag, build={"dockerfile": "images/Dockerfile"})
    try:
        (step,) = ContainerEnvironment().prepare([env], tmp_path)
        assert step.ok, step.message
        out = subprocess.run(
            ["docker", "run", "--rm", tag, "cat", "/note.txt"],
            capture_output=True,
            text=True,
            check=True,
        )
        assert out.stdout == "from the blueprint root\n"
    finally:
        subprocess.run(["docker", "rmi", "-f", tag], capture_output=True, check=False)


def test_prepare_says_why_when_the_build_fails_or_the_dockerfile_is_missing(tmp_path: Path) -> None:
    (tmp_path / "Dockerfile").write_text(f"FROM {IMAGE}\nRUN exit 3\n")
    broken = _env_def(image="agenttrial-prepare-broken:dev", build={"dockerfile": "Dockerfile"})
    (bad,) = ContainerEnvironment().prepare([broken], tmp_path)
    assert not bad.ok and bad.message
    absent = _env_def(
        image="agenttrial-prepare-absent:dev", build={"dockerfile": "nope/Dockerfile"}
    )
    (gone,) = ContainerEnvironment().prepare([absent], tmp_path)
    assert not gone.ok and "nope/Dockerfile" in gone.message


def test_prepare_without_a_build_only_checks_the_image_and_names_how_to_get_it(
    tmp_path: Path,
) -> None:
    present = _env_def(image=IMAGE)
    missing = _env_def(image="agenttrial-never-built:dev", how_to_get="run the build")
    ok, absent = (
        ContainerEnvironment().prepare([present], tmp_path)[0],
        ContainerEnvironment().prepare([missing], tmp_path)[0],
    )
    assert ok.ok
    assert not absent.ok and "run the build" in absent.message


def test_a_colon_in_a_folder_path_is_mounted_whole(tmp_path: Path) -> None:
    folder = tmp_path / "runs:2026"
    folder.mkdir()
    cmd = build_command(_call(folder, read=("a",)), "n", 1, 1)
    mounts = [cmd[i + 1] for i, c in enumerate(cmd) if c == "--mount"]
    assert any(f"source={folder.resolve()}/" in m and "target=/workspace/a" in m for m in mounts)


def test_a_comma_in_a_folder_path_is_refused_with_a_clear_result(tmp_path: Path) -> None:
    folder = tmp_path / "runs,2026"
    folder.mkdir()
    call = _call(folder, read=("a",))
    with pytest.raises(ValueError, match="comma or a quote"):
        build_command(call, "n", 1, 1)
    outcome = ContainerEnvironment().run(call)  # no engine is started
    assert outcome.kind == "crashed" and "comma or a quote" in outcome.log
