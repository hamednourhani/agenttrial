# ADR-0010: Invariant-Based Contributor Governance & Pre-PR Gatekeeper

- **Status:** Accepted
- **Date:** 2026-12-27
- **Enforced by:** `import-linter` contracts in `pyproject.toml` (including the adapter `independence` contract), `tests/scripts/test_require_gatekeep.py`, `tests/skills/test_suite_design_skill.py` (vendor-neutral skill text), `tests/schemas/test_docs_integrity.py`, and the checks named per invariant in [AGENTS.md](../../AGENTS.md).

## Context
Most code in this repository is written by AI coding agents. Agents miss documents (context compaction, short sessions, different tools reading different files) and take the shortest path unless the right one is written down. Several problems had appeared:
- The 10 core principles in `AGENTS.md` were prose with no link to the checks behind them.
- "Adapters stay independent of one another" was documented but not enforced.
- Agent and vendor settings had been added to the core treatment contract, which caused two treatment major versions in one day ([RFC-0003](../design/0003-agent-context-and-governance.md) section 2).

A single always-on governance skill was considered and rejected:
- Skills load on demand, so it would either act as a larger `AGENTS.md` or trigger unreliably.
- Duplicated rules drift.
- Large always-on context measurably raises agent cost.

## Decision
1. **Invariants:** the root `AGENTS.md` lists the rules as numbered invariants (`INV-01`...). Each states its reason, what enforces it (a named test or check, or "gatekeeper" when no automated check exists yet), and where the thing belongs instead. `AGENTS.md` stays the single source of truth for the rules.
2. **Folder-level rules:** `src/agenttrial/core/`, `contracts/`, `adapters/`, and `tests/` carry a short `AGENTS.md` with only the local rules, plus a `CLAUDE.md -> AGENTS.md` symlink like the root file. They are excluded from the wheel. `schemas/` has none, because hatch force-includes that folder into the wheel and ignores the exclude; `INV-05` in the root file covers it.
3. **Gatekeeper:** a vendor-neutral `gatekeep` skill (`.claude/skills/gatekeep/SKILL.md`) and a `gatekeeper` reviewer agent run `scripts/check.sh`, review the diff by changed area against the invariants, report a verdict with findings, and record a pass for the reviewed commit in `<git-dir>/gatekeep-pass`. The gatekeeper points to `AGENTS.md` and does not restate the rules.
4. **Deterministic checkpoint:** a Claude Code `PreToolUse` hook (`.claude/settings.json` -> `scripts/hooks/require_gatekeep.py`) blocks `gh pr create` until the recorded pass matches `HEAD`. Other tools rely on `AGENTS.md` and CI.
5. **Adapter independence enforced:** `import-linter` `independence` contract over `agenttrial.adapters.*`.
6. **Changing an invariant** (adding, removing, or weakening one) requires a new ADR, like a `Protocol` or schema change. Every new ADR states what enforces it (`Enforced by:`), or "review-only" with a reason.

## Consequences & Trade-Offs
- **Pros:**
  - Rules, reasons, and checks sit side by side, so a broken rule fails a check instead of relying on an agent having read a document.
  - Local rules load only where they apply.
  - The PR checkpoint no longer depends on the agent remembering to review.
- **Cons:**
  - The hook only works in Claude Code; other tools get `AGENTS.md` and CI.
  - The gatekeeper's judgment calls are advisory and can be wrong; CI stays the hard gate.
  - Rules marked "gatekeeper" (`INV-01`, `INV-03` beyond domain terms, `INV-07`, `INV-09`, part of `INV-13`) still have no automated check.

## Revisit When
When the architecture fitness checks in [RFC-0003](../design/0003-agent-context-and-governance.md) section 4 land (term and size ratchets, ADR-citation CI job, doc-facts and invariant-to-check tests), switch the matching invariants from "gatekeeper" to those checks. If another tool gains an equivalent hook mechanism, add it next to the Claude Code hook.
