"""Loops: a stage that does not pass sends its loop back to its start (ADR-0022).

The runner reads one thing about a stage inside a loop, its status. A loop may hold other loops;
a loop that uses up its tries fails the loop around it, or stalls the task when it is the
outermost one. This mixin holds only that walk; the runner supplies the stage machinery.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from agenttrial.flow.model import CompiledFlow, Entry, LoopDef, Unit
from agenttrial.flow.recording import Recorder
from agenttrial.flow.state import FINAL, PASS, FlowState, StageProgress, StateStore

logger = logging.getLogger(__name__)

FAIL = "__fail__"  # a stage in the loop did not pass: the loop goes back to its start
STOP = "__stop__"  # a brake ended the task outside any loop: the run goes on with the next unit


@dataclass(frozen=True)
class Group:
    """A loop and what it holds: stages and other groups, in order."""

    loop: str
    items: list[Entry | Group]


Item = Entry | Group


class LoopWalker:
    flow: CompiledFlow
    state: FlowState
    recorder: Recorder
    store: StateStore

    # supplied by the runner
    def _advance(self) -> None:
        raise NotImplementedError

    def _brake_reason(self, unit: Unit) -> str | None:
        raise NotImplementedError

    def _brake(self, unit: Unit, reason: str) -> None:
        raise NotImplementedError

    def _run_stage(self, unit: Unit, entry: Entry) -> None:
        raise NotImplementedError

    def _skip(self, unit: Unit, entry: Entry, reason: str, check: str) -> None:
        raise NotImplementedError

    def _stall(self, unit: Unit, reason: str, check: str) -> str:
        raise NotImplementedError

    def _try_cap(self, declared: int) -> int:
        raise NotImplementedError

    def _path(self, entry: Entry) -> list[str]:
        """The loops around a stage, outermost first."""
        out: list[str] = []
        loop = entry.loop
        while loop is not None:
            out.append(loop)
            loop = self.flow.loops[loop].parent
        return out[::-1]

    def _tree(self, entries: list[Entry], depth: int = 0) -> list[Item]:
        """The unit's stages as a tree: a stage, or a loop id with the items inside it."""
        items: list[Item] = []
        i = 0
        while i < len(entries):
            path = self._path(entries[i])
            if len(path) == depth:
                items.append(entries[i])
                i += 1
                continue
            j = i
            while j < len(entries) and self._path(entries[j])[: depth + 1] == path[: depth + 1]:
                j += 1
            items.append(Group(path[depth], self._tree(entries[i:j], depth + 1)))
            i = j
        return items

    def _run_items(self, unit: Unit, items: list[Item], loop: LoopDef | None) -> str | None:
        """Run the items in order. None: all went on. FAIL: go back. Else: why the task stopped."""
        for item in items:
            if isinstance(item, Group):
                result = self._run_loop(unit, self.flow.loops[item.loop], item.items)
            else:
                result = self._run_entry(unit, item, loop is not None)
            if result is not None:
                return result
        return None

    def _run_entry(self, unit: Unit, entry: Entry, in_loop: bool) -> str | None:
        if self._status(entry.stage) not in FINAL:
            self._advance()
            reason = self._brake_reason(unit)
            if reason:
                self._brake(unit, reason)
                return reason if in_loop else STOP
            self.state.position = entry.stage
            if entry.enabled:
                self._run_stage(unit, entry)
            else:
                self._skip(unit, entry, "turned off by the arm", "RT_SKIPPED")
        status = self._status(entry.stage)
        if not in_loop or status in (PASS, "skipped"):
            return None
        if status == "error":
            msg = "a stage ended in error inside a loop"
            logger.error("%s: %s/%s", msg, unit.name, entry.stage)
            return self._stall(unit, "stage_error", "RT_LOOP_STAGE_ERROR")
        return FAIL

    def _status(self, stage: str) -> str:
        return self.state.stages[stage].status

    def _subtree(self, items: list[Item]) -> tuple[list[str], list[str]]:
        """(stage names, loop ids) inside the items, at any depth."""
        stages: list[str] = []
        loops: list[str] = []
        for item in items:
            if isinstance(item, Group):
                loops.append(item.loop)
                inner_stages, inner_loops = self._subtree(item.items)
                stages += inner_stages
                loops += inner_loops
            else:
                stages.append(item.stage)
        return stages, loops

    def _begin_try(self, unit: Unit, loop: LoopDef, items: list[Item]) -> None:
        st = self.state
        stages, inner = self._subtree(items)
        st.tries[loop.id] = st.tries.get(loop.id, 0) + 1
        for loop_id in inner:
            st.tries.pop(loop_id, None)  # a loop inside starts with fresh tries
        for name in stages:
            st.stages[name] = StageProgress(runs=st.stages[name].runs)
        self.recorder.append_record(
            {
                "event": "try",
                "unit": unit.name,
                "loop": loop.id,
                "try": st.tries[loop.id],
                "top": loop.parent is None,
            }
        )
        self.store.save(st)

    def _note(self, event: str, unit: Unit, loop: LoopDef) -> None:
        """Record a loop's end once, even when a resumed run walks over it again."""
        n = self.state.tries[loop.id]
        for r in self.recorder.read("record.jsonl"):
            same = (r.get("event"), r.get("unit"), r.get("loop"), r.get("try"))
            if same == (event, unit.name, loop.id, n):
                return
        self.recorder.append_record(
            {
                "event": event,
                "unit": unit.name,
                "loop": loop.id,
                "try": n,
                "top": loop.parent is None,
            }
        )

    def _run_loop(self, unit: Unit, loop: LoopDef, items: list[Item]) -> str | None:
        """Repeat the items until all pass. A fail goes back to the start of THIS loop."""
        if self.state.tries.get(loop.id, 0) == 0:
            self._begin_try(unit, loop, items)
        while True:
            result = self._run_items(unit, items, loop)
            if result is None:
                self._note("decided", unit, loop)
                return None
            if result != FAIL:
                return result
            if self.state.tries[loop.id] >= self._try_cap(loop.max_tries):
                self._note("exhausted", unit, loop)
                if loop.parent is None:
                    return self._stall(unit, "max_tries", "RT_LOOP_STALLED")
                return FAIL  # the loop around this one counts it as a failed try
            self._begin_try(unit, loop, items)
