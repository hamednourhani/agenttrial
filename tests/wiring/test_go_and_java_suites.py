"""Layer 3: the Go and Java example suites run end to end with the stub agent.

These use the real toolchains (``go``, ``javac``, ``java``, ``node``) through the language-neutral
``command`` adapters (ADR-0012). A machine without them fails here on purpose: that is what
proves core stays language-agnostic. CI installs all of them.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
_LOCAL_PATH_RE = re.compile(r"/(?:home|Users)/[A-Za-z0-9._-]+")


def _run(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    script = Path(sys.executable).parent / "agenttrial"
    exe = [str(script)] if script.is_file() else [sys.executable, "-m", "agenttrial.cli"]
    env = {k: v for k, v in os.environ.items() if not k.startswith("AGENTTRIAL_")}
    return subprocess.run(
        [*exe, *args], cwd=cwd, env=env, capture_output=True, text=True, timeout=300, check=False
    )


@pytest.mark.parametrize("suite", ["minimal-go", "minimal-java", "minimal-typescript"])
def test_the_stub_agent_passes_both_tasks_with_the_real_toolchain(
    suite: str, tmp_path: Path
) -> None:
    example = REPO_ROOT / "examples" / suite
    runs = tmp_path / "runs"
    assert _run(["validate", str(example)], tmp_path).returncode == 0
    done = _run(
        [
            "run", "--runs-root", str(runs), "--suite", str(example),
            "--experiment-id", "exp", "--arm", "baseline", "--agent", "stub",
            "--stub-script", str(example / "stub_script.json"),
        ],
        tmp_path,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr

    log = next(runs.rglob("run-log.jsonl"))
    events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    finished = [e for e in events if e["event"] == "task_finished"]
    assert [(e["task_id"], e["passed"]) for e in finished] == [("task_01", True), ("task_02", True)]
    gates = [e for e in events if e["event"] == "iteration_finished"]
    assert [(e["active_passed"], e["active_total"]) for e in gates] == [(3, 3), (5, 5)]
    assert all(e["smoke_kind"] == "ok" for e in gates)

    for path in runs.rglob("*"):
        if path.is_file():
            assert not _LOCAL_PATH_RE.search(path.read_text(encoding="utf-8", errors="ignore"))
