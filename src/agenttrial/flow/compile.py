"""Compile a parsed suite bundle (plus one arm) into one frozen, hashed flow.

Input is plain parsed data, so this module needs no file or YAML library. The
bundle shape (all keys optional except suite, flows, stages, files):

    suite, flows{name: doc}, stages{name: doc}, environments{name: doc},
    files{path: text} (the suite folder), arms{name: {treatment, stages, files}}
"""

from __future__ import annotations

import copy
import hashlib
import json
from collections.abc import Mapping
from typing import Any

import agenttrial.flow.kinds as kinds
from agenttrial.flow.arm import apply_arm, place
from agenttrial.flow.errors import CompileError, Problems
from agenttrial.flow.model import PHASES, CompiledFlow, Entry, EnvDef, LoopDef, StageDef, Task
from agenttrial.flow.paths import overlaps

CHECKS: dict[str, str] = {
    "SHAPE": "every file matches its kind (envelope and spec)",
    "NAME_MISMATCH": "a file's name matches the name it is stored under",
    "BLUEPRINT_MISSING": "the suite's blueprint is given and is a valid blueprint",
    "BLUEPRINT_MISMATCH": "the blueprint given is the one the suite names",
    "NEEDS_MISSING": "the suite supplies every workspace name its blueprint needs",
    "FLOW_UNKNOWN": "the blueprint's default flow exists",
    "STAGE_UNKNOWN": "the flow lists only stages that exist",
    "STAGE_TWICE": "no stage appears twice in the flow",
    "ENV_UNKNOWN": "every environment a stage names exists",
    "FILE_MISSING": "every file the suite or arm brings exists",
    "DATA_OVERLAP": "suite data paths do not overlap each other",
    "READ_UNPROVIDED": "every path a stage reads is provided by suite data or an earlier stage",
    "WRITE_OVERLAPS_SUITE": "no stage writes into suite data",
    "RESULTS_NOT_EARLIER": "results come only from stages earlier in the flow",
    "ARM_UNKNOWN": "the arm exists",
    "ARM_STAGE_UNKNOWN": "an arm changes only stages that are in the flow",
    "ARM_INSERT_POINT": "an added stage's insert point is in the same phase",
    "ARM_STAGE_EXISTS": "an arm does not add a stage the suite already has",
    "ARM_STAGE_MISSING": "an arm's added stage has its own stage file",
    "LOOP_DECIDER": "a loop's deciding stage is one of its stages and is turned on",
}


def compile_flow(bundle: Mapping[str, Any], arm: str | None = None) -> CompiledFlow:
    """Return the frozen flow for the suite (and arm), or raise CompileError listing everything."""
    p = Problems()
    docs = _check_docs(bundle, p)
    treatment = _find_arm(bundle, arm, p)
    if p or docs is None:
        raise CompileError(p.items)
    suite, flows, stage_docs, env_docs = docs
    blueprint = bundle["blueprint"]
    spec = {
        **suite["spec"],
        "flow": blueprint["spec"]["flow"],
        "task_file": blueprint["spec"]["task_file"],
    }
    files = place(spec.get("files", []), bundle["files"], "suite", p)
    _check_needs(blueprint, files, p)
    tasks = _tasks(spec["tasks"], bundle["files"], p)
    flow = flows.get(spec["flow"])
    if flow is None:
        p.add("FLOW_UNKNOWN", f"the default flow '{spec['flow']}' does not exist")
        raise CompileError(p.items)
    entries, loops = _entries(flow["spec"])
    stage_docs = dict(stage_docs)
    canaries: list[tuple[str, str]] = []
    if treatment is not None:
        canaries = apply_arm(treatment, entries, stage_docs, files, bundle, p)
    _overlaps(files, spec["task_file"], canaries, p)
    _check_names(entries, stage_docs, p)
    _check_loops(entries, loops, p)
    if p:
        raise CompileError(p.items)
    stages, envs = _stage_defs(entries, stage_docs, env_docs, p)
    provided = [spec["task_file"], *files, *(c[1] for c in canaries)]
    _wire(entries, provided, p)
    if p:
        raise CompileError(p.items)
    limits = flow["spec"].get("limits", {})
    parts = {
        "suite": suite["name"],
        "arm": arm,
        "entries": entries,
        "stages": stages,
        "envs": envs,
        "files": files,
        "tasks": tasks,
        "task_file": spec["task_file"],
        "canaries": canaries,
        "limit": limits.get("task_timeout_seconds"),
        "loops": loops,
    }
    return _freeze(parts)


def _check_needs(blueprint: Mapping[str, Any], files: Mapping[str, Any], p: Problems) -> None:
    """The suite maps something onto every workspace name the blueprint declares it needs."""
    for need, why in blueprint["spec"]["needs"].items():
        if not any(path == need or path.startswith(need.rstrip("/") + "/") for path in files):
            p.add(
                "NEEDS_MISSING",
                f"the blueprint '{blueprint['name']}' needs '{need}' ({why}); "
                f"map a suite folder to it with `files: [{{from: ..., to: {need}}}]`",
            )


def _check_docs(bundle: Mapping[str, Any], p: Problems) -> tuple[Any, ...] | None:
    suite = bundle["suite"]
    kinds.check_suite(suite, "suite", p)
    blueprint = bundle.get("blueprint")
    if blueprint is None:
        p.add("BLUEPRINT_MISSING", "no blueprint was given for this suite")
        return None
    if kinds.check_blueprint(blueprint, "blueprint", p) and isinstance(suite, dict):
        named = suite.get("spec", {}).get("blueprint")
        if named is not None and named != blueprint["name"]:
            p.add(
                "BLUEPRINT_MISMATCH",
                f"the suite names the blueprint '{named}' but '{blueprint['name']}' was given",
            )
    groups = []
    for key, checker in (
        ("flows", kinds.check_flow),
        ("stages", kinds.check_stage),
        ("environments", kinds.check_environment),
    ):
        found = dict(bundle.get(key, {}))
        for name, doc in found.items():
            where = f"{key}/{name}"
            if checker(doc, where, p) and doc["name"] != name:
                p.add(
                    "NAME_MISMATCH", f"{where}: name '{doc['name']}' does not match the file name"
                )
        groups.append(found)
    return None if p else (suite, *groups)


def _find_arm(bundle: Mapping[str, Any], arm: str | None, p: Problems) -> dict[str, Any] | None:
    if arm is None:
        return None
    entry = bundle.get("arms", {}).get(arm)
    if entry is None:
        p.add("ARM_UNKNOWN", f"arm '{arm}' does not exist")
        return None
    treatment = entry.get("treatment")
    if isinstance(treatment, dict) and "spec" not in treatment:  # a bare arm: no changes
        entry = {**entry, "treatment": {**treatment, "spec": {}}}
    if (
        kinds.check_treatment(entry["treatment"], f"arms/{arm}", p)
        and entry["treatment"]["name"] != arm
    ):
        p.add(
            "NAME_MISMATCH",
            f"arms/{arm}: name '{entry['treatment']['name']}' does not match the folder name",
        )
    for name, doc in entry.get("stages", {}).items():
        if kinds.check_stage(doc, f"arms/{arm}/stages/{name}", p) and doc["name"] != name:
            p.add(
                "NAME_MISMATCH",
                f"arms/{arm}/stages/{name}: name '{doc['name']}' does not match the file name",
            )
    return entry


def _tasks(specs: list[dict[str, str]], files: Mapping[str, str], p: Problems) -> list[Task]:
    out = []
    for t in specs:
        if t["file"] not in files:
            p.add("FILE_MISSING", f"task file '{t['file']}' does not exist")
        else:
            out.append(Task(t["id"], files[t["file"]]))
    return out


def _entry_dict(phase: str, e: Mapping[str, Any], loop: str | None) -> dict[str, Any]:
    return {
        "phase": phase,
        "stage": e["stage"],
        "read": list(e["read"]),
        "write": list(e["write"]),
        "results": list(e.get("results", [])),
        "enabled": True,
        "loop": loop,
    }


def _entries(flow_spec: Mapping[str, Any]) -> tuple[list[dict[str, Any]], dict[str, LoopDef]]:
    out: list[dict[str, Any]] = []
    loops: dict[str, LoopDef] = {}
    for phase in PHASES:
        for e in flow_spec.get(phase, []):
            if "loop" not in e:
                out.append(_entry_dict(phase, e, None))
                continue
            group = e["loop"]
            loop_id = f"loop-{len(loops) + 1}"
            loops[loop_id] = LoopDef(loop_id, group["max_rounds"], group["decides"])
            out += [_entry_dict(phase, inner, loop_id) for inner in group["stages"]]
    return out, loops


def _check_loops(entries: list[dict[str, Any]], loops: Mapping[str, LoopDef], p: Problems) -> None:
    for loop in loops.values():
        members = [e for e in entries if e["loop"] == loop.id]
        decider = next((e for e in members if e["stage"] == loop.decides), None)
        if decider is None:
            p.add(
                "LOOP_DECIDER", f"{loop.id}: the deciding stage '{loop.decides}' is not in the loop"
            )
        elif not decider["enabled"]:
            p.add("LOOP_DECIDER", f"{loop.id}: the deciding stage '{loop.decides}' is turned off")


def _overlaps(
    files: Mapping[str, str], task_file: str, canaries: list[tuple[str, str]], p: Problems
) -> None:
    claimed = [task_file, *files, *(c[1] for c in canaries)]
    for i, a in enumerate(claimed):
        for b in claimed[i + 1 :]:
            if overlaps(a, b):
                p.add("DATA_OVERLAP", f"suite data paths '{a}' and '{b}' overlap")


def _check_names(entries: list[dict[str, Any]], stage_docs: Mapping[str, Any], p: Problems) -> None:
    seen: set[str] = set()
    for e in entries:
        if e["stage"] in seen:
            p.add("STAGE_TWICE", f"stage '{e['stage']}' appears more than once in the flow")
        seen.add(e["stage"])
        if e["stage"] not in stage_docs:
            p.add("STAGE_UNKNOWN", f"the flow lists unknown stage '{e['stage']}'")


def _stage_defs(
    entries: list[dict[str, Any]],
    stage_docs: Mapping[str, Any],
    env_docs: Mapping[str, Any],
    p: Problems,
) -> tuple[dict[str, StageDef], dict[str, EnvDef]]:
    stages: dict[str, StageDef] = {}
    envs: dict[str, EnvDef] = {}
    for e in entries:
        doc = stage_docs[e["stage"]]
        spec = doc["spec"]
        ref = spec.get("environment")
        if ref is None:
            env = (
                EnvDef("host", "host")
                if "host" not in env_docs
                else _env_def("host", env_docs["host"]["spec"])
            )
        elif isinstance(ref, dict):
            env = _env_def(
                f"inline-{doc['name']}", ref if "type" in ref else {**ref, "type": "container"}
            )
        elif ref in env_docs:
            env = _env_def(ref, env_docs[ref]["spec"])
        else:
            p.add("ENV_UNKNOWN", f"stage '{doc['name']}' uses unknown environment '{ref}'")
            continue
        envs[env.name] = env
        retry = spec.get("retry", {})
        stages[doc["name"]] = StageDef(
            name=doc["name"],
            environment=env.name,
            run=copy.deepcopy(dict(spec["run"])),
            timeout_seconds=spec.get("timeout_seconds"),
            retry_max=retry.get("max_attempts", 1),
            retry_when=tuple(retry.get("when", ("error", "timeout"))) if retry else (),
            unenforced=tuple(spec.get("unenforced", ())),
            title=doc.get("title", ""),
        )
    return stages, envs


def _env_def(name: str, spec: Mapping[str, Any]) -> EnvDef:
    return EnvDef(name, spec["type"], copy.deepcopy({k: v for k, v in spec.items() if k != "type"}))


def _wire(entries: list[dict[str, Any]], provided: list[str], p: Problems) -> None:
    suite_paths = list(provided)
    written: list[str] = []
    names = [e["stage"] for e in entries]
    for i, e in enumerate(entries):
        for r in e["results"]:
            if r not in names[:i]:
                p.add(
                    "RESULTS_NOT_EARLIER",
                    f"stage '{e['stage']}' receives the result of '{r}', not an earlier stage",
                )
        # inside a loop a stage may read what a later stage of the same loop wrote last round
        same_loop = [w for x in entries if e["loop"] and x["loop"] == e["loop"] for w in x["write"]]
        for path in e["read"]:
            if not any(overlaps(path, q) for q in [*provided, *written, *e["write"], *same_loop]):
                p.add(
                    "READ_UNPROVIDED",
                    f"stage '{e['stage']}' reads '{path}' but nothing provides it",
                )
        for path in e["write"]:
            if any(overlaps(path, q) for q in suite_paths):
                p.add(
                    "WRITE_OVERLAPS_SUITE",
                    f"stage '{e['stage']}' writes '{path}', which overlaps suite data",
                )
        written += e["write"]


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _frozen_dict(parts: Mapping[str, Any], entries: tuple[Entry, ...]) -> dict[str, Any]:
    stages: dict[str, StageDef] = parts["stages"]
    return {
        "suite": parts["suite"],
        "arm": parts["arm"],
        "task_file": parts["task_file"],
        "task_timeout_seconds": parts["limit"],
        "loops": {k: [v.max_rounds, v.decides] for k, v in sorted(parts["loops"].items())},
        "entries": [
            [e.phase, e.stage, list(e.read), list(e.write), list(e.results), e.enabled, e.loop]
            for e in entries
        ],
        "stages": {
            n: {
                "environment": s.environment,
                "run": s.run,
                "timeout_seconds": s.timeout_seconds,
                "retry": [s.retry_max, list(s.retry_when)],
                "unenforced": list(s.unenforced),
            }
            for n, s in sorted(stages.items())
        },
        "environments": {
            n: {"type": v.type, "spec": v.spec} for n, v in sorted(parts["envs"].items())
        },
        "files": {k: _sha(v) for k, v in sorted(parts["files"].items())},
        "tasks": [[t.id, _sha(t.text)] for t in parts["tasks"]],
        "canaries": [list(c) for c in parts["canaries"]],
    }


def _freeze(parts: dict[str, Any]) -> CompiledFlow:
    entries = tuple(
        Entry(
            e["phase"],
            e["stage"],
            tuple(e["read"]),
            tuple(e["write"]),
            tuple(e["results"]),
            e["enabled"],
            e["loop"],
        )
        for e in parts["entries"]
    )
    frozen = _frozen_dict(parts, entries)
    digest = _sha(json.dumps(frozen, sort_keys=True, separators=(",", ":")))
    return CompiledFlow(
        parts["suite"],
        parts["arm"],
        entries,
        parts["stages"],
        parts["envs"],
        parts["files"],
        tuple(parts["tasks"]),
        parts["task_file"],
        parts["limit"],
        parts["loops"],
        tuple(parts["canaries"]),
        frozen,
        digest,
    )
