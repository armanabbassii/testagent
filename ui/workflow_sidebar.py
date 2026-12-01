"""Shared WorkflowStepper and token sidebar for wizard and Batch Tests."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path

import streamlit as st

from src.token_usage import TokenUsage
from ui.usage_view import build_usage_rows, token_usage_label, usage_totals_from
from ui.workflow import STEP_COUNT, STEP_TITLES, STATUS_LABELS, USAGE_NOT_AVAILABLE

_DEFAULT_CAPTION = (
    "Provider-reported usage. Each step's count includes every model call it "
    "made (batches and retries), and is replaced — not added — when the step "
    "is run again. A failed run keeps what it already consumed."
)
_DEFAULT_KEY_PREFIX = "workflow_sidebar_wizard_nav"
_STYLESHEET = Path(__file__).parent / "assets" / "workflow_stepper.css"
_PAGE_KEY = "_workflow_display_page"
BATCH_DISPLAY_KEY = "_batch_workflow_display"


def track_workflow_page(page: str) -> None:
    """Clear only ephemeral Batch display state when the workspace page changes."""
    previous = st.session_state.get(_PAGE_KEY)
    if page != previous:
        st.session_state.pop(BATCH_DISPLAY_KEY, None)
        st.session_state[_PAGE_KEY] = page


def step_visual_status(status: str, step: int, current_step: int | None) -> str:
    """Execution status wins over selection, so failures never look successful."""
    if status in ("failed", "blocked"):
        return "failed"
    if step == current_step or status in ("current", "running"):
        return "active"
    if status in ("completed", "auto_completed"):
        return "completed"
    if status == "locked":
        return "locked"
    if status == "stale":
        return "stale"
    return "pending"


_ICONS = {
    "pending": ":material/radio_button_unchecked:",
    "locked": ":material/lock:",
    "active": ":material/play_circle:",
    "completed": ":material/check_circle:",
    "failed": ":material/error:",
    "stale": ":material/history:",
}


@dataclass(frozen=True)
class WorkflowStepper:
    """One native-button layout, stylesheet and status mapping for both modes."""

    key_prefix: str = _DEFAULT_KEY_PREFIX

    def render(
        self,
        statuses: Iterable[tuple[int, str]],
        *,
        current_step: int | None,
        is_unlocked: Callable[[int], bool],
        on_navigate: Callable[[int], None] | None = None,
        disabled: bool = False,
        progress: float | None = None,
        progress_text: str | None = None,
    ) -> None:
        st.html(_STYLESHEET)
        if progress is not None:
            st.progress(progress, text=progress_text)
        with st.container(key=f"wf_stepper_{self.key_prefix}", gap=4):
            for step, status in statuses:
                visual = step_visual_status(status, step, current_step)
                with st.container(
                    key=f"wf_step_row_{self.key_prefix}_step_{step}_{visual}", gap=0
                ):
                    if st.button(
                        STEP_TITLES[step],
                        key=f"{self.key_prefix}_{step}",
                        icon=_ICONS[visual],
                        type="primary" if visual == "active" else "tertiary",
                        disabled=disabled or not is_unlocked(step) or on_navigate is None,
                        help=STATUS_LABELS.get(status, status),
                        width="stretch",
                    ) and on_navigate is not None:
                        on_navigate(step)
                        st.rerun()


def render_workflow_nav(
    statuses: Iterable[tuple[int, str]],
    *,
    current_step: int | None,
    is_unlocked: Callable[[int], bool],
    key_prefix: str = _DEFAULT_KEY_PREFIX,
    on_navigate: Callable[[int], None] | None = None,
    disabled: bool = False,
    progress: float | None = None,
    progress_text: str | None = None,
) -> None:
    WorkflowStepper(key_prefix).render(
        statuses, current_step=current_step, is_unlocked=is_unlocked,
        on_navigate=on_navigate, disabled=disabled, progress=progress,
        progress_text=progress_text,
    )


def render_token_usage(
    usages: Mapping[int, TokenUsage | None],
    *,
    executed_steps: Iterable[int] = (),
    error_steps: Iterable[int] = (),
    caption: str = _DEFAULT_CAPTION,
    idle: bool = False,
) -> None:
    totals = usage_totals_from(usages.values())
    rows = build_usage_rows(usages, executed_steps, error_steps)
    if idle:
        # A fresh execution has consumed zero. Missing *reported* usage after
        # execution still keeps the shared "not reported" / "no calls" semantics.
        rows = [
            {"Step": f"Step {step}", "Prompt": "0", "Completion": "0", "Total": "0"}
            for step in range(1, STEP_COUNT + 1)
        ] + [{"Step": "All steps", "Prompt": "0", "Completion": "0", "Total": "0"}]
    label = "LLM token usage · 0 tokens" if idle else token_usage_label(totals)
    with st.expander(label, icon=":material/data_usage:"):
        st.dataframe(rows, hide_index=True, width="stretch")
        st.caption(caption)


def render_workflow_sidebar(
    *,
    statuses: Iterable[tuple[int, str]],
    current_step: int | None,
    is_unlocked: Callable[[int], bool],
    usages: Mapping[int, TokenUsage | None],
    executed_steps: Iterable[int] = (),
    error_steps: Iterable[int] = (),
    key_prefix: str = _DEFAULT_KEY_PREFIX,
    on_navigate: Callable[[int], None] | None = None,
    disabled: bool = False,
    progress: float | None = None,
    progress_text: str | None = None,
    caption: str = _DEFAULT_CAPTION,
    footer: Callable[[], None] | None = None,
    idle: bool = False,
    in_sidebar: bool = False,
) -> None:
    with nullcontext() if in_sidebar else st.sidebar:
        st.subheader("Workflow", icon=":material/route:")
        render_workflow_nav(
            statuses, current_step=current_step, is_unlocked=is_unlocked,
            key_prefix=key_prefix, on_navigate=on_navigate, disabled=disabled,
            progress=progress, progress_text=progress_text,
        )
        st.space("small")
        render_token_usage(
            usages, executed_steps=executed_steps, error_steps=error_steps,
            caption=caption, idle=idle,
        )
        if footer is not None:
            footer()


__all__ = [
    "BATCH_DISPLAY_KEY", "USAGE_NOT_AVAILABLE", "WorkflowStepper", "render_token_usage",
    "render_workflow_nav", "render_workflow_sidebar", "step_visual_status", "track_workflow_page",
]
