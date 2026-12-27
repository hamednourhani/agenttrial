"""Layer 3: the real ``agenttrial`` executable as a black box (exit codes, JSON purity, locks)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE_DIR = REPO_ROOT / "examples" / "minimal-v1"
STUB_SCRIPT = EXAMPLE_DIR / "stub_script.json"
_LOCAL_PATH_RE = re.compile(r"/(?:home|Users)/[A-Za-z0-9._-]+")
_TIMEOUT_SECONDS = 120


def _executable() -> list[str]:
    script = Path(sys.executable).parent / "agenttrial"
    return [str(script)] if script.is_file() else [sys.executable, "-m", "agenttrial.cli"]


def _agenttrial(*args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("AGENTTRIAL_")}
    return subprocess.run(
        [*_executable(), *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=_TIMEOUT_SECONDS,
        check=False,
    )


def _stub_run(runs_root: Path, experiment_id: str, *extra: str) -> list[str]:
    return [
        "run",
        "--runs-root",
        str(runs_root),
        "--suite",
        str(EXAMPLE_DIR),
        "--experiment-id",
        experiment_id,
        "--arm",
        "baseline",
        "--agent",
        "stub",
        "--stub-script",
        str(STUB_SCRIPT),
        *extra,
    ]


def test_offline_quickstart_through_the_real_executable(tmp_path: Path) -> None:
    work = tmp_path / "elsewhere"
    work.mkdir()
    runs_root = tmp_path / "runs"

    done = _agenttrial(*_stub_run(runs_root, "bb-quick"), cwd=work)
    assert done.returncode == 0, done.stderr

    report = _agenttrial("report", "bb-quick", "--runs-root", str(runs_root), cwd=work)
    assert report.returncode == 0, report.stderr
    status = _agenttrial("status", "bb-quick", "--runs-root", str(runs_root), cwd=work)
    assert status.returncode == 0, status.stderr

    text = (runs_root / "bb-quick" / "REPORT.md").read_text(encoding="utf-8")
    assert "baseline" in text
    assert not _LOCAL_PATH_RE.search(text)


def test_json_mode_keeps_stdout_pure_and_logs_on_stderr(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    validate = _agenttrial("validate", str(EXAMPLE_DIR), "--json", cwd=tmp_path)
    assert validate.returncode == 0
    assert json.loads(validate.stdout)["valid"] is True

    run = _agenttrial(*_stub_run(runs_root, "bb-json", "--json"), cwd=tmp_path)
    assert run.returncode == 0, run.stderr
    json.loads(run.stdout)  # the whole of stdout is one JSON document, no log lines mixed in
    assert run.stderr.strip(), "progress and warnings belong on stderr"
    assert "INFO" not in run.stdout


def _broken_suite(tmp_path: Path) -> Path:
    broken = tmp_path / "broken-suite"
    shutil.copytree(EXAMPLE_DIR, broken)
    (broken / "suite.json").write_text('{"schema_version": "1"}\n', encoding="utf-8")
    return broken


def test_documented_exit_codes_through_the_real_executable(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    bad_id = _agenttrial(*_stub_run(runs_root, "Bad ID!"), cwd=tmp_path)
    assert bad_id.returncode == 2
    assert not (runs_root / "Bad ID!").exists(), "usage errors must not create files"

    invalid = _agenttrial("validate", str(_broken_suite(tmp_path)), cwd=tmp_path)
    assert invalid.returncode == 3

    unknown = _agenttrial(
        "status", "no-such-experiment", "--runs-root", str(runs_root), cwd=tmp_path
    )
    assert unknown.returncode == 4

    first = _agenttrial(*_stub_run(runs_root, "bb-dup"), cwd=tmp_path)
    assert first.returncode == 0, first.stderr
    again = _agenttrial(*_stub_run(runs_root, "bb-dup"), cwd=tmp_path)
    assert again.returncode == 5, "creating an experiment id that exists is a conflict"


_HOLD_LOCK = textwrap.dedent(
    """
    import sys
    from pathlib import Path
    from agenttrial.core import RunLock

    with RunLock(Path(sys.argv[1]), sys.argv[2], sys.argv[3]):
        print("locked", flush=True)
        sys.stdin.read()
    """
)


def test_second_process_is_refused_while_another_holds_the_run_lock(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    assert _agenttrial(*_stub_run(runs_root, "bb-lock"), cwd=tmp_path).returncode == 0

    holder = subprocess.Popen(
        [sys.executable, "-c", _HOLD_LOCK, str(runs_root / "bb-lock"), "baseline", "run-01"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert holder.stdout is not None
        assert holder.stdout.readline().strip() == "locked"
        blocked = _agenttrial(
            "run",
            "--runs-root",
            str(runs_root),
            "--experiment-id",
            "bb-lock",
            "--arm",
            "baseline",
            "--json",
            cwd=tmp_path,
        )
        assert blocked.returncode == 5
        assert json.loads(blocked.stdout)["error"]["code"] == "E_LOCK_HELD"
    finally:
        if holder.stdin is not None:
            holder.stdin.close()
        holder.wait(timeout=30)
