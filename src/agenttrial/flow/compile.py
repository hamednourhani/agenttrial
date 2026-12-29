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
from agenttrial.flow.model import PHASES, CompiledFlow, Entry, EnvDef, StageDef, Task
from agenttrial.flow.paths import overlaps

CHECKS: dict[str, str] = {
    "SHAPE": "every file matches its kind (envelope and spec)",
    "NAME_MISMATCH": "a file's name matches the name it is stored under",
    "FLOW_UNKNOWN": "the suite's default flow exists",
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
}


def compile_flow(bundle: Mapping[str, Any], arm: str | None = None) -> CompiledFlow:
    """Return the frozen flow for the suite (and arm), or raise CompileError listing everything."""
    p = Problems()
    docs = _check_docs(bundle, p)
    treatment = _find_arm(bundle, arm, p)
    if p or docs is None:
        raise CompileError(p.items)
    suite, flows, stage_docs, env_docs = docs
    spec = suite["spec"]
    files = place(spec.get("files", []), bundle["files"], "suite", p)
    tasks = _tasks(spec["tasks"], bundle["files"], p)
    flow = flows.get(spec["flow"])
    if flow is None:
        p.add("FLOW_UNKNOWN", f"the default flow '{spec['flow']}' does not exist")
        raise CompileError(p.items)
    entries = _entries(flow["spec"])
    stage_docs = dict(stage_docs)
    canaries: list[tuple[str, str]] = []
    if treatment is not None:
        canaries = apply_arm(treatment, entries, stage_docs, files, bundle, p)
    _overlaps(files, spec["task_file"], canaries, p)
    _check_names(entries, stage_docs, p)
    if p:
        raise CompileError(p.items)
    stages, envs = _stage_defs(entries, stage_docs, env_docs, p)
    provided = [spec["task_file"], *files, *(c[1] for c in canaries)]
    _wire(entries, provided, p)
    if p:
        raise CompileError(p.items)
    limit = flow["spec"].get("limits", {}).get("task_timeout_seconds")
    return _freeze(
        suite["name"], arm, entries, stages, envs, files, tasks, spec["task_file"], limit, canaries
    )


def _check_docs(bundle: Mapping[str, Any], p: Problems) -> tuple[Any, ...] | None:
    suite = bundle["suite"]
    kinds.check_suite(suite, "suite", p)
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


def _entries(flow_spec: Mapping[str, Any]) -> list[dict[str, Any]]:
    out = []
    for phase in PHASES:
        for e in flow_spec.get(phase, []):
            out.append(
                {
                    "phase": phase,
                    "stage": e["stage"],
                    "read": list(e["read"]),
                    "write": list(e["write"]),
                    "results": list(e.get("results", [])),
                    "enabled": True,
                }
            )
    return out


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
        spec, run = doc["spec"], doc["spec"]["run"]
        ref = run.get("environment")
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
            command=tuple(run["command"]),
            environment=env.name,
            env=dict(run.get("env", {})),
            pass_env=tuple(run.get("pass_env", ())),
            network=run.get("network", "none"),
            timeout_seconds=run.get("timeout_seconds"),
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
        for path in e["read"]:
            if not any(overlaps(path, q) for q in [*provided, *written, *e["write"]]):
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


def _frozen_dict(
    suite: str,
    arm: str | None,
    compiled_entries: tuple[Entry, ...],
    stages: dict[str, StageDef],
    envs: dict[str, EnvDef],
    files: dict[str, str],
    tasks: list[Task],
    task_file: str,
    limit: int | None,
    canaries: list[tuple[str, str]],
) -> dict[str, Any]:
    return {
        "suite": suite,
        "arm": arm,
        "task_file": task_file,
        "task_timeout_seconds": limit,
        "entries": [
            [e.phase, e.stage, list(e.read), list(e.write), list(e.results), e.enabled]
            for e in compiled_entries
        ],
        "stages": {
            n: {
                "command": list(s.command),
                "environment": s.environment,
                "env": s.env,
                "pass_env": list(s.pass_env),
                "network": s.network,
                "timeout_seconds": s.timeout_seconds,
                "retry": [s.retry_max, list(s.retry_when)],
                "unenforced": list(s.unenforced),
            }
            for n, s in sorted(stages.items())
        },
        "environments": {n: {"type": v.type, "spec": v.spec} for n, v in sorted(envs.items())},
        "files": {k: _sha(v) for k, v in sorted(files.items())},
        "tasks": [[t.id, _sha(t.text)] for t in tasks],
        "canaries": [list(c) for c in canaries],
    }


def _freeze(
    suite: str,
    arm: str | None,
    entries: list[dict[str, Any]],
    stages: dict[str, StageDef],
    envs: dict[str, EnvDef],
    files: dict[str, str],
    tasks: list[Task],
    task_file: str,
    limit: int | None,
    canaries: list[tuple[str, str]],
) -> CompiledFlow:
    compiled_entries = tuple(
        Entry(
            e["phase"],
            e["stage"],
            tuple(e["read"]),
            tuple(e["write"]),
            tuple(e["results"]),
            e["enabled"],
        )
        for e in entries
    )
    frozen = _frozen_dict(
        suite, arm, compiled_entries, stages, envs, files, tasks, task_file, limit, canaries
    )
    digest = _sha(json.dumps(frozen, sort_keys=True, separators=(",", ":")))
    return CompiledFlow(
        suite,
        arm,
        compiled_entries,
        stages,
        envs,
        files,
        tuple(tasks),
        task_file,
        limit,
        tuple(canaries),
        frozen,
        digest,
    )
