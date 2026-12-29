"""Run one attempt of one stage and record what came back (scrubbed, verbatim)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from agenttrial.flow.attempt import interpret, runner_result
from agenttrial.flow.environment import Registry, StageCall
from agenttrial.flow.model import CompiledFlow, Entry, Unit
from agenttrial.flow.recording import Recorder
from agenttrial.flow.scrub import Finding, Scrubber

_MAX_SCAN_BYTES = 1_000_000


def _read_text(path: Path) -> tuple[str | None, str | None]:
    """(text, None) when the file can be scanned; (None, reason) when it cannot."""
    if path.is_symlink():
        return None, "symlink"
    try:
        if path.stat().st_size > _MAX_SCAN_BYTES:
            return None, "too_large"
        return path.read_text(encoding="utf-8"), None
    except UnicodeDecodeError:
        return None, "not_text"
    except OSError:
        return None, "unreadable"


class StageExecutor:
    def __init__(
        self,
        flow: CompiledFlow,
        recorder: Recorder,
        registry: Registry,
        environ: Mapping[str, str],
        workspace: Path,
        clock: Callable[[], float],
    ) -> None:
        self.flow, self.recorder, self.registry = flow, recorder, registry
        self.environ, self.workspace, self.clock = environ, workspace, clock
        self.scrubber = Scrubber()
        self._phase = {e.stage: e.phase for e in flow.entries}

    def _inputs(self, unit: Unit, entry: Entry) -> tuple[dict[str, Path], str | None]:
        for rel in (*entry.read, *entry.write):
            if not (self.workspace / rel).exists():
                return {}, f"declared input '{rel}' does not exist"
        found: dict[str, Path] = {}
        for producer in entry.results:
            phase = self._phase[producer]
            where, kind = (
                (unit.name, unit.kind)
                if phase == unit.kind
                else ((self.flow.tasks[-1].id, "task") if phase == "task" else (phase, phase))
            )
            folder = self.recorder.latest_result_dir(where, kind, producer)
            if folder is None:
                return {}, f"declared input: the result of '{producer}' does not exist"
            found[producer] = folder
        return found, None

    def run_attempt(
        self, unit: Unit, entry: Entry, n: int, rnd: int, extra_env: Mapping[str, str]
    ) -> tuple[dict[str, Any], str | None]:
        stage = self.flow.stages[entry.stage]
        folder = self.recorder.fresh_result_dir(unit.name, unit.kind, entry.stage, n, rnd)
        results, missing = self._inputs(unit, entry)
        started = self.clock()
        exit_code: int | None = None
        cause: str | None = None
        check: str | None = None
        if missing:
            result = runner_result("error", "RT_INPUT_MISSING", missing)
            check = "RT_INPUT_MISSING"
            info, log = {"kind": "not_run"}, ""
        else:
            env_def = self.flow.environments[stage.environment]
            call = StageCall(
                stage=entry.stage,
                unit=unit.name,
                attempt=n,
                workspace=self.workspace,
                read=entry.read,
                write=entry.write,
                result_dir=folder,
                results=results,
                timeout_seconds=stage.timeout_seconds,
                run=stage.run,
                settings=env_def.spec,
                facts=extra_env,
                host=self.environ,
            )
            outcome = self.registry[env_def.type].run(call)
            result, cause, check = interpret(outcome, folder, stage.timeout_seconds)
            info, log = {"kind": outcome.kind, "exit_code": outcome.exit_code}, outcome.log
            exit_code = outcome.exit_code
        findings = self._scrub_and_store(unit, entry, n, rnd, folder, result, info, log)
        self.record(
            unit,
            entry,
            n,
            rnd,
            result,
            cause,
            check,
            exit_code,
            len(findings),
            self.clock() - started,
        )
        return result, cause

    def record_not_run(
        self, unit: Unit, entry: Entry, n: int, rnd: int, result: dict[str, Any], check: str
    ) -> None:
        folder = self.recorder.fresh_result_dir(unit.name, unit.kind, entry.stage, n, rnd)
        self.recorder.write_attempt(folder, result, {"kind": "not_run"}, "")
        self.record(unit, entry, n, rnd, result, None, check, None, 0, 0.0)

    def _scrub_and_store(
        self,
        unit: Unit,
        entry: Entry,
        n: int,
        rnd: int,
        folder: Path,
        result: dict[str, Any],
        info: dict[str, Any],
        log: str,
    ) -> list[Finding]:
        where = f"{unit.name}/{entry.stage}/round-{rnd}/attempt-{n}"
        clean, found = self.scrubber.data(result, f"{where}/result")
        clean_log, more = self.scrubber.text(log, f"{where}/log")
        found += more
        for extra in sorted(
            p
            for p in folder.rglob("*")
            if (p.is_file() or p.is_symlink()) and p.name != "result.json"
        ):
            text, why = _read_text(extra)
            label = f"{where}/result/{extra.name}"
            if text is None:
                found.append(Finding("not_scanned", why or "unknown", label, 1))
                continue
            cleaned, f = self.scrubber.text(text, label)
            extra.write_text(cleaned, encoding="utf-8")
            found += f
        for rel in entry.write:
            found += self._scan_folder(rel)
        result.clear()
        result.update(clean)
        self.recorder.write_attempt(folder, result, info, clean_log)
        self.recorder.append_findings(unit.name, entry.stage, n, found)
        return found

    def _scan_folder(self, rel: str) -> list[Finding]:
        """Scan what a stage wrote. What cannot be read as text is recorded as not scanned."""
        out: list[Finding] = []
        root = self.workspace / rel
        files = [root] if root.is_file() else root.rglob("*")
        for f in sorted(p for p in files if p.is_file() or p.is_symlink()):
            name = str(f.relative_to(self.workspace))
            text, why = _read_text(f)
            if text is None:
                out.append(Finding("not_scanned", why or "unknown", name, 1))
            else:
                out += self.scrubber.scan(text, name)
        return out

    def record(
        self,
        unit: Unit,
        entry: Entry,
        n: int,
        rnd: int,
        result: dict[str, Any],
        cause: str | None,
        check: str | None,
        exit_code: int | None,
        findings: int,
        seconds: float,
    ) -> None:
        loop = self.flow.loops.get(entry.loop) if entry.loop else None
        self.recorder.append_record(
            {
                "event": "stage",
                "unit": unit.name,
                "stage": entry.stage,
                "decides": loop is not None and loop.decides == entry.stage,
                "round": rnd,
                "attempt": n,
                "status": result["status"],
                "summary": result["summary"],
                "check": check,
                "cause": cause,
                "exit_code": exit_code,
                "usage": result.get("usage", "not reported"),
                "findings": findings,
                "unenforced": list(self.flow.stages[entry.stage].unenforced),
                "seconds": round(seconds, 3),
            }
        )
