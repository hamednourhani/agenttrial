"""Apply one arm (treatment) to the compiled pieces: stage changes, added stages, data, canaries."""

from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any

from agenttrial.flow.errors import Problems
from agenttrial.flow.paths import covers


def place(
    specs: list[dict[str, str]], source: Mapping[str, str], who: str, p: Problems
) -> dict[str, str]:
    """Expand `from -> to` entries (files or folders) into workspace path -> text."""
    placed: dict[str, str] = {}
    for item in specs:
        src, dst = item["from"].rstrip("/"), item["to"].rstrip("/")
        hits = {k: v for k, v in source.items() if covers(src, k)}
        if not hits:
            p.add("FILE_MISSING", f"{who} file '{item['from']}' does not exist")
        for key, text in hits.items():
            placed[dst + key[len(src) :]] = text
    return placed


def apply_arm(
    arm: Mapping[str, Any],
    entries: list[dict[str, Any]],
    stage_docs: dict[str, Any],
    files: dict[str, str],
    bundle: Mapping[str, Any],
    p: Problems,
) -> list[tuple[str, str]]:
    spec = arm["treatment"]["spec"]
    for name, change in spec.get("stages", {}).items():
        entry = next((e for e in entries if e["stage"] == name), None)
        if name not in stage_docs or entry is None:
            p.add("ARM_STAGE_UNKNOWN", f"the arm changes stage '{name}', which is not in the flow")
            continue
        _change_stage(entry, name, change, stage_docs)
    for a in spec.get("add_stages", []):
        _add_stage(a, arm, entries, stage_docs, p)
    for path, text in place(spec.get("files", []), arm.get("files", {}), "arm", p).items():
        if path in files:
            p.add("DATA_OVERLAP", f"the arm brings '{path}', which the suite already provides")
        files[path] = text
    return [(c["label"], c["path"].rstrip("/")) for c in spec.get("canaries", [])]


def _change_stage(
    entry: dict[str, Any], name: str, change: Mapping[str, Any], stage_docs: dict[str, Any]
) -> None:
    if change.get("enabled") is False:
        entry["enabled"] = False
    for key, add in (("read", "read_add"), ("write", "write_add"), ("results", "results_add")):
        entry[key] += [x for x in change.get(add, []) if x not in entry[key]]
    if "run" in change:
        doc = copy.deepcopy(stage_docs[name])
        doc["spec"]["run"] = _merge(doc["spec"]["run"], change["run"])
        stage_docs[name] = doc


def _merge(base: Mapping[str, Any], over: Mapping[str, Any]) -> dict[str, Any]:
    """Mappings merge key by key; anything else (text, list, number) is replaced."""
    out = dict(base)
    for key, value in over.items():
        if isinstance(value, Mapping) and isinstance(out.get(key), Mapping):
            out[key] = _merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def _add_stage(
    a: Mapping[str, Any],
    arm: Mapping[str, Any],
    entries: list[dict[str, Any]],
    stage_docs: dict[str, Any],
    p: Problems,
) -> None:
    name = a["stage"]
    if name in stage_docs:
        p.add("ARM_STAGE_EXISTS", f"the arm adds stage '{name}', which the suite already has")
        return
    doc = arm.get("stages", {}).get(name)
    if doc is None:
        p.add("ARM_STAGE_MISSING", f"the arm adds stage '{name}' but has no stage file for it")
        return
    stage_docs[name] = doc
    new = {
        "phase": a["phase"],
        "stage": name,
        "read": list(a["read"]),
        "write": list(a["write"]),
        "results": list(a.get("results", [])),
        "enabled": True,
        "loop": None,
    }
    ref = a.get("before") or a.get("after")
    same = [i for i, e in enumerate(entries) if e["phase"] == a["phase"]]
    if ref is None:
        entries.insert((same[-1] + 1) if same else len(entries), new)
        return
    at = next((i for i in same if entries[i]["stage"] == ref), None)
    if at is None:
        p.add("ARM_INSERT_POINT", f"insert point '{ref}' is not in phase '{a['phase']}'")
    else:
        new["loop"] = entries[at]["loop"]  # next to a loop stage means inside that loop
        entries.insert(at + (0 if "before" in a else 1), new)
