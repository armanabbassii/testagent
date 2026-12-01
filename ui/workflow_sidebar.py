"""
ui/workflow_sidebar.py — one sidebar for the wizard and Batch Tests.

Both pages show the same five-step workflow navigation and the same
provider-reported token table. This module owns that presentation; the
caller only supplies state (statuses, current step, usage) and, for the
wizard, a navigation callback.

The DOM decoration keeps the compact Kibana-style navigation without
rewriting Streamlit's global CSS. It is applied only to buttons inside the
sidebar whose label matches one of the five shared step titles.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Mapping

import streamlit as st
import streamlit.components.v1 as components

from src.token_usage import TokenUsage
from ui.components import STATUS_ICONS
from ui.usage_view import build_usage_rows, token_usage_label, usage_totals_from
from ui.workflow import (
    STEP_COUNT,
    STEP_TITLES,
    STATUS_LABELS,
    USAGE_NOT_AVAILABLE,
)

_DEFAULT_CAPTION = (
    "Provider-reported usage. Each step's count includes every model call it "
    "made (batches and retries), and is replaced — not added — when the step "
    "is run again. A failed run keeps what it already consumed."
)
_DEFAULT_KEY_PREFIX = "workflow_sidebar_nav"


def _decorate_nav(statuses: list[tuple[int, str]], key_prefix: str) -> None:
    """Inline-style only the matching sidebar buttons (no global overrides)."""
    payload = json.dumps(
        {
            "status": {str(step): status for step, status in statuses},
            "titles": {str(step): STEP_TITLES[step] for step in range(1, STEP_COUNT + 1)},
            "prefix": key_prefix,
        }
    )
    components.html(
        "<script>"
        f"const p={payload};"
        "function applySharedWfNav(){"
        " const root = window.parent && window.parent.document ? window.parent.document : document;"
        " const sidebar = root.querySelector('section[data-testid=\"stSidebar\"]');"
        " if (!sidebar) return;"
        " const buttons = Array.from(sidebar.querySelectorAll('button'));"
        " for (const [step,title] of Object.entries(p.titles)) {"
        "  const btn = buttons.find(b => (b.innerText||'').replace(/\\s+/g,' ').trim().includes(title));"
        "  if (!btn) continue;"
        "  btn.classList.add('tf-wf-nav-btn');"
        "  btn.setAttribute('data-step', step);"
        "  btn.setAttribute('data-status', p.status[step]||'');"
        "  btn.setAttribute('data-nav-prefix', p.prefix);"
        "  btn.style.display='flex'; btn.style.alignItems='center'; btn.style.width='100%';"
        "  btn.style.minHeight='48px'; btn.style.height='48px'; btn.style.padding='8px';"
        "  btn.style.gap='8px'; btn.style.boxSizing='border-box';"
        "  const isPrimary = btn.getAttribute('kind')==='primary';"
        "  if(!isPrimary) btn.style.borderLeft='3px solid transparent';"
        "  const icon = btn.querySelector('span[data-testid=\"stIconMaterial\"]');"
        "  if (icon){ icon.style.marginLeft='0'; icon.style.marginRight='0';"
        "   icon.style.flex='0 0 14px'; icon.style.width='14px'; icon.style.maxWidth='14px';"
        "   icon.style.height='14px'; icon.style.display='inline-flex';"
        "   icon.style.alignItems='center'; icon.style.justifyContent='center'; }"
        " }"
        "}"
        "applySharedWfNav(); setTimeout(applySharedWfNav,100); setTimeout(applySharedWfNav,500);"
        "</script>",
        height=0,
    )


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
    """The shared five-step sidebar navigation."""
    steps = list(statuses)
    if progress is not None:
        if progress_text is None:
            st.progress(progress)
        else:
            st.progress(progress, text=progress_text)

    with st.container(gap="small"):
        for step, status in steps:
            if st.button(
                STEP_TITLES[step],
                key=f"{key_prefix}_{step}",
                icon=STATUS_ICONS[status],
                type="primary" if step == current_step else "tertiary",
                disabled=disabled or not is_unlocked(step) or on_navigate is None,
                help=STATUS_LABELS[status],
                width="stretch",
            ):
                if on_navigate is not None:
                    on_navigate(step)
                    st.rerun()
    _decorate_nav(steps, key_prefix)


def render_token_usage(
    usages: Mapping[int, TokenUsage | None],
    *,
    executed_steps: Iterable[int] = (),
    error_steps: Iterable[int] = (),
    caption: str = _DEFAULT_CAPTION,
) -> None:
    """The shared provider-reported token table, with an honest cumulative row."""
    totals = usage_totals_from(usages.values())
    rows = build_usage_rows(usages, executed_steps, error_steps)
    with st.expander(token_usage_label(totals), icon=":material/data_usage:"):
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
) -> None:
    """Header + navigation + token usage — the complete shared sidebar."""
    with st.sidebar:
        st.subheader("Workflow", icon=":material/route:")
        render_workflow_nav(
            statuses,
            current_step=current_step,
            is_unlocked=is_unlocked,
            key_prefix=key_prefix,
            on_navigate=on_navigate,
            disabled=disabled,
            progress=progress,
            progress_text=progress_text,
        )
        st.space("small")
        render_token_usage(
            usages,
            executed_steps=executed_steps,
            error_steps=error_steps,
            caption=caption,
        )
        if footer is not None:
            footer()


__all__ = [
    "USAGE_NOT_AVAILABLE",
    "render_token_usage",
    "render_workflow_nav",
    "render_workflow_sidebar",
]
