# Suite Authoring Guide

> **Status:** Authoritative authoring guide for treatment-neutral Suite Packs
> **Related docs:** [schemas.md](schemas.md) · [architecture.md](architecture.md) · [cli-and-workflows.md](cli-and-workflows.md) · [ADR-0001](adr/0001-pure-runner-and-separate-suites.md) · [ADR-0003](adr/0003-snapshot-first-experiments-and-treatment-neutral-suites.md)

---

## 1. What Makes a Good Suite Pack?

A Suite Pack defines **only the problem and its black-box acceptance gate** — completely free of treatments (no guides, no `--context` files, no model names, no token caps). Because it is treatment-neutral, you can A/B test a new model, skill, or `AGENTS.md` against the exact same frozen suite without ever editing or committing to the suite repository.

### Black-Box Acceptance Principles
1. **Public boundary only:** Scenarios call public entry points and inspect returned outputs. They never import internal modules, touch private attributes, or assert on file layout.
2. **Identical suite across all arms:** Every treatment arm faces the exact same tasks, scenarios, and expectations.
3. **Cumulative gating:** Passing Task `N` requires passing the active scenarios of Tasks `1..N`.
4. **Blind delivery:** Tasks describe *what* must work (business contract), never *future* requirements. Future tasks and scenarios stay outside the agent's workspace.
5. **Deterministic:** Fixed clocks, seeded data, no network flakiness, no wall-clock dependence.
6. **Intentional reversals via `"supersedes"`:** When a later task intentionally changes an earlier business rule, its scenario declares `"supersedes": ["task_XX:..."]` to retire *only* the contradicted old scenario while new scenarios test the replacement behavior.
7. **Mutation-tested before running real experiments:** Validate scenarios against a test-only reference implementation and seed deliberate bugs (mutations) to verify your acceptance suite actually catches real defects — not just happy paths.

---

## 2. Suite Pack Directory Layout

Real suites live in a separate repository (e.g., `agenttrial-suites`) or any local directory tracked in git:

```text
my-suite/
├── suite.json              # Required — manifest (schema_version: 1); NO treatment fields
├── standing_brief.md       # Optional — neutral domain framing & public API contract (all arms)
├── tasks/                  # Required — blind task prompts, ordered deterministically
│   ├── task_01.md
│   ├── task_02.md
│   └── ...
├── scenarios/              # Required — external black-box acceptance scenarios (never mounted)
│   ├── task_01.json
│   ├── task_02.json
│   └── ...
├── hooks.py                # Optional — custom post-scenario Python invariant check
├── fitness.json            # Optional — config for optional structural metrics collector (e.g. python_ast)
├── reference/              # Optional — test-only reference solution (NOT snapshotted into experiments)
└── tests/                  # Optional — suite validation & mutation tests (NOT snapshotted into experiments)
```

> **What gets snapshotted into an experiment?**
> `suite.json`, `standing_brief.md`, `tasks/`, `scenarios/`, and (if declared) `hooks.py` and `fitness.json`.
> `reference/` and `tests/` are authoring-time assets — excluded from both `snapshot/` and `suite_sha256`.

See [schemas.md](schemas.md#3-input-schema-schemassuitev1schemajson-suitejson) for the full `suite.json` field reference and example.

---

## 3. Path Containment & Isolation Rules

When `SuiteResolver` loads a Suite Pack:
- Every relative path declared in `suite.json` (`standing_brief`, `tasks.dir`, `gate.scenarios_dir`, `gate.invariant_hook`, `metrics.config`) MUST resolve **strictly inside `suite_root`**.
- `../` traversals or symlinks escaping `suite_root` fail fast during `agenttrial validate` and `agenttrial run`.
- Files never intended for the agent (`scenarios/`, `hooks.py`, `reference/`, `tests/`) are **never** copied or mounted into `.workspaces/`.

---

## 4. Optional `hooks.py` (Custom Domain Invariants)

Most acceptance checks are pure JSON input/output assertions (send a command → verify the response). Occasionally a domain requires an extra cross-cutting invariant check after each scenario — for example, verifying that every inventory movement across ledger buckets sums to zero and no stock bucket goes negative.

- **If JSON assertions are enough:** Omit `hooks.py` and omit `gate.invariant_hook` in `suite.json`.
- **If you need custom Python checks:** Place them in `hooks.py` and reference them via `"invariant_hook": "hooks.py:audit_invariants"` inside `gate`.

**How `agenttrial` loads `hooks.py`:**
- Loaded via `importlib.util.spec_from_file_location` under an isolated synthetic module name (similar to how `pytest` automatically loads `conftest.py`).
- Never pollutes `sys.path` and never collides with modules inside the agent's generated code or other suites.

---

## 5. Versioning & Reproducibility (Git + Snapshots)

- **Track your Suite Pack in git.** Do not maintain a manual freeze hash inside `suite.json`.
- Whenever an experiment is created, `agenttrial` copies the runtime suite files into `<runs_root>/<experiment_id>/snapshot/` and records `git_commit`, `git_dirty`, and the computed `sha256` in `snapshot/provenance.json`.
- **Uncommitted edits don't block local iteration:** If you edit a task locally and run a quick check, `agenttrial` snapshots the exact files on disk and marks `git_dirty: true` honestly in provenance. For official published experiments, commit the suite first (and pass `--require-clean` if you want strict enforcement).
- **Evolution without breakage:** Even after you evolve your suite or upgrade `agenttrial` to a newer schema version, older git commits remain runnable via `agenttrial`'s Schema Registry and in-memory upcaster ([schemas.md](schemas.md)).

---

## 6. Authoring & Validation Workflow

```bash
# 1. Start from the bundled toy fixture as a reference template
cp -r examples/minimal-v1 ../my-suites/new-suite

# 2. Write suite.json, standing_brief.md, tasks/*.md, scenarios/*.json
#    (plus optional hooks.py, fitness.json, reference/, and mutation tests)

# 3. Validate manifest schema, path containment, and optional hooks.py syntax (zero LLM calls)
agenttrial validate ../my-suites/new-suite

# 4. Inspect resolved canonical SuiteSpec, task order, and required adapters
agenttrial inspect ../my-suites/new-suite

# 5. Run a quick verification against a stub/dry check or low-cost model before committing the suite
```

For suite-level checks (running `reference/` and mutation testing inside your suite repo), keep those tests under `<suite>/tests/` — keeping `agenttrial` itself completely free of domain-specific test fixtures.
