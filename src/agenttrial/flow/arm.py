"""Apply one arm (treatment) to the compiled pieces: stage changes, data, canaries.

An arm never adds a stage or changes the order: every stage an experiment can use is in the
blueprint's flow. An arm turns stages off and changes their settings, access and files.
"""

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
