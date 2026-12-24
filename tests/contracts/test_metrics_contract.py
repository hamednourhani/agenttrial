"""Contract tests for BaselineGitMetrics, PythonAstMetrics, and a stub collector."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from agenttrial.adapters import BaselineGitMetrics, LocalGitWorkspace, PythonAstMetrics
from agenttrial.contracts import Metrics, MetricsResult


class _StubMetrics:
    def collect(self, workspace_path: Path, base_commit: str | None, config: Any) -> MetricsResult:
        _ = (base_commit, config)
        return MetricsResult(
            collector="stub",
            available=workspace_path.is_dir(),
            values={"ok": 1} if workspace_path.is_dir() else {},
            error=None if workspace_path.is_dir() else "missing dir",
        )


@pytest.mark.parametrize(
    "collector",
    [BaselineGitMetrics(), PythonAstMetrics(), _StubMetrics()],
)
def test_metrics_contract_never_raises_on_missing_dir(collector: Metrics, tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist"
    res = collector.collect(missing, None, {})
    assert isinstance(res, MetricsResult)
    assert res.available is False
    assert res.error is not None


def test_baseline_git_collects_counts_and_churn(tmp_path: Path) -> None:
    ws = LocalGitWorkspace()
    repo = tmp_path / "repo"
    ws.prepare(repo)
    base = ws.current_commit(repo)

    (repo / "app").mkdir()
    (repo / "app" / "main.py").write_text("a = 1\nb = 2\nc = 3\n", encoding="utf-8")
    ws.commit_task(repo, "task_01")
    (repo / "app" / "extra.py").write_text("x = 1\ny = 2\n", encoding="utf-8")

    res = BaselineGitMetrics().collect(repo, base, {})
    assert res.available is True
    assert res.values["files"] == 2
    assert res.values["loc"] == 5
    assert res.values["commits"] == 2
    assert res.values["files_changed"] == 2
    assert res.values["lines_added"] == 5

    non_git = tmp_path / "plain"
    non_git.mkdir()
    plain_res = BaselineGitMetrics().collect(non_git, None, {})
    assert plain_res.available is False


def test_python_ast_size_radon_coupling_duplication_and_parse_error(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    pkg = ws / "app"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("", encoding="utf-8")

    dup_block = (
        "def helper_a(x):\n"
        "    # comment ignored\n"
        "    total = 0\n"
        "    for i in range(x):\n"
        "        total += i\n"
        "    if total > 10:\n"
        "        return total\n"
        "    return 0\n"
    )
    indented_dup = (
        "def helper_b(y):\n"
        "    total   =   0\n"
        "    for i in range(x):\n"
        "        total += i\n"
        "    if total > 10:\n"
        "        return total\n"
        "    return 0\n"
    )
    (pkg / "mod_a.py").write_text(
        "from app import mod_b\n\n"
        f"{dup_block}\n"
        "def complex_fn(n):\n"
        "    if n == 1:\n        return 1\n"
        "    if n == 2:\n        return 2\n"
        "    if n == 3:\n        return 3\n"
        "    if n == 4:\n        return 4\n"
        "    if n == 5:\n        return 5\n"
        "    if n == 6:\n        return 6\n"
        "    if n == 7:\n        return 7\n"
        "    if n == 8:\n        return 8\n"
        "    if n == 9:\n        return 9\n"
        "    if n == 10:\n        return 10\n"
        "    return mod_b.helper_b(n)\n",
        encoding="utf-8",
    )
    (pkg / "mod_b.py").write_text(
        "from app import mod_a\n\n"
        f"{indented_dup}\n"
        "def ping():\n"
        "    return mod_a.helper_a(1)\n",
        encoding="utf-8",
    )

    collector = PythonAstMetrics({"package_root": "app", "thresholds": {"max_cc": 10}})
    res = collector.collect(ws, None, {})
    assert res.available is True, res.error
    vals = res.values
    assert vals["module_count"] == 3
    assert vals["function_count"] >= 4
    assert vals["max_cc"] >= 11
    assert vals["functions_over_cc_10"] == 1
    assert vals["mi_avg"] > 0
    assert vals["mi_min"] > 0
    assert vals["max_fan_in"] >= 1
    assert vals["max_fan_out"] >= 1
    assert vals["circular_imports"] == 1
    assert vals["duplication_ratio"] > 0.0
    assert vals["thresholds"] == {"max_cc": 10}

    # Syntax error must return available=False without raising.
    bad_ws = tmp_path / "bad_ws"
    bad_ws.mkdir()
    (bad_ws / "broken.py").write_text("def oops(:\n", encoding="utf-8")
    bad_res = PythonAstMetrics().collect(bad_ws, None, {})
    assert bad_res.available is False
    assert "failed to parse" in (bad_res.error or "")
