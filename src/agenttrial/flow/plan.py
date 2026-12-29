"""The access plan: compiled and shown before every run (ADR-0015). Pure text, no side effects."""

from __future__ import annotations

from agenttrial.flow.model import CompiledFlow
from agenttrial.flow.paths import covers, norm


def _cell(flow_entry_read: tuple[str, ...], write: tuple[str, ...], path: str, off: bool) -> str:
    if off:
        return "(off)"
    if any(norm(w) == path for w in write):
        return "write"
    if any(norm(r) == path for r in flow_entry_read):
        return "read"
    return "-"


def _rows(flow: CompiledFlow) -> list[str]:
    listed = {norm(p) for e in flow.entries for p in (*e.read, *e.write)}
    provided = {norm(p) for p in flow.suite_paths()}
    return sorted(
        p for p in listed | provided if p in listed or not any(covers(q, p) for q in listed)
    )


def render_plan(flow: CompiledFlow) -> str:
    entries = flow.entries
    paths = _rows(flow)
    width = max([len(p) for p in paths] + [12]) + 2
    out = [f"PLAN  {flow.suite} / arm: {flow.arm or '(suite only)'}  (frozen {flow.hash[:12]})", ""]
    out.append("path".ljust(width) + "".join(e.stage.ljust(14) for e in entries))
    for p in paths:
        out.append(
            p.ljust(width)
            + "".join(_cell(e.read, e.write, p, not e.enabled).ljust(14) for e in entries)
        )
    out.append(
        "results from".ljust(width)
        + "".join((",".join(e.results) or "-").ljust(14) for e in entries)
    )
    out += [
        "",
        "stage".ljust(16) + "environment".ljust(16) + "network".ljust(10) + "passes from host",
    ]
    warnings: list[str] = []
    for e in entries:
        s = flow.stages[e.stage]
        out.append(
            e.stage.ljust(16)
            + s.environment.ljust(16)
            + s.network.ljust(10)
            + (",".join(s.pass_env) or "-")
        )
        if s.network != "none":
            warnings.append(f"{e.stage}: network is '{s.network}'")
        if s.pass_env:
            warnings.append(
                f"{e.stage}: receives {', '.join(s.pass_env)} from the host environment"
            )
        if s.unenforced:
            warnings.append(
                f"{e.stage}: UNENFORCED {list(s.unenforced)} (the environment cannot enforce them)"
            )
        if not e.enabled:
            warnings.append(f"{e.stage}: turned off by the arm, recorded as skipped")
    out += [
        "",
        "snapshot tracks (union of write folders): " + (", ".join(flow.tracked_paths()) or "-"),
    ]
    out.append("warnings: " + ("none" if not warnings else ""))
    out += [f"  - {w}" for w in warnings]
    return "\n".join(out) + "\n"
