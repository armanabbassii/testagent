"""
ui/usage_view.py — shared, Streamlit-free formatting for LLM token usage.

Both the Single-Issue Wizard and Batch Tests render the same five-step usage
table. This module is the single source for the labels, the "not reported"
semantics and the cumulative row; neither page duplicates that logic.

``None`` always means "the provider did not report a number". It is never
turned into zero. ``no calls`` and ``not reported`` are kept distinct so a
step that ran without an LLM call cannot be confused with a step whose model
response carried no usage metadata.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from src.token_usage import TokenUsage

USAGE_NOT_AVAILABLE = "—"
USAGE_NO_CALLS = "no calls"
USAGE_NOT_REPORTED = "not reported"

_STEP_PREFIX = "Step "


def format_tokens(value: int | None) -> str:
    """Thousand-separated integer; a missing provider value stays a dash."""
    return USAGE_NOT_AVAILABLE if value is None else f"{value:,}"


def usage_totals_from(usages: Iterable[TokenUsage | None]) -> TokenUsage | None:
    """Combine provider-reported counts; ``None`` when nothing was reported."""
    total = TokenUsage()
    found = False
    for usage in usages:
        if usage is not None and usage.calls:
            total = total.combine(usage)
            found = True
    return total if found else None


def has_cached_tokens(usages: Iterable[TokenUsage | None]) -> bool:
    """Only show the Cached column once a provider actually reported it."""
    return any(usage is not None and usage.cached_tokens is not None for usage in usages)


def usage_values(usage: TokenUsage | None, executed: bool) -> tuple[str, str, str]:
    """(prompt, completion, total) for one row."""
    if not executed:
        return USAGE_NOT_AVAILABLE, USAGE_NOT_AVAILABLE, USAGE_NOT_AVAILABLE
    if usage is None or usage.calls == 0:
        return USAGE_NOT_AVAILABLE, USAGE_NOT_AVAILABLE, USAGE_NO_CALLS
    if (
        usage.prompt_tokens is None
        and usage.completion_tokens is None
        and usage.total_tokens is None
    ):
        return USAGE_NOT_AVAILABLE, USAGE_NOT_AVAILABLE, USAGE_NOT_REPORTED
    return (
        format_tokens(usage.prompt_tokens),
        format_tokens(usage.completion_tokens),
        format_tokens(usage.total_tokens),
    )


def _step_key(step: object) -> tuple[int, object]:
    try:
        return 0, int(step)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 1, str(step)


def build_usage_rows(
    usages: Mapping[object, TokenUsage | None],
    executed_steps: Iterable[object] = (),
    error_steps: Iterable[object] = (),
    *,
    total_label: str = "All steps",
) -> list[dict[str, str]]:
    """One row per step plus the cumulative row, with honest missing states."""
    executed = set(executed_steps)
    errors = set(error_steps)
    show_cached = has_cached_tokens(usages.values())
    rows: list[dict[str, str]] = []

    for step in sorted(usages, key=_step_key):
        usage = usages[step]
        prompt, completion, total = usage_values(usage, step in executed)
        row = {
            "Step": f"{_STEP_PREFIX}{step}" + (" ⚠" if step in errors else ""),
            "Prompt": prompt,
            "Completion": completion,
            "Total": total,
        }
        if show_cached:
            row["Cached"] = format_tokens(usage.cached_tokens if usage else None)
        rows.append(row)

    totals = usage_totals_from(usages.values())
    prompt, completion, total = usage_values(totals, totals is not None)
    total_row = {
        "Step": total_label,
        "Prompt": prompt,
        "Completion": completion,
        "Total": total,
    }
    if show_cached:
        total_row["Cached"] = format_tokens(totals.cached_tokens if totals else None)
    rows.append(total_row)
    return rows


def token_usage_label(totals: TokenUsage | None, base: str = "LLM token usage") -> str:
    """Expander title; the total is visible even while the table is collapsed."""
    if totals is not None and totals.total_tokens is not None:
        return f"{base} · {totals.total_tokens:,} tokens"
    return base


__all__ = [
    "USAGE_NO_CALLS",
    "USAGE_NOT_AVAILABLE",
    "USAGE_NOT_REPORTED",
    "build_usage_rows",
    "format_tokens",
    "has_cached_tokens",
    "token_usage_label",
    "usage_totals_from",
    "usage_values",
]
