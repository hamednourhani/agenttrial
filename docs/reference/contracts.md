# Reference: Contracts & Adapter Registry

> **Status:** Normative until PR #2 freezes `src/agenttrial/contracts/` as code, then code is the source of truth and this file keeps semantics only.
> **Read this when:** Editing `src/agenttrial/contracts/`, `AdapterRegistry`, or any adapter boundary.
> **Source of truth:** This file (pre-PR #2), then `src/agenttrial/contracts/*.py`.

---

## 1. Phase 1 Adapter Table (Canonical Home)

Phase 1 ships **one concrete implementation** per seam (plus `python_ast` alongside `baseline_git`, and a `stub` agent for offline runs and contract tests):

| Contract | Adapter Name | Purpose | Spec |
| --- | --- | --- | --- |
| `Workspace` | `local_git` | Isolated local git repo under `.workspaces/<arm>/<run_id>/`, clean export, fork | [../adapters/local-git.md](../adapters/local-git.md) |
| `Agent` | `direct_api` | OpenAI-compatible chat-completions agent with 6 file tools | [../adapters/direct-api.md](../adapters/direct-api.md) |
| `Agent` | `stub` | Deterministic offline agent for quickstart and engine tests | (this file, §5) |
| `SmokeCheck` | `python_callable` | Fresh child Python subprocess compile/import/boot check | [../adapters/python-callable-smoke.md](../adapters/python-callable-smoke.md) |
| `Gate` | `python_subprocess` | Fresh child Python subprocess cumulative black-box gate | [../adapters/python-subprocess-gate.md](../adapters/python-subprocess-gate.md) |
| `Metrics` | `baseline_git` | Always-on language-agnostic git/LOC/churn metrics | [../adapters/metrics-collectors.md](../adapters/metrics-collectors.md) |
| `Metrics` | `python_ast` | Per-task Python AST structure/complexity metrics | [../adapters/metrics-collectors.md](../adapters/metrics-collectors.md) |

Phase 2+ ideas (external CLI agents, Agent Bundles/Profiles, entry-point plugin discovery) live exclusively in [../roadmap.md](../roadmap.md).

---

## 2. Typed Request / Result Dataclasses

All `contracts/` types are stdlib-only, frozen dataclasses. Core and adapters exchange **only typed dataclasses**, never raw `dict[str, Any]` config blocks.

### Universal Telemetry & Errors

```python
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

SessionMode = Literal["continuous", "cold_per_task"]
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
StopReason = Literal[
    "passed",
    "max_iters",
    "token_cap",
    "step_cap",
    "infra_error",
]

@dataclass(frozen=True)
class DiffStats:
    files_changed: int
    lines_added: int
    lines_deleted: int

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
    extensions: dict[str, Any] = field(default_factory=dict)
```

Token normalization rule:
- `input_tokens` **always** includes `cached_tokens` (`cached_tokens <= input_tokens`). Adapters talking to providers that exclude cache reads from `input_tokens` MUST add cached tokens before returning `ExecutionTelemetry`.
- Uncached prompt tokens = `input_tokens - cached_tokens`.
- `cost_usd` is `None` when provider/model pricing is unknown; reports render `n/a`, never `$0`.

### Agent

```python
@dataclass(frozen=True)
class AgentRequest:
    task_id: str
    kind: TurnKind                        # "task" | "gate_feedback" | "smoke_feedback"
    iteration: int                        # 1-based outer iteration
    workspace_path: Path
    prompt: str                           # Task prompt or formatted feedback
    standing_brief: str | None
    context_blocks: tuple[tuple[str, str], ...]   # Ordered (relative_label, content)
    max_response_tokens: int              # Per-response output token cap
    remaining_tokens: int | None          # Remaining per-task budget (input + output)
    step_cap: int                         # Max tool-loop steps per turn
    session_mode: SessionMode = "continuous"
```

Contract rules:
- **No `smoke` callback:** `AgentRequest` intentionally carries no smoke-check handle; smoke runs exclusively as the post-turn harness stage.
- **`session_mode` default:** Default is `"continuous"` (the runner imposes no forced memory wipe; stateless adapters naturally behave like cold start). `"cold_per_task"` is an explicit opt-in via `--session-mode cold_per_task`. If an adapter cannot honor the requested mode, it fails fast at startup with exit `2`.
- **Infra vs stall:** `AgentResult` sets `infra_error: str | None` for provider 5xx/rate-limit/network failures (mapped to `stop_reason = "infra_error"`, exit `7`).

```python
@dataclass(frozen=True)
class AgentResult:
    telemetry: ExecutionTelemetry
    stop_reason: Literal["completed", "step_cap", "token_cap", "infra_error"]
    infra_error: str | None = None
```

### Smoke Check & Gate

```python
@dataclass(frozen=True)
class SmokeResult:
    passed: bool
    kind: Literal["ok", "boot_syntax", "boot_runtime", "timeout", "crash"]
    summary: str                          # Neutral boot error text (size-capped, path-scrubbed)
    wall_time_ms: int

@dataclass(frozen=True)
class Failure:
    kind: FailureKind
    task_id: str
    scenario: str
    step_index: int | None                # None for boot/timeout/crash; -1 invariant; -2 perf_budget
    expected: str                         # Pre-stringified, size-capped, path-scrubbed
    actual: str                           # Pre-stringified, size-capped, path-scrubbed

@dataclass(frozen=True)
class GateResult:
    passed: bool                          # True iff total active scenarios > 0 and failures is empty
    active_total: int
    active_passed: int
    failures: tuple[Failure, ...]
    passed_ids: tuple[str, ...]
    failed_ids: tuple[str, ...]
    superseded_ids: tuple[str, ...]
    wall_time_ms: int
```

### `failure_class` Derivation (Core-Owned)

`core/` derives a single `failure_class` for `iteration_finished` from `GateResult.failures` using this precedence (highest first):
1. `timeout` (if any failure has `kind == "timeout"`)
2. `boot_syntax` (if any failure has `kind == "boot_syntax"`)
3. `boot_runtime` (if any failure has `kind in {"boot_runtime", "crash"}`)
4. `regression` (if any failure has `failure.task_id != current_task_id`)
5. `semantic` (otherwise: `step_mismatch`, `raised`, `bad_response`, `invariant`, `perf_budget`)

There is **zero** domain-specific string matching (no `unregistered_op`) inside `core/`.

### Metrics

```python
@dataclass(frozen=True)
class MetricsResult:
    collector: str                        # e.g. "baseline_git", "python_ast"
    available: bool                       # False if collector failed (never fails the task)
    values: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
```

---

## 3. The Five `Protocol` Boundaries

Each adapter registers:
- `config_type`: a frozen dataclass with `from_dict(data: dict[str, Any]) -> ConfigT`
- `config_schema`: a JSON Schema object used by `AdapterRegistry` to validate its `suite.json` config block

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

---

## 4. `AdapterRegistry` & Core-Owned `FeedbackFormatter`

### `AdapterRegistry` (Explicit In-Process)
- Maps `(contract_kind, type_name) -> AdapterRegistration(factory, config_type, config_schema)`.
- Validates every `suite.json` capability block (`smoke_check`, `gate`, each item in `metrics[]`) against the registered adapter's `config_schema` and parses it into `config_type`.
- Core never receives or forwards raw `dict[str, Any]` config blocks to adapters.
- Unknown `type_name` fails fast with exit `2` (or `3` during `validate`).

### Core-Owned `FeedbackFormatter`
- Single core implementation shared by every `Gate` adapter so feedback is identical and symmetric across arms.
- Caps output at **15 failures** per turn.
- Caps each individual string field (`expected`, `actual`, error text) to a fixed byte limit so one huge value cannot blow up the prompt.
- Runs all strings through `PathScrubber` before formatting.
- Deterministic ordering (matches `GateResult.failures`).
- Exposes `version: str` (recorded in `treatments/<arm>.json` as `feedback_formatter_version`).

---

## 5. Required Contract Tests (`tests/contracts/` & `tests/integration/`)

Every contract boundary is verified with a **shared parametrized pytest suite** executed against both the real adapter and a minimal stub adapter:

- `test_workspace_contract.py` - prepare, commit, reset, `diff_stats`, clean export (no `.git`/bytecode), `init_from_commit` fork copy, pinned git identity.
- `test_agent_contract.py` - valid `AgentResult`, normalized `cached_tokens <= input_tokens`, honors `session_mode`, surfaces `infra_error` cleanly.
- `test_smoke_contract.py` - pass, syntax failure, runtime failure, timeout, env-scrub check (provider key not visible inside subprocess).
- `test_gate_contract.py` - pass, failure typing, regression `task_id` attribution, `supersedes`, empty active set fails, timeout, env-scrub check, hook exception maps to `Failure(kind="invariant")`.
- `test_metrics_contract.py` - returns typed `MetricsResult`, never raises on failure (`available=False`).
- `test_engine_stub_integration.py` - runs the full orchestration loop (create, snapshot, bounded smoke retries, gate feedback, resume after stall with changed limits, fork, report) using **100% stub adapters** and zero network/API calls.

The `stub` agent is a built-in deterministic `Agent` adapter registered alongside `direct_api` so both CI and the README offline quickstart run end-to-end with zero API keys.
