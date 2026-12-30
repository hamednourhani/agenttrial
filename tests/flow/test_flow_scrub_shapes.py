"""What the last hiding step treats as a secret by shape, and what it leaves alone (code)."""

from __future__ import annotations

import pytest

from agenttrial.flow.scrub import Scrubber

# Built from parts so this file never holds a string that looks like a real key.
KEY = "sk-" + "projA1b2C3d4E5f6G7h8"
QUOTED = 'password = "' + "correct" + "horsebattery" + '"'
WITH_DIGIT = "api_token: " + "abcdefg" + "12345"
ENV_STYLE = "API_KEY=" + "abcdefghij" + "klmn"


def _hide(text: str) -> tuple[str, list[tuple[str, str]]]:
    clean, found = Scrubber(guess=True).text(text, "t")
    return clean, [(f.kind, f.label) for f in found]


@pytest.mark.parametrize(
    "text", [KEY, "ghp_" + "A" * 20, "AKIA" + "ABCDEFGHIJKLMNOP", "xoxb-" + "1" * 14]
)
def test_a_real_key_shape_is_hidden(text: str) -> None:
    clean, found = _hide(f"token {text} end")
    assert text not in clean
    assert ("secret", "key-prefix") in found


@pytest.mark.parametrize("text", [QUOTED, WITH_DIGIT, ENV_STYLE])
def test_a_secret_looking_assignment_is_hidden(text: str) -> None:
    clean, found = _hide(text)
    assert "[secret]" in clean
    assert ("secret", "assignment") in found


@pytest.mark.parametrize(
    "code",
    [
        "r.skipWhitespace(); resp := skuOrderRulesResult(x)",
        "IdempotencyKey:      idempotencyKey,",
        "dispatchByKey:   map[string][]byte{}",
        "const sku_allocation_state = load()",
    ],
)
def test_ordinary_code_is_not_reported_as_a_secret(code: str) -> None:
    clean, found = _hide(code)
    assert clean == code
    assert found == []
