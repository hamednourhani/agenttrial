"""Snapshots (git outside the workspace) and the access plan text."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import Any

import pytest

from agenttrial.flow import HostEnvironment, preflight, render_plan
from agenttrial.flow.snapshot import Snapshots
from flow_support import flow_for, stage
from stub_environment import StubEnvironment


def _workspace(tmp_path: Path) -> tuple[Path, Snapshots]:
    ws = tmp_path / "ws"
    for rel, text in {
        "src/a.go": "a",
        "report/out/r.md": "r",
        "report/other.md": "o",
        "scenarios/s.json": "s",
    }.items():
        (ws / rel).parent.mkdir(parents=True, exist_ok=True)
        (ws / rel).write_text(text, encoding="utf-8")
    return ws, Snapshots(tmp_path / "run/git", ws, ["src", "report/out"])


def test_only_write_folders_are_tracked_and_git_stays_outside(tmp_path: Path) -> None:
    ws, snap = _workspace(tmp_path)
    snap.init()
    assert sorted(snap.tracked_files()) == ["report/out/r.md", "src/a.go"]
    assert not (ws / ".git").exists() and (tmp_path / "run/git/HEAD").is_file()


def test_restore_puts_a_folder_back_and_removes_new_files(tmp_path: Path) -> None:
    ws, snap = _workspace(tmp_path)
    base = snap.init()
    (ws / "src/a.go").write_text("changed", encoding="utf-8")
    (ws / "src/new.go").write_text("new", encoding="utf-8")
    (ws / "report/other.md").write_text("untracked edit", encoding="utf-8")
    snap.restore(["src"], base)
    assert (ws / "src/a.go").read_text(encoding="utf-8") == "a" and not (ws / "src/new.go").exists()
    assert (ws / "report/other.md").read_text(
        encoding="utf-8"
    ) == "untracked edit"  # not this stage's folder


def test_restore_of_a_folder_that_was_empty_recreates_it(tmp_path: Path) -> None:
    ws, snap = _workspace(tmp_path)
    (ws / "build").mkdir()
    snap = Snapshots(tmp_path / "run/git", ws, ["src", "build"])
    base = snap.init()
    (ws / "build/x").write_text("x", encoding="utf-8")
    snap.restore(["build"], base)
    assert (ws / "build").is_dir() and not (ws / "build/x").exists()


def test_the_plan_shows_who_reads_and_writes_where() -> None:
    plan = render_plan(flow_for("with-canary"))
    rows = {
        line.split()[0]: line.split()
        for line in plan.splitlines()
        if line and line.split()[0] in {"src", "scenarios", "notes"}
    }
    assert rows["src"][1:5] == ["write", "read", "read", "read"]
    assert rows["scenarios"][1:5] == ["-", "-", "read", "-"]
    assert rows["notes"][1] == "read"
    assert (
        "results from" in plan
        and "snapshot tracks (union of write folders): build, out, report, src" in plan
    )


def test_the_plan_warns_about_unenforced_scopes_and_what_the_environment_reports() -> None:
    def risky(b: dict[str, Any]) -> None:
        s = stage("report", environment=None, unenforced=["read", "write"], pass_env=["API_TOKEN"])
        s["spec"]["run"]["command"] = [sys.executable, "-c", "pass"]
        b["stages"]["report"] = s

    flow = flow_for("plain", risky)
    registry = {"stub": StubEnvironment({}), "host": HostEnvironment()}
    plan = render_plan(flow, registry)
    assert "UNENFORCED" in plan and "receives API_TOKEN" in plan
    # the host environment says, in its own words, that it enforces nothing and proposes a container
    assert "NOT enforced" in plan and "use a container environment" in plan


def test_preflight_is_clean_for_a_wired_flow() -> None:
    registry = {
        "stub": StubEnvironment(
            {n: lambda v: None for n in ("agent", "build-check", "acceptance", "report")}
        ),
        "host": HostEnvironment(),
    }
    assert preflight(flow_for("plain"), registry, {}) == []


def test_preflight_reports_component_requirements_and_a_missing_git(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = {"stub": StubEnvironment({}), "host": HostEnvironment()}
    problems = preflight(flow_for("plain"), registry, {})
    assert {p.code for p in problems} == {"REQUIREMENT"} and len(problems) == 4
    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert "GIT_MISSING" in {p.code for p in preflight(flow_for("plain"), registry, {})}
