"""The blind flow runner (phase 1): run the stages in order, record what they return, verbatim.

It never reads `pass` or `fail`. It enforces the four rules (access, scrubbing with findings,
verbatim recording, freeze) and the blind brakes (retries for infrastructure errors, task time).
"""

from __future__ import annotations

import json
import logging
import os
import secrets
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agenttrial.flow.attempt import RUNTIME_CHECKS, interpret, runner_result
from agenttrial.flow.environment import Registry, StageCall
from agenttrial.flow.errors import FlowError, FrozenMismatch, NotConfirmed, PreflightError
from agenttrial.flow.model import CompiledFlow, Entry
from agenttrial.flow.plan import render_plan
from agenttrial.flow.preflight import preflight
from agenttrial.flow.recording import Recorder
from agenttrial.flow.scrub import Finding, Scrubber
from agenttrial.flow.snapshot import Snapshots
from agenttrial.flow.state import FINAL, RUNNING, FlowState, StageProgress, StateStore

__all__ = ["RUNTIME_CHECKS", "FlowRunner", "RunSummary"]
logger = logging.getLogger(__name__)
_MAX_SCAN_BYTES = 1_000_000


@dataclass(frozen=True)
class Unit:
    name: str
    kind: str  # setup | task | finish
    entries: tuple[Entry, ...]


@dataclass(frozen=True)
class RunSummary:
    frozen_hash: str
    tasks_done: list[str]
    records: list[dict[str, Any]]
    findings: list[dict[str, Any]]

    def stages(self, unit: str | None = None) -> list[dict[str, Any]]:
        return [
            r for r in self.records if r["event"] == "stage" and (unit is None or r["unit"] == unit)
        ]

    def stops(self) -> dict[str, str]:
        return {r["unit"]: r["reason"] for r in self.records if r["event"] == "stop"}


class FlowRunner:
    def __init__(
        self,
        flow: CompiledFlow,
        run_dir: Path,
        workspace: Path,
        registry: Registry,
        confirm: Callable[[str], bool],
        *,
        environ: Mapping[str, str] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.flow, self.run_dir, self.workspace = flow, Path(run_dir), Path(workspace)
        self.registry, self.confirm, self.clock = registry, confirm, clock
        self.environ = dict(os.environ if environ is None else environ)
        self.recorder = Recorder(self.run_dir)
        self.snap = Snapshots(self.run_dir / "git", self.workspace, flow.tracked_paths())
        self.store = StateStore(self.run_dir / "state.yaml")
        self._phase = {e.stage: e.phase for e in flow.entries}
        self._last = 0.0

    # ---- public -----------------------------------------------------------------------
    def run(self, *, resume: bool = False) -> RunSummary:
        problems = preflight(self.flow, self.registry, self.environ)
        if problems:
            raise PreflightError(problems)
        if resume:
            self.state = self._load_for_resume()
        elif self.store.exists():
            why = "this run folder already has a state; resume it or use a new folder"
            raise FlowError(why)
        self._confirm_plan()
        if not resume:
            self.state = self._prepare()
        self.scrubber = self._make_scrubber()
        for unit in self._units():
            if unit.name not in self.state.tasks_done:
                self._enter(unit)
                self._run_unit(unit)
                self._leave(unit)
        return self.summary()

    def summary(self) -> RunSummary:
        return RunSummary(
            self.flow.hash,
            list(self.state.tasks_done),
            self.recorder.read("record.jsonl"),
            self.recorder.read("findings.jsonl"),
        )

    # ---- start up ---------------------------------------------------------------------
    def _load_for_resume(self) -> FlowState:
        if not self.store.exists():
            why = "nothing to resume: this run folder has no state"
            raise FlowError(why)
        state = self.store.load()
        if state.frozen_hash != self.flow.hash:
            why = (
                f"RT_FROZEN_MISMATCH: the run was frozen as {state.frozen_hash[:12]} but this "
                f"flow is {self.flow.hash[:12]}; a changed flow cannot resume"
            )
            raise FrozenMismatch(why)
        return state

    def _confirm_plan(self) -> None:
        marker = self.run_dir / "confirmed"
        if marker.is_file() and marker.read_text(encoding="utf-8") == self.flow.hash:
            return
        plan = render_plan(self.flow)
        if not self.confirm(plan):
            why = "RT_NOT_CONFIRMED: the access plan was not confirmed; nothing was run"
            raise NotConfirmed(why)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        marker.write_text(self.flow.hash, encoding="utf-8")
        (self.run_dir / "plan.txt").write_text(plan, encoding="utf-8")

    def _prepare(self) -> FlowState:
        if self.workspace.exists() and any(self.workspace.iterdir()):
            why = "the workspace folder is not empty; a new run needs an empty one"
            raise FlowError(why)
        for rel, text in self.flow.files.items():
            self._put(rel, text)
        for folder in self.flow.tracked_paths():
            (self.workspace / folder).mkdir(parents=True, exist_ok=True)
        for label, rel in self.flow.canaries:
            self._put(rel, f"CANARY-{label}-{secrets.token_hex(8)}\n")
        (self.run_dir / "frozen.json").write_text(
            json.dumps(self.flow.frozen, indent=2, sort_keys=True), encoding="utf-8"
        )
        commit = self.snap.init()
        return FlowState(self.run_dir.name, self.flow.hash, "", last_commit=commit)

    def _put(self, rel: str, text: str) -> None:
        target = self.workspace / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def _make_scrubber(self) -> Scrubber:
        names = {n for s in self.flow.stages.values() for n in s.pass_env}
        secret_values = {n: self.environ[n] for n in names if n in self.environ}
        canaries = {
            label: (self.workspace / rel).read_text(encoding="utf-8").strip()
            for label, rel in self.flow.canaries
        }
        return Scrubber(
            secret_values, canaries, (str(self.workspace.resolve()), str(self.run_dir.resolve()))
        )

    # ---- units ------------------------------------------------------------------------
    def _units(self) -> list[Unit]:
        out = [Unit("setup", "setup", tuple(self.flow.phase("setup")))]
        out += [Unit(t.id, "task", tuple(self.flow.phase("task"))) for t in self.flow.tasks]
        out.append(Unit("finish", "finish", tuple(self.flow.phase("finish"))))
        return [u for u in out if u.entries]

    def _enter(self, unit: Unit) -> None:
        st = self.state
        if not (st.task == unit.name and st.stages):
            st.task, st.position, st.task_elapsed_seconds, st.stop_reason = (
                unit.name,
                unit.entries[0].stage,
                0.0,
                None,
            )
            st.stages = {e.stage: StageProgress() for e in unit.entries}
        if unit.kind == "task":
            self._put(
                self.flow.task_file, next(t.text for t in self.flow.tasks if t.id == unit.name)
            )
        self._last = self.clock()
        self.store.save(st)

    def _leave(self, unit: Unit) -> None:
        st = self.state
        st.last_commit = self.snap.commit(f"end of {unit.name}")
        st.tasks_done.append(unit.name)
        st.position, st.stages = None, {}
        self.store.save(st)

    def _advance(self) -> None:
        now = self.clock()
        self.state.task_elapsed_seconds += max(0.0, now - self._last)
        self._last = now

    def _run_unit(self, unit: Unit) -> None:
        limit = self.flow.task_timeout_seconds if unit.kind == "task" else None
        for i, entry in enumerate(unit.entries):
            if self.state.stages[entry.stage].status in FINAL:
                continue
            self._advance()
            if limit is not None and self.state.task_elapsed_seconds >= limit:
                self._brake(unit, unit.entries[i:])
                return
            self.state.position = entry.stage
            if entry.enabled:
                self._run_stage(unit, entry)
            else:
                self._skip(unit, entry, "turned off by the arm", "RT_SKIPPED")

    def _brake(self, unit: Unit, rest: tuple[Entry, ...]) -> None:
        self.state.stop_reason = "task_timeout"
        self.recorder.append_record(
            {
                "event": "stop",
                "unit": unit.name,
                "reason": "task_timeout",
                "check": "RT_BRAKE_TASK_TIMEOUT",
            }
        )
        for entry in rest:
            if self.state.stages[entry.stage].status not in FINAL:
                self._skip(unit, entry, "the task stopped: task_timeout", "RT_BRAKE_TASK_TIMEOUT")

    # ---- stages -----------------------------------------------------------------------
    def _skip(self, unit: Unit, entry: Entry, reason: str, check: str) -> None:
        prog = self.state.stages[entry.stage]
        attempt = max(prog.attempts, 1)
        result = runner_result("skipped", check, reason)
        folder = self.recorder.fresh_result_dir(unit.name, unit.kind, entry.stage, attempt)
        self.recorder.write_attempt(folder, result, {"kind": "not_run"}, "")
        self._record(unit, entry, attempt, result, None, None, 0, 0.0)
        prog.status = "skipped"
        self.store.save(self.state)

    def _run_stage(self, unit: Unit, entry: Entry) -> None:
        stage, prog = self.flow.stages[entry.stage], self.state.stages[entry.stage]
        if prog.attempts == 0:
            self.state.last_commit = self.snap.commit(f"before {unit.name}/{entry.stage}")
        while True:
            if prog.attempts >= stage.retry_max:
                msg = (
                    f"the stage used its {stage.retry_max} attempt(s); "
                    "an interrupted attempt still counts"
                )
                self._finish_unrun(
                    unit, entry, prog, runner_result("error", "RT_ATTEMPTS_EXHAUSTED", msg)
                )
                return
            if prog.attempts > 0 and self.state.last_commit:
                self.snap.restore(entry.write, self.state.last_commit)
            prog.attempts += 1
            prog.status = RUNNING
            self.store.save(self.state)
            result, cause = self._attempt(unit, entry, prog.attempts)
            prog.status = result["status"]
            self._advance()
            self.store.save(self.state)
            if (
                cause in stage.retry_when
                and result["status"] == "error"
                and prog.attempts < stage.retry_max
            ):
                continue
            return

    def _finish_unrun(
        self, unit: Unit, entry: Entry, prog: StageProgress, result: dict[str, Any]
    ) -> None:
        attempt = max(prog.attempts, 1)
        folder = self.recorder.fresh_result_dir(unit.name, unit.kind, entry.stage, attempt + 1)
        self.recorder.write_attempt(folder, result, {"kind": "not_run"}, "")
        self._record(unit, entry, attempt + 1, result, None, None, 0, 0.0)
        prog.status = result["status"]
        self.store.save(self.state)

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

    def _attempt(self, unit: Unit, entry: Entry, n: int) -> tuple[dict[str, Any], str | None]:
        stage = self.flow.stages[entry.stage]
        folder = self.recorder.fresh_result_dir(unit.name, unit.kind, entry.stage, n)
        results, missing = self._inputs(unit, entry)
        started = self.clock()
        if missing:
            exit_code = None
            result, cause, info, log = (
                runner_result("error", "RT_INPUT_MISSING", missing),
                None,
                {"kind": "not_run"},
                "",
            )
        else:
            env = {**stage.env, **{k: self.environ[k] for k in stage.pass_env}}
            call = StageCall(
                entry.stage,
                unit.name,
                n,
                stage.command,
                env,
                self.workspace,
                entry.read,
                entry.write,
                folder,
                results,
                stage.timeout_seconds,
                stage.network,
                self.flow.environments[stage.environment].spec,
            )
            outcome = self.registry[self.flow.environments[stage.environment].type].run(call)
            result, cause = interpret(outcome, folder, stage.timeout_seconds)
            info, log = {"kind": outcome.kind, "exit_code": outcome.exit_code}, outcome.log
            exit_code = outcome.exit_code
        findings = self._scrub_and_store(unit, entry, n, folder, result, info, log)
        self._record(
            unit,
            entry,
            n,
            result,
            cause,
            exit_code,
            len(findings),
            self.clock() - started,
        )
        return result, cause

    def _scrub_and_store(
        self,
        unit: Unit,
        entry: Entry,
        n: int,
        folder: Path,
        result: dict[str, Any],
        info: dict[str, Any],
        log: str,
    ) -> list[Finding]:
        where = f"{unit.name}/{entry.stage}/attempt-{n}"
        clean, found = self.scrubber.data(result, f"{where}/result")
        clean_log, more = self.scrubber.text(log, f"{where}/log")
        found += more
        for extra in sorted(
            p for p in folder.rglob("*") if p.is_file() and p.name != "result.json"
        ):
            text = _read_text(extra)
            if text is not None:
                cleaned, f = self.scrubber.text(text, f"{where}/result/{extra.name}")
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
        out: list[Finding] = []
        root = self.workspace / rel
        for f in sorted(p for p in ([root] if root.is_file() else root.rglob("*")) if p.is_file()):
            text = _read_text(f)
            if text is not None:
                out += self.scrubber.scan(text, str(f.relative_to(self.workspace)))
        return out

    def _record(
        self,
        unit: Unit,
        entry: Entry,
        n: int,
        result: dict[str, Any],
        cause: str | None,
        exit_code: int | None,
        findings: int,
        seconds: float,
    ) -> None:
        self.recorder.append_record(
            {
                "event": "stage",
                "unit": unit.name,
                "stage": entry.stage,
                "attempt": n,
                "status": result["status"],
                "summary": result["summary"],
                "check": result.get("details", {}).get("check")
                if isinstance(result.get("details"), dict)
                else None,
                "cause": cause,
                "exit_code": exit_code,
                "usage": result.get("usage", "not reported"),
                "findings": findings,
                "unenforced": list(self.flow.stages[entry.stage].unenforced),
                "seconds": round(seconds, 3),
            }
        )


def _read_text(path: Path) -> str | None:
    try:
        if path.stat().st_size > _MAX_SCAN_BYTES:
            return None
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
