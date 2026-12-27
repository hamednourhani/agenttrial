# `contracts/` rules (adds to the root `AGENTS.md`)

- Standard library only; this is the leaf layer (INV-02, `test_contracts_imports_are_stdlib_or_internal`).
- Dataclasses stay frozen. Any change to the public surface needs an accepted ADR first, then the change plus an updated `tests/contracts/contract_surface.json` in the same PR (INV-04). Stop and ask before editing.
- Do not add fields for one adapter or one provider (INV-03). Adapter-specific data belongs in the adapter's own config or in `extensions`.
- Update `docs/reference/contracts.md` in the same PR.
