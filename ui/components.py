"""
ui/components.py — تکه‌های نمایشیِ مشترکِ قدم‌ها داخلِ ویزارد

هر قدم در ویزارد ورودی‌هایش را از وضعیتِ جریان می‌گیرد، نه از کپی/پیستِ
JSON. این ماژول همان نمایشِ مشترکِ آن ورودی‌هاست: به کاربر نشان می‌دهد چه
چیزی خودکار از قدم‌های قبلی رسیده و امکانِ دیدنِ خودِ JSON را هم می‌دهد.

هیچ منطقِ کسب‌وکاری اینجا نیست — فقط نمایش.
"""

from __future__ import annotations

import streamlit as st

from ui.workflow import (
    STATUS_AUTO_COMPLETED,
    STATUS_AVAILABLE,
    STATUS_BLOCKED,
    STATUS_COMPLETED,
    STATUS_CURRENT,
    STATUS_FAILED,
    STATUS_LABELS,
    STATUS_LOCKED,
    STATUS_RUNNING,
    STATUS_STALE,
    STEP_TITLES,
    WorkflowState,
    propagated_steps,
)

# ── نمایشِ وضعیتِ قدم‌ها ────────────────────────────────────────────────────
# فقط ظاهرِ همان وضعیت‌های ui/workflow.py (WorkflowState.status)؛ هیچ وضعیتی
# این‌جا ساخته یا حدس زده نمی‌شود.
STATUS_ICONS: dict[str, str] = {
    STATUS_COMPLETED: ":material/check_circle:",
    STATUS_AUTO_COMPLETED: ":material/task_alt:",
    STATUS_CURRENT: ":material/radio_button_checked:",
    STATUS_AVAILABLE: ":material/radio_button_unchecked:",
    STATUS_STALE: ":material/history:",
    STATUS_LOCKED: ":material/lock:",
    STATUS_RUNNING: ":material/progress_activity:",
    STATUS_FAILED: ":material/error:",
    STATUS_BLOCKED: ":material/block:",
}

# رنگ‌های st.badge و متنِ رنگیِ Markdown.
STATUS_COLORS: dict[str, str] = {
    STATUS_COMPLETED: "green",
    STATUS_AUTO_COMPLETED: "blue",
    STATUS_CURRENT: "primary",
    STATUS_AVAILABLE: "gray",
    STATUS_STALE: "orange",
    STATUS_LOCKED: "gray",
    STATUS_RUNNING: "blue",
    STATUS_FAILED: "red",
    STATUS_BLOCKED: "red",
}

STEP_SYMBOLS: dict[int, str] = {
    1: ":material/assignment:",
    2: ":material/api:",
    3: ":material/account_tree:",
    4: ":material/inventory_2:",
    5: ":material/fact_check:",
}


# ── رنگِ دکمه‌های اجرا ──────────────────────────────────────────────────────
# تمِ Streamlit فقط یک رنگِ اصلی (primaryColor، فیروزه‌ای) دارد که دکمه‌ی تأیید
# و بقیه‌ی دکمه‌های primary هم از آن استفاده می‌کنند. دکمه‌های اجرا رنگِ خودشان
# را دارند تا با سبزِ «تأیید/تمام‌شده» اشتباه نشوند — با همان روشِ مستند:
# کلیدِ ویجت → کلاسِ «st-key-<key>». فقط همین دکمه‌ها هدف‌اند؛ اندازه، فاصله و
# چیدمان دست نمی‌خورد و حالتِ غیرفعال همان ظاهرِ پیش‌فرضِ تم را دارد.
RUN_ALL_KEY = "workflow_run_all"


def run_step_key(step: int) -> str:
    """کلیدِ دکمه‌ی «Run Step N» — همان کلاسی که رنگِ آبی را می‌گیرد."""
    return f"workflow_run_{step}"


# آبی برای «Run Step»: قاب و متنِ آبی روی پس‌زمینه‌ی کم‌رنگ (کمتر برجسته).
# بنفش برای «Run All»: پُر، متنِ سفید (کنتراست ۵٫۷:۱) — دکمه‌ی اصلی.
# Kibana/EUI-inspired execution buttons (light theme).
_EXECUTION_BUTTON_CSS = """
<style>
{run_step} {{
  background-color: #E6F1FA;
  border: 1px solid #0077CC;
  color: #0061A6;
  font-weight: 500;
}}
{run_step_hover} {{
  background-color: #CCE4F5;
  border-color: #0061A6;
  color: #004D84;
}}
{run_step_active} {{
  background-color: #B3D7F0;
  border-color: #004D84;
}}
{run_step_focus} {{
  outline: 2px solid #0077CC;
  outline-offset: 2px;
}}
{run_all} {{
  background-color: #0077CC;
  border: 1px solid #0077CC;
  color: #FFFFFF;
  font-weight: 600;
}}
{run_all_hover} {{
  background-color: #0061A6;
  border-color: #0061A6;
  color: #FFFFFF;
}}
{run_all_active} {{
  background-color: #004D84;
  border-color: #004D84;
}}
{run_all_focus} {{
  outline: 2px solid #0077CC;
  outline-offset: 2px;
}}
</style>
"""


def _selectors(keys: list[str], state: str = "") -> str:
    # :not(:disabled) — دکمه‌ی غیرفعال همان ظاهرِ پیش‌فرضِ تم را نگه می‌دارد.
    return ",\n".join(f".st-key-{key} button:not(:disabled){state}" for key in keys)


def execution_button_css(step_count: int) -> str:
    """CSSِ رنگِ دکمه‌های اجرا — فقط برای کلیدهای run_step_key و RUN_ALL_KEY."""
    steps = [run_step_key(step) for step in range(1, step_count + 1)]
    return _EXECUTION_BUTTON_CSS.format(
        run_step=_selectors(steps),
        run_step_hover=_selectors(steps, ":hover"),
        run_step_active=_selectors(steps, ":active"),
        run_step_focus=_selectors(steps, ":focus-visible"),
        run_all=_selectors([RUN_ALL_KEY]),
        run_all_hover=_selectors([RUN_ALL_KEY], ":hover"),
        run_all_active=_selectors([RUN_ALL_KEY], ":active"),
        run_all_focus=_selectors([RUN_ALL_KEY], ":focus-visible"),
    )


def apply_execution_button_styles(step_count: int) -> None:
    """رنگِ دکمه‌های اجرا را یک بار برای کلِ صفحه اعمال می‌کند (بدونِ جای‌گرفتن در صفحه)."""
    st.html(execution_button_css(step_count))




_KIBANA_GLOBAL_CSS = """
<style>
:root {
  --header-bg: #23262D;
  --page-bg: #FFFFFF;
  --sidebar-bg: #FFFFFF;
  --toolbar-bg: #FBFCFD;

  --primary: #0077CC;
  --primary-hover: #0065B3;
  --primary-text: #0061A6;
  --primary-light: #CCE4F5;
  --primary-weak: #F5FBFF;

  --text-heading: #1E293B;
  --text-primary: #343741;
  --text-secondary: #697386;
  --text-disabled: #7A869A;

  --border: #CDD3DF;
  --border-color: #CDD3DF;
  --border-strong: #BFCAD9;
  --input-bg: #FBFCFD;
  --input-border: #D3D8E8;

  --success: #00A69B;
  --success-bg: #E6F9F7;
  --warning-bg: #FFF9E8;
  --warning-text: #83650A;
  --control-bg: #E9EDF3;
  --badge-bg: #E0E5EE;

  --font-family: "Calibri", Arial, sans-serif;
  --font-size: 14px;
  --font-size-small: 12px;
  --radius: 4px;
  --border-radius: 4px;

  --header-height: 48px;
  --navbar-height: 48px;
  --sidebar-width: 256px;
  --content-padding: 24px;
  --page-padding-top: 8px;
  --page-padding-x: 24px;
  --page-title-size: 24px;
  --page-title-weight: 600;
  --page-title-line-height: 32px;
  --title-description-gap: 8px;
  --description-content-gap: 16px;
  --section-gap: 16px;
}

/* Base */
html, body, [class*="css"], .stApp {
  font-family: var(--font-family) !important;
  color: var(--text-primary);
  background: var(--page-bg);
}
.stApp { background: var(--page-bg); }

/* Hide default Streamlit chrome */
#MainMenu { visibility: hidden; }
footer { visibility: hidden; }
[data-testid="stDeployButton"] { display: none !important; }

/* Global header: fixed bar, space reserved below */
header[data-testid="stHeader"] {
  position: fixed !important;
  top: 0; left: 0; right: 0;
  width: 100%;
  height: var(--header-height) !important;
  min-height: var(--header-height) !important;
  background: var(--header-bg) !important;
  border-bottom: 1px solid #3A3F48;
  z-index: 999;
  display: flex;
  align-items: center;
  padding: 0 16px;
  margin: 0 !important;
}
header[data-testid="stHeader"] * { color: #E2E8F0 !important; }
header[data-testid="stHeader"] svg { fill: #E2E8F0 !important; }
header[data-testid="stHeader"] button:hover { background: rgba(255,255,255,0.08) !important; }

/* Reserve header space - no overlap */
section[data-testid="stSidebar"] {
  background: var(--sidebar-bg) !important;
  border-right: 1px solid var(--border) !important;
  min-width: var(--sidebar-width) !important;
  width: var(--sidebar-width) !important;
  padding-top: calc(var(--header-height) + 12px) !important;
}
section[data-testid="stSidebar"] > div:first-child { padding-top: 0; }
section[data-testid="stSidebar"] .block-container,
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"],
section[data-testid="stSidebarContent"] {
  padding: 0 12px 1rem 12px !important;
}

.main .block-container,
[data-testid="stAppViewBlockContainer"],
[data-testid="stMainBlockContainer"],
section.main > div.block-container {
  padding-top: calc(var(--navbar-height) + var(--page-padding-top)) !important;
  padding-left: var(--page-padding-x) !important;
  padding-right: var(--page-padding-x) !important;
  padding-bottom: 1.5rem !important;
  max-width: 100% !important;
}
/* Remove extra top padding/margin Streamlit sometimes adds */
.main .block-container > div:first-child,
[data-testid="stMainBlockContainer"] > div:first-child {
  padding-top: 0 !important;
  margin-top: 0 !important;
}


/* Sidebar nav */
section[data-testid="stSidebar"] [data-testid="stSidebarNav"]::before {
  content: "WORKSPACE";
  display: block; font-size: 11px; font-weight: 600; color: var(--text-secondary);
  letter-spacing: 0.04em; padding: 0 0.5rem 0.5rem 0.5rem; margin: 0;
}
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a {
  border-radius: var(--radius) !important; font-size: 14px !important; font-weight: 400;
  min-height: 34px; padding: 0.35rem 0.5rem !important; gap: 10px;
  color: var(--text-primary) !important; border-left: 3px solid transparent; margin-bottom: 4px;
}
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a:hover { background: #F3F6FA !important; }
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a[aria-current="page"] {
  background: var(--primary-light) !important; color: var(--primary-text) !important;
  font-weight: 600 !important; border-left-color: var(--primary) !important;
}
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a span { font-size: 14px; }
section[data-testid="stSidebar"] hr { margin: 0.75rem 0; border-color: var(--border); }

/* Page headings - visible, consistent spacing */
h1, .stTitle h1, [data-testid="stHeadingWithActionElements"] h1 {
  font-size: var(--page-title-size) !important; font-weight: var(--page-title-weight) !important;
  line-height: var(--page-title-line-height) !important;
  color: #1E293B !important; margin-top: 0 !important; margin-bottom: var(--title-description-gap) !important;
  letter-spacing: -0.01em;
}
[data-testid="stHeadingWithActionElements"] { margin-top: 0 !important; padding-top: 0 !important; margin-bottom: 0 !important; }
.stTitle { margin-top: 0 !important; padding-top: 0 !important; margin-bottom: 0 !important; }
[data-testid="stHeadingWithActionElements"] h1 { margin-bottom: var(--title-description-gap) !important; }
h2, h2 * { font-size: 20px !important; font-weight: 600 !important; color: var(--text-heading); }
h3, h3 * { font-size: 16px !important; font-weight: 600 !important; color: var(--text-heading); }
h4, h4 * { font-size: 14px !important; font-weight: 600 !important; color: var(--text-heading); }
.stCaption, [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {
  font-size: 13px !important; font-weight: 400; line-height: 20px; color: var(--text-secondary) !important;
}

/* Buttons */
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {
  border-radius: var(--radius) !important; font-size: 14px; font-weight: 500;
  min-height: 34px; padding: 0.25rem 0.75rem; border: 1px solid var(--border); box-shadow: none !important;
}
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {
  background: var(--primary) !important; border-color: var(--primary) !important; color: #FFFFFF !important;
}
.stButton > button[kind="primary"]:hover, .stFormSubmitButton > button[kind="primary"]:hover {
  background: var(--primary-hover) !important; border-color: var(--primary-hover) !important;
}
.stButton > button[kind="secondary"], .stDownloadButton > button {
  background: #FFFFFF; color: var(--primary-text); border-color: var(--border);
}
.stButton > button[kind="secondary"]:hover, .stDownloadButton > button:hover {
  background: #F8FAFC; border-color: var(--primary); color: var(--primary-text);
}

/* Inputs */
.stTextInput input, .stTextArea textarea, .stSelectbox [data-baseweb="select"] > div,
.stMultiSelect [data-baseweb="select"] > div, .stNumberInput input, .stDateInput input {
  border-radius: var(--radius) !important; border-color: var(--input-border) !important;
  background: var(--input-bg) !important; font-size: 14px; box-shadow: none !important; color: var(--text-primary) !important;
}
.stTextInput input:focus, .stTextArea textarea:focus { border-color: var(--primary) !important; box-shadow: 0 0 0 1px var(--primary) !important; }
.stTextInput label, .stTextArea label, .stSelectbox label, .stMultiSelect label,
.stNumberInput label, .stDateInput label, .stRadio label, .stCheckbox label,
.stFileUploader label, [data-testid="stWidgetLabel"] label, [data-testid="stWidgetLabel"] p {
  color: var(--text-primary) !important; font-size: 14px !important; font-weight: 500; opacity: 1 !important;
}

/* Tables / expanders / alerts / metrics / tabs */
[data-testid="stDataFrame"], [data-testid="stTable"] { border: 1px solid var(--border); border-radius: var(--radius); overflow: hidden; }
details[data-testid="stExpander"] { border: 1px solid var(--border) !important; border-radius: var(--radius) !important; background: #FFFFFF; box-shadow: none !important; }
details[data-testid="stExpander"] summary { font-size: 14px; font-weight: 500; color: var(--text-primary); }
[data-testid="stAlert"] { border-radius: var(--radius); border: 1px solid var(--border); box-shadow: none; }
[data-testid="stMetric"] { background: #FFFFFF; border: 1px solid var(--border); border-radius: var(--radius); padding: 0.75rem; }
.stTabs [data-baseweb="tab-list"] { gap: 0; border-bottom: 1px solid var(--border); }
.stTabs [data-baseweb="tab"] { font-size: 14px; padding: 0.5rem 0.75rem; border-radius: 0; }
.stTabs [aria-selected="true"] { color: var(--primary-text) !important; border-bottom-color: var(--primary) !important; }
hr { border-color: var(--border); margin: 16px 0; }
pre, code, [data-testid="stCode"] { border-radius: var(--radius) !important; border: 1px solid var(--border); }
[data-testid="stFileUploader"] section { border-radius: var(--radius); border-color: var(--input-border); background: var(--input-bg); }
[data-testid="stBadge"] { border-radius: 4px; font-size: 12px; font-weight: 500; }
[data-testid="stVerticalBlock"] > div { gap: 0.5rem; }
.main .block-container > div[data-testid="stVerticalBlock"] > div:first-child { margin-top: 0 !important; padding-top: 0 !important; }

/* Workflow step cards */
[class*="st-key-workflow_step_card_"] > div[data-testid="stVerticalBlockBorderWrapper"] {
  border: 1px solid var(--border) !important; border-radius: 4px !important;
  background: #FFFFFF !important; box-shadow: none !important;
}
[class*="st-key-workflow_step_card_"] > div[data-testid="stVerticalBlockBorderWrapper"] > div {
  padding: 12px 14px !important;
}
[class*="st-key-workflow_step_card_"] .stButton > button {
  justify-content: flex-start; font-size: 13px !important; font-weight: 500 !important;
  min-height: 30px; padding: 0.2rem 0.5rem !important; border: none !important;
  background: transparent !important; color: var(--text-primary) !important;
}
[class*="st-key-workflow_step_card_"] .stButton > button:hover { background: #F5F7FA !important; }
[class*="st-key-workflow_step_card_"] .stButton > button[kind="primary"] {
  color: var(--primary-text) !important; background: transparent !important; font-weight: 600 !important;
}
[class*="st-key-workflow_step_card_"] .stButton > button:disabled {
  background: transparent !important; border: none !important; opacity: 1 !important; color: var(--text-disabled) !important;
}
[class*="st-key-workflow_step_card_"] [data-testid="stCaptionContainer"] p {
  font-size: 11px !important; color: var(--text-secondary) !important; margin: 0 !important;
}
/* active/selected step card highlight via primary button presence */
[class*="st-key-workflow_step_card_"]:has(button[kind="primary"]) > div[data-testid="stVerticalBlockBorderWrapper"] {
  border-color: var(--primary) !important; background: var(--primary-weak) !important;
}
/* locked cards - keep readable, only mute text */
[class*="st-key-workflow_step_card_"]:has(button:disabled) [data-testid="stCaptionContainer"] p,
[class*="st-key-workflow_step_card_"]:has(button:disabled) [data-testid="stMarkdownContainer"] p {
  color: var(--text-disabled) !important;
}

/* Workflow progress row */
.tf-workflow-progress {
  font-size: 12px; color: var(--text-secondary); font-weight: 500;
  margin: 0 0 12px 0; white-space: nowrap;
}


/* Sidebar workflow buttons - structured left-aligned list */
section[data-testid="stSidebar"] [data-testid="stVerticalBlock"]:has([class*="st-key-workflow_sidebar_nav_"]) {
  gap: 4px !important;
}
section[data-testid="stSidebar"] [class*="st-key-workflow_sidebar_nav_"] {
  margin: 0 !important;
}
section[data-testid="stSidebar"] [class*="st-key-workflow_sidebar_nav_"] .stButton {
  margin: 0 !important;
}
section[data-testid="stSidebar"] [class*="st-key-workflow_sidebar_nav_"] .stButton > button,
section[data-testid="stSidebar"] button.tf-wf-nav-btn {
  display: flex !important;
  align-items: center !important;
  justify-content: flex-start !important;
  width: 100% !important;
  min-height: 48px !important;
  height: 48px !important;
  padding: 8px !important;
  margin: 0 !important;
  border-radius: 4px !important;
  border: 0 solid transparent !important;
  border-left: 3px solid transparent !important;
  background: transparent !important;
  color: #64748B !important;
  font-size: 13px !important;
  font-weight: 400 !important;
  line-height: 18px !important;
  text-align: left !important;
  box-shadow: none !important;
  gap: 8px !important;
  white-space: nowrap !important;
  overflow: hidden !important;
  box-sizing: border-box !important;
}
section[data-testid="stSidebar"] [class*="st-key-workflow_sidebar_nav_"] .stButton > button > div[data-testid="stMarkdownContainer"],
section[data-testid="stSidebar"] button.tf-wf-nav-btn > div[data-testid="stMarkdownContainer"] {
  flex: 1 1 0;
  min-width: 0;
  text-align: left;
  overflow: hidden;
}
section[data-testid="stSidebar"] [class*="st-key-workflow_sidebar_nav_"] .stButton > button > div[data-testid="stMarkdownContainer"] p,
section[data-testid="stSidebar"] button.tf-wf-nav-btn > div[data-testid="stMarkdownContainer"] p {
  text-align: left !important;
  font-size: 13px !important;
  line-height: 18px !important;
  margin: 0 !important;
  padding: 0 !important;
  white-space: nowrap !important;
  overflow: hidden !important;
  text-overflow: ellipsis !important;
}
/* Number column */
section[data-testid="stSidebar"] [class*="st-key-workflow_sidebar_nav_"] .stButton > button::before,
section[data-testid="stSidebar"] button.tf-wf-nav-btn::before {
  content: "";
  flex: 0 0 24px;
  width: 24px; height: 24px; min-width: 24px; max-width: 24px;
  display: inline-flex; align-items: center; justify-content: center;
  border-radius: 50%; font-size: 12px; font-weight: 600; line-height: 24px;
  background: #EDF0F4; color: #64748B; align-self: center;
  box-sizing: border-box;
}
/* Status icon column on right */
section[data-testid="stSidebar"] [class*="st-key-workflow_sidebar_nav_"] .stButton > button span[data-testid="stIconMaterial"],
section[data-testid="stSidebar"] button.tf-wf-nav-btn span[data-testid="stIconMaterial"] {
  flex: 0 0 14px;
  width: 14px; min-width: 14px; max-width: 14px; height: 14px;
  display: inline-flex; align-items: center; justify-content: center;
  font-size: 14px !important; line-height: 1 !important;
  color: #8492A6; margin: 0 !important; align-self: center;
}
/* Active step */
section[data-testid="stSidebar"] [class*="st-key-workflow_sidebar_nav_"] .stButton > button[kind="primary"],
section[data-testid="stSidebar"] button.tf-wf-nav-btn[kind="primary"] {
  background: #E1EFF9 !important;
  color: #0061A6 !important;
  font-weight: 600 !important;
  border-left: 3px solid #0077CC !important;
}
section[data-testid="stSidebar"] [class*="st-key-workflow_sidebar_nav_"] .stButton > button[kind="primary"]::before,
section[data-testid="stSidebar"] button.tf-wf-nav-btn[kind="primary"]::before {
  background: #0077CC; color: #FFFFFF;
}
section[data-testid="stSidebar"] [class*="st-key-workflow_sidebar_nav_"] .stButton > button[kind="primary"] span[data-testid="stIconMaterial"],
section[data-testid="stSidebar"] button.tf-wf-nav-btn[kind="primary"] span[data-testid="stIconMaterial"] {
  color: #0061A6;
}
/* Locked/disabled - readable, not faded */
section[data-testid="stSidebar"] [class*="st-key-workflow_sidebar_nav_"] .stButton > button:disabled,
section[data-testid="stSidebar"] button.tf-wf-nav-btn:disabled {
  opacity: 1 !important;
  background: transparent !important;
  color: #64748B !important;
  cursor: default;
}
section[data-testid="stSidebar"] [class*="st-key-workflow_sidebar_nav_"] .stButton > button:disabled span[data-testid="stIconMaterial"],
section[data-testid="stSidebar"] button.tf-wf-nav-btn:disabled span[data-testid="stIconMaterial"] {
  color: #8492A6;
}
/* Completed: green check icon */
section[data-testid="stSidebar"] [class*="st-key-workflow_sidebar_nav_"] .stButton > button[data-status="completed"] span[data-testid="stIconMaterial"],
section[data-testid="stSidebar"] [class*="st-key-workflow_sidebar_nav_"] .stButton > button[data-status="auto_completed"] span[data-testid="stIconMaterial"],
section[data-testid="stSidebar"] button.tf-wf-nav-btn[data-status="completed"] span[data-testid="stIconMaterial"],
section[data-testid="stSidebar"] button.tf-wf-nav-btn[data-status="auto_completed"] span[data-testid="stIconMaterial"] {
  color: #00A69B;
}
/* hover */
section[data-testid="stSidebar"] [class*="st-key-workflow_sidebar_nav_"] .stButton > button:not(:disabled):not([kind="primary"]):hover,
section[data-testid="stSidebar"] button.tf-wf-nav-btn:not(:disabled):not([kind="primary"]):hover {
  background: #F3F6FA !important;
}


/* Per-step number fallback by key class */
section[data-testid="stSidebar"] .st-key-workflow_sidebar_nav_1 .stButton > button::before { content: "1"; }
section[data-testid="stSidebar"] .st-key-workflow_sidebar_nav_2 .stButton > button::before { content: "2"; }
section[data-testid="stSidebar"] .st-key-workflow_sidebar_nav_3 .stButton > button::before { content: "3"; }
section[data-testid="stSidebar"] .st-key-workflow_sidebar_nav_4 .stButton > button::before { content: "4"; }
section[data-testid="stSidebar"] .st-key-workflow_sidebar_nav_5 .stButton > button::before { content: "5"; }
/* Per-step number by data-step (JS fallback) */
section[data-testid="stSidebar"] button.tf-wf-nav-btn[data-step="1"]::before { content: "1"; }
section[data-testid="stSidebar"] button.tf-wf-nav-btn[data-step="2"]::before { content: "2"; }
section[data-testid="stSidebar"] button.tf-wf-nav-btn[data-step="3"]::before { content: "3"; }
section[data-testid="stSidebar"] button.tf-wf-nav-btn[data-step="4"]::before { content: "4"; }
section[data-testid="stSidebar"] button.tf-wf-nav-btn[data-step="5"]::before { content: "5"; }

/* Aggressive top-spacing normalization */
[data-testid="stAppViewContainer"] .main .block-container,
[data-testid="stAppViewBlockContainer"],
[data-testid="stMainBlockContainer"] {
  padding-top: calc(var(--navbar-height) + var(--page-padding-top)) !important;
}
.main .block-container > div[data-testid="stVerticalBlock"],
[data-testid="stMainBlockContainer"] > div[data-testid="stVerticalBlock"] {
  padding-top: 0 !important; margin-top: 0 !important; gap: 0.75rem;
}
div[data-testid="stVerticalBlock"] > div:has(> [data-testid="stHeadingWithActionElements"]) {
  margin-top: 0 !important; padding-top: 0 !important;
}

/* Sidebar branding header */
.tf-sidebar-brand {
  position: fixed;
  top: 0;
  left: 0;
  width: var(--sidebar-width);
  height: var(--header-height);
  background: #23262D;
  display: flex;
  align-items: center;
  padding: 0 12px;
  box-sizing: border-box;
  z-index: 1000;
  border-right: 1px solid var(--border);
  border-bottom: 1px solid #2F353F;
}
.tf-sidebar-brand-logo {
  width: 36px; height: 36px; flex: 0 0 36px;
  background: transparent; border-radius: 7px;
  display: flex; align-items: center; justify-content: center;
  overflow: hidden;
}
.tf-sidebar-brand-logo img { width: 36px; height: 36px; display: block; object-fit: contain; }
.tf-sidebar-brand-text { margin-left: 10px; min-width: 0; display: flex; flex-direction: column; justify-content: center; }
.tf-sidebar-brand-title { font-size: 18px; font-weight: 600; color: #FFFFFF; line-height: 22px; white-space: nowrap; }
.tf-sidebar-brand-subtitle { font-size: 11px; color: #B6C3D1; line-height: 14px; margin-top: 2px; white-space: nowrap; }
/* Move collapse button into branding header */
section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"],
section[data-testid="stSidebar"] [data-testid="stBaseButton-headerNoPadding"] {
  position: fixed !important;
  top: calc((var(--header-height) - 32px) / 2) !important;
  left: calc(var(--sidebar-width) - 40px) !important;
  z-index: 1001 !important;
}
section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] button,
section[data-testid="stSidebar"] [data-testid="stBaseButton-headerNoPadding"] {
  color: #B6C3D1 !important;
}
section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] button:hover {
  color: #FFFFFF !important;
  background: rgba(255,255,255,0.08) !important;
}
/* Hide any empty spacer row left by collapse button */
section[data-testid="stSidebar"] [data-testid="stSidebarHeader"] {
  height: 0 !important;
  min-height: 0 !important;
  padding: 0 !important;
  margin: 0 !important;
  overflow: hidden !important;
}
/* Hide branding when sidebar collapsed */
section[data-testid="stSidebar"][aria-expanded="false"] .tf-sidebar-brand,
[data-testid="stSidebarCollapsedControl"] ~ * .tf-sidebar-brand {
  display: none !important;
}
/* Responsive */
@media (max-width: 1279px) {
  :root { --sidebar-width: 240px; --content-padding: 16px; }
  section[data-testid="stSidebar"] { min-width: 240px !important; width: 240px !important; }
}
@media (max-width: 768px) {
  :root { --sidebar-width: 220px; --content-padding: 12px; }
  section[data-testid="stSidebar"] { min-width: 220px !important; width: 220px !important; }
}
</style>
"""


def apply_global_styles() -> None:
    """Inject Kibana-inspired global CSS and sidebar brand on every full script run.

    Rerun-safe and no-flash: CSS is injected into parent <head> once (stable component
    args) so it persists across Streamlit reruns/DOM rebuilds. No session-state gating.
    Per-run ctx dedup prevents duplicate component elements in the same run.
    """
    try:
        from streamlit.runtime.scriptrunner_utils.script_run_context import get_script_run_ctx
    except Exception:
        try:
            from streamlit.runtime.scriptrunner import get_script_run_ctx  # type: ignore
        except Exception:
            get_script_run_ctx = None  # type: ignore

    ctx = get_script_run_ctx() if get_script_run_ctx else None
    already_injected = bool(getattr(ctx, "_tf_global_css_injected", False)) if ctx else False
    if not already_injected:
        try:
            import json as _json
            import streamlit.components.v1 as _components

            css_json = _json.dumps(_KIBANA_GLOBAL_CSS)
            _components.html(
                f"""
<script>
(function() {{
  try {{
    var css = {css_json};
    css = css.replace(/^\\s*<style[^>]*>/i, '').replace(/<\\/style>\\s*$/i, '');
    var root = window.parent && window.parent.document ? window.parent.document : document;
    var head = root.head || root.getElementsByTagName('head')[0];
    if (!head) return;
    var el = root.getElementById('tf-global-css');
    if (!el) {{
      el = root.createElement('style');
      el.id = 'tf-global-css';
      head.appendChild(el);
    }}
    if (el.textContent !== css) el.textContent = css;
  }} catch (e) {{}}
}})();
</script>
""",
                height=0,
            )
        except Exception:
            # Fallback: main-flow injection with non-style-only marker.
            css_payload = (
                _KIBANA_GLOBAL_CSS
                + '<span data-tf-css-marker="1" style="display:none!important;position:absolute!important;width:0;height:0;overflow:hidden"></span>'
            )
            try:
                st.html(css_payload)
            except Exception:
                st.markdown(css_payload, unsafe_allow_html=True)
        if ctx is not None:
            try:
                setattr(ctx, "_tf_global_css_injected", True)
            except Exception:
                pass

    brand_done = bool(getattr(ctx, "_tf_sidebar_brand_injected", False)) if ctx else False
    if not brand_done:
        _inject_sidebar_brand()
        if ctx is not None:
            try:
                setattr(ctx, "_tf_sidebar_brand_injected", True)
            except Exception:
                pass


def _inject_sidebar_brand() -> None:
    """Inject compact sidebar branding header (all pages). Idempotent in DOM."""
    try:
        import time
        import streamlit.components.v1 as _components

        nonce = str(time.time_ns())
        _components.html(
            f"""
<script>
(function(){{
  try {{
    var root = window.parent && window.parent.document ? window.parent.document : document;
    function mount(){{
      var sidebar = root.querySelector('section[data-testid="stSidebar"]');
      if (!sidebar) return false;
      if (sidebar.querySelector('.tf-sidebar-brand')) return true;
      var brand = root.createElement('div');
      brand.className = 'tf-sidebar-brand';
      brand.innerHTML = ''
        + '<div class="tf-sidebar-brand-logo" aria-hidden="true">'
        + '<img src="data:image/png;base64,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" alt="" />'
        + '</div>'
        + '<div class="tf-sidebar-brand-text">'
        + '<div class="tf-sidebar-brand-title">Test Agent</div>'
        + '<div class="tf-sidebar-brand-subtitle">AI-Powered API Testing</div></div>';
      sidebar.appendChild(brand);
      return true;
    }}
    mount();
    if (!root.__tfBrandObserverInstalled) {{
      var obs = new MutationObserver(function(){{ mount(); }});
      obs.observe(root.body || root.documentElement, {{childList:true, subtree:true}});
      root.__tfBrandObserverInstalled = true;
    }}
  }} catch(e) {{}}
}})();
</script>
<!-- {nonce} -->
""",
            height=0,
        )
    except Exception:
        pass
def status_badge(status: str) -> None:
    """برچسبِ رنگیِ وضعیتِ یک قدم (done، out of date، locked، …)."""
    st.badge(STATUS_LABELS[status], icon=STATUS_ICONS[status], color=STATUS_COLORS[status])


def status_line(step: int, status: str) -> str:
    """یک خطِ Markdown برای وضعیتِ یک قدم — آیکونِ رنگی، عنوان و برچسب."""
    color = STATUS_COLORS[status]
    return (
        f":{color}[{STATUS_ICONS[status]}] **Step {step}** · {STEP_TITLES[step]} "
        f"— :{color}[{STATUS_LABELS[status]}]"
    )


# درخواستِ Run All بینِ دو اجرای اسکریپت: کلیک فقط این پرچم را می‌گذارد و
# صفحه دوباره کشیده می‌شود؛ اجرای بعد پرچم را برمی‌دارد و جریان را اجرا می‌کند
# (همان الگوی دومرحله‌ایِ دکمه‌های Update در ui/swagger_refresh.py).
_RUN_ALL_REQUEST_KEY = "_workflow_run_all_requested"


def request_run_all() -> None:
    """Run All را برای اجرای بعدیِ اسکریپت درخواست می‌کند."""
    st.session_state[_RUN_ALL_REQUEST_KEY] = True


def take_run_all_request() -> bool:
    """درخواستِ معلق را برمی‌دارد — هر کلیک دقیقاً یک بار اجرا می‌شود.

    پرچم پیش از اجرا برداشته می‌شود تا اگر اجرا قطع شد، خودبه‌خود دوباره
    شروع نشود.
    """
    return bool(st.session_state.pop(_RUN_ALL_REQUEST_KEY, False))


def render_propagated_inputs(workflow: WorkflowState, step: int) -> None:
    """نتیجه‌های قدم‌های قبلی را که خودکار به این قدم داده شده‌اند نشان می‌دهد.

    کاربر چیزی وارد نمی‌کند و چیزی کپی نمی‌کند؛ فقط می‌بیند این قدم روی چه
    ورودی‌ای اجرا می‌شود.
    """
    sources = propagated_steps(step)
    if not sources:
        return

    labels = ", ".join(f"Step {source} result" for source in sources)
    st.caption(
        f"Input for this step: {labels} — taken from the workflow automatically. "
        f"Nothing to paste."
    )

    for source in sources:
        with st.expander(
            f"Step {source} result (input to Step {step})", icon=":material/data_object:"
        ):
            st.json(workflow.result(source))
