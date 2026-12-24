# Adapters: `baseline_git` & `python_ast` (`Metrics`)

> **Status:** Normative
> **Read this when:** Implementing or testing `src/agenttrial/adapters/baseline_git.py` or `src/agenttrial/adapters/python_ast.py`.
> **Source of truth:** Protocol signature in [../reference/contracts.md](../reference/contracts.md).

---

## Core Rule

Both `baseline_git` and `python_ast` are **in Phase 1** (ready before running any real experiment). Both are **always optional and non-gating**: if a collector raises an error, it returns `MetricsResult(available=False, error=...)` and never fails a task.

Per-iteration blast-radius tracking uses cheap `Workspace.diff_stats(...)` on `iteration_finished`. Full `Metrics` collectors run **once per task** and are stored in `task_finished.metrics`.

---

## 1. `baseline_git` (Always On)

- Language-agnostic default collector that always runs, even if `--metrics` overrides `suite.json`.
- Collects:
  - Total tracked files, total lines of code (non-blank/comment agnostic line count reported explicitly)
  - Task git churn vs `base_commit` (`files_changed`, `lines_added`, `lines_deleted`)
  - Cumulative commit count in the workspace

## 2. `python_ast` (Python Static Analysis)

- Runs per task on `.py` files inside the workspace (excluding `.git/`, `__pycache__/`, and tests if absent).
- Collects structural supporting evidence (non-gating):
  - Module count, total LOC, average/max lines per module
  - Function/method count, average/max lines per function
  - Cyclomatic / branching complexity summary (average/max)
  - Import graph fan-in / fan-out and circular import count
  - Duplicate-block / clone ratio indicator (optional, documented formula)
- Records clear error info with `available=False` if any file fails to parse (e.g., syntax error on a stalled task).
