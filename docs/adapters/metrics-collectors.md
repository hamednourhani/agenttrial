# Adapters: `baseline_git` & `python_ast` (`Metrics`)

> **Status:** Normative
> **Read this when:** Implementing or testing `src/agenttrial/adapters/baseline_git.py` or `src/agenttrial/adapters/python_ast.py`.
> **Source of truth:** Protocol signature in [../reference/contracts.md](../reference/contracts.md).

---

## Core Rule

Both `baseline_git` and `python_ast` are **in Phase 1** (ready before running any real experiment). Both are **always optional and non-gating**: any failure returns `MetricsResult(available=False, error=...)` and never fails a task.

Per-iteration blast-radius tracking uses cheap `Workspace.diff_stats(...)` on `iteration_finished`. Full `Metrics` collectors run **once per task** and are stored in `task_finished.metrics`.

---

## 1. `baseline_git` (Always On)

- Language-agnostic default collector that always runs, even if `--metrics` overrides `suite.json`.
- Collects:
  - Total tracked files and total lines across workspace files
  - Task git churn vs `base_commit` (`files_changed`, `lines_added`, `lines_deleted`)
  - Cumulative commit count in the workspace

## 2. `python_ast` (Python Static Analysis)

Runs per task on `.py` files inside the workspace (excluding `.git/` and `__pycache__/`). Optional config block in `suite.json` `metrics[]`:
- `package_root`: optional subdirectory to restrict scanning
- `thresholds`: optional dict of advisory threshold values reported alongside measured numbers (never gating)

Collected metrics:
- **Size:** module count, total LOC, average/max lines per module, function/method count, average/max lines per function
- **Complexity & maintainability (via `radon`):**
  - Cyclomatic complexity: `max_cc`, `avg_cc`, `functions_over_cc_10`
  - Maintainability Index: `mi_avg`, `mi_min`
- **Coupling:** import graph fan-in / fan-out and circular import count
- **Duplication ratio (explicit formula):** normalize every non-empty non-comment line (strip leading/trailing whitespace, collapse internal whitespace), slide a **6-line window** across each `.py` file, and compute `duplicated_windows / total_windows` (percentage of windows appearing more than once across the scanned package).
- Returns `available=False` with a clear error message if a file fails to parse (e.g., syntax error on a stalled task).
