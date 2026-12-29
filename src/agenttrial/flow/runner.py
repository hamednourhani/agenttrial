"""The flow runner: stages in order, results recorded verbatim, loops with a deciding stage.

Phase 1 is blind: it never reads `pass` or `fail`. Phase 2 reads one thing only, the status of
the stage a loop names in `decides`, to end the loop. It enforces the four rules (access,
scrubbing with findings, verbatim recording, freeze) and the blind brakes (retries for
infrastructure errors, task time, task tokens, loop rounds).
"""

from __future__ import annotations

import json
import logging
import os
import secrets
import shutil
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agenttrial.flow.attempt import RUNTIME_CHECKS, runner_result
from agenttrial.flow.environment import Registry
from agenttrial.flow.errors import FlowError, FrozenMismatch, NotConfirmed, PreflightError
from agenttrial.flow.model import CompiledFlow, Entry, LoopDef, Unit
from agenttrial.flow.options import ForkSpec, RunOptions
from agenttrial.flow.plan import render_plan
from agenttrial.flow.preflight import preflight
from agenttrial.flow.recording import Recorder
from agenttrial.flow.scrub import Scrubber
from agenttrial.flow.snapshot import Snapshots
from agenttrial.flow.stagerun import StageExecutor
from agenttrial.flow.state import (
    FINAL,
    PASS,
    RUNNING,
    FlowState,
    StageProgress,
    StateStore,
)

__all__ = ["RUNTIME_CHECKS", "FlowRunner", "ForkSpec", "RunOptions", "RunSummary"]
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RunSummary:
    frozen_hash: str
    tasks_done: list[str]
    records: list[dict[str, Any]]
    findings: list[dict[str, Any]]
    stalled: dict[str, str] | None = None

    def stages(self, unit: str | None = None) -> list[dict[str, Any]]:
        return [
            r for r in self.records if r["event"] == "stage" and (unit is None or r["unit"] == unit)
        ]

    def stops(self) -> dict[str, str]:
        return {r["unit"]: r["reason"] for r in self.records if r["event"] == "stop"}

    def decisions(self) -> dict[str, int]:
        """Unit -> the round in which its loop was decided (passed)."""
        return {r["unit"]: r["round"] for r in self.records if r["event"] == "decided"}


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
        options: RunOptions | None = None,
    ) -> None:
        self.opts = options or RunOptions()
        self.flow, self.run_dir, self.workspace = flow, Path(run_dir), Path(workspace)
        self.registry, self.confirm, self.clock = registry, confirm, clock
        self.environ = dict(os.environ if environ is None else environ)
        self.recorder = Recorder(self.run_dir)
        self.snap = Snapshots(self.run_dir / "git", self.workspace, flow.tracked_paths())
        self.store = StateStore(self.run_dir / "state.yaml")
        self.exec = StageExecutor(
            flow, self.recorder, registry, self.environ, self.workspace, clock, self.opts.env or {}
        )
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
            self.store.save(self.state)  # a crash from here on resumes instead of being refused
        self.exec.scrubber = self._make_scrubber()
        self._record_limits()
        for unit in self._units():
            if unit.name in self.state.tasks_done:
                if unit.name == self.opts.until:
                    break  # the asked-for range is already finished: nothing more to run
                continue
            if unit.kind == "finish" and self.opts.until is not None:
                break  # a partial run (--tasks) never runs the finish phase
            self._enter(unit)
            stall = self._run_unit(unit)
            if stall:
                self.state.stalled = True
                self.store.save(self.state)
                break
            self._leave(unit)
            if unit.name == self.opts.until:
                break
        return self.summary()

    def _task_cap(self) -> int | None:
        given = self.opts.task_tokens
        return given if given is not None else self.flow.task_token_limit

    def _round_cap(self, declared: int) -> int:
        given = self.opts.max_rounds
        return given if given is not None else declared

    def _record_limits(self) -> None:
        o = self.opts
        self.recorder.append_record(
            {
                "event": "limits",
                "max_rounds": o.max_rounds,
                "task_tokens": o.task_tokens,
                "env_overrides": {k: sorted(v) for k, v in (o.env or {}).items()},
                "until": o.until,
            }
        )

    def summary(self) -> RunSummary:
        st = self.state
        stalled = {"unit": st.task, "reason": st.stop_reason or ""} if st.stalled else None
        return RunSummary(
            self.flow.hash,
            list(st.tasks_done),
            self.recorder.read("record.jsonl"),
            self.recorder.read("findings.jsonl"),
            stalled,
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
        fork = self.opts.fork
        if fork is None:
            return FlowState(self.run_dir.name, self.flow.hash, "", last_commit=self.snap.init())
        shutil.copytree(fork.source_git, self.run_dir / "git")
        self.snap.write_excludes()
        self.snap.restore(self.flow.tracked_paths(), fork.commit)
        commit = self.snap.commit("fork")
        self.recorder.inherit(fork.source_git.parent / "results", fork.tasks_done)
        self.recorder.append_record(
            {"event": "forked", "inherited": list(fork.tasks_done), "commit": fork.commit}
        )
        return FlowState(
            self.run_dir.name,
            self.flow.hash,
            "",
            tasks_done=list(fork.tasks_done),
            last_commit=commit,
        )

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
        resuming = st.task == unit.name and bool(st.stages)
        if resuming and st.stalled:  # a stalled task starts again from where it began
            self.snap.restore(self.flow.tracked_paths(), st.base_commit or st.last_commit or "")
            self.recorder.archive_stalled(unit.name, unit.kind)
            resuming = False
        if not resuming:
            st.task, st.position, st.task_elapsed_seconds = unit.name, unit.entries[0].stage, 0.0
            st.stop_reason, st.stalled, st.round, st.task_tokens = None, False, 0, 0
            st.base_commit = st.last_commit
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

    def _segments(self, unit: Unit) -> list[tuple[str | None, list[Entry]]]:
        out: list[tuple[str | None, list[Entry]]] = []
        for entry in unit.entries:
            if out and out[-1][0] == entry.loop and entry.loop is not None:
                out[-1][1].append(entry)
            else:
                out.append((entry.loop, [entry]))
        return out

    def _run_unit(self, unit: Unit) -> str | None:
        """Run the unit. Returns why it stalled (a loop gave up), else None."""
        for loop_id, entries in self._segments(unit):
            if loop_id is None:
                if self._run_entries(unit, entries):
                    return None  # a blind brake ended the task; the run goes on
                continue
            reason = self._run_loop(unit, self.flow.loops[loop_id], entries)
            if reason:
                return reason
        return None

    def _brake_reason(self, unit: Unit) -> str | None:
        st = self.state
        limit = self.flow.task_timeout_seconds if unit.kind == "task" else None
        if limit is not None and st.task_elapsed_seconds >= limit:
            return "task_timeout"
        cap = self._task_cap()
        if cap is not None and unit.kind == "task" and st.task_tokens >= cap:
            return "token_cap"
        return None

    def _stop(self, unit: Unit, reason: str, check: str) -> None:
        self.state.stop_reason = reason
        self.recorder.append_record(
            {"event": "stop", "unit": unit.name, "reason": reason, "check": check}
        )

    def _brake(self, unit: Unit, reason: str) -> None:
        check = "RT_BRAKE_TASK_TIMEOUT" if reason == "task_timeout" else "RT_BRAKE_TOKEN_CAP"
        self._stop(unit, reason, check)
        for entry in unit.entries:
            if self.state.stages[entry.stage].status not in FINAL:
                self._skip(unit, entry, f"the task stopped: {reason}", check)

    def _run_entries(self, unit: Unit, entries: list[Entry]) -> str | None:
        """Run entries in order. Returns the brake reason if one ended the task."""
        for entry in entries:
            if self.state.stages[entry.stage].status in FINAL:
                continue
            self._advance()
            reason = self._brake_reason(unit)
            if reason:
                self._brake(unit, reason)
                return reason
            self.state.position = entry.stage
            if entry.enabled:
                self._run_stage(unit, entry)
            else:
                self._skip(unit, entry, "turned off by the arm", "RT_SKIPPED")
        return None

    def _status(self, stage: str) -> str:
        return self.state.stages[stage].status

    def _run_loop(self, unit: Unit, loop: LoopDef, entries: list[Entry]) -> str | None:
        """Rounds of the loop's stages until the deciding stage passes. Returns the stall reason."""
        st = self.state
        while True:
            done = all(self._status(e.stage) in FINAL for e in entries)
            if st.round == 0 or done:
                if st.round and self._status(loop.decides) == PASS:
                    return None
                if st.round >= self._round_cap(loop.max_rounds):
                    return self._stall(unit, "max_rounds", "RT_LOOP_STALLED")
                st.round += 1
                for e in entries:
                    st.stages[e.stage] = StageProgress()
                self.store.save(st)
            reason = self._run_entries(unit, entries)
            if reason:
                return reason
            if any(self._status(e.stage) == "error" for e in entries):
                return self._stall(unit, "stage_error", "RT_LOOP_STAGE_ERROR")
            if self._status(loop.decides) == PASS:
                self.recorder.append_record(
                    {"event": "decided", "unit": unit.name, "round": st.round, "by": loop.decides}
                )
                return None

    def _stall(self, unit: Unit, reason: str, check: str) -> str:
        self._stop(unit, reason, check)
        self.store.save(self.state)
        return reason

    # ---- stages -----------------------------------------------------------------------
    def _loop_round(self, entry: Entry) -> int:
        return self.state.round if entry.loop else 0

    def _skip(self, unit: Unit, entry: Entry, reason: str, check: str) -> None:
        prog = self.state.stages[entry.stage]
        result = runner_result("skipped", check, reason)
        self.exec.record_not_run(
            unit, entry, max(prog.attempts, 1), self._loop_round(entry), result
        )
        prog.status = "skipped"
        self.store.save(self.state)

    def _extra_env(self, unit: Unit, n: int, rnd: int) -> dict[str, str]:
        env = {
            "AGENTTRIAL_UNIT": unit.name,
            "AGENTTRIAL_ROUND": str(rnd),
            "AGENTTRIAL_ATTEMPT": str(n),
        }
        cap = self._task_cap()
        if cap is not None and unit.kind == "task":
            env["AGENTTRIAL_TOKENS_LEFT"] = str(max(0, cap - self.state.task_tokens))
        return env

    def _run_stage(self, unit: Unit, entry: Entry) -> None:
        stage, prog = self.flow.stages[entry.stage], self.state.stages[entry.stage]
        rnd = self._loop_round(entry)
        if prog.attempts == 0:
            self.state.last_commit = self.snap.commit(f"before {unit.name}/{entry.stage}")
        while True:
            if prog.attempts >= stage.retry_max:
                msg = (
                    f"the stage used its {stage.retry_max} attempt(s); "
                    "an interrupted attempt still counts"
                )
                result = runner_result("error", "RT_ATTEMPTS_EXHAUSTED", msg)
                self.exec.record_not_run(unit, entry, prog.attempts + 1, rnd, result)
                prog.status = "error"
                self.store.save(self.state)
                return
            if prog.attempts > 0 and self.state.last_commit:
                self.snap.restore(entry.write, self.state.last_commit)
            prog.attempts += 1
            prog.status = RUNNING
            self.store.save(self.state)
            extra = self._extra_env(unit, prog.attempts, rnd)
            result, cause = self.exec.run_attempt(unit, entry, prog.attempts, rnd, extra)
            prog.status = result["status"]
            self._count_tokens(result)
            self._advance()
            self.store.save(self.state)
            retry = cause in stage.retry_when and prog.attempts < stage.retry_max
            if result["status"] == "error" and retry:
                continue
            return

    def _count_tokens(self, result: Mapping[str, Any]) -> None:
        usage = result.get("usage")
        if isinstance(usage, dict):
            self.state.task_tokens += int(usage.get("tokens_in", 0)) + int(
                usage.get("tokens_out", 0)
            )
