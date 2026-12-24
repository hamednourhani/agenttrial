"""Deterministic CLI and REPORT.md report generation."""

from agenttrial.report.generator import (
    build_report_data,
    compute_mttr_episodes,
    render_report_markdown,
    render_report_text,
    write_report_markdown,
)

__all__ = [
    "build_report_data",
    "compute_mttr_episodes",
    "render_report_markdown",
    "render_report_text",
    "write_report_markdown",
]
