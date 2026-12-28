# RFC-0003: Agent Context & Architecture Governance

> **Status:** Draft (governance checks implemented, refactors open; see [section 7](#7-implementation-status-and-where-to-resume))
> **Date:** 2026-12-27
> **Baseline:** `main` @ `66baee6`
> **Related:** [RFC-0001](0001-testing-strategy.md) · [RFC-0002](0002-capability-roadmap.md) · [AGENTS.md](../../AGENTS.md) · [ADR index](../adr/README.md)

Most code in this repository is written by AI coding agents. This RFC covers three things:
1. Where the core design currently leaks.
2. How to keep the architecture small, safe, vendor- and adapter-agnostic, and extendable over the long run.
3. How to give agents the right context, so the design catches mistakes even when an agent never reads the docs.

---

## 1. Principle: Docs Explain, Checks Enforce

Agents miss documents: context is compacted, sessions are short, and different tools read different files. Each decision therefore needs three things, in this order of importance:

1. **A check that fails** when the decision is broken (CI). This is the only part every agent and every tool is guaranteed to hit.
2. **A short rule at the point of change** that explains why and names the check: a folder-level `AGENTS.md`, a hook message, or the test's failure message.
3. **The full explanation** (ADR, `architecture.md`) for humans and for agents that need the reason.

Stale or bloated agent context is a real cost, not a style issue. Published `agenttrial` experiments showed it: removing two stale tool names from an agent's guide cut total cost by about a fifth, and a deliberately bloated context arm cost almost three times as much as the lean arms. The same applies to the agents that develop this repository.

A decision is final only when it exists here as an **ADR plus the check that enforces it**. Proposals live in `docs/design/` and are not binding.

---

## 2. Where the Core Design Leaks Today

**What holds:**
- `contracts/` is a stdlib-only leaf.
- `core/` imports only the standard library and `contracts`.
- Four `import-linter` rules enforce the dependency direction.
- Adapters do not import each other.
- Adapters are wired only in the composition root (`cli.py`).
- Contract-surface and schema-hash snapshots guard changes.
- Run-log `extensions` is an open object. #35 used it to add four telemetry fields with no schema or contract change. That is the pattern to repeat.

**Leaks, ranked by future cost:**

1. **Agent and vendor settings live in the core treatment contract.**
   - `TreatmentSpec` and `RunConfig` carry `base_url*`, `api_key_env`, `provider`, `temperature`, `reasoning_effort`, `prompt_template_version`, `tool_set_version` and `stub_script_sha256`. `PricingSnapshot` is keyed by `(host, model)`.
   - The treatment schema went `v2 -> v3 -> v4` in one day for an agent setting and a fork field. Every future model setting would bump a core schema.
   - **Proposal (a future ADR, `treatment/v5`):**
     - Core identity stays in core: experiment, arm, adapter name and version, context blocks, session mode, feedback version, metrics collectors, fork origin.
     - Adapter settings move into an opaque **`agent_config`** owned by the adapter, which publishes its own `config_schema` and `config_version`. Core validates the mapping through the adapter, freezes it and hashes it.
     - Cost calculation moves into the agent adapter.
2. **The engine knows adapter names:** `"stub"` in two places, a `"local_git"` default, and `api_key` in `RunConfig`. It also always requests a metrics collector named `baseline_git`, so an out-of-tree adapter set for another language must register one under that name (found by the canary adapter in `tests/canary/`). Adapters should declare capabilities, and defaults belong in the composition root; "always-on collectors" should become a suite or composition-root choice.
3. **Core assumes Python:** `core/validator.py` checks `hooks.py` with `ast.parse`. Suite-specific validation belongs behind the gate or smoke adapter, for example an optional `validate_suite(config)`.
4. **The pipeline is fixed on paper but not in code:** `ExperimentEngine.run` is about 836 lines in a ~1,600-line `engine.py`. Make the documented stages explicit (stage objects or lifecycle hooks) before adding Pillar A features ([RFC-0002](0002-capability-roadmap.md)), with [RFC-0001](0001-testing-strategy.md) Layer 1 as the safety net.
5. **Adapter configs are untyped:** `SmokeCheck`, `Gate` and `Metrics` take `config: Any`. Use the same adapter-owned schema pattern as item 1.
6. **One stated rule was not enforced:** "adapters stay independent of one another" held by convention only. **Fixed with ADR-0010** (`import-linter` `independence` contract).

---

## 3. Stale or Missing Documentation

Stale docs act as wrong instructions to the next agent.

| Doc | Problem |
| --- | --- |
| [architecture.md section 6](../architecture.md#6-repository-layout--dependency-direction) | **Fixed with ADR-0010.** Was: the layout tree listed `treatment` `v1`-`v2` only and ADRs 0001-0006; `tests/` lacked `core/` and `skills/`; the `core/` module list omitted `treatment.py`, `registry.py`, `validator.py`, `snapshot.py`, `schemas.py`, `locks.py`. |
| [contracts.md](../reference/contracts.md) | **Fixed.** Was: the header still said it is normative "until PR #2 freezes contracts". It also stated core and adapters never exchange raw config, but three protocols take `config: Any`. |
| `llms.txt` | **Fixed with ADR-0010.** Was: "ADR-0001 to ADR-0006". |
| `.github/PULL_REQUEST_TEMPLATE.md` | **Fixed.** Was: "Phase 1 step / scope" no longer fit. |
| `CODEOWNERS` | **Fixed.** Was: existed both at the root and in `.github/`; GitHub reads only `.github/CODEOWNERS`, so the root file's protected paths were ignored. |

**Missing decisions or sections:**
1. Who owns which settings (core identity vs adapter config): leak 1 above.
2. A numeric definition of "small core" (budgets for module size, function length, complexity).
3. Language neutrality of core.
4. A compatibility policy for published run data. Proposal: readable forever, guarded by a fixture corpus ([RFC-0001](0001-testing-strategy.md) section 5).
5. An end-to-end "add an adapter" guide for contributors (`contracts.md` is a reference, not a recipe).
6. A testing reference in `docs/reference/` once [RFC-0001](0001-testing-strategy.md) is accepted.
7. A map from pipeline stage to code location (after the stage refactor).
8. A deprecation policy for CLI flags and adapter config fields.

---

## 4. Architecture Fitness Checks (Early Alerts)

Three alert levels:
- **Hard fail:** a boundary is broken.
- **Ratchet:** today's value is frozen in `tests/architecture/baseline.json`. It may only get better. Making it worse means editing the baseline in the same PR, which is visible in review and needs an ADR reference.
- **Trend:** numbers reported at each release; no fail.

| Goal | Check | Level |
| --- | --- | --- |
| Dependency direction | Existing 4 `import-linter` rules, plus: adapters independent of each other; `tests/acceptance` isolated from adapters; stdlib-only check extended from `contracts/` to `core/` | Hard fail |
| Core agnostic to vendors and adapters | Count of adapter names (`direct_api`, `stub`, `local_git`, `python_`) and vendor/transport terms (`base_url`, `api_key`, `temperature`, `reasoning`, `http`, provider names) in `core/` and `contracts/`. It may only go down | Ratchet |
| Core stays small | LOC per `core/` module, longest function, max cyclomatic complexity | Ratchet |
| Extension needs no core diff | Canary out-of-tree adapter ([RFC-0001](0001-testing-strategy.md) section 5) | Hard fail |
| Schemas stay stable | A schema diff check fails if a core schema gains a field matching the vendor term list; major bumps per release are tracked | Hard fail + trend |
| Contract changes are deliberate | A PR touching `contracts/`, `schemas/`, `tests/architecture/baseline.json`, or the contract/schema snapshots must cite an `ADR-` in its description (CI job) | Hard fail |
| Every ADR is enforced | ADRs gain an `Enforced by:` field (test names, or "review-only" with a reason); a test fails if it is missing or names a test that does not exist | Hard fail |
| Docs match code | "Doc facts" test: ADR index matches files; schema versions in `architecture.md` match `schemas/`; adapter table matches `AdapterRegistry`; `llms.txt` ADR range matches files | Hard fail |
| Invariants have checks | Every `INV-xx` in `AGENTS.md` names at least one existing check | Hard fail |
| Published data stays readable | Compatibility fixture corpus ([RFC-0001](0001-testing-strategy.md) section 5) | Hard fail |
| Long-run code health | Dogfooding: run the `python_ast` collector on `agenttrial` itself at each release and publish the trend (max CC, MI, duplication) | Trend |

`CODEOWNERS` with a single owner notifies but does not block an AI-written PR. The CI checks above are what block. Proposed: keep only `.github/CODEOWNERS` and add `src/agenttrial/core/` and `tests/architecture/`.

---

## 5. Agent Context

1. **`AGENTS.md` as numbered invariants**, each with its reason, its check, and where the thing belongs instead. Keep it under about 100 lines, because it loads in every session:
   ```text
   INV-03  Core is vendor- and adapter-agnostic.
           Why: new agents and models must not change core schemas (ADR-0004).
           Enforced by: tests/architecture/test_core_terms.py (ratchet), canary adapter test.
           If you think you need it: put it in the adapter's own config or in extensions.
   ```
   The last line matters most: it routes the agent to the correct design instead of only forbidding the wrong one.
2. **Folder-level `AGENTS.md` files** (with `CLAUDE.md` symlinks) in `src/agenttrial/core/`, `contracts/`, `adapters/` and `schemas/`, 5-10 lines each with only the local rules. Tools that support nested agent files load them when working in that folder.
3. **Change recipes** in `docs/guides/`, linked from `AGENTS.md`, for the common changes:
   - add a model or agent setting (adapter config, no core change);
   - add telemetry (`extensions`, as #35 did);
   - add an adapter;
   - add a CLI flag (docs, `cli.md`, `--json`);
   - change a schema (ADR, new version file, upcaster, snapshots, compatibility fixtures);
   - release.

   Agents take the shortest path unless the right path is written down.
4. **Contributor skills** in `.claude/skills/` next to the user skills: `add-adapter`, `change-schema`, `release`. They load only when relevant, so they add no always-on context.
5. **Editor hooks** (for example Claude Code `PostToolUse` on edits under `core/`, `contracts/`, `schemas/`) that run `lint-imports` and `tests/architecture` in a few seconds and show failures to the agent right away. Hooks are tool-specific early warnings; CI stays the gate for every tool.
6. **Optional architecture-review step before a PR:** a reviewer subagent or CI job that checks the diff against the invariant list. Advisory only; the deterministic checks stay authoritative.
7. **Generate facts instead of hand-writing them where possible** (layout tree, ADR index, schema list, adapter table, CLI flag table). Where that is too much work, the doc-facts test verifies them.

---

## 6. Suggested Order

1. Fix the stale docs (section 3) and add the doc-facts test so they stay fixed.
2. Invariant-style `AGENTS.md`, folder-level `AGENTS.md` files, change recipes (docs only).
3. Architecture checks: ratchets with today's baseline, adapter independence, ADR `Enforced by`, invariant mapping, the ADR-citation CI job. Together with [RFC-0001](0001-testing-strategy.md) as Pre-Wave-1.
4. The `agent_config` split ADR and the compatibility corpus, before any new model provider.
5. Engine stage refactor behind Layer 1, before Pillar A features.
6. Move `hooks.py` validation out of core before new languages.
7. Hooks, contributor skills, and the reviewer step once the checks exist for them to call.

---

## 7. Implementation status and where to resume

As of 2026-12-28. A progress note, not a rule.

**Done:**
- Stale docs fixed (section 3; PR #40), and the doc-facts test added so they stay fixed (`tests/architecture/test_doc_facts.py`, PR #43).
- Invariant-style `AGENTS.md`, folder-level `AGENTS.md` files, the gatekeeper skill and agent (ADR-0010).
- Architecture fitness checks (section 4): ratchets, ADR and invariant name resolution, doc facts (PR #43, `tests/architecture/`).
- The safety net the refactors rely on: RFC-0001 Layer 1, Layer 3, the compatibility corpus and the canary adapter (see RFC-0001 section 7).
- Leak 6 (adapter independence) fixed by ADR-0010.

**Done in the refactor pass (merged 2026-12-28):**
- `agent_config` split (leak 1): [ADR-0011](../adr/0011-adapter-owned-agent-config-and-treatment-v5.md), `treatment/v5` with an in-memory upcaster for `v1` to `v4`, pricing and cost moved into the `direct_api` adapter.
- Language-neutral `command` smoke check and gate ([ADR-0012](../adr/0012-language-neutral-command-adapters.md)) with Go, Java and TypeScript example suites, each run end to end by the stub agent and by a real model.
- Engine stage refactor (leak 4, first part): `ExperimentEngine.run` is split into stage functions; the longest function went from 829 to 166 lines.

**Open, in the order to do them** (each behind the tests above, small PRs, an ADR first where a `Protocol`, schema or invariant changes):
1. **Adapter names and defaults out of core (leak 2).** Move `stub`, `local_git` and the always-requested `baseline_git` collector to the composition root or to adapter capabilities. Success check: the canary registers no `baseline_git` stand-in and the Layer 1 suite is unchanged.
2. **Move `hooks.py` validation out of core (leak 3).** Success check: a non-Python suite validates with no Python assumption, and `tests/architecture/baseline.json` ratchet values go down.
3. **Typed adapter configs (leak 5)**, with the same adapter-owned schema pattern as `agent_config`.
4. **Finish the engine split (leak 4, rest):** `run` is still about 165 lines (target about 100).

**Governance polish, not started:**
- A CI job that requires an ADR citation on PRs touching `contracts/` or `schemas/`.
- An ADR that makes the architecture checks formally binding (ADR-0011).
- ADR-0010 still says INV-07 has no automated check; it is append-only history, so correct it with a later ADR note, not an edit.

**Release marker:** the hardening pass ends at the v0.6.1 release; its git tag is the "before the refactors" baseline. To compare behavior across the refactors, diff the corpus and acceptance results against that tag.
