# Adapter: `local_git` (`Workspace`)

> **Status:** Normative
> **Read this when:** Implementing or testing `src/agenttrial/adapters/local_git.py`.
> **Source of truth:** Protocol signature in [../reference/contracts.md](../reference/contracts.md).

---

## Purpose

Manages an isolated local git repository per `(arm, run_id)` under `<runs_root>/<experiment_id>/.workspaces/<arm>/<run_id>/` for task checkpoints, churn measurement, resumable resets, history-preserving arm forks, and clean code exports.

## Behavior

- **Pinned git identity:** Initializes every workspace with `user.name = "agenttrial"` and `user.email = "agenttrial@local"` so exported git metadata never leaks the operator's personal identity.
- **`prepare(path, base_commit)`:** Creates the workspace directory and git repo if missing (with an initial empty commit), or checks it out cleanly.
- **`commit_task(path, task_id)`:** Stages all workspace changes and commits with message `task_id`; returns the commit SHA.
- **`reset_to_commit(path, commit)`:** Performs a hard reset and cleans untracked files (used when resuming a stalled/crashed task from its `base_commit`).
- **`diff_stats(path, base_commit)`:** Computes `DiffStats(files_changed, lines_added, lines_deleted)` against `base_commit` via `git diff --numstat` (cheap enough for every iteration).
- **`init_from_commit(source_path, commit, dest_path)`:** Supports `--fork-from` by performing a **history-preserving clone** (`git clone --no-hardlinks` equivalent) from `source_path` into `dest_path`, checking out `commit` as the starting point (keeping commit history comparable across forked arms). Requires the source `(arm, run_id)` lock to be free before calling.
- **`export_clean(path, dest_path)`:** Copies workspace files to `<experiment_id>/code/<arm>/<run_id>/`, excluding `.git/`, `__pycache__/`, `*.pyc`, and `.pytest_cache/`.

## Edge Cases

- Workspaces never contain `scenarios/`, `hooks.py`, `reference/`, or `tests/`.
- All paths returned in error summaries pass through `PathScrubber`.
