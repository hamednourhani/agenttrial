# Reference: Contracts & Adapter Registry

This page describes the contracts between the `agenttrial` core and its adapters: the typed dataclasses they exchange and the `Protocol` interfaces adapters implement. It is written mainly for contributors who edit `src/agenttrial/contracts/`, `AdapterRegistry`, or any adapter boundary. Users choosing adapters will mostly want section 1.

> **Status:** Descriptive. The contracts are frozen as code and their public surface is snapshotted (`tests/contracts/contract_surface.json`); this file explains their semantics.
> **Source of truth:** `src/agenttrial/contracts/*.py`. If this file and the code disagree, the code wins and this file is the bug.

**Contents**
1. Phase 1 adapter table (which adapter fills which seam)
2. Typed request / result dataclasses
3. The five `Protocol` boundaries and factory signatures
4. The core-owned `FeedbackFormatter`
5. The scripted `stub` agent and required contract tests

---

## 1. Phase 1 Adapter Table (Canonical Home)

A "seam" is a boundary where core calls an adapter through a contract. This table lists which adapter fills each seam in Phase 1. Phase 1 ships **one concrete implementation** per seam (plus `python_ast` alongside `baseline_git`, and a scripted `stub` agent for offline runs and engine tests):

| Contract | Adapter Name | Purpose | Spec |
| --- | --- | --- | --- |
| `Workspace` | `local_git` | Isolated local git repo under `.workspaces/<arm>/<run_id>/`, clean export, history-preserving fork | [../adapters/local-git.md](../adapters/local-git.md) |
| `Agent` | `direct_api` | OpenAI-compatible chat-completions agent with 6 file tools | [../adapters/direct-api.md](../adapters/direct-api.md) |
| `Agent` | `stub` | Scripted offline agent reading `--stub-script` JSON (zero domain logic in `src/`) | §5 below |
| `SmokeCheck` | `python_callable` | Fresh child Python subprocess compile/import/boot/`handle` check | [../adapters/python-callable-smoke.md](../adapters/python-callable-smoke.md) |
| `Gate` | `python_subprocess` | Fresh child Python subprocess cumulative black-box gate | [../adapters/python-subprocess-gate.md](../adapters/python-subprocess-gate.md) |
| `Metrics` | `baseline_git` | Always-on language-agnostic git/LOC/churn metrics | [../adapters/metrics-collectors.md](../adapters/metrics-collectors.md) |
| `Metrics` | `python_ast` | Per-task Python AST structure, CC, MI, and duplication metrics | [../adapters/metrics-collectors.md](../adapters/metrics-collectors.md) |

Phase 2+ ideas (external CLI agents, Agent Bundles/Profiles, entry-point plugin discovery) live exclusively in [../roadmap.md](../roadmap.md).

---

## 2. Typed Request / Result Dataclasses

This section defines the data that crosses each boundary: what core sends to an adapter and what comes back. All `contracts/` types are stdlib-only, frozen dataclasses. Requests and results are typed dataclasses. Adapter configuration is the exception: `SmokeCheck`, `Gate`, and `Metrics` receive their `suite.json` config block as `config: Any`. `AdapterRegistry` validates that block against the adapter's registered `config_schema` before the adapter is built, but the value passed through the contract is the validated JSON object, not a typed dataclass.

### Enums & Telemetry

Shared literal types, plus the diff, error and telemetry records used by several contracts.

```python
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

SessionMode = Literal["cold_per_task"]  # Forward-compatible; Phase 2+ may add cross-task modes
TurnKind = Literal["task", "gate_feedback", "smoke_feedback"]
FailureKind = Literal[
    "step_mismatch",
    "raised",
    "bad_response",
    "invariant",
    "perf_budget",
    "boot_syntax",
    "boot_runtime",
    "timeout",
    "crash",
]
FailureClass = Literal[
    "boot_syntax",
    "boot_runtime",
    "regression",
    "semantic",
    "timeout",
]
AgentStopReason = Literal[
    "completed",
    "step_cap",
    "token_cap",
    "context_overflow",
    "infra_error",
]
StopReason = Literal[
    "passed",
    "max_iters",
    "token_cap",
    "step_cap",
    "context_overflow",
    "infra_error",
]

@dataclass(frozen=True)
class DiffStats:
    files_changed: int
    lines_added: int
    lines_deleted: int

@dataclass(frozen=True)
class ErrorInfo:
    kind: str                             # e.g. "http_5xx", "rate_limit", "context_overflow", "network"
    http_status: int | None
    message: str                          # Size-capped, path-scrubbed

@dataclass(frozen=True)
class ExecutionTelemetry:
    input_tokens: int                     # TOTAL prompt tokens, INCLUDING cached_tokens
    cached_tokens: int                    # Subset of input_tokens (0 if unsupported)
    output_tokens: int
    reasoning_tokens: int | None          # None if provider does not report reasoning tokens
    served_model: str | None              # Actual model string returned by provider
    cost_usd: float | None                # None when pricing is unknown (never guessed as 0)
    tool_calls: int
    wall_time_ms: int
    provider_retries: int = 0             # Retry attempts during this turn (HTTP 429/5xx/network)
    backoff_ms: int = 0                   # Subset of wall_time_ms spent in retry backoff
    extensions: dict[str, Any] = field(default_factory=dict)
```

Token normalization rule:
- `input_tokens` **always** includes `cached_tokens` (`cached_tokens <= input_tokens`). Adapters normalize providers that exclude cache reads from `input_tokens`.
- Uncached prompt tokens = `input_tokens - cached_tokens`.
- `cost_usd` is `None` when `(host, model)` pricing is unknown; reports render `n/a`, never `$0`.

### Agent

An `Agent` receives one `AgentRequest` per turn and returns an `AgentResult`.

```python
@dataclass(frozen=True)
class AgentRequest:
    task_id: str
    attempt: int                          # 1-based attempt (new session when (task_id, attempt) changes)
    kind: TurnKind                        # "task" | "gate_feedback" | "smoke_feedback"
    iteration: int                        # 1-based outer iteration
    workspace_path: Path
    prompt: str                           # Task prompt or formatted feedback
    standing_brief: str | None
    context_blocks: tuple[tuple[str, str], ...]   # Ordered (relative_label, content)
    max_response_tokens: int              # Per-response output token cap
    remaining_tokens: int | None          # Remaining per-task budget (input + output)
    step_cap: int                         # Max model responses (+ their tool calls) per turn
    session_mode: SessionMode = "cold_per_task"

@dataclass(frozen=True)
class AgentResult:
    telemetry: ExecutionTelemetry
    stop_reason: AgentStopReason
    error: ErrorInfo | None = None        # Populated on infra_error or context_overflow (scrubbed, capped)
```

Contract rules:
- **No `smoke` callback:** `AgentRequest` carries no smoke-check handle; smoke runs exclusively as the post-turn harness stage.
- **`session_mode` is `"cold_per_task"` in Phase 1:** Fresh session whenever `(task_id, attempt)` changes; continuous across iterations within the same `(task_id, attempt)`. The `session_mode` field remains in `treatment.json` for forward compatibility with Phase 2+ agents that manage cross-task memory.
- **Infra vs stall:** Provider 5xx, rate-limit exhaustion, and network errors set `stop_reason = "infra_error"` and `error = ErrorInfo(...)` (exit `7`). HTTP 400 context-length errors set `stop_reason = "context_overflow"` and `error = ErrorInfo(...)` (exit `6`, resumable stall).

### Smoke Check & Gate

The smoke check is a quick boot test; the gate is the cumulative black-box test. Each returns a typed result.

```python
@dataclass(frozen=True)
class SmokeResult:
    passed: bool
    kind: Literal["ok", "boot_syntax", "boot_runtime", "missing_method", "timeout", "crash"]
    summary: str                          # Neutral boot error text (size-capped, path-scrubbed)
    wall_time_ms: int

@dataclass(frozen=True)
class Failure:
    kind: FailureKind
    task_id: str
    scenario: str
    step_index: int | None                # 0-based step index; None for non-step failures (boot/timeout/crash/invariant/perf_budget)
    expected: str                         # Pre-stringified, size-capped, path-scrubbed
    actual: str                           # Pre-stringified, size-capped, path-scrubbed

@dataclass(frozen=True)
class GateResult:
    passed: bool                          # True iff active_total > 0 and failures is empty
    active_total: int
    active_passed: int
    failures: tuple[Failure, ...]
    passed_ids: tuple[str, ...]
    failed_ids: tuple[str, ...]
    superseded_ids: tuple[str, ...]
    wall_time_ms: int
```

### `failure_class` Derivation (Core-Owned)

Adapters report raw failure kinds; core groups them into a coarser `failure_class`.

`core/` derives `failure_class` for `iteration_finished` from `GateResult.failures` (highest precedence first):
1. `timeout` (any `kind == "timeout"`)
2. `boot_syntax` (any `kind == "boot_syntax"`)
3. `boot_runtime` (any `kind in {"boot_runtime", "crash"}`)
4. `regression` (any `failure.task_id != current_task_id`)
5. `semantic` (otherwise: `step_mismatch`, `raised`, `bad_response`, `invariant`, `perf_budget`)

Zero domain-specific string matching exists inside `core/`.

### Metrics

A metrics collector returns a `MetricsResult` and never fails the task.

```python
@dataclass(frozen=True)
class MetricsResult:
    collector: str                        # e.g. "baseline_git", "python_ast"
    available: bool                       # False if collector failed (never fails the task)
    values: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
```

---

## 3. The Five `Protocol` Boundaries & Factory Signatures

These are the interfaces an adapter must implement, one per contract.

```python
class Workspace(Protocol):
    def prepare(self, path: Path, base_commit: str | None = None) -> None: ...
    def init_from_commit(self, source_path: Path, commit: str, dest_path: Path) -> None: ...
    def current_commit(self, path: Path) -> str: ...
    def commit_task(self, path: Path, task_id: str) -> str: ...
    def reset_to_commit(self, path: Path, commit: str) -> None: ...
    def diff_stats(self, path: Path, base_commit: str) -> DiffStats: ...
    def export_clean(self, path: Path, dest_path: Path) -> None: ...

class Agent(Protocol):
    def run_turn(self, request: AgentRequest) -> AgentResult: ...

class SmokeCheck(Protocol):
    def check(self, workspace_path: Path, config: Any) -> SmokeResult: ...

class Gate(Protocol):
    def evaluate(
        self,
        snapshot_path: Path,
        workspace_path: Path,
        task_id: str,
        config: Any,
    ) -> GateResult: ...

class Metrics(Protocol):
    def collect(
        self,
        workspace_path: Path,
        base_commit: str | None,
        config: Any,
    ) -> MetricsResult: ...
```

### `AdapterRegistry` Factory Signatures

`AdapterRegistry` builds adapters from config using the factories below. Adapters register typed factories explicitly in process (no dynamic plugin loader in Phase 1):

| Contract | Factory Signature | Config Source |
| --- | --- | --- |
| `Workspace` | `() -> Workspace` | None |
| `Agent` | `(treatment: TreatmentSpec, api_key: str | None) -> Agent` | `treatment.json` + resolved API key from `api_key_env` |
| `SmokeCheck` | `(config: SmokeConfigT) -> SmokeCheck` | `suite.json` `smoke_check` validated against adapter `config_schema` |
| `Gate` | `(config: GateConfigT) -> Gate` | `suite.json` `gate` validated against adapter `config_schema` |
| `Metrics` | `(config: MetricsConfigT | None) -> Metrics` | Optional `suite.json` `metrics[]` entry validated against `config_schema` |

Unknown `type` names fail fast with exit `2` (or `3` during `validate`).

---

## 4. Core-Owned `FeedbackFormatter`

The formatter turns gate failures into the feedback text sent back to the agent, so feedback looks the same for every arm.

- Single core implementation shared by every `Gate` adapter so feedback is identical across arms.
- Caps output at **15 failures** per turn, caps each string field (`expected`, `actual`, error text) to a fixed byte limit (512 bytes default), runs all text through `PathScrubber`, and formats deterministically.
- Returns `(formatted_text, feedback_truncated)` where `feedback_truncated` is `{"shown": int, "total": int} | None`; when truncated, appends a visible line (`"showing N of M failures"`) to the feedback text itself.
- Records its version in `treatments/<arm>/treatment.json` (`feedback_formatter_version`).

---

## 5. Scripted `stub` Agent & Required Contract Tests

This section describes the offline test agent and the contract tests every adapter must pass.

### Scripted `stub` Agent (Zero Domain Logic in `src/`)

The `stub` agent contains **zero** embedded solutions. It reads an explicit JSON file passed via `--stub-script <path>` (e.g., `examples/minimal-v1/stub_script.json`):
- Per-task entries: `{"task_id": "task_01", "files": {"app/__init__.py": "..."}, "fail_iterations": 0, "stall": null, "infra_error_at": null}`.
- Records `stub_script_sha256` in `treatments/<arm>/treatment.json`.
- Built-in fault-injection knobs (`fail_iterations`, `stall`, `infra_error_at`) drive engine integration tests for bounded smoke retries, gate feedback, stall exit `6`, infra exit `7`, and resume without extra fake adapters.
- `model` is `null` for `stub` (`--model` is required iff `--agent direct_api`).

### Shared Parametrized Contract Tests (`tests/contracts/`)

Each file below runs against both real and stub adapters:

- `test_workspace_contract.py` - prepare, commit, reset, `diff_stats`, clean export, history-preserving `init_from_commit`, pinned git identity.
- `test_agent_contract.py` - valid `AgentResult`, normalized `cached_tokens <= input_tokens`, `cold_per_task` session reset on `(task_id, attempt)` change, `context_overflow` and `infra_error`.
- `test_smoke_contract.py` - pass, syntax/runtime/missing-method failures, timeout, env-scrub check.
- `test_gate_contract.py` - pass, failure typing, `step_index=None` for non-step failures, fresh instance per scenario, result-file verdict channel (stray `print()` does not crash gate), regression `task_id` attribution, `supersedes`, empty active set fails, timeout, env-scrub check, opt-in `run_hook` exception -> `invariant`.
- `test_metrics_contract.py` - typed `MetricsResult`, never raises on failure (`available=False`).
- `test_engine_stub_integration.py` - full orchestration loop (create, atomic snapshot, bounded smoke retries, gate feedback, `infra_error`, `step_cap`/`token_cap`/`context_overflow`, resume without re-reading `--context`, `--fork-from`, report) using scripted `stub` + stub adapters.
