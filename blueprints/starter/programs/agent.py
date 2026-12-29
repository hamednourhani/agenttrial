"""Stub agent: writes the answer its script lists for this task and round. No model, no key."""

from __future__ import annotations

import json
import os
from pathlib import Path


def main() -> None:
    workspace = Path(os.environ["AGENTTRIAL_WORKSPACE"])
    unit = os.environ["AGENTTRIAL_UNIT"]
    round_number = int(os.environ.get("AGENTTRIAL_ROUND", "1"))
    script_path = workspace / os.environ.get("SCRIPT", "stub/script.json")
    result = Path(os.environ["AGENTTRIAL_RESULT_DIR"]) / "result.json"
    if not script_path.is_file():
        why = "no script: this stage needs the arm's stub/script.json"
        out = {"status": "error", "summary": why}
    else:
        answers = json.loads(script_path.read_text(encoding="utf-8")).get(unit, [])
        if not answers:
            out = {"status": "fail", "summary": f"the script has no answer for {unit}"}
        else:
            answer = answers[min(max(round_number - 1, 0), len(answers) - 1)]
            target = workspace / "code" / "answers" / f"{unit}.txt"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(answer, encoding="utf-8")
            out = {
                "status": "pass",
                "summary": f"wrote the answer for {unit} (round {round_number})",
                "usage": {"steps": 1},
            }
    result.write_text(json.dumps(out), encoding="utf-8")


if __name__ == "__main__":
    main()
