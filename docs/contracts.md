# Pluggable Contracts & Adapter Registry

> **Status:** Authoritative contract specification (Seam 2)
> **Related docs:** [architecture.md](architecture.md) · [schemas.md](schemas.md) · [roadmap.md](roadmap.md) · [ADR-0004](adr/0004-pluggable-contracts-and-event-stream-telemetry.md)

---

## 1. Why Typed Contracts?

If the core orchestration loop directly imports concrete implementations (local git helpers, a specific LLM API client, Python AST parsers, or a Python in-process grader), then adding a second coding agent (e.g., Claude Code or Codex CLI), a second language (e.g., TypeScript or Go), or a richer metric collector forces edits deep inside the engine.

Instead, the five inner stages of `agenttrial` communicate **strictly through explicit Python `Protocol` interfaces and frozen dataclass Request/Result payloads**:

```text
Core Engine (fixed longitudinal loop)
  │
  ├── 1. Workspace    : isolate, commit, diff, export
  ├── 2. Agent        : run_task(AgentRequest) -> AgentResult
  ├── 3. SmokeCheck   : check(SmokeRequest) -> SmokeResult
  ├── 4. Gate         : evaluate(GateRequest) -> GateResult
  └── 5. Metrics      : collect(MetricsRequest) -> MetricsResult  (optional, non-gating)
```

Adapters **never** receive raw `suite.json` dicts or global config objects.

> **Refinement note:** This 5-boundary cut is locked for Phase 1. If implementation reveals natural sub-boundaries (for example, separating `AgentTools` from `Agent` if multiple in-process tool loops diverge, or sharing subprocess lifecycle helpers between `SmokeCheck` and `Gate`), capture them as ADRs rather than over-splitting upfront.

---

## 2. The Five Contracts

> Exact field names may be tightened during Phase 1 scaffolding; the **boundary semantics**, **typed Request/Result isolation**, **layered telemetry (`core` + `extensions`)**, and **optional non-gating `Metrics`** are locked invariants.

```python
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol


# --- 1. Workspace ---
@dataclass(frozen=True)
class DiffStats:
    files_changed: int
    insertions: int
    deletions: int
    changed_paths: tuple[str, ...]


class Workspace(Protocol):
    root: Path

    def prepare(self) -> None: ...
    def current_commit(self) -> str: ...
    def reset_to_commit(self, commit: str) -> None: ...
    def commit_task(self, task_id: str, message: str) -> str: ...
    def diff_stats(self, base_commit: str) -> DiffStats: ...
    def export_clean(self, dest: Path) -> None: ...


# --- 2. Agent ---
@dataclass(frozen=True)
class ExecutionTelemetry:
    # Universal cross-agent core (always emitted for apples-to-apples comparisons)
    input_tokens: int
    output_tokens: int
    cached_tokens: int
    cost_usd: float | None
    duration_ms: int
    tool_calls: int
    # Optional agent-specific richer signals (namespaced, e.g. {"claude": {...}})
    extensions: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AgentRequest:
    workspace_root: Path
    task_id: str
    task_prompt: str
    standing_brief: str | None
    context_blocks: tuple[tuple[str, str], ...]  # ordered (sanitized_label, content) from --context
    feedback: str | None
    max_tokens: int


@dataclass(frozen=True)
class AgentResult:
    completed: bool
    stop_reason: str
    telemetry: ExecutionTelemetry


class Agent(Protocol):
    adapter_type: str

    def run_task(self, req: AgentRequest) -> AgentResult: ...


# --- 3. SmokeCheck ---
@dataclass(frozen=True)
class SmokeRequest:
    workspace_root: Path
    config: dict[str, Any]


@dataclass(frozen=True)
class SmokeResult:
    passed: bool
    error_summary: str | None
    duration_ms: int


class SmokeCheck(Protocol):
    adapter_type: str

    def check(self, req: SmokeRequest) -> SmokeResult: ...


# --- 4. Gate (sole pass/fail authority) ---
@dataclass(frozen=True)
class GateRequest:
    workspace_root: Path
    suite_root: Path
    task_id: str
    prior_task_ids: tuple[str, ...]
    config: dict[str, Any]


@dataclass(frozen=True)
class GateResult:
    passed: bool
    active_passed: int
    active_total: int
    failures: tuple[dict[str, Any], ...]
    regression_task_ids: tuple[str, ...]
    duration_ms: int


class Gate(Protocol):
    adapter_type: str

    def evaluate(self, req: GateRequest) -> GateResult: ...


# --- 5. Metrics (always optional, never gating) ---
@dataclass(frozen=True)
class MetricsRequest:
    workspace_root: Path
    base_commit: str | None
    config: dict[str, Any] | None


@dataclass(frozen=True)
class MetricsResult:
    collector_type: str
    available: bool
    metrics: dict[str, Any]
    note: str | None = None


class Metrics(Protocol):
    adapter_type: str

    def collect(self, req: MetricsRequest) -> MetricsResult: ...
```

### Contract Guarantees
- **`Workspace`:** Guarantees `export_clean(dest)` strips `.git/`, `__pycache__/`, `.pytest_cache/`, `*.pyc`, and `*.pyo`, and replaces stale files cleanly.
- **`Agent`:** Always returns `ExecutionTelemetry` with universal core fields even if the underlying agent cannot report `cost_usd` (`None`). Extra native metrics go under a namespaced key inside `extensions`.
- **`SmokeCheck`:** Must remain **strictly neutral** — compile/import/boot only, never reading or leaking hidden acceptance scenarios.
- **`Gate`:** Is the **only** pass/fail authority. Must support cumulative evaluation (`prior_task_ids + task_id`) and identify which earlier tasks regressed (`regression_task_ids`).
- **`Metrics`:** Never raises a run-aborting error when a collector is unavailable or omitted; returns `MetricsResult(..., available=False, metrics={}, note="...")`.

---

## 3. `AdapterRegistry`

### Phase 1 — Explicit In-Process Registry (Option A)
Adapters are registered explicitly in a simple `AdapterRegistry` mapping `(contract_kind, type_name) -> factory`:

```python
registry.register("workspace", "local_git", LocalGitWorkspace)
registry.register("agent", "direct_api", DirectApiAgent)
registry.register("smoke_check", "python_callable", PythonCallableSmokeCheck)
registry.register("gate", "python_in_process", PythonInProcessGate)
registry.register("metrics", "baseline_git", BaselineGitMetrics)  # universal default
registry.register("metrics", "python_ast", PythonAstMetrics)      # opt-in / suite-selected
```

**Why Option A in Phase 1:**
- Matches the `type` discriminators in `suite.json` 1-to-1 ([schemas.md](schemas.md)).
- Zero discovery magic — imports are explicit, traceable, and fast.
- Requesting an unregistered `type` fails fast before any LLM call with a structured error listing available adapters for that contract.

### Long-Term Additive Upgrade Path — Plugin Discovery (Option B, Deferred)
When external or third-party plugins become necessary, `AdapterRegistry.load()` can additionally scan Python `importlib.metadata` entry points declared in external packages' `pyproject.toml` files (e.g., `[project.entry-points."agenttrial.adapters"]`). Because both sources register factories against the exact same `Protocol` contracts, existing adapters and the core engine remain completely untouched.

---

## 4. Optional, Layered Metrics & Future Agent Bundles

Different coding agents and languages expose different levels of observability. `agenttrial` handles this cleanly with **two distinct layers**:

### Layer 1 — Standard Execution Telemetry (on every `Agent`)
- Universal core fields (`input_tokens`, `output_tokens`, `cached_tokens`, `cost_usd`, `duration_ms`, `tool_calls`) are **always** recorded so comparisons across different models/agents remain apples-to-apples.
- Richer agent-native signals (e.g., cache creation breakdown, reasoning tokens, subagent counts, compaction events) ride inside `extensions: dict[str, Any]` under a vendor/adapter namespace (e.g., `{"claude": {...}}`).

### Layer 2 — Selectable Codebase/Workspace Metrics (`Metrics` contract)
- **Universal default:** `baseline_git` (language-agnostic file counts, LOC, git churn/diff stats) runs when no specialized collector is specified.
- **Selectable/composable overrides:** Suites or users can opt into specialized collectors (e.g., `python_ast` for cyclomatic complexity, Maintainability Index, duplication, coupling) via `suite.json` or CLI selection.
- **Non-gating guarantee:** If a suite omits `metrics` or a requested collector is unavailable, the run still completes normally and records `available: false`.

### Future Extension Concept — Cohesive Agent Bundles / Profiles *(Deferred)*
When external agentic coding harnesses (e.g., Claude Code, Codex CLI, OpenCode) are added later, `agenttrial` can introduce **named Agent Bundles/Profiles** that package an `Agent` adapter together with its native telemetry parser and optional richer metric collector(s) — e.g., a `claude` bundle or `codex` bundle:
- Selecting a bundle automatically enables its richer native metrics alongside the universal baseline.
- Users can still override any individual component (e.g., use the `claude` agent adapter with only `baseline_git` metrics).
- Keeping the 5 contracts independent today makes bundles purely additive later.

---

## 5. Phase 1 vs. Future Additive Adapters

| Contract | Phase 1 Concrete Adapter(s) | Future Additive Adapters (Not Built in Phase 1) |
| --- | --- | --- |
| `Workspace` | `local_git` (isolated repo + clean export) | Docker/container sandbox, remote sandbox |
| `Agent` | `direct_api` (API tool loop with path-jailed file tools) | `claude_code` CLI, `codex` CLI, `opencode` CLI, warm-memory / code-graph agents |
| `SmokeCheck` | `python_callable` (compile + import + entrypoint check) | `shell_command` (e.g., `npm run build`, `go test -c`, `cargo check`) |
| `Gate` | `python_in_process` (JSON scenarios + optional `hooks.py`) | `http_blackbox`, `cli_subprocess`, `grpc_blackbox` |
| `Metrics` | `baseline_git` (universal default) + `python_ast` (optional) | `ts_ast`, `go_ast`, agent-native collectors (via future Agent Bundles) |

---

## 6. Mandatory Phase 1 Contract Test Matrix

Every adapter contract MUST have a parametrized test suite under `tests/contracts/` executed against **both** the real Phase 1 adapter **and** a minimal fake/stub adapter:

| Test File | What It Proves |
| --- | --- |
| `tests/contracts/test_contract_workspace.py` | Isolated prepare, deterministic commit/reset, accurate `DiffStats`, clean export strips `.git`/bytecode and stale files. |
| `tests/contracts/test_contract_agent.py` | Honors `AgentRequest` (including ordered `context_blocks`), returns universal `ExecutionTelemetry`, preserves namespaced `extensions` without loss. |
| `tests/contracts/test_contract_smoke_check.py` | Passes valid bootable code, rejects syntax/import errors concisely, leaks zero scenario info. |
| `tests/contracts/test_contract_gate.py` | Cumulative evaluation across `prior_task_ids + task_id`, accurate `regression_task_ids`, deterministic pass/fail verdict. |
| `tests/contracts/test_contract_metrics.py` | Non-gating behavior, `available=False` fallback on unavailable/missing collector, valid dict shape for `baseline_git` and `python_ast`. |

In addition, `tests/integration/` MUST include:
1. **100%-stub engine integration test:** Runs the full outer pipeline against `examples/minimal-v1/` using only stub adapters — proving `src/agenttrial/core/` has zero coupling to concrete adapters.
2. **Unregistered adapter error test:** Requesting an unknown `type` fails fast before execution and lists registered adapters for that contract.
3. **Optional/unavailable metrics test:** Verifies the pipeline succeeds cleanly when `metrics` is omitted or returns `available=False`.
