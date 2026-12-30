"""The report is built from the record alone and knows no stage and no usage key by name."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agenttrial.flowio.report import render_report, task_rows


def _run_dir(tmp: Path, rows: list[dict[str, Any]]) -> Path:
    (tmp / "results").mkdir(parents=True)
    (tmp / "results/record.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8"
    )
    (tmp / "state.yaml").write_text(
        json.dumps({"spec": {"tasks_done": ["t1"], "stalled": False}}), encoding="utf-8"
    )
    return tmp


def _loop_events() -> list[dict[str, Any]]:
    return [
        {"event": "try", "unit": "t1", "loop": "loop-1", "try": 1, "top": True},
        {"event": "decided", "unit": "t1", "loop": "loop-1", "try": 1, "top": True},
    ]


def _stage(stage: str, status: str, usage: Any) -> dict[str, Any]:
    return {
        "event": "stage",
        "unit": "t1",
        "stage": stage,
        "loop": "loop-1",
        "try": 1,
        "status": status,
        "summary": "s",
        "usage": usage,
    }


def test_usage_is_summed_by_the_key_names_the_stages_chose(tmp_path: Path) -> None:
    run_dir = _run_dir(
        tmp_path,
        [
            *_loop_events()[:1],
            _stage("one", "pass", {"mana": 3, "gold": 0.5}),
            _stage("two", "pass", {"mana": 4}),
            _stage("three", "pass", "not reported"),
            *_loop_events()[1:],
        ],
    )
    rows = task_rows(run_dir)
    assert rows[0]["usage"] == {"mana": 7, "gold": 0.5}
    assert rows[0]["tries"] == 1 and rows[0]["final"] == "pass"
    text = render_report("e", "a", "r", run_dir)
    assert "| unit | tries | last loop stage ended | first pass | gold | mana |" in text
    assert "| t1 | 1 | pass | 1 | 0.5000 | 7 |" in text
    assert "Totals: gold 0.5000, mana 7" in text


def test_a_run_where_no_stage_reported_usage_says_so(tmp_path: Path) -> None:
    run_dir = _run_dir(tmp_path, [*_loop_events(), _stage("only", "pass", "not reported")])
    text = render_report("e", "a", "r", run_dir)
    assert "Totals: no stage reported usage" in text and "| t1 | 1 | pass | 1 |" in text
