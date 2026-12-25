"""Single source of truth for operational defaults and package version.

Kept inside ``agenttrial.contracts`` (stdlib-only leaf layer) so ``core``,
``adapters``, ``cli``, and tests share one definition without breaking
import-linter boundaries. Intentionally not re-exported from
``agenttrial.contracts.__all__`` so the frozen v1 contract surface snapshot
remains unchanged.
"""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

from agenttrial.contracts.types import TaskLimits

DEFAULT_MAX_ITERS = 10
DEFAULT_MAX_TASK_TOKENS = 20_000_000
DEFAULT_MAX_RESPONSE_TOKENS = 16_384
DEFAULT_AUTO_SMOKE_RETRIES = 3
DEFAULT_STEP_CAP = 150
DEFAULT_REQUEST_TIMEOUT_SECONDS = 240.0
DEFAULT_PROVIDER_RETRIES = 5

DEFAULT_TASK_LIMITS = TaskLimits(
    max_iters=DEFAULT_MAX_ITERS,
    max_task_tokens=DEFAULT_MAX_TASK_TOKENS,
    auto_smoke_retries=DEFAULT_AUTO_SMOKE_RETRIES,
    step_cap=DEFAULT_STEP_CAP,
)


def get_package_version() -> str:
    """Return the installed package version from ``pyproject.toml`` metadata."""
    try:
        return version("agenttrial")
    except PackageNotFoundError:
        return "0.0.0+dev"
