"""Compatibility: results written by every released runner still work with today's code.

Fixtures are real runs of each tag, frozen (see ``tests/compat/README.md``): ``corpus/`` from the
offline ``stub`` agent (log structure, treatments, forks) and ``provider_corpus/`` from each tag's
own ``direct_api`` against a loopback fake provider (model, tokens, cost, retries, adapter extras).
The tests drive the real CLI entry point and assert on public outputs only.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from agenttrial.cli import main
from agenttrial.core import IterationFinishedEvent
from fakekit import read_events

HERE = Path(__file__).parent
STUB_CORPUS = HERE / "corpus"
PROVIDER_CORPUS = HERE / "provider_corpus"
EXAMPLE_DIR = Path(__file__).resolve().parents[2] / "examples" / "minimal-v1"
STUB_SCRIPT = EXAMPLE_DIR / "stub_script.json"
VERSIONS = sorted(p.name for p in STUB_CORPUS.iterdir() if p.is_dir())
SUITE_SHA = "9c09e9f068ab5d3e62e06fb14b02b3819219bdfec9e0ba44f3ba2dade3a45a4d"
_LOCAL_PATH_RE = re.compile(r"/(?:home|Users)/[A-Za-z0-9._-]+")
_RELEASED = ("v0.1.0", "v0.2.0", "v0.3.0", "v0.3.1", "v0.4.0", "v0.5.0", "v0.6.0")


def _restore(tmp_path: Path, version: str) -> Path:
    """Copy one published stub run into a fresh runs root and restore its workspace bundle."""
    runs_root = tmp_path / "runs"
    experiment = runs_root / "corpus"
    shutil.copytree(STUB_CORPUS / version, experiment, ignore=shutil.ignore_patterns("*.bundle"))
    workspace = experiment / ".workspaces" / "baseline" / "run-01"
    workspace.parent.mkdir(parents=True)
    subprocess.run(
        ["git", "clone", "-q", str(STUB_CORPUS / version / "workspace.bundle"), str(workspace)],
        check=True,
        capture_output=True,
    )
    return runs_root


def _restore_provider(tmp_path: Path, version: str) -> Path:
    runs_root = tmp_path / "runs"
    shutil.copytree(PROVIDER_CORPUS / version, runs_root / "provider")
    return runs_root


def _json(capsys: pytest.CaptureFixture[str], *argv: str) -> dict[str, Any]:
    capsys.readouterr()
    assert main([*argv, "--json"]) == 0
    payload: dict[str, Any] = json.loads(capsys.readouterr().out)
    return payload


def _fork_args(runs_root: Path, experiment: str, source: str) -> list[str]:
    return [
        "run",
        "--runs-root",
        str(runs_root),
        "--experiment-id",
        experiment,
        "--arm",
        "branch",
        "--agent",
        "stub",
        "--stub-script",
        str(STUB_SCRIPT),
        "--fork-from",
        source,
    ]


def test_every_released_version_is_in_both_corpora() -> None:
    assert set(_RELEASED) <= set(VERSIONS), "a released version has no stub corpus fixture"
    provider = {p.name for p in PROVIDER_CORPUS.iterdir() if p.is_dir()}
    assert set(_RELEASED) <= provider, "a released version has no provider corpus fixture"


def test_fixtures_are_exactly_what_was_frozen() -> None:
    manifest: dict[str, str] = json.loads((HERE / "MANIFEST.json").read_text("utf-8"))
    actual = {
        p.relative_to(HERE).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for root in (STUB_CORPUS, PROVIDER_CORPUS)
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }
    assert actual == manifest, "a published fixture was added, removed, or changed"


@pytest.mark.parametrize("version", VERSIONS)
def test_status_reads_the_published_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], version: str
) -> None:
    runs_root = _restore(tmp_path, version)
    status = _json(capsys, "status", "corpus", "--runs-root", str(runs_root))
    assert status["suite_sha256"] == SUITE_SHA
    arms = {a["arm"]: a for a in status["arms"]}
    assert set(arms) == {"baseline", "forked"}
    baseline, forked = arms["baseline"], arms["forked"]
    assert (baseline["run_id"], baseline["state"]) == ("run-01", "passed")
    assert (baseline["passed"], baseline["inherited"], baseline["pending"]) == (2, 0, 0)
    assert (baseline["input_tokens"], baseline["output_tokens"]) == (200, 100)
    # ``passed`` counts an arm's own passes; ``inherited`` is the task taken from its source.
    assert (forked["state"], forked["passed"], forked["inherited"], forked["pending"]) == (
        "passed",
        1,
        1,
        0,
    )


@pytest.mark.parametrize("version", VERSIONS)
def test_report_reads_the_published_run_and_writes_a_clean_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], version: str
) -> None:
    runs_root = _restore(tmp_path, version)
    report = _json(capsys, "report", "corpus", "--runs-root", str(runs_root))
    assert report["runner_version"] == version.removeprefix("v")
    arms = {a["arm"]: a for a in report["arms"]}
    assert set(arms) == {"baseline", "forked"}
    assert (arms["baseline"]["passed"], arms["baseline"]["total_tasks"]) == (2, 2)
    assert (arms["baseline"]["input_tokens"], arms["baseline"]["output_tokens"]) == (200, 100)
    origin = arms["forked"]["forked_from"]
    assert (origin["arm"], origin["task_id"], origin["inherited_task_ids"]) == (
        "baseline",
        "task_01",
        ["task_01"],
    )
    assert {(t["arm"], t["task_id"], t["status"]) for t in report["tasks"]} == {
        ("baseline", "task_01", "passed"),
        ("baseline", "task_02", "passed"),
        ("forked", "task_01", "inherited"),
        ("forked", "task_02", "passed"),
    }
    markdown = (runs_root / "corpus" / "REPORT.md").read_text("utf-8")
    assert "baseline" in markdown and not _LOCAL_PATH_RE.search(markdown)


@pytest.mark.parametrize("version", VERSIONS)
def test_a_new_arm_can_fork_from_the_published_run_in_place(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], version: str
) -> None:
    runs_root = _restore(tmp_path, version)
    log = runs_root / "corpus" / "run-log.jsonl"
    published = log.read_bytes()

    assert main(_fork_args(runs_root, "corpus", "baseline@task_01")) == 0

    assert log.read_bytes().startswith(published), "the published events were rewritten"
    status = _json(capsys, "status", "corpus", "--runs-root", str(runs_root))
    arms = {a["arm"]: a for a in status["arms"]}
    assert set(arms) == {"baseline", "forked", "branch"}
    assert (arms["baseline"]["passed"], arms["baseline"]["state"]) == (2, "passed")
    branch = arms["branch"]
    assert (branch["state"], branch["passed"], branch["inherited"], branch["pending"]) == (
        "passed",
        1,
        1,
        0,
    )
    report = _json(capsys, "report", "corpus", "--runs-root", str(runs_root))
    assert {a["arm"] for a in report["arms"]} == {"baseline", "forked", "branch"}


@pytest.mark.parametrize("version", VERSIONS)
def test_a_new_experiment_can_fork_from_the_published_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], version: str
) -> None:
    runs_root = _restore(tmp_path, version)
    log = runs_root / "corpus" / "run-log.jsonl"
    published = log.read_bytes()

    assert main(_fork_args(runs_root, "child", "corpus/baseline@task_01")) == 0

    assert log.read_bytes() == published, "forking changed the source experiment"
    treatment = json.loads(
        (runs_root / "child" / "treatments" / "branch" / "treatment.json").read_text("utf-8")
    )
    assert treatment["forked_from"]["experiment_id"] == "corpus"
    assert treatment["forked_from"]["inherited_task_ids"] == ["task_01"]
    status = _json(capsys, "status", "child", "--runs-root", str(runs_root))
    assert status["suite_sha256"] == SUITE_SHA
    (arm,) = status["arms"]
    assert (arm["state"], arm["passed"], arm["inherited"], arm["pending"]) == ("passed", 1, 1, 0)


@pytest.mark.parametrize("version", VERSIONS)
def test_provider_run_keeps_model_tokens_cost_and_retries(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], version: str
) -> None:
    runs_root = _restore_provider(tmp_path, version)
    status = _json(capsys, "status", "provider", "--runs-root", str(runs_root))
    (status_arm,) = status["arms"]
    assert (status_arm["state"], status_arm["passed"]) == ("passed", 2)
    assert (status_arm["input_tokens"], status_arm["output_tokens"]) == (700, 140)
    assert status_arm["cost_usd"] == pytest.approx(0.00098)

    report = _json(capsys, "report", "provider", "--runs-root", str(runs_root))
    (arm,) = report["arms"]
    assert (arm["agent"], arm["model"], arm["served_models"]) == (
        "direct_api",
        "fake-model",
        ["fake-model-1"],
    )
    assert (arm["input_tokens"], arm["output_tokens"]) == (700, 140)
    assert arm["cost_usd"] == pytest.approx(0.00098)
    assert [t["cost_usd"] for t in report["tasks"]] == [pytest.approx(0.00049)] * 2
    markdown = (runs_root / "provider" / "REPORT.md").read_text("utf-8")
    assert "fake-model-1" in markdown and not _LOCAL_PATH_RE.search(markdown)


@pytest.mark.parametrize("version", VERSIONS)
def test_provider_events_keep_their_fields_after_upgrade(tmp_path: Path, version: str) -> None:
    runs_root = _restore_provider(tmp_path, version)
    iterations = [
        e for e in read_events(runs_root, "provider") if isinstance(e, IterationFinishedEvent)
    ]
    assert [(e.task_id, e.iteration) for e in iterations] == [("task_01", 1), ("task_02", 1)]
    for event in iterations:
        assert event.served_model == "fake-model-1"
        assert (event.input_tokens, event.output_tokens) == (350, 70)
        assert event.cost_usd == pytest.approx(0.00049)
        assert event.error is None
        extras = event.extensions["direct_api"]
        assert extras["tool_calls_by_name"] == {"read_file": 1, "write_file": 1}
        assert extras["truncated_responses"] == 0
    assert [e.provider_retries for e in iterations] == [1, 0], "a recorded retry was lost"


def test_the_newest_extras_are_read_back_unchanged(tmp_path: Path) -> None:
    runs_root = _restore_provider(tmp_path, "v0.6.0")
    first = next(
        e for e in read_events(runs_root, "provider") if isinstance(e, IterationFinishedEvent)
    )
    extras = first.extensions["direct_api"]
    assert extras["missing_paths"] == {"docs/missing.md": 1}
    assert extras["files_edited"] == {"app/__init__.py": 1}
    assert extras["failed_tool_calls_by_name"] == {"read_file": 1}
