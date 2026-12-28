# RFC-0001: Contract-Boundary & Acceptance Testing Strategy

> **Status:** Draft (largely implemented; see [section 7](#7-implementation-status))
> **Date:** 2026-12-27
> **Baseline:** `main` @ `66baee6` (after #35, `134` tests)
> **Related:** [RFC-0003](0003-agent-context-and-governance.md) (architecture fitness checks) · [architecture.md](../architecture.md) · [contracts.md](../reference/contracts.md)

---

## 1. Goal & 3-Layer Hexagonal Test Pyramid

Protect the core orchestration engine **independently of which concrete adapters exist today or arrive later** (other languages, containers, other model providers, LLM judges). Adding or swapping an adapter should only require passing its contract suite, never rewriting engine tests.

The pyramid guards **behavior**. It does not by itself guard **extendability**: a change such as `if treatment.agent == "<vendor>": ...` inside the engine would pass every behavioral test. Section 5 adds tests for extendability, and [RFC-0003](0003-agent-context-and-governance.md) adds architecture fitness checks.

```mermaid
flowchart TD
    L3["Layer 3: Thin Real-Wiring Smoke Tests<br/>Subprocess CLI binary + loopback mock-HTTP direct_api E2E"]
    L2["Layer 2: Per-Adapter Contract Suites<br/>Shared Fake Kit AND every real adapter parametrized together"]
    L1["Layer 1: Engine Boundary Acceptance Suite (tests/acceptance/)<br/>100% adapter-independent (5 contract fakes only)"]

    L3 --> L2
    L2 --> L1
```

- **Layer 1 (`tests/acceptance/`):** exercises every system requirement strictly through the 5 `Protocol` contracts (`Workspace`, `Agent`, `SmokeCheck`, `Gate`, `Metrics`) using fast in-memory fakes: zero `git`, zero child processes, zero HTTP, zero Python-suite assumptions. It asserts only on **public outputs** (run-log events, files, exit codes, `REPORT.md`), never on engine internals, so the engine can be refactored without rewriting it.
- **Layer 2 (contract suites):** runs both the shared Fake Kit and every concrete adapter through the same parametrized contract tests, so fakes never drift from real behavior.
- **Layer 3 (thin wiring):** just enough real end-to-end coverage to catch CLI argument wiring, `AdapterRegistry`, packaged `_resources/`, cross-process locking, and HTTP transport bugs (such as the pre-`v0.3.1` `--log-http` gap).

---

## 2. Current Coverage Audit

| Suite | Count | What It Covers | Gap |
| --- | ---: | --- | --- |
| `tests/contracts/` | ~46 | Adapter `Protocol` invariants (`direct_api`, `stub`, `local_git`, `python_*`), `contract_surface.json`, stdlib-only check, hygiene/denylist | Private engine fakes are not run through these tests |
| `tests/core/` | 10 | `Snapshotter`, `SuiteResolver`, `PathScrubber`, `RunLock`, `FeedbackFormatter`, `EventLogger`, `AdapterRegistry`, `--log-http` formatting | Unit-level only |
| `tests/integration/test_engine_stub_integration.py` | 11 | `ExperimentEngine` with private fakes and `StubAgent`, 13 no-silent-degradation rows | Several state transitions, blind-delivery assertions, multi-arm/multi-run isolation, crash recovery, snapshot tamper, full privacy scan |
| `tests/integration/test_cli_and_report.py` | 17 | In-process `cli.main()` with real `local_git` + Python adapters and `--agent stub` | Never invokes the real `agenttrial` binary; never runs `CLI -> Engine -> DirectApiAgent` over HTTP |
| `tests/schemas/` | ~41 | Schema hashes, `v1 -> v4` upcasters, forward-schema guard, docs links/examples/CLI parse | No corpus of real published run data |
| `tests/skills/` | 9 | Bundled `suite-design` and `run-experiment` skill invariants | None |

**Boundary gaps:**
1. No `CLI -> Engine -> DirectApiAgent` HTTP end-to-end test (mock loopback server).
2. No subprocess binary black-box test (exit codes `0-7`, `--json` stdout/stderr purity, wheel `_resources/`, two-process `flock` contention).
3. Engine fakes are unverified private helpers.
4. No single requirements-driven acceptance suite independent of concrete adapters.
5. No test that adding an adapter needs zero core changes (see section 5).

---

## 3. Layer 1: Engine-Boundary Requirements to Lock Down

1. **Shared contract-verified Fake Kit:** promote `_FakeWorkspace`, `_FakeSmoke`, `_FakeGate`, and `_FakeMetrics` out of `test_engine_stub_integration.py` and parametrize the contract tests against both fakes and real adapters. Proposed home: `src/agenttrial/testing/` (shipped), so out-of-tree adapters can run the same contract suite (see section 5.2).
2. **Full turn-result state-transition matrix** ([architecture.md section 3](../architecture.md#3-fixed-longitudinal-pipeline--bounded-inner-loop)):
   - `auto_smoke_retries == 0` skips the smoke check completely.
   - Exhausted smoke retries still proceed to `Gate`.
   - `infra_error`, `token_cap`, `step_cap`, and `context_overflow` occurring inside a smoke retry turn.
   - Mid-loop `token_cap` before starting the next iteration.
   - `max_iters` exhaustion stops the arm before the next task.
   - Multi-iteration `gate_feedback` -> regression -> pass loop with exact `failure_class` and `regression_task_ids`.
3. **Blind delivery & frozen `--context`:** on every `AgentRequest`, the workspace contains no `scenarios/`, `hooks.py`, or future task files; the prompt contains only the current task; `--context` blocks arrive in frozen order across tasks and resumes.
4. **Multi-arm / multi-run isolation & `--tasks` slicing:** N arms x K runs, single-task and range `--tasks`, with zero cross-arm or cross-run state leakage.
5. **Crash recovery & honest cost accounting:** a partial `iteration_finished` without `task_finished`; resume resets the workspace to `base_commit`, increments `attempt`, and `REPORT.md` sums both crashed and completed iterations.
6. **Snapshot tamper & fork rollback:** mutating `snapshot/` fails before `Agent.run_turn` is called; a failed cross-experiment fork rolls back cleanly; `suite_sha256` mismatch, unpassed fork target, and held source lock fail with the expected error types.
7. **End-to-end privacy & report determinism:** inject synthetic host paths and secret tokens into prompts, errors, smoke summaries, gate failures, and metrics outputs; assert zero leaks across `run-log.jsonl`, `treatments/`, `REPORT.md`, and `.logs/`; byte-identical `REPORT.md` on repeated generation.

**Isolation rule:** an `import-linter` contract forbids `tests/acceptance` from importing `agenttrial.adapters` or private engine names.

---

## 4. Layer 3: Thin Real-Wiring Smoke Tests

1. **Subprocess CLI black-box test:** invoke the real `agenttrial` executable (`subprocess.run`) against `minimal-v1` with `--agent stub`; verify exit codes `0-7`, `--json` stdout purity (logs on stderr only), packaged `_resources/` resolution, and real OS-level `flock` contention between two concurrent processes.
2. **Loopback mock-HTTP `direct_api` end-to-end test:** start an ephemeral local `http.server` that answers like an OpenAI-compatible endpoint with scripted tool calls, and run the CLI through `AdapterRegistry -> ExperimentEngine -> DirectApiAgent -> EventLogger -> REPORT.md`, asserting prompts, tool calls, retries, pricing, the `--log-http` wire log, `extensions["direct_api"]`, and report totals. A manual version of this test verified #35 (scripted tool calls including missing files, `./` paths, an absolute path, and `search_files` on a file); it can be turned into the automated test directly.

Both are offline, deterministic, and fast (target under 5 seconds), with zero network access.

---

## 5. Testing Extendability, Not Only Behavior

1. **Canary out-of-tree adapter:** a test-only plugin package with a new `Agent` and a `Gate` for a fake non-Python "language". It imports only public API (`agenttrial.contracts` plus the registry), registers itself, and runs the Layer 1 scenarios. If adding something like it ever requires a core change, the design has regressed and the test fails.
2. **Shipped contract kit:** fakes and parametrized contract tests in `src/agenttrial/testing/`, so out-of-tree adapters can prove conformance with the same suite. This kit is effectively the extension API.
3. **Backward-compatibility corpus:** freeze published run data (`run-log.jsonl`, `treatment.json`, snapshot hash) written by runner versions `v0.1` to the current release as fixtures. `report`, `status`, and `--fork-from` must read all of them. Published results must never be orphaned by a runner change.
4. **Engine mutation testing:** run mutation testing (for example `mutmut`) on the turn-result state machine weekly or per release, not per PR, to check that Layer 1 actually catches broken transitions.
5. **Enforced time budgets:** Layer 1 and Layer 3 runtime budgets are checked (duration assertion or `pytest-timeout`) so the fast gate stays fast.

**Scope note:** "never gate on internal structure" is a rule for the *experiments* `agenttrial` runs on coding agents. Architecture tests on `agenttrial`'s own code are a separate, legitimate form of governance (see [RFC-0003](0003-agent-context-and-governance.md)).

---

## 6. Open Decisions (with recommendations)

1. **Sequencing:** build Layer 1 + Layer 3 + section 5 items 1-3 **before** the next engine feature wave. They are the safety net for the engine stage refactor proposed in [RFC-0003](0003-agent-context-and-governance.md).
2. **Fake Kit location:** `src/agenttrial/testing/` (shipped) rather than `tests/fakes.py`.
3. **Default gate membership:** Layer 1, Layer 3, and the canary run in `scripts/check.sh` with enforced time budgets. Mutation testing and trend reports run outside the per-PR gate.

---

## 7. Implementation status

As of 2026-12-28 (the hardening pass before the v0.6.1 release). This section records what exists, where, and what was deliberately left out. It is a progress note, not a rule: the binding rules are the ADRs, `docs/reference/`, and `AGENTS.md`.

**Layer 1 (`tests/acceptance/`), all seven requirements of section 3 are in place** (PRs #45 to #49):

| Section 3 item | Where |
| --- | --- |
| 1. Shared Fake Kit | `tests/fakekit/` (kept in `tests/`, see open decision 2 below); the contract tests run the kit too |
| 2. Turn-result state matrix | `test_turn_result_state_matrix.py` (every row of the architecture.md section 3 table) |
| 3. Blind delivery and frozen context | `test_blind_delivery.py`, `test_context_blocks.py`, `test_feedback_blind_delivery.py` (gate-feedback turns) |
| 4. Multi-arm and multi-run isolation, `--tasks` | `test_arm_and_run_isolation.py` |
| 5. Crash recovery and cost accounting | `test_resume_and_recovery.py` |
| 6. Snapshot tamper and fork rollback | `test_snapshot_integrity_and_forks.py` |
| 7. Privacy and report determinism | `test_privacy_and_report_determinism.py` |

The isolation rule is enforced by `tests/architecture/test_acceptance_isolation.py` (it also covers `tests/fakekit/` and `tests/canary/`).

**Layer 3 (`tests/wiring/`)** is in place (PR #44): the real executable, and a loopback `direct_api` endpoint on 127.0.0.1.

**Section 5 (extendability):**

| Item | Status |
| --- | --- |
| 1. Canary out-of-tree adapter | Done, `tests/canary/` (PR #50). It found that the engine always requests a collector named `baseline_git` (tracked in RFC-0003 section 2, item 2). |
| 2. Shipped contract kit | Not done. Decision: the kit stays in `tests/` for now; ship it as `src/agenttrial/testing/` when outside adapter authors need it. |
| 3. Backward-compatibility corpus | Done, `tests/compat/` (PR #50): real runs from every release `v0.1.0` to `v0.6.0`, plus per-release `direct_api` runs against a loopback fake provider. Frozen by a hash manifest; add a tag when the saved format changes, never edit or delete one. |
| 4. Engine mutation testing | Not automated. Every acceptance and compat PR was mutation-checked by hand (break the engine, confirm a named test fails, revert). Run an automated tool after the engine stage refactor. |
| 5. Enforced time budgets | Not done. `scripts/check.sh` takes about two minutes (267 tests); the wiring tests alone add about 17s against the 5s target in section 4. Add a budget when the suite passes about 2.5 minutes. |

**Known gaps** (none block the refactors):
- Layer 2: the per-adapter contract suites run the kit, but this RFC has not been re-audited to confirm every real adapter is parametrized alongside it.
- The corpus has no run where a provider error ended a task, no crashed or resumed attempt, and no treatment with context files.
- The blind-delivery assertions use string markers, not the full text of real scenarios or hooks.
- Wheel packaging (`_resources/`) and exit codes 1, 6 and 7 through the real executable are not exercised.
- The placeholders `<TMP>` and `<WORKSPACE>` are not asserted to appear in scrubbed output (the privacy tests assert that the raw values are gone).

**Open decisions (section 6), resolved:** 1. Sequencing: followed (Layer 1, Layer 3, and section 5 items 1 and 3 landed before any engine refactor). 2. Fake Kit location: `tests/fakekit/`, not shipped. 3. Gate membership: Layer 1, Layer 3, the compat corpus and the canary run in `scripts/check.sh`; mutation testing and time budgets are not in the gate yet.
