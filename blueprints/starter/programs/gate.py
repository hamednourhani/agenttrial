"""Gate: every task so far must have its answer, equal to the hidden expected one."""

from __future__ import annotations

import json
import os
from pathlib import Path


def main() -> None:
    workspace = Path(os.environ["AGENTTRIAL_WORKSPACE"])
    unit = os.environ["AGENTTRIAL_UNIT"]
    expected = json.loads((workspace / "checks" / "expected.json").read_text(encoding="utf-8"))
    ids = list(expected)
    so_far = ids[: ids.index(unit) + 1] if unit in ids else ids
    wrong = [
        t
        for t in so_far
        if not (workspace / "code" / "answers" / f"{t}.txt").is_file()
        or (workspace / "code" / "answers" / f"{t}.txt").read_text(encoding="utf-8") != expected[t]
    ]
    feedback = workspace / "feedback" / "gate"
    feedback.mkdir(parents=True, exist_ok=True)
    text = "all answers so far are right" if not wrong else f"wrong or missing: {', '.join(wrong)}"
    (feedback / "feedback.txt").write_text(text + "\n", encoding="utf-8")
    out = {
        "status": "pass" if not wrong else "fail",
        "summary": f"{len(so_far) - len(wrong)} of {len(so_far)} answers right",
        "details": {"wrong": wrong},
    }
    (Path(os.environ["AGENTTRIAL_RESULT_DIR"]) / "result.json").write_text(
        json.dumps(out), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
