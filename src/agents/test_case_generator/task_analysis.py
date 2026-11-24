"""
test_case_generator/task_analysis.py — تحلیلِ تسک و تولیدِ تست‌کیس ساختاریافته

قدمِ اولِ جریانِ انسان-در-حلقه:

    Task Description + Developed Services → LLM → تست‌کیس‌های ساختاریافته

این ماژول عمداً کارهای زیر را انجام نمی‌دهد:
  - تحلیلِ Swagger یا دریافتِ سندِ OpenAPI   (قدمِ بعدیِ جریان است)
  - ساختِ Postman Collection یا اسکریپت      (قدمِ بعدیِ جریان است)
  - اجرای API، اجرای تست، یا فراخوانیِ سرویس‌های اپلیکیشن
  - ساختِ Authorization header یا متغیرهای Postman

منبعِ حقیقت، «توصیفِ تسک» است. «سرویس‌های توسعه‌داده‌شده» فقط زمینه‌اند تا
مشخص شود هر تست‌کیس به کدام API مربوط است؛ نه منبعِ قواعدِ کسب‌وکار. اگر
نگاشتِ API قابلِ تعیین نباشد، به‌جای حدس‌زدن مقدارِ REQUIRES_MAPPING
برگردانده می‌شود.

خروجیِ LLM سخت‌گیرانه اعتبارسنجی می‌شود: اگر با قرارداد نخواند،
TaskAnalysisError پرتاب می‌شود تا نتیجه‌ی ناقص بی‌سروصدا به گامِ بعد نرود.
"""

from __future__ import annotations

import json
import re
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from typing import Any

from typing_extensions import NotRequired, TypedDict

from src.agents.test_case_generator.auth_intent import (
    DEFAULT_AUTH_INTENT,
    AuthIntentError,
    normalize_auth_intent,
)
from src.agents.test_case_generator.environment_decisions import (
    extract_environment_decisions,
)
from src.agents.test_case_generator.json_output import (
    JsonExtractionError,
    extract_json_object,
)
from src.agents.test_case_generator.postman_summary import build_postman_summary
from src.agents.test_case_generator.task_analysis_diagnostics import (
    DIAG_STAGE_CONDENSE,
    DIAG_STAGE_DIRECT,
    DIAG_STAGE_EXPAND,
    DIAG_STAGE_PLAN,
    error_metadata,
    input_composition,
    request_sizes,
    response_metadata,
    stage_label,
)
from src.agents.test_case_generator.task_condenser import (
    CONDENSE_MAX_OUTPUT_TOKENS,
    TaskCondensationError,
    condense_task,
)
from src.agents.test_case_generator.variable_dependencies import (
    RequestedVariable,
    validate_requested_variables,
)
from src.debug import DebugConfig
from src.llm_client import LLMClient, diagnostic_stage, truncation_message
from src.task_sources.sources import TaskSource, sources_from_text

_PROMPT_PATH = Path(__file__).parent / "prompts" / "step1_task_analysis.md"

# پرامپت‌های مسیرِ مرحله‌ای: اول برنامه‌ی فشرده، بعد جزئیات در دسته‌های کوچک.
_PLAN_PROMPT_PATH = Path(__file__).parent / "prompts" / "step1_task_plan.md"
_DETAILS_PROMPT_PATH = Path(__file__).parent / "prompts" / "step1_test_case_details.md"

_VALID_TYPES = ("positive", "negative", "boundary", "state_transition")
_VALID_PRIORITIES = ("high", "medium", "low")

# مقداری که وقتی نگاشتِ API قابلِ تعیین نیست استفاده می‌شود
REQUIRES_MAPPING = "Unknown - requires API mapping"

# نشانه‌هایی که یعنی مدل نتوانسته نگاشت را تعیین کند (نه یک مسیرِ واقعی)
_UNKNOWN_MARKERS = (
    "unknown",
    "requires api mapping",
    "not available",
    "n/a",
    "none",
    "tbd",
)

# جای‌نگهدارهای فایل‌های پرامپت
_PLACEHOLDER_RE = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")

# بخشِ INPUT در فایلِ پرامپت: از این‌جا به بعد قالبِ ورودیِ کاربر است
_INPUT_SECTION_RE = re.compile(
    r"^={3,}[ \t]*\nINPUT[ \t]*\n={3,}[ \t]*\n", re.MULTILINE
)

# وقتی کاربر سرویسی معرفی نکرده باشد
_EMPTY_SERVICES = "(none provided)"

# وقتی پاسخِ کاملِ یک‌فراخوانی هیچ تست‌کیسی ندارد — ورودیِ تولیدِ مرحله‌ای
_EMPTY_SINGLE_RESPONSE = (
    "The single-call LLM response was complete but contained no test cases, so "
    "it could not be used."
)

# ── تشخیصِ «هیچ مرحله‌ای تست‌کیس نساخت» ─────────────────────────────────────
# وقتی هم پاسخِ یک‌فراخوانی و هم برنامه‌ی مرحله‌ای تست‌کیس ندارند، پیامِ خطا
# می‌گوید کدام مرحله چه برگرداند و مدل چرا تست‌کیسی نساخت (خلاصه و چند
# clarification از خودِ پاسخ، کوتاه‌شده). پاسخِ خام، استدلالِ مدل و پرامپت هرگز
# در پیام یا لاگ نمی‌آیند؛ لاگ فقط وضعیت، شناسه و تعداد را ثبت می‌کند.
STAGE_SINGLE_CALL = "single-call analysis"
STAGE_PLAN = "staged generation (test case plan)"

_DIAG_SUMMARY_CHARS = 300
_DIAG_CLARIFICATIONS = 3
_DIAG_CLARIFICATION_CHARS = 200


@dataclass(frozen=True)
class GenerationAttempt:
    """یک مرحله که هیچ تست‌کیسِ قابلِ استفاده‌ای برنگرداند."""

    stage: str
    # missing | null | empty | not an array (<type>) | truncated (…)
    test_cases_state: str
    response_id: str = ""
    task_summary: str = ""
    clarifications: tuple[str, ...] = ()


def cases_state(data: dict) -> str:
    """چرا ``test_cases`` قابلِ استفاده نیست: نبودن، null، خالی یا غیرِ آرایه."""
    if "test_cases" not in data:
        return "missing"
    value = data["test_cases"]
    if value is None:
        return "null"
    if isinstance(value, list):
        return "empty" if not value else "present"
    return f"not an array ({type(value).__name__})"


def _response_id(raw: object) -> str:
    """شناسه‌ی پاسخِ ارائه‌دهنده، اگر کلاینت گزارش کرده باشد."""
    value = getattr(raw, "response_id", "")
    return value if isinstance(value, str) else ""


def _shorten(value: object, limit: int) -> str:
    text = " ".join(str(value).split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _empty_attempt(stage: str, data: dict, raw: object) -> GenerationAttempt:
    clarifications = data.get("clarifications")
    texts = (
        tuple(str(item) for item in clarifications if isinstance(item, str) and item.strip())
        if isinstance(clarifications, list)
        else ()
    )
    summary = data.get("task_summary")
    return GenerationAttempt(
        stage=stage,
        test_cases_state=cases_state(data),
        response_id=_response_id(raw),
        task_summary=summary.strip() if isinstance(summary, str) else "",
        clarifications=texts,
    )


def no_test_cases_diagnostics(attempts: list[GenerationAttempt]) -> str:
    """بخشِ تشخیصیِ پیامِ خطا — مرحله‌ها، وضعیت، شناسه، خلاصه و clarificationها.

    خلاصه و clarificationها از آخرین مرحله‌ای می‌آیند که آن‌ها را داشت (معمولاً
    برنامه‌ی مرحله‌ای)، کوتاه‌شده و حداکثر _DIAG_CLARIFICATIONS مورد.
    """
    lines = ["", "", "No test cases were produced by any generation stage:"]
    for attempt in attempts:
        state = attempt.test_cases_state
        described = state if state.startswith("truncated") else f"'test_cases' was {state}"
        reference = f" (response id: {attempt.response_id})" if attempt.response_id else ""
        lines.append(f"  - {attempt.stage}: {described}{reference}.")

    source = next((a for a in reversed(attempts) if a.task_summary), None)
    if source is not None:
        lines.append(
            f"Model task summary ({source.stage}): "
            f"{_shorten(source.task_summary, _DIAG_SUMMARY_CHARS)}"
        )
    source = next((a for a in reversed(attempts) if a.clarifications), None)
    if source is not None:
        shown = source.clarifications[:_DIAG_CLARIFICATIONS]
        lines.append(
            f"Model clarifications ({source.stage}; {len(shown)} of "
            f"{len(source.clarifications)}):"
        )
        lines += [f"  - {_shorten(item, _DIAG_CLARIFICATION_CHARS)}" for item in shown]
    else:
        lines.append("The model gave no clarifications.")
    return "\n".join(lines)


# حداکثر تعداد تست‌کیس در هر فراخوانیِ «گسترش» (مسیرِ مرحله‌ای).
#
# چرا لازم است: خروجیِ این قدم یک لیستِ باز است و تعدادش را مدل تعیین می‌کند؛
# پس برخلافِ قدم دوم نمی‌شود ورودی را از قبل دسته‌بندی کرد. وقتی پاسخِ کامل به
# سقفِ توکن می‌خورد، اول یک «برنامه‌ی فشرده» ساخته می‌شود و بعد جزئیاتِ هر
# دسته جداگانه تولید می‌شود. حجمِ هر پاسخِ گسترش با این عدد محدود می‌ماند.
#
# چرا ۸: هر تست‌کیسِ کامل (preconditions + چند step + expected_result) حدودِ
# ۲۰۰–۳۵۰ توکن است؛ ۸ تست‌کیس ≈ ۱٬۶۰۰–۲٬۸۰۰ توکن، با حاشیه‌ی کافی زیرِ
# ۸٬۱۹۲. مقدار با batch_size در سازنده قابلِ تغییر است.
DEFAULT_TEST_CASE_BATCH_SIZE = 8

# فقط برای سقفِ صریحی که فراخوان به سازنده می‌دهد: زیرِ این عدد یک هشدار لاگ
# می‌شود و سقف هرگز عوض نمی‌شود. برنامه خودش هیچ سقفی برای این قدم نمی‌فرستد.
#
# چرا ۴۰۹۶: یک دسته‌ی گسترشِ کامل (۸ تست‌کیس × ۲۰۰–۳۵۰ توکن) به‌تنهایی تا
# ۲٬۸۰۰ توکن است و «برنامه‌ی فشرده» هم سربارِ ثابتِ requirements/evidence
# دارد؛ پس با سقفی کمتر از این، حتی تسک‌های کوچک احتمالاً بریده می‌شوند. این
# عدد تخمین است، نه ظرفیتِ مدل.
LOW_OUTPUT_LIMIT_WARNING_THRESHOLD = 4096

# سقفِ خروجیِ فقط فراخوانیِ یک‌مرحله‌ای (Direct). پاسخی که به این سقف بخورد
# (finish_reason="length") هرگز خوانده نمی‌شود و تولیدِ مرحله‌ای (برنامه، سپس
# دسته‌های گسترش) جایگزین می‌شود. بدونِ این سقف، Direct برای تسکی که خروجی‌اش
# بزرگ است تا timeoutِ gateway ادامه می‌داد (HTTP 504) به‌جای این‌که زود به مسیرِ
# مرحله‌ای برود. مرحلهها این سقفِ کوچک را ارث نمیبرند:
# سقفِ جداگانه و کافیِ STAGED_MAX_OUTPUT_TOKENS را میگیرند
# (توضیحِ پایین).
DIRECT_MAX_OUTPUT_TOKENS = 8192

# سقفِ صریحِ مرحله‌های مرحلهای (برنامه و دستههای گسترش) وقتی فراخوانِ سازی
# ``max_tokens`` نداده است. دلیلِ لزوم: پیشفرضِ ارائهدهنده ۴۰۹۶ توکن است و با
# تسکهای متوسط (مثلاً ۱۳۲هزار کاراکتر → ۵۸ حقیقت) «برنامهی فشرده» خودش به این
# سقف میخورد و چون هیچ مسیرِ جایگزینی بعد از برنامه نیست، Step 1 کاملاً شکست
# میخورد. ``max_tokens`` یک سقف است نه هدف — مدل وقتی JSON اش تمام شد متوقف
# میشود (finish_reason="stop") و تنها در تسکهای خیلی بزرگ به سقف نزدیک میشود.
# کاوشِ gateway تأیید کرد مقادیر تا ۶۵۵۳۶ پذیرفته میشوند؛ ۱۶۳۸۴ حاشیهی کافی
# میدهد و retryِ پس از 504 با نصف آن (۸۱۹۲) هنوز هم جای کافی برای برنامه است.
STAGED_MAX_OUTPUT_TOKENS = 16_384

# حتی با سقفِ بزرگ، gateway نمی‌تواند «برنامه»ی یک تسکِ بزرگ را در یک فراخوانی
# قابل‌اتکا تمام کند (کاوشِ زنده: ۵۸ حقیقت → 504؛ حتی partهای ۱۶حقیقتی روی داده‌ی
# واقعی نیز ممکن است 504 بگیرند). بنابراین «برنامه» به partهای کوچک تقسیم می‌شود؛
# و اگر یک part بعد از retryِ داخلیِ _chat همچنان gateway timeout بگیرد، همان part
# به صورت تطبیقی به subpartهای کوچک‌تر شکسته می‌شود (fail-closed: بدون partial JSON).
PLAN_FACTS_PER_CHUNK = 8
PLAN_MIN_FACTS_PER_CHUNK = 1

# retryِ SDK برای فراخوانی‌های این قدم. هر فراخوانی چند دقیقه طول می‌کشد و یک
# timeoutِ gateway (HTTP 504) با همان درخواستِ یکسان دوباره رخ می‌دهد؛ retry فقط
# زمانِ شکست را سه برابر می‌کرد. بقیه‌ی قدم‌ها همان پیش‌فرضِ SDK را دارند.
TASK_ANALYSIS_MAX_RETRIES = 0

# Step 1 تنها مرحلهای است که نباید توسط timeoutِ سمت پروژه (SDK/httpx) قطع شود.
# تسکهای خیلی بزرگ (مثلاً ۱۷۰٬۰۰۰ کاراکتر) ممکن است بیشتر از سقفِ پیشفرضِ
# SDK زمان ببرند؛ با ``timeout=None`` فقط ارائهدهنده/ gateway در صورت لزوم
# timeout میدهد و همان خطا از سمت آنهاست، نه از سمت پروژه. بقیه قدمها همان
# پیشفرض SDK را نگه میدارند.
TASK_ANALYSIS_DISABLE_TIMEOUT = True

# Step 1 should never spend its whole output budget on hidden reasoning.
#
# Observed on the configured gateway: for large/ambiguous prompts the model
# returned finish_reason='length' with reasoning_tokens == completion_tokens
# and an empty content — no JSON was ever produced, so neither the Direct nor
# the staged plan could be read. Probing the API showed that the top-level
# ``enable_thinking`` body key is the only control this gateway honours;
# reasoning_effort, reasoning.effort, thinking.type and
# chat_template_kwargs.enable_thinking were all ignored. False is passed for
# every Step 1 call (condense, direct, plan and expansion) through
# LLMClient.chat(enable_thinking=...). Other steps are untouched.
TASK_ANALYSIS_ENABLE_THINKING = False


class TaskAnalysisError(RuntimeError):
    """ورودیِ نامعتبر یا خروجیِ LLM مغایر با قراردادِ تست‌کیس."""


class RelatedService(TypedDict):
    """نگاشتِ یک تست‌کیس به سرویس/API — مقدارها ممکن است REQUIRES_MAPPING باشند."""

    method: str
    path: str
    service: str


class TaskTestCase(TypedDict):
    id: str
    title: str
    type: str
    priority: str
    preconditions: list[str]
    steps: list[str]
    expected_result: str
    related_service: RelatedService
    # رفتارِ اعتبارنامه‌ی همین تست‌کیس — مستقل از قراردادِ احراز هویتِ API.
    # مقادیرِ مجاز در auth_intent.py تعریف شده‌اند.
    auth_intent: str
    # ردیابیِ نیازمندی و طراحیِ سطحِ نیازمندی — همه اختیاری؛ نتیجه‌ی قدیمیِ
    # بدونِ این فیلدها همان رفتارِ قبلی را دارد.
    requirement_refs: NotRequired[list[str]]
    checks: NotRequired[list[dict]]
    input_intent: NotRequired[list[dict]]


class TaskAnalysisResult(TypedDict):
    task_summary: str
    identified_requirements: list[str]
    test_cases: list[TaskTestCase]
    clarifications: list[str]
    # متغیرهایی که کاربر صراحتاً خواسته (استخراج از پاسخ، ذخیره، مصرف) — از
    # این‌جا به بعد داده‌ی ساختاریافته است، نه متن. نتیجه‌ی قدیمیِ بدونِ این
    # فیلد یعنی «هیچ متغیری خواسته نشده».
    variables: list[RequestedVariable]
    # تصمیم‌های محیطِ سنجیده‌شده (environment_decisions.py) — نتیجه‌ی قدیمیِ
    # بدونِ این فیلدها یعنی «هیچ تصمیمی»، پس همه‌ی تست‌کیس‌ها base_url می‌گیرند.
    environment_decisions: NotRequired[list[dict]]
    rejected_environment_decisions: NotRequired[list[dict]]
    environment_sources: NotRequired[list[dict]]
    environment_warnings: NotRequired[list[str]]
    # نیازمندی‌های ساختاریافته (رفتاری یا پیاده‌سازی)، تست‌کیس‌های کنارگذاشته
    # با دلیل و پوشش‌دهنده، و هشدارهای ردیابی — همه اختیاری و افزایشی.
    requirements: NotRequired[list[dict]]
    dropped_test_cases: NotRequired[list[dict]]
    traceability_warnings: NotRequired[list[str]]


class PlannedTestCase(TypedDict):
    """یک تست‌کیس در برنامه — فقط «چه چیزی» بدونِ جزئیاتِ اجرایی.

    عنوان و نوع و اولویت همان چیزی است که فراخوانیِ گسترش باید حفظ کند؛
    preconditions/steps/expected_result عمداً اینجا نیستند تا حجمِ برنامه
    چند برابر کوچک‌تر از خروجیِ کامل بماند.
    """

    id: str
    title: str
    type: str
    priority: str
    related_service: RelatedService
    # در برنامه هم نگه داشته می‌شود تا تولیدِ مرحله‌ای آن را از دست ندهد.
    auth_intent: str
    # ردیابی و طراحیِ سطحِ نیازمندی همین‌جا قطعی می‌شود (اختیاری).
    requirement_refs: NotRequired[list[str]]
    checks: NotRequired[list[dict]]
    input_intent: NotRequired[list[dict]]


class TaskAnalysisPlan(TypedDict):
    """برنامه‌ی فشرده‌ی تست‌کیس‌ها — مرحله‌ی اولِ تولیدِ مرحله‌ای."""

    task_summary: str
    identified_requirements: list[str]
    test_cases: list[PlannedTestCase]
    clarifications: list[str]
    # در برنامه می‌آید چون شناسه‌ی تست‌کیس‌ها همین‌جا قطعی می‌شود.
    variables: list[RequestedVariable]
    # خروجیِ خامِ مدل برای تصمیم‌های محیط — بعد از ساختِ نتیجه سنجیده می‌شود.
    environment_decisions: NotRequired[Any]
    requirements: NotRequired[list[dict]]
    dropped_test_cases: NotRequired[list[dict]]


class TestCaseDetails(TypedDict):
    """جزئیاتِ اجراییِ یک تست‌کیسِ برنامه‌ریزی‌شده — مرحله‌ی دوم."""

    id: str
    preconditions: list[str]
    steps: list[str]
    expected_result: str


# ── ساختِ prompt ─────────────────────────────────────────────────────────────

def _split_input_section(
    text: str, placeholders: tuple[str, ...]
) -> tuple[str, str]:
    """فایلِ پرامپت را به (system prompt، قالبِ پیامِ کاربر) تقسیم می‌کند.

    هرچه پیش از بخشِ INPUT است دستورِ سیستم است — یعنی قواعدِ تولید و قراردادِ
    خروجی. از بخشِ INPUT به بعد قالبی است که با ورودیِ کاربر پر می‌شود.
    """
    matches = list(_INPUT_SECTION_RE.finditer(text))
    if not matches:
        raise TaskAnalysisError(
            "Prompt file has no INPUT section — expected a line 'INPUT' between "
            "two '====' separators."
        )

    match = matches[-1]
    system_prompt = text[: match.start()].strip()
    user_template = text[match.end() :].strip()
    if not system_prompt or not user_template:
        raise TaskAnalysisError(
            "Prompt file has an empty system prompt or an empty INPUT section."
        )

    found = set(_PLACEHOLDER_RE.findall(user_template))
    missing = set(placeholders) - found
    if missing:
        raise TaskAnalysisError(
            "Prompt INPUT section is missing placeholder(s): "
            + ", ".join(sorted(f"{{{{{name}}}}}" for name in missing))
        )
    return system_prompt, user_template


def _render(template: str, values: dict[str, str]) -> str:
    """جای‌گذاری در یک پاس؛ جای‌نگهدارِ ناشناخته دست‌نخورده می‌ماند."""
    return _PLACEHOLDER_RE.sub(
        lambda match: values.get(match.group(1), match.group(0)), template
    )


def split_prompt(text: str) -> tuple[str, str]:
    """فایلِ پرامپتِ اصلی را تقسیم می‌کند.

    پرتاب می‌کند:
        TaskAnalysisError : بخشِ INPUT پیدا نشود، خالی باشد، یا جای‌نگهدارها را نداشته باشد
    """
    return _split_input_section(text, ("task_description", "developed_services"))


def split_plan_prompt(text: str) -> tuple[str, str]:
    """فایلِ پرامپتِ «برنامه‌ی تست‌کیس» را تقسیم می‌کند."""
    return _split_input_section(text, ("task_description", "developed_services"))


def split_details_prompt(text: str) -> tuple[str, str]:
    """فایلِ پرامپتِ «گسترشِ تست‌کیس» را تقسیم می‌کند."""
    return _split_input_section(text, ("task_description", "test_case_plan"))


_POSTMAN_PLACEHOLDER = "{{postman_summary}}"


def _with_postman_slot(template: str, summary: str) -> str:
    """جای‌نگهدارِ اختیاریِ {{postman_summary}} را آماده می‌کند.

    بدونِ خلاصه، خطِ جای‌نگهدار (و فاصله‌ی بعدش) حذف می‌شود تا پیامِ کاربر
    بایت‌به‌بایت همان پیامِ پیش از این ویژگی باشد. با خلاصه، اگر قالب (مثلاً
    پرامپتِ سفارشیِ تست) جای‌نگهدار نداشته باشد، خلاصه به انتها افزوده می‌شود تا
    شاهد بی‌صدا گم نشود.
    """
    if not summary:
        return template.replace(_POSTMAN_PLACEHOLDER + "\n\n", "").replace(
            _POSTMAN_PLACEHOLDER, ""
        )
    if _POSTMAN_PLACEHOLDER not in template:
        return template.rstrip() + "\n\n" + _POSTMAN_PLACEHOLDER
    return template


def render_prompt(
    template: str,
    task_description: str,
    developed_services: str = "",
    postman_summary: str = "",
) -> str:
    """قالب را با ورودیِ کاربر پر می‌کند.

    جای‌گذاری در یک پاس انجام می‌شود؛ بنابراین اگر متنِ خودِ کاربر (یا خلاصه‌ی
    Postman با «{{baseUrl}}») شامل «{{...}}» باشد به‌عنوان جای‌نگهدار تفسیر نمی‌شود.
    ``postman_summary`` خلاصه‌ی postman_summary.build_postman_summary است؛ "" یعنی
    هیچ — همان پیامِ قبلی.
    """
    summary = (postman_summary or "").strip()
    values = {
        "task_description": (task_description or "").strip(),
        "developed_services": (developed_services or "").strip() or _EMPTY_SERVICES,
        "postman_summary": summary,
    }
    return _render(_with_postman_slot(template, summary), values)


def render_plan_prompt(
    template: str,
    task_description: str,
    developed_services: str = "",
    postman_summary: str = "",
) -> str:
    """قالبِ پرامپتِ برنامه را پر می‌کند — همان ورودی‌های پرامپتِ اصلی."""
    return render_prompt(template, task_description, developed_services, postman_summary)


def render_details_prompt(
    template: str,
    task_description: str,
    planned_cases: list[PlannedTestCase],
) -> str:
    """قالبِ پرامپتِ گسترش را با توصیفِ تسک و دسته‌ی برنامه‌ریزی‌شده پر می‌کند."""
    values = {
        "task_description": (task_description or "").strip(),
        "test_case_plan": json.dumps(planned_cases, ensure_ascii=False, indent=2),
    }
    return _render(template, values)


def build_prompt(
    prompt_path: Path | str,
    task_description: str,
    developed_services: str = "",
    postman_summary: str = "",
) -> tuple[str, str]:
    """(system prompt، پیامِ کاربرِ ساخته‌شده) را از فایلِ پرامپت برمی‌گرداند."""
    text = Path(prompt_path).read_text(encoding="utf-8")
    system_prompt, template = split_prompt(text)
    return system_prompt, render_prompt(
        template, task_description, developed_services, postman_summary
    )


def build_plan_prompt(
    prompt_path: Path | str,
    task_description: str,
    developed_services: str = "",
    postman_summary: str = "",
) -> tuple[str, str]:
    """(system prompt، پیامِ کاربر) برای مرحله‌ی «برنامه‌ی تست‌کیس»."""
    text = Path(prompt_path).read_text(encoding="utf-8")
    system_prompt, template = split_plan_prompt(text)
    return system_prompt, render_plan_prompt(
        template, task_description, developed_services, postman_summary
    )


_PLAN_ENV_HEADER = "## Environment evidence"
_PLAN_META_HEADER = "## Condensation metadata"
_PLAN_BULLET_RE = re.compile(r"^- \[")
_PLAN_PART_MARKER_RE = re.compile(r"^This is plan part \d+ of \d+\.")


def split_condensed_task_for_plan(
    task_description: str, facts_per_chunk: int = PLAN_FACTS_PER_CHUNK
) -> list[str]:
    """Split a condensed Step 1 task into bounded plan parts.

    Only the fact bullets are divided. The verbatim environment-evidence
    section and the condensation metadata are copied into every part: the
    plan prompt must still be able to emit ``environment_decisions`` from the
    original sources. A task that is not in the condensed format, or that fits
    in one part, is returned unchanged so small inputs keep their exact path.
    """
    lines = task_description.splitlines()
    section_starts = [i for i, line in enumerate(lines) if line.startswith("## ")]
    if not section_starts:
        return [task_description]

    env_index = next(
        (i for i in section_starts if lines[i].startswith(_PLAN_ENV_HEADER)), None
    )
    if env_index is None:
        return [task_description]
    meta_index = next(
        (i for i in section_starts if i > env_index and lines[i].startswith(_PLAN_META_HEADER)),
        None,
    )

    preamble = [
        line
        for line in lines[: section_starts[0]]
        if not _PLAN_PART_MARKER_RE.match(line)
        and not line.startswith("Cover ONLY the facts in this part;")
    ]
    # Drop blank lines left at the edges after marker removal.
    while preamble and not preamble[0].strip():
        preamble.pop(0)
    while preamble and not preamble[-1].strip():
        preamble.pop()
    fact_lines = lines[section_starts[0] : env_index]
    env_lines = lines[env_index : meta_index if meta_index is not None else len(lines)]
    meta_lines = lines[meta_index:] if meta_index is not None else []

    # Group consecutive bullet blocks under their section header. A bullet
    # block starts with "- [label; kind]" and continues with indented lines.
    sections: list[tuple[str, list[list[str]]]] = []
    current_bullet: list[str] | None = None
    for line in fact_lines:
        if line.startswith("## "):
            if current_bullet is not None:
                sections[-1][1].append(current_bullet)
                current_bullet = None
            sections.append((line, []))
        elif _PLAN_BULLET_RE.match(line):
            if current_bullet is not None:
                sections[-1][1].append(current_bullet)
            current_bullet = [line]
        elif current_bullet is not None and (line.startswith("  ") or not line.strip()):
            current_bullet.append(line)
        elif current_bullet is not None:
            sections[-1][1].append(current_bullet)
            current_bullet = None
    if current_bullet is not None:
        sections[-1][1].append(current_bullet)
    sections = [(header, bullets) for header, bullets in sections if header and bullets]

    total = sum(len(bullets) for _, bullets in sections)
    if total <= facts_per_chunk:
        return [task_description]

    # Flatten, then re-group. Section headers are restored when rebuilt.
    flat: list[tuple[str, list[str]]] = []
    for header, bullets in sections:
        flat.extend((header, bullet) for bullet in bullets)
    parts: list[list[tuple[str, list[str]]]] = [
        flat[i : i + facts_per_chunk] for i in range(0, len(flat), facts_per_chunk)
    ]

    rendered: list[str] = []
    for number, part in enumerate(parts, start=1):
        body = list(preamble)
        body += [
            f"This is plan part {number} of {len(parts)}. Cover ONLY the facts "
            "in this part; other parts cover the rest of the task.",
            "",
        ]
        for header, bullet in part:
            if not body or body[-1] != header:
                body += [header, ""]
            body += bullet
        body += ["", *env_lines]
        if meta_lines:
            body += ["", *meta_lines]
            body = [
                (
                    f"- Extracted facts: {len(part)}"
                    if line.startswith("- Extracted facts:")
                    else line
                )
                for line in body
            ]
        rendered.append("\n".join(body).rstrip() + "\n")
    return rendered


def _plan_fact_count(task_description: str) -> int:
    """Count condensed fact bullets in a Step 1 plan task/part."""
    return sum(
        1
        for line in task_description.splitlines()
        if _PLAN_BULLET_RE.match(line)
        and "environment]" not in line
    )


def merge_plans(plans: list[TaskAnalysisPlan]) -> TaskAnalysisPlan:
    """Deterministically merge the bounded plan parts into one plan.

    Every test case and requirement id is rewritten once, and all references
    (requirement refs, dropped cases, requested variables) are remapped with
    it. Duplicate requirements, clarifications and variables are removed in
    first-seen order; environment decisions stay as raw model data for the
    original-source validator.
    """
    if len(plans) == 1:
        return plans[0]

    merged_cases: list[dict] = []
    merged_requirements: list[dict] = []
    merged_identified: list[str] = []
    merged_clarifications: list[str] = []
    merged_variables: list[dict] = []
    merged_environment: list[object] = []
    seen_environment: set[str] = set()
    merged_dropped: list[dict] = []
    summaries: list[str] = []

    for part_number, plan in enumerate(plans, start=1):
        summaries.extend(str(plan.get("task_summary") or "").split())
        case_ids: dict[str, str] = {}
        part_cases: list[dict] = []
        for case in plan.get("test_cases") or []:
            new_id = f"TC-{len(merged_cases) + 1:03d}"
            case_ids[str(case.get("id"))] = new_id
            copied = dict(case)
            copied["id"] = new_id
            part_cases.append(copied)
            merged_cases.append(copied)

        req_ids: dict[str, str] = {}
        for requirement in plan.get("requirements") or []:
            old = str(requirement.get("id"))
            new = f"{old}-P{part_number}"
            req_ids[old] = new
            copied = dict(requirement)
            copied["id"] = new
            merged_requirements.append(copied)

        def remap_refs(value: object) -> object:
            if isinstance(value, list):
                return [req_ids.get(str(ref), str(ref)) for ref in value]
            return value

        def remap_case_ids(value: object) -> object:
            if isinstance(value, list):
                return [case_ids.get(str(ref), str(ref)) for ref in value]
            return value

        for case in part_cases:
            if case.get("requirement_refs") is not None:
                case["requirement_refs"] = remap_refs(case["requirement_refs"])
            for check in case.get("checks") or []:
                if isinstance(check, dict) and check.get("requirement_ref") is not None:
                    check["requirement_ref"] = req_ids.get(
                        str(check["requirement_ref"]), str(check["requirement_ref"])
                    )

        for value in plan.get("identified_requirements") or []:
            if value not in merged_identified:
                merged_identified.append(value)
        for value in plan.get("clarifications") or []:
            if value not in merged_clarifications:
                merged_clarifications.append(value)
        seen_variables = {var.get("name") for var in merged_variables}
        for variable in plan.get("variables") or []:
            copied = dict(variable)
            if copied.get("source_test_case_id") is not None:
                copied["source_test_case_id"] = case_ids.get(
                    str(copied["source_test_case_id"]), str(copied["source_test_case_id"])
                )
            for consumer in copied.get("consumers") or []:
                if isinstance(consumer, dict) and consumer.get("test_case_id") is not None:
                    consumer["test_case_id"] = case_ids.get(
                        str(consumer["test_case_id"]), str(consumer["test_case_id"])
                    )
            if copied.get("name") not in seen_variables:
                seen_variables.add(copied.get("name"))
                merged_variables.append(copied)

        for dropped in plan.get("dropped_test_cases") or []:
            copied = dict(dropped)
            if copied.get("covered_by") is not None:
                copied["covered_by"] = remap_case_ids(copied["covered_by"])
            if copied.get("requirement_refs") is not None:
                copied["requirement_refs"] = remap_refs(copied["requirement_refs"])
            merged_dropped.append(copied)

        decisions = plan.get("environment_decisions")
        if isinstance(decisions, list):
            for decision in decisions:
                copied = (
                    json.loads(json.dumps(decision, ensure_ascii=False))
                    if isinstance(decision, (dict, list))
                    else decision
                )
                case_refs: list[str] = []
                if isinstance(copied, dict) and copied.get("test_case_ids") is not None:
                    case_refs = [str(ref) for ref in (remap_case_ids(copied["test_case_ids"]) or [])]
                key_source = dict(copied) if isinstance(copied, dict) else copied
                if isinstance(key_source, dict):
                    key_source.pop("test_case_ids", None)
                key = json.dumps(key_source, ensure_ascii=False, sort_keys=True, default=str)
                if key not in seen_environment:
                    seen_environment.add(key)
                    if isinstance(copied, dict) and case_refs:
                        copied["test_case_ids"] = case_refs
                    merged_environment.append(copied)
                elif isinstance(copied, dict) and case_refs:
                    for existing in merged_environment:
                        if not isinstance(existing, dict):
                            continue
                        existing_key = dict(existing)
                        existing_key.pop("test_case_ids", None)
                        if json.dumps(existing_key, ensure_ascii=False, sort_keys=True, default=str) == key:
                            current = [str(ref) for ref in existing.get("test_case_ids") or []]
                            existing["test_case_ids"] = list(dict.fromkeys(current + case_refs))
                            break

    merged = TaskAnalysisPlan(
        task_summary=" ".join(summaries) or f"Plan parts: {len(plans)}",
        identified_requirements=merged_identified,
        test_cases=merged_cases,  # type: ignore[typeddict-item]
        clarifications=merged_clarifications,
        variables=merged_variables,  # type: ignore[typeddict-item]
    )
    if merged_requirements:
        merged["requirements"] = merged_requirements
    if merged_dropped:
        merged["dropped_test_cases"] = merged_dropped
    merged["environment_decisions"] = merged_environment
    return merged


def build_details_prompt(
    prompt_path: Path | str,
    task_description: str,
    planned_cases: list[PlannedTestCase],
) -> tuple[str, str]:
    """(system prompt، پیامِ کاربر) برای گسترشِ یک دسته از برنامه."""
    text = Path(prompt_path).read_text(encoding="utf-8")
    system_prompt, template = split_details_prompt(text)
    return system_prompt, render_details_prompt(
        template, task_description, planned_cases
    )


# ── اعتبارسنجیِ خروجی ────────────────────────────────────────────────────────

def _clean(value: object) -> str:
    """رشته را trim می‌کند؛ هر چیزِ دیگری رشته‌ی خالی می‌شود."""
    return value.strip() if isinstance(value, str) else ""


def _is_unknown_marker(value: str) -> bool:
    lowered = _clean(value).lower()
    return not lowered or lowered in _UNKNOWN_MARKERS or "unknown" in lowered


def _string_list(
    value: object,
    where: str,
    errors: list[str],
    *,
    required: bool,
) -> list[str]:
    """یک لیستِ رشته‌ای را اعتبارسنجی و نرمال می‌کند.

    یک رشته‌ی تنها هم پذیرفته و به لیستِ یک‌عضوی تبدیل می‌شود — محتوا نه ساخته
    می‌شود و نه از دست می‌رود، فقط شکلِ خروجیِ مدل تحمل می‌شود.
    """
    if value is None:
        if required:
            errors.append(f"{where}: is required and must be a non-empty array of strings.")
        return []

    if isinstance(value, str):
        value = [value]

    if not isinstance(value, list):
        errors.append(
            f"{where}: must be an array of strings, got {type(value).__name__}."
        )
        return []

    items: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str):
            errors.append(
                f"{where}[{index}]: must be a string, got {type(item).__name__}."
            )
            continue
        if item.strip():
            items.append(item.strip())

    if required and not items:
        errors.append(f"{where}: must contain at least one entry.")
    return items


def _validate_related_service(
    value: object,
    where: str,
    errors: list[str],
) -> RelatedService:
    """نگاشتِ سرویس را اعتبارسنجی و نرمال می‌کند.

    سه شکل پذیرفته می‌شود:
      - شیءِ {"method", "path", "service"}            → همان (method به حروف بزرگ)
      - رشته‌ی نگاشت‌نشده ("Unknown - requires API mapping") → شیءِ نگاشت‌نشده
      - غایب / null / شیءِ خالی                       → شیءِ نگاشت‌نشده

    حدس‌زدن مسیر یا متد ممنوع است؛ اگر یکی از آن‌ها نباشد خطا ثبت می‌شود.
    """
    unmapped = RelatedService(method=REQUIRES_MAPPING, path=REQUIRES_MAPPING, service="")

    if value is None:
        return unmapped

    if isinstance(value, str):
        if _is_unknown_marker(value):
            return unmapped
        errors.append(
            f"{where}: must be an object with 'method' and 'path', or the string "
            f"'{REQUIRES_MAPPING}' — got the bare string {value!r}."
        )
        return unmapped

    if not isinstance(value, dict):
        errors.append(
            f"{where}: must be an object or a string, got {type(value).__name__}."
        )
        return unmapped

    raw_method = _clean(value.get("method"))
    raw_path = _clean(value.get("path"))
    if not raw_method and not raw_path:
        return unmapped

    if raw_method:
        method = REQUIRES_MAPPING if _is_unknown_marker(raw_method) else raw_method.upper()
    else:
        # نگاشت مشخص نشده است — مقدارِ sentinel جای حدس‌زدن می‌نشیند
        method = REQUIRES_MAPPING
        errors.append(
            f"{where}: 'method' is missing — use '{REQUIRES_MAPPING}' if it is unknown."
        )

    if raw_path:
        path = REQUIRES_MAPPING if _is_unknown_marker(raw_path) else raw_path
    else:
        path = REQUIRES_MAPPING
        errors.append(
            f"{where}: 'path' is missing — use '{REQUIRES_MAPPING}' if it is unknown."
        )

    raw_service = value.get("service")
    if raw_service is None:
        service = ""
    elif isinstance(raw_service, str):
        service = "" if _is_unknown_marker(raw_service) else raw_service.strip()
    else:
        errors.append(f"{where}: 'service' must be a string when present.")
        service = ""

    return RelatedService(method=method, path=path, service=service)


def _validate_auth_intent(value: object, where: str, errors: list[str]) -> str:
    """قصدِ احراز هویت را نرمال می‌کند؛ غیبتِ فیلد یعنی ``inherit``.

    فیلد برای نتیجه‌های ذخیره‌شده‌ی قدیمی اجباری نیست. مقدارِ ناشناخته ولی
    خطاست و به‌جای حدس زدن، به مدل گزارش می‌شود.
    """
    try:
        intent = normalize_auth_intent(value)
    except AuthIntentError as exc:
        errors.append(f"{where}: {exc}")
        return DEFAULT_AUTH_INTENT
    return intent or DEFAULT_AUTH_INTENT


def _validate_test_case(
    case: object,
    where: str,
    errors: list[str],
) -> TaskTestCase | None:
    """یک تست‌کیس را اعتبارسنجی و نرمال می‌کند؛ در صورت خرابی None برمی‌گرداند."""
    if not isinstance(case, dict):
        errors.append(f"{where}: expected an object, got {type(case).__name__}.")
        return None

    case_id = _clean(case.get("id"))
    if not case_id:
        errors.append(f"{where}: 'id' is missing or empty.")
    where = f"{where} ('{case_id or '?'}')"

    title = _clean(case.get("title"))
    if not title:
        errors.append(f"{where}: 'title' is missing or empty.")

    case_type = _clean(case.get("type")).lower()
    if case_type not in _VALID_TYPES:
        errors.append(
            f"{where}: 'type' must be one of {_VALID_TYPES}, got {case.get('type')!r}."
        )

    priority = _clean(case.get("priority")).lower()
    if priority not in _VALID_PRIORITIES:
        errors.append(
            f"{where}: 'priority' must be one of {_VALID_PRIORITIES}, "
            f"got {case.get('priority')!r}."
        )

    auth_intent = _validate_auth_intent(
        case.get("auth_intent"), f"{where}.auth_intent", errors
    )

    expected_result = _clean(case.get("expected_result"))
    if not expected_result:
        errors.append(f"{where}: 'expected_result' is missing or empty.")

    preconditions = _string_list(
        case.get("preconditions"), f"{where}.preconditions", errors, required=False
    )
    steps = _string_list(case.get("steps"), f"{where}.steps", errors, required=True)
    related_service = _validate_related_service(
        case.get("related_service"), f"{where}.related_service", errors
    )

    valid = (
        bool(case_id)
        and bool(title)
        and case_type in _VALID_TYPES
        and priority in _VALID_PRIORITIES
        and bool(expected_result)
        and bool(steps)
    )
    if not valid:
        return None

    return TaskTestCase(
        id=case_id,
        title=title,
        type=case_type,
        priority=priority,
        preconditions=preconditions,
        steps=steps,
        expected_result=expected_result,
        related_service=related_service,
        auth_intent=auth_intent,
    )


def _dedupe(cases: list[TaskTestCase]) -> list[TaskTestCase]:
    """تست‌کیس‌های کاملاً تکراری را حذف می‌کند.

    «تکراری» یعنی نوع، عنوان، قدم‌ها، نتیجه‌ی مورد انتظار و قصدِ احراز هویت
    یکسان باشند. اگر دو سناریو در یکی از این‌ها تفاوت داشته باشند، هر دو
    می‌مانند — از جمله دو تستِ یک endpoint با رفتارِ اعتبارنامه‌ی متفاوت.
    """
    seen: set[tuple] = set()
    kept: list[TaskTestCase] = []
    for case in cases:
        key = (
            case["type"],
            case["title"].lower(),
            tuple(step.lower() for step in case["steps"]),
            case["expected_result"].lower(),
            case["auth_intent"],
            tuple(sorted(case.get("requirement_refs") or [])),
        )
        if key in seen:
            continue
        seen.add(key)
        kept.append(case)
    return kept


# ── ردیابیِ نیازمندی، ضرورت و پوشش ───────────────────────────────────────────
#
# همه‌ی این فیلدها اختیاری‌اند: نبودِ آن‌ها یعنی همان قراردادِ قبلی. وقتی مدل
# آن‌ها را می‌فرستد، قطعی سنجیده می‌شوند تا
#   * هر تست‌کیس به یک نیازمندیِ رفتاری قابلِ ردیابی باشد؛
#   * نیازمندیِ «پیاده‌سازی» (مثلاً ثبتِ یک endpoint در یک سیستمِ دسترسی) به
#     تنهایی تست‌کیس نسازد؛ این مورد به‌عنوان traceability warning گزارش می‌شود
#     (نه خطای سخت) تا خروجیِ قابلِ بازبینیِ LLM دور ریخته نشود؛
#   * کنارگذاشتنِ یک تست‌کیس هیچ پوششِ نیازمندی‌ای را بی‌صدا از بین نبرد.

REQUIREMENT_KINDS = ("behavior", "implementation")
REQUIREMENT_SOURCES = ("description", "comment", "attachment", "user")
CHECK_KINDS = (
    "field_present",
    "field_absent",
    "field_value",
    "field_type",
    "list_empty",
    "list_count",
    "pagination",
    "rejected",
    "success",
    "other",
)


def _validate_requirements(raw: object, errors: list[str]) -> list[dict] | None:
    if raw is None:
        return None
    if not isinstance(raw, list):
        errors.append("'requirements' must be an array.")
        return None
    requirements: list[dict] = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        where = f"requirements[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{where}: expected an object.")
            continue
        requirement_id = _clean(item.get("id"))
        text = _clean(item.get("text"))
        kind = _clean(item.get("kind")).lower()
        source = _clean(item.get("source")).lower()
        if not requirement_id:
            errors.append(f"{where}: 'id' is missing or empty.")
            continue
        if requirement_id in seen:
            errors.append(f"{where}: duplicate requirement id {requirement_id!r}.")
            continue
        seen.add(requirement_id)
        if not text:
            errors.append(f"{where} ('{requirement_id}'): 'text' is missing or empty.")
        if kind not in REQUIREMENT_KINDS:
            errors.append(
                f"{where} ('{requirement_id}'): 'kind' must be one of {REQUIREMENT_KINDS}."
            )
        if source and source not in REQUIREMENT_SOURCES:
            errors.append(
                f"{where} ('{requirement_id}'): 'source' must be one of {REQUIREMENT_SOURCES}."
            )
        normalized = {"id": requirement_id, "text": text, "kind": kind}
        if source:
            normalized["source"] = source
        for key in ("source_reference", "evidence"):
            if _clean(item.get(key)):
                normalized[key] = _clean(item.get(key))
        requirements.append(normalized)
    return requirements


def _validate_refs(
    raw: object, where: str, known: dict[str, str] | None, errors: list[str]
) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
        errors.append(f"{where}: must be an array of requirement ids.")
        return []
    refs = [item.strip() for item in raw if item.strip()]
    if refs and known is None:
        errors.append(f"{where}: requirement ids are given but 'requirements' is missing.")
        return refs
    for ref in refs:
        if known is not None and ref not in known:
            errors.append(f"{where}: unknown requirement id {ref!r}.")
    return list(dict.fromkeys(refs))


def _validate_checks(raw: object, where: str, errors: list[str]) -> list[dict]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        errors.append(f"{where}: must be an array.")
        return []
    checks: list[dict] = []
    for index, item in enumerate(raw):
        item_where = f"{where}[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{item_where}: expected an object.")
            continue
        kind = _clean(item.get("kind")).lower()
        description = _clean(item.get("description"))
        if kind not in CHECK_KINDS:
            errors.append(f"{item_where}: 'kind' must be one of {CHECK_KINDS}.")
            continue
        if not description:
            errors.append(f"{item_where}: 'description' is missing or empty.")
            continue
        fields = item.get("fields")
        if fields is not None and (
            not isinstance(fields, list) or not all(isinstance(f, str) for f in fields)
        ):
            errors.append(f"{item_where}: 'fields' must be an array of strings.")
            continue
        check = {"kind": kind, "description": description}
        names = [name.strip() for name in fields or [] if name.strip()]
        if names:
            check["fields"] = names
        for key in ("requirement_ref", "evidence"):
            if _clean(item.get(key)):
                check[key] = _clean(item.get(key))
        checks.append(check)
    return checks


def _validate_input_intent(raw: object, where: str, errors: list[str]) -> list[dict]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        errors.append(f"{where}: must be an array.")
        return []
    intents: list[dict] = []
    for index, item in enumerate(raw):
        item_where = f"{where}[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{item_where}: expected an object.")
            continue
        intent = _clean(item.get("intent"))
        if not intent:
            errors.append(f"{item_where}: 'intent' is missing or empty.")
            continue
        normalized = {"name": _clean(item.get("name")), "intent": intent}
        value = item.get("value")
        if value is not None and isinstance(value, (str, int, float, bool)):
            normalized["value"] = value
        if _clean(item.get("evidence")):
            normalized["evidence"] = _clean(item.get("evidence"))
        intents.append(normalized)
    return intents


def _case_traceability(
    raw_case: dict,
    case_id: str,
    known: dict[str, str] | None,
    errors: list[str],
    warnings: list[str] | None = None,
) -> dict:
    """فیلدهای اختیاریِ ردیابی و طراحیِ سطحِ نیازمندیِ یک تست‌کیس."""
    where = f"test case {case_id!r}"
    extras: dict = {}
    refs = _validate_refs(
        raw_case.get("requirement_refs"), f"{where}.requirement_refs", known, errors
    )
    if refs:
        extras["requirement_refs"] = refs
        if known is not None and all(known.get(ref) == "implementation" for ref in refs):
            msg = (
                f"{where}: it is traced only to implementation requirement(s) "
                f"{', '.join(refs)}. An implementation requirement is kept for "
                f"traceability but does not by itself require a test case; trace the "
                f"case to a behaviour requirement or drop it."
            )
            if warnings is not None:
                warnings.append(msg)
            else:
                errors.append(msg)
    checks = _validate_checks(raw_case.get("checks"), f"{where}.checks", errors)
    if checks:
        extras["checks"] = checks
    intents = _validate_input_intent(
        raw_case.get("input_intent"), f"{where}.input_intent", errors
    )
    if intents:
        extras["input_intent"] = intents
    return extras


def _validate_dropped(
    raw: object,
    kept: list[dict],
    known: dict[str, str] | None,
    errors: list[str],
) -> list[dict] | None:
    """تست‌کیس‌های کنارگذاشته — هر حذف دلیل و پوشش‌دهنده دارد و پوشش را نمی‌کاهد."""
    if raw is None:
        return None
    if not isinstance(raw, list):
        errors.append("'dropped_test_cases' must be an array.")
        return None
    kept_ids = {case["id"] for case in kept}
    covered: set[str] = set()
    for case in kept:
        covered.update(case.get("requirement_refs") or [])
    dropped: list[dict] = []
    for index, item in enumerate(raw):
        where = f"dropped_test_cases[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{where}: expected an object.")
            continue
        title = _clean(item.get("title"))
        reason = _clean(item.get("reason"))
        if not title or not reason:
            errors.append(f"{where}: 'title' and 'reason' are required.")
            continue
        covered_by = item.get("covered_by")
        if covered_by is None:
            covered_by = []
        if not isinstance(covered_by, list) or not all(isinstance(c, str) for c in covered_by):
            errors.append(f"{where}: 'covered_by' must be an array of test case ids.")
            continue
        covered_by = [c.strip() for c in covered_by if c.strip()]
        for case_id in covered_by:
            if case_id not in kept_ids:
                errors.append(f"{where}: 'covered_by' names unknown test case {case_id!r}.")
        refs = _validate_refs(item.get("requirement_refs"), f"{where}.requirement_refs", known, errors)
        lost = [ref for ref in refs if ref not in covered]
        if lost:
            errors.append(
                f"{where} ('{title}'): dropping it would lose coverage of requirement(s) "
                f"{', '.join(lost)} — no kept test case is traced to them. Keep the case "
                f"or trace a kept case to those requirements."
            )
        entry = {"title": title, "reason": reason, "covered_by": covered_by}
        if refs:
            entry["requirement_refs"] = refs
        dropped.append(entry)
    return dropped


def _apply_traceability(
    data: dict, kept: list[TaskTestCase], errors: list[str]
) -> tuple[list[dict] | None, list[dict] | None, list[str]]:
    """فیلدهای ردیابی را می‌سنجد و روی تست‌کیس‌های نگه‌داشته‌شده می‌گذارد.

    برمی‌گرداند: (نیازمندی‌ها، تست‌کیس‌های کنارگذاشته، هشدارها) — None یعنی
    مدل آن بخش را نفرستاده است.
    """
    requirements = _validate_requirements(data.get("requirements"), errors)
    known = (
        {item["id"]: item["kind"] for item in requirements}
        if requirements is not None
        else None
    )
    raw_by_id: dict[str, dict] = {}
    for raw_case in data.get("test_cases") or []:
        if isinstance(raw_case, dict) and _clean(raw_case.get("id")):
            raw_by_id.setdefault(_clean(raw_case.get("id")), raw_case)

    warnings: list[str] = []
    for case in kept:
        extras = _case_traceability(
            raw_by_id.get(case["id"], {}), case["id"], known, errors, warnings
        )
        case.update(extras)  # type: ignore[typeddict-item]
        if requirements and not extras.get("requirement_refs"):
            warnings.append(
                f"Test case {case['id']!r} is not traced to any requirement."
            )
    dropped = _validate_dropped(data.get("dropped_test_cases"), kept, known, errors)
    return requirements, dropped, warnings


def validate_analysis(data: dict) -> TaskAnalysisResult:
    """خروجیِ JSON مدل را اعتبارسنجی و نرمال می‌کند.

    همه‌ی خطاها یک‌جا جمع و در یک پیام گزارش می‌شوند تا مدل بتواند در یک دور
    همه را اصلاح کند. تست‌کیس‌های تکراری حذف می‌شوند.

    پرتاب می‌کند:
        TaskAnalysisError : خروجی با قرارداد نخواند
    """
    errors: list[str] = []

    task_summary = _clean(data.get("task_summary"))
    if not task_summary:
        errors.append("'task_summary' is missing or empty.")

    requirements = _string_list(
        data.get("identified_requirements"),
        "identified_requirements",
        errors,
        required=False,
    )
    clarifications = _string_list(
        data.get("clarifications"), "clarifications", errors, required=False
    )

    raw_cases = data.get("test_cases")
    cases: list[TaskTestCase] = []
    if not isinstance(raw_cases, list) or not raw_cases:
        errors.append("'test_cases' must be a non-empty array.")
    else:
        for index, raw_case in enumerate(raw_cases):
            case = _validate_test_case(raw_case, f"test_cases[{index}]", errors)
            if case is not None:
                cases.append(case)

    seen_ids: set[str] = set()
    for case in cases:
        if case["id"] in seen_ids:
            errors.append(f"duplicate test case id {case['id']!r} — ids must be unique.")
        seen_ids.add(case["id"])

    # Attach requirement_refs before dedupe so identical executable cases that
    # cover different requirements (e.g. chunked plan parts) are not collapsed.
    raw_by_id: dict[str, dict] = {}
    for raw_case in raw_cases if isinstance(raw_cases, list) else []:
        if isinstance(raw_case, dict) and _clean(raw_case.get("id")):
            raw_by_id.setdefault(_clean(raw_case.get("id")), raw_case)
    for case in cases:
        raw = raw_by_id.get(case["id"], {})
        refs = raw.get("requirement_refs")
        if isinstance(refs, list):
            case["requirement_refs"] = [str(r) for r in refs if str(r).strip()]
    kept = _dedupe(cases)
    variables = validate_requested_variables(data.get("variables"), kept, errors)
    structured, dropped, trace_warnings = _apply_traceability(data, kept, errors)

    if errors:
        raise TaskAnalysisError(
            "LLM output does not match the required test case format:\n  - "
            + "\n  - ".join(errors)
        )

    # identified_requirements از نیازمندی‌های ساختاریافته ساخته می‌شود — مدل دیگر
    # آن را جداگانه نمی‌نویسد (همان متن‌ها، به همان ترتیب). فقط خروجیِ بدونِ
    # "requirements" (قالبِ قدیمی) فهرستِ خودِ مدل را نگه می‌دارد.
    if structured:
        requirements = [item["text"] for item in structured if item["text"]]
    result = TaskAnalysisResult(
        task_summary=task_summary,
        identified_requirements=requirements,
        test_cases=kept,
        clarifications=clarifications,
        variables=variables,
    )
    # کلیدهای اختیاری فقط وقتی مدل آن‌ها را فرستاده است.
    if structured is not None:
        result["requirements"] = structured
    if dropped is not None:
        result["dropped_test_cases"] = dropped
    if trace_warnings:
        result["traceability_warnings"] = trace_warnings
    return result


def parse_analysis(raw: str) -> TaskAnalysisResult:
    """پاسخِ خامِ LLM را به نتیجه‌ی تحلیلِ تسک تبدیل می‌کند.

    پرتاب می‌کند:
        TaskAnalysisError : پاسخ خالی/غیرِ JSON باشد یا با قرارداد نخواند
    """
    try:
        data = extract_json_object(raw)
    except JsonExtractionError as exc:
        raise TaskAnalysisError(str(exc)) from exc
    return validate_analysis(data)


def _has_no_test_cases(data: dict) -> bool:
    """آیا پاسخِ JSONِ کامل هیچ تست‌کیسِ قابلِ استفاده‌ای ندارد؟

    نبودنِ کلید، مقدارِ غیرلیستی و لیستِ خالی همه «بدونِ تست‌کیس» هستند. این
    تنها حالتی است که در آن پاسخِ کاملِ یک‌فراخوانی به تولیدِ مرحله‌ای سپرده
    می‌شود — نه پذیرفته و نه به‌عنوان JSONِ نامعتبر گزارش می‌شود.
    """
    cases = data.get("test_cases")
    return not isinstance(cases, list) or not cases


def _validate_planned_case(
    case: object,
    where: str,
    errors: list[str],
) -> PlannedTestCase | None:
    """یک تست‌کیسِ برنامه (بدونِ جزئیاتِ اجرایی) را اعتبارسنجی می‌کند."""
    if not isinstance(case, dict):
        errors.append(f"{where}: expected an object, got {type(case).__name__}.")
        return None

    case_id = _clean(case.get("id"))
    if not case_id:
        errors.append(f"{where}: 'id' is missing or empty.")
    where = f"{where} ('{case_id or '?'}')"

    title = _clean(case.get("title"))
    if not title:
        errors.append(f"{where}: 'title' is missing or empty.")

    case_type = _clean(case.get("type")).lower()
    if case_type not in _VALID_TYPES:
        errors.append(
            f"{where}: 'type' must be one of {_VALID_TYPES}, got {case.get('type')!r}."
        )

    priority = _clean(case.get("priority")).lower()
    if priority not in _VALID_PRIORITIES:
        errors.append(
            f"{where}: 'priority' must be one of {_VALID_PRIORITIES}, "
            f"got {case.get('priority')!r}."
        )

    auth_intent = _validate_auth_intent(
        case.get("auth_intent"), f"{where}.auth_intent", errors
    )

    related_service = _validate_related_service(
        case.get("related_service"), f"{where}.related_service", errors
    )

    valid = (
        bool(case_id)
        and bool(title)
        and case_type in _VALID_TYPES
        and priority in _VALID_PRIORITIES
    )
    if not valid:
        return None

    planned = PlannedTestCase(
        id=case_id,
        title=title,
        type=case_type,
        priority=priority,
        related_service=related_service,
        auth_intent=auth_intent,
    )
    # فیلدهای اختیاریِ ردیابی همان‌طور که آمده‌اند حمل می‌شوند؛ سنجشِ کاملشان
    # در validate_plan و دوباره در validate_analysis انجام می‌شود.
    for key in ("requirement_refs", "checks", "input_intent"):
        if case.get(key) is not None:
            planned[key] = case[key]  # type: ignore[literal-required]
    return planned


def validate_plan(data: dict) -> TaskAnalysisPlan:
    """خروجیِ JSON مرحله‌ی «برنامه» را اعتبارسنجی و نرمال می‌کند.

    برنامه فقط «چه چیزی» را تعیین می‌کند — شناسه، عنوان، نوع، اولویت و سرویسِ
    مرتبط. جزئیاتِ اجرایی در مرحله‌ی بعد و در دسته‌های کوچک تولید می‌شوند.

    پرتاب می‌کند:
        TaskAnalysisError : خروجی با قرارداد نخواند
    """
    errors: list[str] = []

    task_summary = _clean(data.get("task_summary"))
    if not task_summary:
        errors.append("'task_summary' is missing or empty.")

    requirements = _string_list(
        data.get("identified_requirements"),
        "identified_requirements",
        errors,
        required=False,
    )
    clarifications = _string_list(
        data.get("clarifications"), "clarifications", errors, required=False
    )

    raw_cases = data.get("test_cases")
    cases: list[PlannedTestCase] = []
    if not isinstance(raw_cases, list) or not raw_cases:
        errors.append("'test_cases' must be a non-empty array.")
    else:
        for index, raw_case in enumerate(raw_cases):
            case = _validate_planned_case(raw_case, f"test_cases[{index}]", errors)
            if case is not None:
                cases.append(case)

    seen_ids: set[str] = set()
    for case in cases:
        if case["id"] in seen_ids:
            errors.append(f"duplicate test case id {case['id']!r} — ids must be unique.")
        seen_ids.add(case["id"])

    variables = validate_requested_variables(data.get("variables"), cases, errors)
    # همان سنجشِ ردیابی روی کپیِ تست‌کیس‌ها — تا خطا پیش از گسترش برگردد.
    _apply_traceability(data, [dict(case) for case in cases], errors)  # type: ignore[misc]

    if errors:
        raise TaskAnalysisError(
            "LLM output does not match the required test case plan format:\n  - "
            + "\n  - ".join(errors)
        )

    plan = TaskAnalysisPlan(
        task_summary=task_summary,
        identified_requirements=requirements,
        test_cases=cases,
        clarifications=clarifications,
        variables=variables,
    )
    for key in ("requirements", "dropped_test_cases"):
        if data.get(key) is not None:
            plan[key] = data[key]  # type: ignore[literal-required]
    return plan


def validate_details(
    data: dict,
    planned: list[PlannedTestCase],
) -> list[TestCaseDetails]:
    """جزئیاتِ یک دسته را اعتبارسنجی می‌کند و به ترتیبِ برنامه برمی‌گرداند.

    قرارداد سخت‌گیرانه است: دقیقاً همان شناسه‌های برنامه، هر کدام یک‌بار.
    شناسه‌ی ناشناخته، تکراری یا گم‌شده خطاست — هیچ تست‌کیسی نه اضافه می‌شود و
    نه بی‌سروصدا حذف می‌گردد.

    پرتاب می‌کند:
        TaskAnalysisError : خروجی با قرارداد نخواند
    """
    errors: list[str] = []
    planned_ids = [case["id"] for case in planned]
    planned_set = set(planned_ids)

    raw_cases = data.get("test_cases")
    by_id: dict[str, TestCaseDetails] = {}
    if not isinstance(raw_cases, list) or not raw_cases:
        errors.append("'test_cases' must be a non-empty array.")
    else:
        for index, raw_case in enumerate(raw_cases):
            if not isinstance(raw_case, dict):
                errors.append(
                    f"test_cases[{index}]: expected an object, got "
                    f"{type(raw_case).__name__}."
                )
                continue

            case_id = _clean(raw_case.get("id"))
            if not case_id:
                errors.append(f"test_cases[{index}]: 'id' is missing or empty.")
                continue

            where = f"test_cases[{index}] ('{case_id}')"
            if case_id not in planned_set:
                errors.append(
                    f"{where}: id is not in the planned test cases — do not add "
                    "or rename test cases."
                )
                continue
            if case_id in by_id:
                errors.append(f"{where}: duplicate detail for the same id.")
                continue

            preconditions = _string_list(
                raw_case.get("preconditions"),
                f"{where}.preconditions",
                errors,
                required=False,
            )
            steps = _string_list(
                raw_case.get("steps"), f"{where}.steps", errors, required=True
            )
            expected_result = _clean(raw_case.get("expected_result"))
            if not expected_result:
                errors.append(f"{where}: 'expected_result' is missing or empty.")

            if steps and expected_result:
                by_id[case_id] = TestCaseDetails(
                    id=case_id,
                    preconditions=preconditions,
                    steps=steps,
                    expected_result=expected_result,
                )

    missing = [case_id for case_id in planned_ids if case_id not in by_id]
    if missing:
        errors.append(
            "missing details for planned test case id(s): "
            + ", ".join(repr(case_id) for case_id in missing)
            + " — every planned test case must be expanded."
        )

    if errors:
        raise TaskAnalysisError(
            "LLM output does not match the required test case format:\n  - "
            + "\n  - ".join(errors)
        )

    return [by_id[case_id] for case_id in planned_ids]


def _assemble_result(
    plan: TaskAnalysisPlan,
    details: list[TestCaseDetails],
) -> TaskAnalysisResult:
    """برنامه و جزئیات را به قراردادِ نهاییِ TaskAnalysisResult تبدیل می‌کند."""
    expected = [case["id"] for case in plan["test_cases"]]
    actual = [detail["id"] for detail in details]
    if actual != expected:
        raise TaskAnalysisError(
            "Internal error: expanded details do not match the planned test cases "
            f"({len(actual)} detail(s) for {len(expected)} planned case(s), or "
            "their order changed). No partial result can be used."
        )

    details_by_id = {detail["id"]: detail for detail in details}
    test_cases: list[dict] = []
    for planned in plan["test_cases"]:
        detail = details_by_id[planned["id"]]
        test_cases.append(
            {
                "id": planned["id"],
                "title": planned["title"],
                "type": planned["type"],
                "priority": planned["priority"],
                "preconditions": detail["preconditions"],
                "steps": detail["steps"],
                "expected_result": detail["expected_result"],
                "related_service": planned["related_service"],
                "auth_intent": planned["auth_intent"],
                **{
                    key: planned[key]  # type: ignore[literal-required]
                    for key in ("requirement_refs", "checks", "input_intent")
                    if key in planned
                },
            }
        )

    assembled = {
        "task_summary": plan["task_summary"],
        "identified_requirements": plan["identified_requirements"],
        "test_cases": test_cases,
        "clarifications": plan["clarifications"],
        "variables": plan.get("variables") or [],
    }
    for key in ("requirements", "dropped_test_cases"):
        if key in plan:
            assembled[key] = plan[key]  # type: ignore[literal-required]
    return validate_analysis(assembled)


def _batches(items: list, size: int) -> list[list]:
    """اقلام را به دسته‌های پیوسته‌ی حداکثر `size`تایی تقسیم می‌کند."""
    return [items[start : start + size] for start in range(0, len(items), size)]


def _is_gateway_timeout(exc: BaseException) -> bool:
    """HTTP 504 from the provider gateway/proxy, not a project-side error."""
    if getattr(exc, "status_code", None) == 504:
        return True
    text = str(exc)
    return "HTTP 504" in text or "Gateway Timeout" in text


def _smaller_max_tokens(max_tokens: int | None) -> int | None:
    """Halve the output cap for one retry after a gateway timeout."""
    if max_tokens is None:
        return 4_096
    return max(256, max_tokens // 2)


def _annotate_gateway_timeout(exc: BaseException, stage: str) -> None:
    """Name the exact Step 1 call in the final gateway error message."""
    if not _is_gateway_timeout(exc):
        return
    if exc.args and str(exc.args[0]).startswith("Step 1 LLM call ["):
        return
    prefix = f"Step 1 LLM call [{stage}] hit an upstream gateway timeout. "
    if exc.args:
        exc.args = (prefix + str(exc.args[0]), *exc.args[1:])
    else:
        exc.args = (prefix,)


# ── تولید ────────────────────────────────────────────────────────────────────

class TaskAnalysisGenerator:
    """از توصیفِ تسک، تست‌کیس‌های ساختاریافته برای بازبینیِ انسانی می‌سازد.

    مسیرِ عادی یک فراخوانی است. اگر پاسخ به سقفِ توکن بخورد، تولیدِ مرحله‌ای
    جایگزین می‌شود: اول یک «برنامه‌ی فشرده» (بدونِ preconditions/steps/
    expected_result) و بعد جزئیات در دسته‌های کوچک. هیچ پاسخِ بریده‌ای ترمیم یا
    پذیرفته نمی‌شود.

    پارامترها:
        debug_config        : تنظیماتِ لاگِ پروژه
        temperature         : دمای LLM — پایین، چون خروجی باید ساختاریافته باشد
        max_tokens          : سقفِ برنامه و دسته‌های گسترش. پیش‌فرض
                              STAGED_MAX_OUTPUT_TOKENS (16,384) — سقفِ پیش‌فرضِ
                              ارائه‌دهنده (4,096) برای «برنامهِ فشرده»ِ تسک‌های
                              متوسط کافی نبود و Step 1 را میشکست. هر مقدارِ
                              صریح جایگزین آن میشود. هیچ متغیرِ محیطی‌ای این را
                              عوض نمی‌کند.
        direct_max_tokens   : سقفِ فقط فراخوانیِ یک‌مرحله‌ای (Direct)؛ پیش‌فرض
                              DIRECT_MAX_OUTPUT_TOKENS (۸۱۹۲). None یعنی Direct هم
                              بدونِ سقف. برنامه و گسترش هرگز این مقدار را نمی‌گیرند.
        prompt_path         : مسیرِ فایلِ پرامپتِ اصلی (برای تست قابلِ جایگزینی است)
        plan_prompt_path    : مسیرِ پرامپتِ مرحله‌ی «برنامه‌ی تست‌کیس»
        details_prompt_path : مسیرِ پرامپتِ مرحله‌ی «گسترشِ تست‌کیس»
        batch_size          : حداکثر تعداد تست‌کیس در هر فراخوانیِ گسترش
    """

    # نامی که در LLMClient و observation استفاده می‌شود
    name = "task_analysis"

    def __init__(
        self,
        debug_config: DebugConfig | None = None,
        temperature: float = 0.1,
        max_tokens: int | None = None,
        prompt_path: Path | str | None = None,
        plan_prompt_path: Path | str | None = None,
        details_prompt_path: Path | str | None = None,
        batch_size: int | None = None,
        direct_max_tokens: int | None = DIRECT_MAX_OUTPUT_TOKENS,
    ) -> None:
        self._log = (debug_config or DebugConfig.off()).get_logger(self.name)
        self._prompt_path = Path(prompt_path) if prompt_path else _PROMPT_PATH
        self._plan_prompt_path = (
            Path(plan_prompt_path) if plan_prompt_path else _PLAN_PROMPT_PATH
        )
        self._details_prompt_path = (
            Path(details_prompt_path) if details_prompt_path else _DETAILS_PROMPT_PATH
        )
        self._temperature = temperature
        # برخلافِ Direct، مرحلهها نمیتوانند به پیشفرضِ ۴۰۹۶ ارائهدهنده تکیه
        # کنند: «برنامه» تنها مسیر است و بریدگیاش هیچ جایگزینی ندارد. بنابراین
        # پیشفرض، سقفِ صریح و کافیِ STAGED_MAX_OUTPUT_TOKENS است؛ مقدارِ صریحِ
        # فراخوان آنرا override میکند.
        self._max_tokens: int | None = (
            STAGED_MAX_OUTPUT_TOKENS if max_tokens is None else max_tokens
        )
        self._direct_max_tokens: int | None = direct_max_tokens
        for label, value in (("max_tokens", max_tokens), ("direct_max_tokens", direct_max_tokens)):
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, int) or value < 1
            ):
                raise ValueError(f"{label} must be a positive integer.")
        self._batch_size = (
            DEFAULT_TEST_CASE_BATCH_SIZE if batch_size is None else batch_size
        )
        if self._batch_size < 1:
            raise ValueError("batch_size must be at least 1.")
        if self._max_tokens is not None and self._max_tokens < LOW_OUTPUT_LIMIT_WARNING_THRESHOLD:
            self._log.warning(
                "سقفِ توکنِ خروجیِ تحلیلِ تسک پایین است — پاسخ‌ها احتمالاً بریده می‌شوند",
                max_tokens=self._max_tokens,
                source="max_tokens argument",
                threshold=LOW_OUTPUT_LIMIT_WARNING_THRESHOLD,
            )

    def generate(
        self,
        task_description: str,
        user_id: str,
        developed_services: str = "",
        sources: tuple[TaskSource, ...] | None = None,
    ) -> TaskAnalysisResult:
        """تست‌کیس‌ها را از توصیفِ تسک تولید می‌کند.

        ``sources`` منابعی است که شاهدِ تصمیم‌های محیط در آن‌ها سنجیده می‌شود
        (Description/Comments/پیوست‌های Jira)؛ None یعنی یک منبعِ description با
        همین متن. پرامپت از آن ساخته نمی‌شود — مدل همان task_description را می‌بیند.

        پرتاب می‌کند:
            ValueError           : توصیفِ تسک خالی باشد
            TaskAnalysisError    : خروجیِ LLM خالی/نامعتبر/مغایرِ قرارداد باشد
        """
        if not (task_description or "").strip():
            raise ValueError("task_description is empty — nothing to analyze.")
        started = time.perf_counter()

        # خلاصه‌ی محدودِ Collectionهای پیوست‌شده — شاهدِ کمکی، جدا از متنِ تسک. بدونِ
        # Collection متنش خالی است و پیامِ کاربر دقیقاً همان پیامِ قبلی می‌ماند.
        postman = build_postman_summary(sources)
        llm = LLMClient(
            user_id=user_id,
            agent_name=self.name,
            max_retries=TASK_ANALYSIS_MAX_RETRIES,
            disable_timeout=TASK_ANALYSIS_DISABLE_TIMEOUT,
        )
        analysis_task = self._condense_for_analysis(llm, task_description, user_id)
        system_prompt, user_message = build_prompt(
            self._prompt_path, analysis_task, developed_services, postman.text
        )
        self._log.info(
            "شروع تحلیل تسک",
            user_id=user_id,
            task_chars=len(task_description),
            analysis_task_chars=len(analysis_task),
            services_chars=len(developed_services or ""),
            postman_collections=len(postman.collections),
            postman_requests_listed=postman.included,
            postman_requests_extracted=postman.extracted,
        )
        # فقط شمارش و اندازه — هیچ متن، نامِ فایل یا مقدارِ Postmanی ثبت نمی‌شود.
        self._log.info(
            "ترکیبِ ورودیِ تحلیلِ تسک",
            **input_composition(sources, task_description, developed_services, postman),
        )
        self._log.trace(
            "prompt ساخته شد",
            system_chars=len(system_prompt),
            user_chars=len(user_message),
        )

        self._log.debug("ارسال تسک به LLM")
        try:
            raw = self._chat(
                llm,
                system_prompt,
                user_message,
                stage=DIAG_STAGE_DIRECT,
                max_tokens=self._direct_max_tokens,
            )
        except Exception as exc:
            if not _is_gateway_timeout(exc):
                raise
            return self._staged_after_direct_gateway_timeout(
                llm,
                analysis_task,
                developed_services,
                sources,
                task_description,
                postman.text,
                exc,
            )
        self._log.trace("پاسخ LLM دریافت شد", response_chars=len(raw or ""))

        # پاسخِ بریده را نه ترمیم می‌کنیم و نه حدس می‌زنیم. به‌جای خطا، تولیدِ
        # مرحله‌ای اجرا می‌شود؛ خودِ پاسخِ ناقص هرگز خوانده نمی‌شود.
        if truncation_message(raw):
            self._log.warning(
                "پاسخِ یک‌مرحله‌ای بریده شد — تولیدِ مرحله‌ای آغاز می‌شود",
                finish_reason="length",
                direct_max_tokens=self._direct_max_tokens,
                batch_size=self._batch_size,
            )
            result, raw_decisions = self._generate_staged(
                llm,
                analysis_task,
                developed_services,
                self._direct_truncation_reason(),
                single_call=GenerationAttempt(
                    stage=STAGE_SINGLE_CALL,
                    test_cases_state="truncated (finish_reason='length'; nothing was read)",
                    response_id=_response_id(raw),
                ),
                postman_summary=postman.text,
            )
        else:
            result, raw_decisions = self._analyze_single_call(
                llm, raw, analysis_task, developed_services, postman.text
            )

        result.update(
            extract_environment_decisions(
                raw_decisions,
                sources if sources is not None else sources_from_text(task_description),
                [case["id"] for case in result["test_cases"]],
            )
        )
        self._log_result(result)
        self._log.info(
            "زمانِ کلِ تحلیلِ تسک",
            total_elapsed_s=round(time.perf_counter() - started, 3),
            test_cases=len(result["test_cases"]),
        )
        return result

    def _condense_for_analysis(
        self, llm: LLMClient, task_description: str, user_id: str
    ) -> str:
        """متنِ Step 1 را فقط برای تسکهای خیلی بزرگ فشرده میکند.

        منابعِ اصلی دستنخورده میمانند؛ فقط متنی که به پرامپت میرود کوچک میشود.
        هر خطای فشردهساز به ``TaskAnalysisError`` تبدیل میشود تا پیامش صریح باشد،
        ولی خطای شبکه/ gateway همانطور که هست بالا میرود.
        """

        def chat(
            system_prompt: str, user_message: str, number: int, total: int
        ) -> str:
            return self._chat(
                llm,
                system_prompt,
                user_message,
                stage=DIAG_STAGE_CONDENSE,
                max_tokens=CONDENSE_MAX_OUTPUT_TOKENS,
                batch=number,
                batches=total,
            )

        try:
            condensed = condense_task(task_description, chat)
        except TaskCondensationError as exc:
            raise TaskAnalysisError(str(exc)) from exc
        if condensed.condensed:
            self._log.info(
                "ورودیِ خیلی بزرگِ Step 1 فشرده شد",
                user_id=user_id,
                original_chars=condensed.original_chars,
                analysis_chars=len(condensed.text),
                source_parts=condensed.chunks,
                facts=condensed.facts,
                retried_chunks=condensed.retried_chunks,
            )
        return condensed.text

    def _analyze_single_call(
        self,
        llm: LLMClient,
        raw: str,
        task_description: str,
        developed_services: str,
        postman_summary: str = "",
    ) -> tuple[TaskAnalysisResult, Any]:
        """پاسخِ کاملِ مسیرِ یک‌فراخوانی را اعتبارسنجی می‌کند.

        خروجی: (نتیجه، environment_decisionsِ خامِ همان پاسخی که پذیرفته شد).

        اگر پاسخ JSONِ کامل باشد ولی هیچ تست‌کیسی نداشته باشد، «نتیجه‌ی خالی»
        پذیرفته نمی‌شود؛ به‌جای آن همان تولیدِ مرحله‌ای اجرا می‌شود که برای
        پاسخِ بریده استفاده می‌شد. اگر برنامه‌ی مرحله‌ی اول هم خالی یا نامعتبر
        باشد، خطای همان مرحله بالا می‌رود و هیچ لیستِ خالی‌ای برنمی‌گردد.
        """
        try:
            data = extract_json_object(raw)
        except JsonExtractionError as exc:
            raise TaskAnalysisError(str(exc)) from exc

        if _has_no_test_cases(data):
            attempt = _empty_attempt(STAGE_SINGLE_CALL, data, raw)
            self._log.warning(
                "پاسخِ یک‌فراخوانی هیچ تست‌کیسی نداشت — تولیدِ مرحله‌ای آغاز می‌شود",
                reason="empty_test_cases",
                test_cases=attempt.test_cases_state,
                response_id=attempt.response_id,
                clarifications=len(attempt.clarifications),
                batch_size=self._batch_size,
            )
            return self._generate_staged(
                llm,
                task_description,
                developed_services,
                _EMPTY_SINGLE_RESPONSE,
                single_call=attempt,
                postman_summary=postman_summary,
            )
        return validate_analysis(data), data.get("environment_decisions")

    def _direct_truncation_reason(self) -> str:
        """چرا پاسخِ یک‌مرحله‌ای کنار گذاشته شد — فقط اگر برنامه هم شکست بخورد دیده می‌شود."""
        if self._direct_max_tokens is None:
            cap = "the provider's own output limit"
        else:
            cap = f"the Direct Analysis output cap of {self._direct_max_tokens} tokens"
        return (
            f"The single-call (Direct Analysis) response reached {cap} "
            "(finish_reason='length'). It was discarded unread - nothing was repaired "
            "or guessed - and staged generation (test case plan, then detail batches) "
            "was used instead."
        )

    def _direct_gateway_timeout_reason(self) -> str:
        """Why the single large Direct call was abandoned — shown only if staging fails."""
        return (
            "The single-call (Direct Analysis) request hit an upstream HTTP 504 "
            "gateway timeout, both on the original attempt and on one retry with a "
            "smaller output cap. No response was read or repaired. Staged generation "
            "(test case plan, then detail batches) was used instead."
        )

    def _staged_after_direct_gateway_timeout(
        self,
        llm: LLMClient,
        task_description: str,
        developed_services: str,
        sources: Any,
        original_task: str,
        postman_summary: str,
        exc: Exception,
    ) -> TaskAnalysisResult:
        """A gateway timeout on the large Direct call must not end Step 1.

        Staged generation sends several smaller requests, so it can still succeed
        when the one large request timed out upstream. The original sources are
        still used for environment evidence; nothing is silently dropped.
        """
        self._log.warning(
            "Direct Analysis hit a gateway timeout — falling back to staged generation",
            **error_metadata(exc),
            batch_size=self._batch_size,
        )
        result, raw_decisions = self._generate_staged(
            llm,
            task_description,
            developed_services,
            self._direct_gateway_timeout_reason(),
            single_call=GenerationAttempt(
                stage=STAGE_SINGLE_CALL,
                test_cases_state="gateway timeout (HTTP 504; no response was read)",
                response_id="",
            ),
            postman_summary=postman_summary,
        )
        result.update(
            extract_environment_decisions(
                raw_decisions,
                sources if sources is not None else sources_from_text(original_task),
                [case["id"] for case in result["test_cases"]],
            )
        )
        self._log_result(result)
        return result

    def _limit_hint(self, sent_caps: list[int | None] | None = None) -> str:
        """کدام سقف واقعاً فرستاده شد —including a gateway-timeout retry.

        ``sent_caps`` همان چیزی است که ``_chat`` واقعاً فرستاده است (مثلاً
        ``[16384, 8192]`` وقتی درخواستِ اول 504 داد و retry با سقفِ نصفه انجام شد).
        نبودنش یعنی هنوز تلاشی ثبت نشده، پس رفتارِ قدیمی حفظ میشود.
        """
        caps = sent_caps or [self._max_tokens]
        if all(cap == caps[0] for cap in caps) and caps[0] is not None:
            return (
                f"Task Analysis used an output limit of {caps[0]} tokens per "
                "call (source: the staged-generation default unless the caller "
                "overrode it). Whether the configured model can actually produce "
                "that many tokens cannot be determined from the application."
            )
        if all(cap is None for cap in caps):
            return (
                "Task Analysis does not impose an output token limit: no max_tokens "
                "was sent with any of its requests, so the provider's own limits "
                "applied. The limit that was reached came from the provider, model, "
                "context window or gateway, not from this application. Reducing the "
                "size of the task or its attachments, or raising the provider-side "
                "limit, are the remaining options."
            )
        described = ", ".join(
            "the provider's own default" if cap is None else f"{cap} tokens" for cap in caps
        )
        return (
            f"In this Step 1 stage the output caps actually sent were: {described}. "
            "A smaller cap is used once when the first request hits an upstream "
            "HTTP 504 gateway timeout. If the response stopped early with no usable "
            "JSON, the provider spent its output budget without returning an answer; "
            "the application never repairs or guesses a partial response. The limit "
            "came from the provider, model, context window or gateway, not from an "
            "undocumented application setting."
        )

    def _chat(
        self,
        llm: LLMClient,
        system_prompt: str,
        user_message: str,
        *,
        stage: str,
        max_tokens: int | None,
        batch: int | None = None,
        batches: int | None = None,
        sent_caps: list[int | None] | None = None,
    ) -> str:
        """همه‌ی فراخوانی‌ها همان temperature و سقفِ توکن را می‌گیرند.

        عیب‌یابی (فقط فراداده): پیش از درخواست اندازه‌ی ورودی، پس از آن زمان و
        نتیجه و usage، و در خطا نوع/کدِ HTTP/request id ثبت می‌شود. خودِ فراخوانی،
        پاسخ و خطا دقیقاً هماناند — خطا بدونِ تغییر دوباره پرتاب میشود.
        ``sent_caps`` (اختیاری) هر سقفی که واقعاً فرستاده میشود را ثبت میکند تا
        پیامِ بریدگی بتواند دقیقاً بگوید کدام سقفها بکار رفتهاند.
        """
        # One gateway 504 gets a single retry with a smaller output cap;
        # every other error rethrows unchanged. The stage is added to final 504s.
        where: dict[str, object] = {"stage": stage, "max_tokens": max_tokens}
        if sent_caps is not None:
            sent_caps.append(max_tokens)
        if batch is not None:
            where.update(batch=batch, batches=batches)
        self._log.info(
            "درخواستِ LLMِ تحلیلِ تسک ارسال می‌شود",
            **where,
            **request_sizes(system_prompt, user_message),
        )
        started = time.perf_counter()
        try:
            with diagnostic_stage(stage_label(stage, batch, batches)):
                raw = llm.chat(
                    user_message=user_message,
                    system_prompt=system_prompt,
                    temperature=self._temperature,
                    max_tokens=max_tokens,
                    enable_thinking=TASK_ANALYSIS_ENABLE_THINKING,
                )
        except Exception as exc:
            if not _is_gateway_timeout(exc):
                raise
            # 504 is the upstream gateway giving up, not a malformed request.
            # Repeating the identical request would only spend another gateway
            # timeout, so retry once with a smaller output budget.
            retry_tokens = _smaller_max_tokens(max_tokens)
            if sent_caps is not None:
                sent_caps.append(retry_tokens)
            self._log.warning(
                "gateway timeout — retrying once with a smaller output limit",
                **where,
                retry_max_tokens=retry_tokens,
                **error_metadata(exc),
            )
            try:
                with diagnostic_stage(stage_label(stage, batch, batches)):
                    raw = llm.chat(
                        user_message=user_message,
                        system_prompt=system_prompt,
                        temperature=self._temperature,
                        max_tokens=retry_tokens,
                        enable_thinking=TASK_ANALYSIS_ENABLE_THINKING,
                    )
            except Exception as retry_exc:
                _annotate_gateway_timeout(retry_exc, stage_label(stage, batch, batches))
                self._log.error(
                    "Step 1 LLM retry also failed after gateway timeout",
                    **where,
                    retry_max_tokens=retry_tokens,
                    elapsed_s=round(time.perf_counter() - started, 3),
                    **error_metadata(retry_exc),
                )
                raise
            self._log.info(
                "LLM response received after gateway-timeout retry",
                **where,
                retry_max_tokens=retry_tokens,
                elapsed_s=round(time.perf_counter() - started, 3),
                **response_metadata(raw),
            )
            return raw
        self._log.info(
            "پاسخِ LLMِ تحلیلِ تسک دریافت شد",
            **where,
            elapsed_s=round(time.perf_counter() - started, 3),
            **response_metadata(raw),
        )
        return raw

    def _generate_staged(
        self,
        llm: LLMClient,
        task_description: str,
        developed_services: str,
        fallback_reason: str,
        single_call: GenerationAttempt | None = None,
        postman_summary: str = "",
    ) -> tuple[TaskAnalysisResult, Any]:
        """برنامه‌ی فشرده می‌سازد و جزئیات را دسته‌به‌دسته گسترش می‌دهد.

        ``single_call`` می‌گوید پاسخِ یک‌فراخوانی چرا کنار گذاشته شد — فقط برای
        پیامِ خطا اگر برنامه هم تست‌کیسی نداشته باشد. ``postman_summary`` فقط به
        پرامپتِ برنامه می‌رود؛ گسترشِ دسته‌ها از همان برنامه کار می‌کند.
        """
        plan = self._plan(
            llm,
            task_description,
            developed_services,
            fallback_reason,
            single_call,
            postman_summary=postman_summary,
        )
        details = self._expand_all(llm, task_description, plan["test_cases"])
        return _assemble_result(plan, details), plan.get("environment_decisions")

    def _plan(
        self,
        llm: LLMClient,
        task_description: str,
        developed_services: str,
        fallback_reason: str,
        single_call: GenerationAttempt | None = None,
        postman_summary: str = "",
    ) -> TaskAnalysisPlan:
        parts = split_condensed_task_for_plan(task_description)
        if len(parts) == 1:
            return self._plan_part_with_adaptive_split(
                llm,
                parts[0],
                developed_services,
                fallback_reason,
                single_call,
                postman_summary,
                facts_per_chunk=PLAN_FACTS_PER_CHUNK,
            )

        self._log.info(
            "تولیدِ مرحله‌ای: «برنامه» به قسمت‌های کوچک تقسیم شد",
            parts=len(parts),
            facts_per_part=PLAN_FACTS_PER_CHUNK,
            task_chars=len(task_description),
        )
        plans: list[TaskAnalysisPlan] = []
        queue: list[tuple[str, int | None]] = [(part, PLAN_FACTS_PER_CHUNK) for part in parts]
        index = 0
        while index < len(queue):
            part_text, facts_per_chunk = queue[index]
            try:
                plans.append(
                    self._plan_part(
                        llm,
                        part_text,
                        developed_services,
                        fallback_reason,
                        single_call if index == 0 else None,
                        postman_summary,
                        part=index + 1,
                        total=len(queue),
                    )
                )
                index += 1
            except Exception as exc:
                if not _is_gateway_timeout(exc):
                    raise
                subparts = self._split_plan_part_for_timeout(
                    part_text, facts_per_chunk=facts_per_chunk
                )
                if len(subparts) <= 1:
                    raise
                self._log.warning(
                    "gateway timeout on plan part — splitting adaptively",
                    part=index + 1,
                    total=len(queue),
                    facts_in_part=_plan_fact_count(part_text),
                    subparts=len(subparts),
                    previous_facts_per_chunk=facts_per_chunk,
                )
                queue[index : index + 1] = [
                    (subpart, max(PLAN_MIN_FACTS_PER_CHUNK, facts_per_chunk // 2))
                    for subpart in subparts
                ]
        return merge_plans(plans)

    def _split_plan_part_for_timeout(
        self, task_description: str, *, facts_per_chunk: int
    ) -> list[str]:
        """Split a timed-out plan part into smaller parts, if possible."""
        fact_count = _plan_fact_count(task_description)
        if fact_count <= PLAN_MIN_FACTS_PER_CHUNK:
            return [task_description]
        next_size = max(PLAN_MIN_FACTS_PER_CHUNK, facts_per_chunk // 2)
        # Ensure progress even when facts_per_chunk was already small.
        if next_size >= fact_count:
            next_size = max(PLAN_MIN_FACTS_PER_CHUNK, fact_count // 2)
        if next_size < PLAN_MIN_FACTS_PER_CHUNK:
            return [task_description]
        parts = split_condensed_task_for_plan(task_description, facts_per_chunk=next_size)
        return parts if len(parts) > 1 else [task_description]

    def _plan_part_with_adaptive_split(
        self,
        llm: LLMClient,
        task_description: str,
        developed_services: str,
        fallback_reason: str,
        single_call: GenerationAttempt | None = None,
        postman_summary: str = "",
        *,
        facts_per_chunk: int,
    ) -> TaskAnalysisPlan:
        """Plan a single (possibly unsplit) task, splitting adaptively on 504."""
        queue: list[tuple[str, int | None]] = [(task_description, facts_per_chunk)]
        plans: list[TaskAnalysisPlan] = []
        index = 0
        while index < len(queue):
            part_text, current_size = queue[index]
            try:
                plans.append(
                    self._plan_part(
                        llm,
                        part_text,
                        developed_services,
                        fallback_reason,
                        single_call if index == 0 and len(queue) == 1 else None,
                        postman_summary,
                        part=index + 1 if len(queue) > 1 else None,
                        total=len(queue) if len(queue) > 1 else None,
                    )
                )
                index += 1
            except Exception as exc:
                if not _is_gateway_timeout(exc):
                    raise
                subparts = self._split_plan_part_for_timeout(
                    part_text, facts_per_chunk=current_size or facts_per_chunk
                )
                if len(subparts) <= 1:
                    raise
                self._log.warning(
                    "gateway timeout on plan — splitting adaptively",
                    part=index + 1,
                    total=len(queue),
                    facts_in_part=_plan_fact_count(part_text),
                    subparts=len(subparts),
                    previous_facts_per_chunk=current_size,
                )
                queue[index : index + 1] = [
                    (subpart, max(PLAN_MIN_FACTS_PER_CHUNK, (current_size or facts_per_chunk) // 2))
                    for subpart in subparts
                ]
        return merge_plans(plans) if len(plans) > 1 else plans[0]

    def _plan_part(
        self,
        llm: LLMClient,
        task_description: str,
        developed_services: str,
        fallback_reason: str,
        single_call: GenerationAttempt | None = None,
        postman_summary: str = "",
        part: int | None = None,
        total: int | None = None,
    ) -> TaskAnalysisPlan:
        system_prompt, user_message = build_plan_prompt(
            self._plan_prompt_path, task_description, developed_services, postman_summary
        )
        sent_caps: list[int | None] = []
        raw = self._chat(
            llm,
            system_prompt,
            user_message,
            stage=DIAG_STAGE_PLAN,
            max_tokens=self._max_tokens,
            batch=part,
            batches=total,
            sent_caps=sent_caps,
        )

        truncated = truncation_message(raw)
        if truncated:
            self._log.error("برنامه‌ی تست‌کیس نیز بریده شد", finish_reason="length")
            raise TaskAnalysisError(
                f"{fallback_reason}\n\n"
                "A staged generation was attempted because the single-call "
                "response could not be used, but the compact test case plan also "
                "reached the output token limit. No partial test case list was "
                "used.\n\n"
                f"{self._limit_hint(sent_caps)}"
            )

        try:
            data = extract_json_object(raw)
        except JsonExtractionError as exc:
            raise TaskAnalysisError(str(exc)) from exc
        if not _has_no_test_cases(data):
            plan = validate_plan(data)
            plan["environment_decisions"] = data.get("environment_decisions")
            return plan

        # A plan part returned valid JSON but empty test_cases. Retry once with
        # an explicit corrective note; if still empty, fail closed with diagnostics.
        self._log.warning(
            "plan part returned empty test_cases — retrying once with corrective note",
            batch=part,
            batches=total,
            response_chars=len(raw or ""),
        )
        retry_raw = self._chat(
            llm,
            system_prompt,
            user_message
            + "\n\nCORRECTION: Your previous response returned an empty \"test_cases\" array. "
            "You MUST produce at least one test case covering the facts given in this part. "
            "Do not omit cases because attachments are summarized or unavailable in this part; "
            "use the facts present here, and list any ambiguity in \"clarifications\".",
            stage=DIAG_STAGE_PLAN,
            max_tokens=self._max_tokens,
            batch=part,
            batches=total,
            sent_caps=sent_caps,
        )
        retry_truncated = truncation_message(retry_raw)
        if retry_truncated:
            attempts = [
                a
                for a in (
                    single_call,
                    _empty_attempt(STAGE_PLAN, data, raw),
                    _empty_attempt(f"{STAGE_PLAN} retry", {}, retry_raw),
                )
                if a
            ]
            raise TaskAnalysisError(
                f"{fallback_reason}\n\n"
                "A staged plan part returned empty test_cases and the corrective "
                "retry reached the output token limit. No partial test case list was "
                "used.\n\n"
                f"{self._limit_hint(sent_caps)}"
                f"{no_test_cases_diagnostics(attempts)}"
            )
        try:
            retry_data = extract_json_object(retry_raw)
        except JsonExtractionError as exc:
            attempts = [a for a in (single_call, _empty_attempt(STAGE_PLAN, data, raw)) if a]
            raise TaskAnalysisError(f"{exc}{no_test_cases_diagnostics(attempts)}") from exc
        if not _has_no_test_cases(retry_data):
            plan = validate_plan(retry_data)
            plan["environment_decisions"] = retry_data.get("environment_decisions")
            return plan

        attempts = [
            a
            for a in (
                single_call,
                _empty_attempt(STAGE_PLAN, data, raw),
                _empty_attempt(f"{STAGE_PLAN} retry", retry_data, retry_raw),
            )
            if a
        ]
        try:
            return validate_plan(retry_data)
        except TaskAnalysisError as exc:
            self._log.error(
                "plan part returned empty test_cases after corrective retry",
                stages=[a.stage for a in attempts],
                test_cases=[a.test_cases_state for a in attempts],
                response_ids=[a.response_id for a in attempts],
                clarifications=[len(a.clarifications) for a in attempts],
            )
            raise TaskAnalysisError(f"{exc}{no_test_cases_diagnostics(attempts)}") from exc

    def _expand_all(
        self,
        llm: LLMClient,
        task_description: str,
        planned: list[PlannedTestCase],
    ) -> list[TestCaseDetails]:
        batches = _batches(planned, self._batch_size)
        self._log.info(
            "تولیدِ مرحله‌ای: گسترشِ برنامه در دسته‌ها",
            planned=len(planned),
            batches=len(batches),
            batch_size=self._batch_size,
        )

        details: list[TestCaseDetails] = []
        for number, batch in enumerate(batches, start=1):
            try:
                details.extend(
                    self._expand(llm, task_description, batch, number=number, total=len(batches))
                )
            except TaskAnalysisError as exc:
                if len(batches) == 1:
                    raise
                first = (number - 1) * self._batch_size + 1
                last = first + len(batch) - 1
                raise TaskAnalysisError(
                    f"{exc}\n\nExpanding the test case plan failed for planned "
                    f"test cases {first}-{last} of {len(planned)} (batch "
                    f"{number} of {len(batches)}, batch size "
                    f"{self._batch_size}). No partial result can be used."
                ) from exc
        return details

    def _expand(
        self,
        llm: LLMClient,
        task_description: str,
        batch: list[PlannedTestCase],
        *,
        number: int = 1,
        total: int = 1,
    ) -> list[TestCaseDetails]:
        system_prompt, user_message = build_details_prompt(
            self._details_prompt_path, task_description, batch
        )
        raw = self._chat(
            llm,
            system_prompt,
            user_message,
            stage=DIAG_STAGE_EXPAND,
            max_tokens=self._max_tokens,
            batch=number,
            batches=total,
        )

        # ترتیب مهم است: اول بریدگی، بعد JSON. پاسخِ بریده هرگز به‌عنوان
        # «JSON نامعتبر» گزارش نمی‌شود و هرگز ترمیم نمی‌گردد.
        truncated = truncation_message(raw)
        if truncated:
            self._log.error("پاسخِ گسترش بریده شد", finish_reason="length")
            raise TaskAnalysisError(f"{truncated}\n\n{self._limit_hint()}")

        try:
            data = extract_json_object(raw)
        except JsonExtractionError as exc:
            raise TaskAnalysisError(str(exc)) from exc
        return validate_details(data, batch)

    def _log_result(self, result: TaskAnalysisResult) -> None:
        counts = Counter(case["type"] for case in result["test_cases"])
        self._log.info(
            "تحلیل تسک کامل شد",
            total=len(result["test_cases"]),
            positive=counts.get("positive", 0),
            negative=counts.get("negative", 0),
            boundary=counts.get("boundary", 0),
            state_transition=counts.get("state_transition", 0),
            clarifications=len(result["clarifications"]),
        )
        if not counts.get("positive"):
            self._log.warning(
                "هیچ تست‌کیسِ مثبتی تولید نشد — خروجی برای بازبینی انسانی است",
                total=len(result["test_cases"]),
            )
