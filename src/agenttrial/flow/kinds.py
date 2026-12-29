"""Shape checks for the generic kinds (docs/v1/schemas). One envelope, one owner per spec."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from agenttrial.flow.errors import Problems
from agenttrial.flow.paths import ENV_NAME_RE, is_slug, is_valid_path

SHAPE = "SHAPE"
_RETRY_WHEN = ("error", "timeout")
_SCOPES = ("read", "write", "network")


def _keys(
    obj: Any, where: str, required: Iterable[str], optional: Iterable[str], p: Problems
) -> bool:
    if not isinstance(obj, dict):
        p.add(SHAPE, f"{where}: must be a mapping")
        return False
    ok = True
    for key in required:
        if key not in obj:
            p.add(SHAPE, f"{where}: '{key}' is a required property")
            ok = False
    allowed = {*required, *optional}
    for key in obj:
        if key not in allowed:
            p.add(SHAPE, f"{where}: unknown property '{key}'")
            ok = False
    return ok


def _list_of(value: Any, where: str, test: Callable[[Any], bool], what: str, p: Problems) -> bool:
    if not isinstance(value, list):
        p.add(SHAPE, f"{where}: must be a list")
        return False
    ok = True
    for item in value:
        if not test(item):
            p.add(SHAPE, f"{where}: '{item}' is not a valid {what}")
            ok = False
    if len(set(map(str, value))) != len(value):
        p.add(SHAPE, f"{where}: entries must be unique")
        ok = False
    return ok


def _paths(value: Any, where: str, p: Problems) -> bool:
    return _list_of(value, where, is_valid_path, "path", p)


def _slugs(value: Any, where: str, p: Problems) -> bool:
    return _list_of(value, where, is_slug, "name", p)


def envelope(doc: Any, kind: str, versions: tuple[str, ...], where: str, p: Problems) -> bool:
    if not _keys(doc, where, ("kind", "version", "name", "spec"), ("title",), p):
        return False
    ok = True
    if doc["kind"] != kind:
        p.add(SHAPE, f"{where}: kind must be '{kind}'")
        ok = False
    if doc["version"] not in versions:
        p.add(SHAPE, f"{where}: version must be one of {list(versions)}")
        ok = False
    if not is_slug(doc["name"]):
        p.add(SHAPE, f"{where}: name '{doc['name']}' is not a valid name")
        ok = False
    if not isinstance(doc["spec"], dict):
        p.add(SHAPE, f"{where}: spec must be a mapping")
        ok = False
    return ok


def _entry(entry: Any, where: str, p: Problems) -> None:
    if _keys(entry, where, ("stage", "read", "write"), ("results",), p):
        if not is_slug(entry["stage"]):
            p.add(SHAPE, f"{where}: stage '{entry['stage']}' is not a valid name")
        _paths(entry["read"], f"{where}.read", p)
        _paths(entry["write"], f"{where}.write", p)
        if "results" in entry:
            _slugs(entry["results"], f"{where}.results", p)


def check_suite(doc: Any, where: str, p: Problems) -> bool:
    if not envelope(doc, "Suite", ("v2",), where, p):
        return False
    spec = doc["spec"]
    start = len(p.items)
    if _keys(spec, f"{where}.spec", ("flow", "task_file", "tasks"), ("description", "files"), p):
        if not is_slug(spec["flow"]):
            p.add(SHAPE, f"{where}.spec.flow: '{spec['flow']}' is not a valid name")
        if not is_valid_path(spec["task_file"]):
            p.add(SHAPE, f"{where}.spec.task_file: not a valid path")
        tasks = spec["tasks"]
        if not isinstance(tasks, list) or not tasks:
            p.add(SHAPE, f"{where}.spec.tasks: must be a non-empty list")
        else:
            ids = [t.get("id") for t in tasks if isinstance(t, dict)]
            for dup in sorted({i for i in ids if ids.count(i) > 1}, key=str):
                p.add(SHAPE, f"{where}.spec.tasks: the id '{dup}' is used twice")
            for i, t in enumerate(tasks):
                if _keys(t, f"{where}.spec.tasks[{i}]", ("id", "file"), (), p) and (
                    not is_slug(t["id"]) or t["id"] in ("setup", "finish")
                ):
                    p.add(
                        SHAPE,
                        f"{where}.spec.tasks[{i}].id: not a valid name (setup, finish reserved)",
                    )
        for i, f in enumerate(spec.get("files", [])):
            if _keys(f, f"{where}.spec.files[{i}]", ("from", "to"), (), p) and not is_valid_path(
                f["to"]
            ):
                p.add(SHAPE, f"{where}.spec.files[{i}].to: not a valid path")
    return len(p.items) == start


def _loop(group: Any, where: str, p: Problems) -> None:
    if not _keys(group, where, ("max_rounds", "decides", "stages"), (), p):
        return
    rounds = group["max_rounds"]
    if not isinstance(rounds, int) or isinstance(rounds, bool) or rounds < 1:
        p.add(SHAPE, f"{where}.max_rounds: must be an integer >= 1")
    if not is_slug(group["decides"]):
        p.add(SHAPE, f"{where}.decides: not a valid name")
    stages = group["stages"]
    if not isinstance(stages, list) or not stages:
        p.add(SHAPE, f"{where}.stages: must be a non-empty list")
        return
    for i, e in enumerate(stages):
        _entry(e, f"{where}.stages[{i}]", p)


def _phase_entries(entries: Any, phase: str, where: str, p: Problems) -> None:
    if not isinstance(entries, list) or (phase == "task" and not entries):
        extra = " with entries" if phase == "task" else ""
        p.add(SHAPE, f"{where}: must be a list{extra}")
        return
    for i, e in enumerate(entries):
        if isinstance(e, dict) and "loop" in e:
            if phase != "task" or set(e) != {"loop"}:
                p.add(SHAPE, f"{where}[{i}]: a loop is allowed only in the task phase, alone")
            else:
                _loop(e["loop"], f"{where}[{i}].loop", p)
        else:
            _entry(e, f"{where}[{i}]", p)


def check_flow(doc: Any, where: str, p: Problems) -> bool:
    if not envelope(doc, "Flow", ("v1",), where, p):
        return False
    spec, start = doc["spec"], len(p.items)
    if _keys(spec, f"{where}.spec", ("task",), ("setup", "finish", "limits"), p):
        for phase in ("setup", "task", "finish"):
            _phase_entries(spec.get(phase, []), phase, f"{where}.spec.{phase}", p)
        limits = spec.get("limits", {})
        if _keys(limits, f"{where}.spec.limits", (), ("task_timeout_seconds", "task_tokens"), p):
            for key in ("task_timeout_seconds", "task_tokens"):
                t = limits.get(key, 1)
                if not isinstance(t, int) or isinstance(t, bool) or t < 1:
                    p.add(SHAPE, f"{where}.spec.limits.{key}: must be an integer >= 1")
    return len(p.items) == start


def _env_map(value: Any, where: str, p: Problems) -> None:
    if not isinstance(value, dict):
        p.add(SHAPE, f"{where}: must be a mapping")
        return
    for k, v in value.items():
        if not ENV_NAME_RE.match(str(k)) or not isinstance(v, str):
            p.add(SHAPE, f"{where}: '{k}' must be an UPPER_CASE name with a text value")


def _command(value: Any, where: str, p: Problems) -> None:
    if not isinstance(value, list) or not value or not all(isinstance(x, str) for x in value):
        p.add(SHAPE, f"{where}: must be a non-empty list of text arguments (never a shell string)")


def check_stage(doc: Any, where: str, p: Problems) -> bool:
    if not envelope(doc, "Stage", ("v1",), where, p):
        return False
    spec, start = doc["spec"], len(p.items)
    if not _keys(spec, f"{where}.spec", ("run",), ("description", "retry", "unenforced"), p):
        return False
    run = spec["run"]
    keys = ("environment", "env", "pass_env", "network", "timeout_seconds", "limits")
    if _keys(run, f"{where}.spec.run", ("command",), keys, p):
        _command(run["command"], f"{where}.spec.run.command", p)
        if "env" in run:
            _env_map(run["env"], f"{where}.spec.run.env", p)
        if "pass_env" in run:
            _list_of(
                run["pass_env"],
                f"{where}.spec.run.pass_env",
                lambda x: isinstance(x, str) and bool(ENV_NAME_RE.match(x)),
                "variable name",
                p,
            )
        env = run.get("environment")
        if env is not None and not (isinstance(env, dict) or is_slug(env)):
            p.add(SHAPE, f"{where}.spec.run.environment: must be a name or an inline spec")
        if "network" in run and not isinstance(run["network"], str):
            p.add(SHAPE, f"{where}.spec.run.network: must be text")
        t = run.get("timeout_seconds", 1)
        if not isinstance(t, int) or isinstance(t, bool) or t < 1:
            p.add(SHAPE, f"{where}.spec.run.timeout_seconds: must be an integer >= 1")
    if "retry" in spec and _keys(
        spec["retry"], f"{where}.spec.retry", ("max_attempts",), ("when",), p
    ):
        m = spec["retry"]["max_attempts"]
        if not isinstance(m, int) or isinstance(m, bool) or m < 1:
            p.add(SHAPE, f"{where}.spec.retry.max_attempts: must be an integer >= 1")
        _list_of(
            spec["retry"].get("when", []),
            f"{where}.spec.retry.when",
            lambda x: x in _RETRY_WHEN,
            "outcome (error or timeout)",
            p,
        )
    if "unenforced" in spec:
        _list_of(spec["unenforced"], f"{where}.spec.unenforced", lambda x: x in _SCOPES, "scope", p)
    return len(p.items) == start


def check_environment(doc: Any, where: str, p: Problems) -> bool:
    if not envelope(doc, "Environment", ("v1",), where, p):
        return False
    t = doc["spec"].get("type")
    if (
        not isinstance(t, str)
        or not t
        or not t.replace("-", "").replace("_", "").isalnum()
        or not t[0].isalpha()
        or t != t.lower()
    ):
        p.add(SHAPE, f"{where}.spec.type: required, a lower-case name")
        return False
    return True


def _treatment_stage(name: str, ch: Any, where: str, p: Problems) -> None:
    keys = ("enabled", "env", "command", "read_add", "write_add", "results_add")
    if not _keys(ch, where, (), keys, p):
        return
    if "enabled" in ch and not isinstance(ch["enabled"], bool):
        p.add(SHAPE, f"{where}.enabled: must be true or false")
    if "env" in ch:
        _env_map(ch["env"], f"{where}.env", p)
    if "command" in ch:
        _command(ch["command"], f"{where}.command", p)
    for key in ("read_add", "write_add"):
        if key in ch:
            _paths(ch[key], f"{where}.{key}", p)
    if "results_add" in ch:
        _slugs(ch["results_add"], f"{where}.results_add", p)


def check_treatment(doc: Any, where: str, p: Problems) -> bool:
    if not envelope(doc, "Treatment", ("v6",), where, p):
        return False
    spec, start = doc["spec"], len(p.items)
    if not _keys(
        spec, f"{where}.spec", (), ("description", "stages", "add_stages", "files", "canaries"), p
    ):
        return False
    for name, ch in spec.get("stages", {}).items():
        _treatment_stage(name, ch, f"{where}.spec.stages.{name}", p)
    for i, a in enumerate(spec.get("add_stages", [])):
        w = f"{where}.spec.add_stages[{i}]"
        if _keys(a, w, ("stage", "phase", "read", "write"), ("before", "after", "results"), p):
            if a["phase"] not in ("setup", "task", "finish"):
                p.add(SHAPE, f"{w}.phase: must be setup, task or finish")
            if "before" in a and "after" in a:
                p.add(SHAPE, f"{w}: give before or after, not both")
            _entry({k: a[k] for k in ("stage", "read", "write", "results") if k in a}, w, p)
    for i, f in enumerate(spec.get("files", [])):
        if _keys(f, f"{where}.spec.files[{i}]", ("from", "to"), (), p) and not is_valid_path(
            f["to"]
        ):
            p.add(SHAPE, f"{where}.spec.files[{i}].to: not a valid path")
    for i, c in enumerate(spec.get("canaries", [])):
        w = f"{where}.spec.canaries[{i}]"
        if _keys(c, w, ("label", "path"), (), p) and not (
            is_slug(c["label"]) and is_valid_path(c["path"])
        ):
            p.add(SHAPE, f"{w}: label must be a name and path a valid path")
    return len(p.items) == start
