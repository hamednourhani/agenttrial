# Schemas & Versioning

> **Status:** Authoritative schema specification (Seams 1 & 4)
> **Related docs:** [architecture.md](architecture.md) · [contracts.md](contracts.md) · [suite-authoring.md](suite-authoring.md) · [cli-and-workflows.md](cli-and-workflows.md) · [ADR-0002](adr/0002-versioned-schemas-and-in-memory-upcaster.md)

---

## 1. Schema Registry & In-Memory Upcaster

Suites and run logs are meant to be pinned in git and stay reproducible long after the runner evolves. Reading raw JSON directly breaks old commits or litters the engine with `if "old_field" in data:` branches.

`agenttrial` solves this with a single **Schema Registry + In-Memory Upcaster** pipeline applied to every versioned JSON/JSONL artifact:

```mermaid
flowchart LR
    A["Raw JSON / JSONL<br/>(schema_version: N)"] --> B["Schema Registry<br/>validate against vN.schema.json"]
    B -->|invalid| X["Fail fast with structured<br/>field-level errors"]
    B -->|valid| C["In-Memory Upcaster Chain<br/>v1 -> v2 -> ... -> latest"]
    C --> D["Typed Canonical Model<br/>(e.g. SuiteSpec)"]
    D --> E["Core Engine / Report / Skill"]
```

**Hard rules:**
- Every schema file lives in `schemas/<kind>/v<N>.schema.json` and requires `"schema_version"` (integer).
- The core engine, adapters, and report generator **never** consume raw JSON dicts — only typed canonical objects.
- When `v2` is introduced later, existing `v1` suites and `v1` run logs continue executing and rendering untouched without forcing user migrations.
- `examples/minimal-v1/` acts as a living CI fixture proving `v1` still validates and runs end-to-end.

---

## 2. Overview of All Four Schemas

| Schema File | File It Governs | Direction | Purpose & Primary Consumers |
| --- | --- | --- | --- |
| `schemas/suite/v1.schema.json` | `<suite>/suite.json` | **Input** | Contract for a treatment-neutral Suite Pack (`runtime`, `tasks`, `smoke_check`, `gate`, optional `metrics`). Used by `validate`, `inspect`, `SuiteResolver`, and future suite-authoring skills. |
| `schemas/provenance/v1.schema.json` | `snapshot/provenance.json` | **Output** | Immutable origin record linking `experiment_id` to decoupled suite identity (`suite_id`, `git_commit`, `git_dirty`, `sha256`) and runner identity (`name`, `version`, `git_commit`). Used by `status`, `report`, and reproducibility checks. |
| `schemas/treatment/v1.schema.json` | `treatments/<arm>.json` | **Output** | Exact per-arm treatment config (`agent_adapter`, `model`, caps, selected metrics collectors, and ordered copied `--context` files + `sha256`). Used to verify resume consistency and fair A/B comparison. |
| `schemas/run-log/v1.schema.json` | `run-log.jsonl` | **Output** | Discriminated event stream (`oneOf` on `event_type`: `task_started`, `iteration_finished`, `task_finished`, `experiment_note`). Minimal deterministic `report` reads `task_finished`; humans and AI analysis skills inspect the full stream + `extensions`. |

---

## 3. Input Schema: `schemas/suite/v1.schema.json` (`suite.json`)

### Field Reference

| Field | Required | Type | Semantics & Notes |
| --- | --- | --- | --- |
| `schema_version` | Yes | `integer` (`1`) | Selects validator and starting point in the upcaster chain. |
| `suite_id` | Yes | `string` (kebab-case) | Stable machine identifier (e.g., `b2b-retail-py`). |
| `name` | Yes | `string` | Human-readable title for CLI output and reports. |
| `description` | No | `string` | Short summary of domain scope and what the suite tests. |
| `runtime` | Yes | `object` | Target runtime metadata (Phase 1: `language: "python"`, `package_name`). |
| `standing_brief` | No | `string` (rel. path) | Neutral brief shared identically with all arms (never a treatment context file). |
| `tasks` | Yes | `object` | `{ dir, order }` — relative directory of blind task prompts and ordering rule (Phase 1: `"filename"`). |
| `smoke_check` | Yes | `object` (`type`-discriminated) | Phase 1: `type: "python_callable"`, `target: "<module>:<callable>"`, optional `expect_method`. |
| `gate` | Yes | `object` (`type`-discriminated) | Phase 1: `type: "python_in_process"`, `scenarios_dir`, `entrypoint: "<module>:<callable>"`, optional `invariant_hook: "<file>:<fn>"`. |
| `metrics` | No | `object` (`type`-discriminated) | Phase 1: `type: "python_ast"`, `config: "<rel. path>"`. Optional; omitting runs only universal default (`baseline_git`) or skips gracefully. |

**Explicitly excluded from `suite.json`:**
- Treatment inputs (`context`, `guides`, skills, model names, token caps) — these belong at run time so suites remain treatment-neutral (`additionalProperties: false` rejects them).
- Hardcoded freeze hashes (`suite_sha256`) — git commit SHA is the suite pin; the computed content fingerprint is logged automatically in `snapshot/provenance.json`.
- Runner-internal paths or output directories.

### Concrete `v1` Example (`b2b-retail-py`)

```json
{
  "schema_version": 1,
  "suite_id": "b2b-retail-py",
  "name": "B2B Retail Supply Chain (Python)",
  "description": "37-task longitudinal black-box suite for a stateful B2B inventory and order engine.",
  "runtime": {
    "language": "python",
    "package_name": "b2b_retail"
  },
  "standing_brief": "standing_brief.md",
  "tasks": {
    "dir": "tasks",
    "order": "filename"
  },
  "smoke_check": {
    "type": "python_callable",
    "target": "b2b_retail:create_system",
    "expect_method": "handle"
  },
  "gate": {
    "type": "python_in_process",
    "scenarios_dir": "scenarios",
    "entrypoint": "b2b_retail:create_system",
    "invariant_hook": "hooks.py:audit_invariants"
  },
  "metrics": {
    "type": "python_ast",
    "config": "fitness.json"
  }
}
```

### Additive Future Extension Example (Non-Breaking)

Because `smoke_check`, `gate`, and `metrics` use explicit `"type"` discriminators, adding TypeScript or HTTP black-box testing later adds new variants **without breaking any `v1` Python suite**:

```json
{
  "smoke_check": {
    "type": "shell_command",
    "cmd": "npm run build"
  },
  "gate": {
    "type": "http_blackbox",
    "scenarios_dir": "scenarios",
    "start_cmd": "npm start",
    "base_url": "http://127.0.0.1:8080"
  },
  "metrics": {
    "type": "ts_ast",
    "config": "fitness.json"
  }
}
```

---

## 4. Output Schema: `schemas/provenance/v1.schema.json` (`snapshot/provenance.json`)

Decouples **suite identity** from **runner identity** so fixing a runner bug never makes a suite look modified, and evolving a suite repo never obscures which runner version produced a run.

```json
{
  "schema_version": 1,
  "experiment_id": "exp_20261224_a1b2c3",
  "created_at": "2026-12-24T17:15:00Z",
  "suite": {
    "suite_id": "b2b-retail-py",
    "schema_version": 1,
    "source_label": "b2b-retail-py",
    "git_commit": "a1b2c3d4e5f6",
    "git_dirty": false,
    "sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
  },
  "runner": {
    "name": "agenttrial",
    "version": "0.1.0",
    "git_commit": "deadbeef1234"
  }
}
```

> **Privacy constraint:** `source_label` stores only a sanitized identifier (e.g., suite directory basename or `suite_id`) — **never** a workstation absolute path.

---

## 5. Output Schema: `schemas/treatment/v1.schema.json` (`treatments/<arm>.json`)

Captures the exact treatment configuration for one arm, including ordered references and SHA-256 digests for all copied `--context` files under `treatments/<arm>/context/`.

```json
{
  "schema_version": 1,
  "experiment_id": "exp_20261224_a1b2c3",
  "arm": "guided",
  "agent_adapter": "direct_api",
  "model": "deepseek-flash",
  "max_iters": 10,
  "max_task_tokens": 8000000,
  "metrics_collectors": ["baseline_git", "python_ast"],
  "context": [
    {
      "order": 1,
      "label": "AGENTS.md",
      "snapshot_path": "treatments/guided/context/01_AGENTS.md",
      "sha256": "3b7c001122334455"
    },
    {
      "order": 2,
      "label": "rules/architecture.md",
      "snapshot_path": "treatments/guided/context/02_architecture.md",
      "sha256": "8e12aabbccddeeff"
    }
  ]
}
```

When resuming an existing `(arm, run_id)`, `agenttrial` verifies the active flags and context hashes match `treatments/<arm>.json` so arms cannot silently drift mid-run.

---

## 6. Output Schema: `schemas/run-log/v1.schema.json` (`run-log.jsonl`)

### Event-Stream Design (`oneOf` on `event_type`)

`run-log.jsonl` is an append-only JSON Lines event stream. Every line shares a **7-field envelope**:

```text
schema_version · event_type · timestamp · experiment_id · arm · run_id · task_id
```

Four core event types cover the full lifecycle:

| `event_type` | When Emitted | Key Fields |
| --- | --- | --- |
| `task_started` | Before the first agent turn on a task | `base_commit` |
| `iteration_finished` | After each agent attempt (+ smoke check + gate) | `iteration`, `input_tokens`, `output_tokens`, `cached_tokens`, `cost_usd`, `duration_ms`, `tool_calls`, `smoke_passed`, `gate_passed`, `failure_class`, `extensions` |
| `task_finished` | Once when the task passes or stalls | `passed`, `first_try`, `stop_reason`, `iterations`, `active_passed`, `active_total`, `regression_task_ids`, summed tokens/`cost_usd`/`duration_ms`, optional `metrics` |
| `experiment_note` | Optional lifecycle marker (resume, cap override, etc.) | `note_kind`, `message`, optional `details` |

### Concrete Example Sequence

```json
{"schema_version":1,"event_type":"task_started","timestamp":"2026-12-24T17:16:00Z","experiment_id":"exp_20261224_a1b2c3","arm":"guided","run_id":"run-01","task_id":"task_01","base_commit":"1111aaaa"}
{"schema_version":1,"event_type":"iteration_finished","timestamp":"2026-12-24T17:16:42Z","experiment_id":"exp_20261224_a1b2c3","arm":"guided","run_id":"run-01","task_id":"task_01","iteration":1,"input_tokens":18400,"output_tokens":2100,"cached_tokens":12000,"cost_usd":0.0042,"duration_ms":42100,"tool_calls":9,"smoke_passed":true,"gate_passed":true,"failure_class":null,"extensions":{}}
{"schema_version":1,"event_type":"task_finished","timestamp":"2026-12-24T17:16:43Z","experiment_id":"exp_20261224_a1b2c3","arm":"guided","run_id":"run-01","task_id":"task_01","passed":true,"first_try":true,"stop_reason":"passed","iterations":1,"active_passed":3,"active_total":3,"regression_task_ids":[],"input_tokens":18400,"output_tokens":2100,"cached_tokens":12000,"cost_usd":0.0042,"duration_ms":42100,"metrics":{"baseline_git":{"available":true,"files_changed":3,"loc_added":142}}}
```

### Enforcement & Reporting Split
- **On write:** `EventLogger` accepts *only* typed event dataclasses (never raw dicts).
- **Minimal deterministic report (code):** The built-in `agenttrial report` command filters strictly for `task_finished` rows to deterministically compute summary tables (`pass/total`, `first-try`, `cost_usd`, tokens, wall time, regressions) — ignoring unknown future `extensions`.
- **Deep analysis (humans & AI agents):** Because `schemas/run-log/v1.schema.json` is committed in the repo and `iteration_finished` + `extensions` are preserved in the same file, engineers and AI analysis skills can investigate per-iteration retries, failure classes, tool calls, and cost spikes without guessing field names.

---

## 7. Hard Privacy & Portability Constraint

Machine-local absolute workstation paths (user home directories, absolute checkout prefixes) MUST **never** be persisted into:
- `snapshot/provenance.json`
- `treatments/<arm>.json` or `treatments/<arm>/context/` metadata
- `run-log.jsonl`
- generated `README.md`

Persist only sanitized relative paths, repo-relative identifiers, git commit SHAs, and content SHA-256 digests.

---

## 8. Mandatory Phase 1 Schema & Hygiene Tests (`tests/schemas/`)

1. **Suite schema validation:** Valid `v1` fixtures (`examples/minimal-v1/suite.json`) pass; invalid manifests fail fast with structured field-level errors (missing/unknown `schema_version`, unknown adapter `type`, `../` traversal, unexpected treatment fields like `context`/`guides`).
2. **Output schema validation:** Validate every emitted `snapshot/provenance.json`, `treatments/<arm>.json`, and every `run-log.jsonl` line across all 4 event types + namespaced `extensions`.
3. **In-memory upcaster tests:** Register a simulated `v2` schema and verify `v1` suites and `v1` event streams upcast cleanly to identical canonical objects.
4. **Deterministic minimal report test:** Verify `report` reads only `task_finished` rows and handles arbitrary N arms × K runs and unknown `extensions`.
5. **Path-sanitization contract test:** Execute the full pipeline from a nested temporary directory and assert zero workstation absolute/home paths appear in any persisted artifact.
6. **Zero-domain-leak test:** Static check confirming `src/agenttrial/` contains no real-suite identifiers (e.g., `b2b_retail`, `exp01`).
