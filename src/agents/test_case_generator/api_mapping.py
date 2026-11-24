"""
api_mapping.py — نگاشتِ تست‌کیس‌های قدم اول به عملیات‌های واقعیِ API

جریانِ قدم دوم:

    تست‌کیس‌ها (قدم ۱) + سرویس‌های کشف‌شده (api_discovery)
        → LLM فقط برای «معنای کسب‌وکاری» و «انتخابِ عملیات»
        → اعتبارسنجیِ سخت‌گیرانه در برابر عملیات‌های واقعی
        → نتیجه‌ی ساختاریافته‌ی قدم دوم برای بازبینیِ انسانی

قاعده‌ی اصلی: LLM هیچ اطلاعاتِ Swagger ای نمی‌سازد. هر نگاشتی که به عملیاتی
اشاره کند که در سند وجود ندارد خطا است — نه یک نگاشتِ کم‌اعتماد. اگر نگاشت
قابلِ تعیین نباشد، `api` باید null بماند و ابهام برای انسان گزارش شود.

این ماژول هیچ‌چیز را اجرا نمی‌کند: نه API ای صدا زده می‌شود، نه Postman ساخته
می‌شود و نه متغیرِ زمانِ اجرا استخراج می‌شود.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from typing_extensions import NotRequired, TypedDict

from src.agents.test_case_generator.api_discovery import (
    DiscoveredApi,
    DiscoveredService,
    SwaggerLoadError,
    discover_services,
    operation_ids,
    operation_index,
    operation_key,
)
from src.agents.test_case_generator.api_relevance import (
    RelevanceSelection,
    select_candidates,
)
from src.agents.test_case_generator.host_selection import HOST_RESOLVED, resolve_hosts
from src.agents.test_case_generator.json_output import (
    JsonExtractionError,
    extract_json_object,
)
from src.agents.test_case_generator.postman_evidence import (
    PostmanEvidence,
    render_postman_evidence,
)
from src.agents.test_case_generator.postman_matching import match_postman_to_swagger
from src.agents.test_case_generator.swagger_snapshots import load_snapshots
from src.config import LLM_MAX_OUTPUT_TOKENS
from src.debug import DebugConfig
from src.llm_client import LLMClient, truncation_message

_PROMPT_PATH = Path(__file__).parent / "prompts" / "step2_api_mapping.md"

# مقادیرِ مجازِ اطمینانِ نگاشت
_VALID_CONFIDENCE = ("high", "medium", "low")

# متدهای HTTP ای که یک نگاشت مجاز است به آن‌ها اشاره کند
_VALID_METHODS = ("GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS", "TRACE")

# حداکثر تعداد تست‌کیس در هر فراخوانیِ LLM.
#
# چرا لازم است: پاسخِ این قدم برای هر تست‌کیس یک نگاشت دارد، پس حجمِ خروجی با
# تعدادِ تست‌کیس‌ها خطی رشد می‌کند و یک درخواستِ بزرگ در هر سقفِ توکنی دیر یا
# زود می‌شکند (بریده‌شدگی با سقفِ ۴۰۹۶ مشاهده شده است؛ بالا بردنِ سقف فقط
# آستانه را جابه‌جا می‌کند، چون رشد خروجی خطی است). تقسیم به دسته حجمِ هر
# پاسخ را مستقل از تعدادِ کلِ تست‌کیس‌ها محدود می‌کند.
#
# چرا ۱۰: هر نگاشت (شناسه + متد/مسیر/operation_id + اطمینان + دلیل + ابهام)
# حدودِ ۱۵۰–۲۵۰ توکن است؛ ۱۰ نگاشت ≈ ۱٬۵۰۰–۲٬۵۰۰ توکن، یعنی کمتر از یک‌سومِ
# بودجه‌ی پیش‌فرضِ ۸٬۱۹۲. بقیه‌ی بودجه برای مقدمه‌ی احتمالی و بلوکِ
# clarifications می‌ماند. مقدار با batch_size در سازنده قابلِ تغییر است
# (مثلاً وقتی max_tokens را پایین‌تر می‌آورید).
DEFAULT_MAPPING_BATCH_SIZE = 10

# reasoning خاموش: بودجه‌ی خروجی برای JSON نگاشت محفوظ می‌ماند. الگوی Step 1/3.
API_MAPPING_ENABLE_THINKING = False

# سقف مرحله‌ای: اگر پاسخ با بودجه‌ی پیش‌فرض بریده شد، یک بار با سقف بزرگ‌تر
# تلاش می‌شود؛ اگر باز هم بریده شد و batch قابل تقسیم است، split می‌شود.
API_MAPPING_STAGED_MAX_OUTPUT_TOKENS = 16_384

# تعدادِ تلاش‌های اضافی وقتی پاسخ، JSONِ معتبر نیست (نه وقتی بریده شده است).
#
# چرا لازم است: در یک اجرای واقعی مدل در وسطِ یک مقدارِ رشته‌ای، نقل‌قول را
# باز نکرد (`"reason": The toggleWebService operation on`) و پاسخ با
# finish_reason="stop" برگشت. این خطای شکل‌دهی نیست که با ترمیمِ متن درست شود؛
# یک درخواستِ تازه با یادآوریِ قراردادِ JSON امن‌ترین راه است. بریدگی عمداً
# دوباره تلاش نمی‌شود: همان درخواست دوباره هم بریده می‌شود و فقط توکن هدر
# می‌دهد. پاسخِ نامعتبر هرگز ترمیم، حدس یا به‌عنوان نتیجه پذیرفته نمی‌شود.
MALFORMED_JSON_RETRIES = 1

# یادآوریِ کوتاه که فقط به تلاشِ دوم اضافه می‌شود؛ تست‌کیس‌ها و نامزدها عوض
# نمی‌شوند تا دامنه‌ی نگاشت دقیقاً همان دامنه‌ی تلاشِ اول بماند.
_MALFORMED_JSON_RETRY_SUFFIX = (
    "CORRECTION REQUIRED:\n"
    "Your previous response was not valid JSON. Return the mapping again as "
    "exactly one JSON object and nothing else.\n"
    "Every string value MUST be enclosed in double quotes — including "
    '"reason" and "clarification". Never start a value with a bare word.\n'
    "Keep every test_case_id unchanged and return a mapping for every test case."
)

# بخشِ INPUT در فایلِ پرامپت
_INPUT_SECTION_RE = re.compile(
    r"^={3,}[ \t]*\nINPUT[ \t]*\n={3,}[ \t]*\n", re.MULTILINE
)

# جای‌نگهدارهای فایلِ پرامپتِ قدم دوم
_PLACEHOLDER_RE = re.compile(r"\{\{\s*(test_cases|discovered_apis)\s*\}\}")

_PROMPT_PLACEHOLDERS = ("test_cases", "discovered_apis")

# جای‌نگهدارِ اختیاریِ شاهدِ Postman (postman_evidence.render_postman_evidence).
# الزامی نیست؛ بدونِ شاهد، خطش حذف می‌شود تا پیامِ کاربر همان پیامِ قبلی بماند.
_POSTMAN_PLACEHOLDER = "{{postman_evidence}}"
_RENDER_RE = re.compile(r"\{\{\s*(test_cases|discovered_apis|postman_evidence)\s*\}\}")


class ApiMappingError(RuntimeError):
    """ورودیِ نامعتبر قدم دوم یا نگاشتی که با قرارداد نمی‌خواند."""


class MappedApi(TypedDict):
    """اشاره به یک عملیاتِ کشف‌شده."""

    method: str
    path: str
    operation_id: str


class ApiMapping(TypedDict):
    """نگاشتِ یک تست‌کیس به یک عملیات — یا null وقتی نگاشت قابلِ تعیین نیست."""

    test_case_id: str
    api: MappedApi | None
    confidence: str
    reason: str
    clarification: str


class Step2Result(TypedDict):
    services: list[dict[str, Any]]
    mappings: list[ApiMapping]
    clarifications: list[str]
    # انتخابِ قطعیِ میزبانِ هر تست‌کیس (host_selection.resolve_hosts) — قدم‌های
    # ۴ و ۵ فقط همین را می‌خوانند و محیط را دوباره تعیین نمی‌کنند.
    host_resolution: NotRequired[dict[str, Any]]
    # شاهدِ ساختاریافته‌ی Postman (postman_evidence.PostmanEvidence.to_dict) — فقط
    # وقتی Collectionی پیوست شده باشد. کمکی است، نه Swagger؛ هیچ قدمی به آن وابسته نیست.
    postman_evidence: NotRequired[dict[str, Any]]


class CompactMapping(TypedDict):
    """نگاشتِ فشرده‌ی یک تست‌کیس — همان قراردادِ قدم دوم بدونِ کاتالوگ.

    ``operation`` تعریفِ کاملِ همان عملیاتی است که این نگاشت به آن اشاره
    می‌کند (و ``None`` وقتی نگاشت حل نشده). فقط عملیات‌هایی که نگاشتی به آن‌ها
    اشاره دارد اینجا می‌آیند — پس حجمِ این ساختار با تعدادِ تست‌کیس‌ها محدود
    می‌شود، نه با اندازه‌ی کاتالوگ.
    """

    test_case_id: str
    service: str
    method: str
    path: str
    operation_id: str
    confidence: str
    reason: str
    clarification: str
    operation: dict[str, Any] | None


class Step3Contract(TypedDict):
    """ورودیِ قدم سوم: نگاشت‌های فشرده — بدونِ کاتالوگِ Swagger."""

    mappings: list[CompactMapping]
    clarifications: list[str]


# ── ساختِ prompt ─────────────────────────────────────────────────────────────

def split_prompt(text: str) -> tuple[str, str]:
    """فایلِ پرامپتِ قدم دوم را به (system prompt، قالبِ پیامِ کاربر) تقسیم می‌کند.

    پرتاب می‌کند:
        ApiMappingError : بخشِ INPUT نباشد یا جای‌نگهدارها کامل نباشند
    """
    matches = list(_INPUT_SECTION_RE.finditer(text))
    if not matches:
        raise ApiMappingError(
            "Prompt file has no INPUT section — expected a line 'INPUT' between "
            "two '====' separators."
        )

    match = matches[-1]
    system_prompt = text[: match.start()].strip()
    user_template = text[match.end() :].strip()
    if not system_prompt or not user_template:
        raise ApiMappingError(
            "Prompt file has an empty system prompt or an empty INPUT section."
        )

    found = set(_PLACEHOLDER_RE.findall(user_template))
    missing = set(_PROMPT_PLACEHOLDERS) - found
    if missing:
        raise ApiMappingError(
            "Prompt INPUT section is missing placeholder(s): "
            + ", ".join(sorted(f"{{{{{name}}}}}" for name in missing))
        )
    return system_prompt, user_template


def _with_postman_slot(template: str, evidence: str) -> str:
    """بدونِ شاهد خطِ جای‌نگهدار حذف می‌شود؛ قالبِ بی‌جای‌نگهدار شاهد را در انتها می‌گیرد."""
    if not evidence:
        return template.replace(_POSTMAN_PLACEHOLDER + "\n\n", "").replace(
            _POSTMAN_PLACEHOLDER, ""
        )
    if _POSTMAN_PLACEHOLDER not in template:
        return template.rstrip() + "\n\n" + _POSTMAN_PLACEHOLDER
    return template


def render_prompt(
    template: str,
    test_cases: list[dict],
    services: list[DiscoveredService],
    postman_evidence: str = "",
) -> str:
    """قالب را با تست‌کیس‌ها و فهرستِ عملیات‌های کشف‌شده پر می‌کند.

    جای‌گذاری در یک پاس است؛ پس «{{...}}»ِ داخلِ تست‌کیس‌ها یا شاهدِ Postman
    (مثلاً «{{base_url}}») هرگز به‌عنوانِ جای‌نگهدار تفسیر نمی‌شود.
    """
    evidence = (postman_evidence or "").strip()
    values = {
        "test_cases": json.dumps(test_cases, ensure_ascii=False, indent=2),
        "discovered_apis": json.dumps(
            [_service_for_prompt(service) for service in services],
            ensure_ascii=False,
            indent=2,
        ),
        "postman_evidence": evidence,
    }
    return _RENDER_RE.sub(lambda m: values[m.group(1)], _with_postman_slot(template, evidence))


def build_prompt(
    prompt_path: Path | str,
    test_cases: list[dict],
    services: list[DiscoveredService],
    postman_evidence: str = "",
) -> tuple[str, str]:
    """(system prompt، پیامِ کاربرِ ساخته‌شده) را از فایلِ پرامپت برمی‌گرداند."""
    text = Path(prompt_path).read_text(encoding="utf-8")
    system_prompt, template = split_prompt(text)
    return system_prompt, render_prompt(template, test_cases, services, postman_evidence)


def _service_for_prompt(service: DiscoveredService) -> dict[str, Any]:
    """نمای فشرده‌ی یک سرویس برای پرامپت.

    LLM فقط به method/path/operationId/summary نیاز دارد تا معنا را تطبیق دهد؛
    پارامترها و بدنه‌های کامل به پرامپت فرستاده نمی‌شوند.
    """
    return {
        "name": service.name,
        "base_url": service.base_url,
        "operations": [
            {
                "method": api.method,
                "path": api.path,
                "operation_id": api.operation_id,
                "summary": api.summary,
            }
            for api in service.apis
        ],
    }


# ── کمکی‌های اعتبارسنجی ──────────────────────────────────────────────────────

def _clean(value: object) -> str:
    """رشته را trim می‌کند؛ هر چیزِ دیگری رشته‌ی خالی می‌شود."""
    return value.strip() if isinstance(value, str) else ""


def _string_list(value: object, where: str, errors: list[str]) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        errors.append(f"{where}: must be an array of strings.")
        return []
    items: list[str] = []
    for index, item in enumerate(value):
        if isinstance(item, str):
            text = item.strip()
        elif isinstance(item, dict):
            text = ""
            for key in (
                "clarification",
                "question",
                "text",
                "message",
                "reason",
                "issue",
                "description",
                "detail",
            ):
                candidate = item.get(key)
                if isinstance(candidate, str) and candidate.strip():
                    text = candidate.strip()
                    break
            if not text:
                text = json.dumps(item, ensure_ascii=False, separators=(",", ":"))
        elif isinstance(item, (int, float, bool)):
            text = str(item)
        else:
            errors.append(f"{where}[{index}]: must be a string.")
            continue
        if text:
            items.append(text)
    return items


def _resolve_operation(
    reference: object,
    index: dict[tuple[str, str], DiscoveredApi],
    by_operation_id: dict[str, list[DiscoveredApi]],
) -> DiscoveredApi | None:
    """اشاره‌ی LLM را به یک عملیاتِ واقعیِ کشف‌شده resolve می‌کند.

    اول با (متد، مسیر) و در صورتِ نبود با operationId تطبیق داده می‌شود. اگر
    عملیات پیدا نشود یا متد با عملیاتِ پیدا‌شده نخواند، None برمی‌گردد تا
    نگاشتِ ساختگی هرگز پذیرفته نشود.
    """
    if not isinstance(reference, dict):
        return None

    method = _clean(reference.get("method")).upper()
    path = _clean(reference.get("path"))
    operation_id = _clean(reference.get("operation_id"))

    matched: DiscoveredApi | None = None
    if method and path:
        matched = index.get(operation_key(method, path))

    if matched is None and operation_id:
        candidates = by_operation_id.get(operation_id, [])
        matched = candidates[0] if len(candidates) == 1 else None

    if matched is None:
        return None
    if method and matched.method.upper() != method:
        return None
    return matched


# ── اعتبارسنجیِ خروجیِ LLM ───────────────────────────────────────────────────

def validate_mapping_payload(
    data: dict,
    *,
    test_cases: list[dict],
    services: list[DiscoveredService],
) -> tuple[list[ApiMapping], list[str]]:
    """خروجیِ JSON مدل را اعتبارسنجی و نرمال می‌کند.

    همه‌ی خطاها یک‌جا جمع و در یک پیام گزارش می‌شوند. نگاشت باید:

      - برای هر تست‌کیس دقیقاً یک ورودی داشته باشد
      - به تست‌کیسی اشاره نکند که وجود ندارد
      - در صورتِ اشاره به API، همان عملیاتِ کشف‌شده را نام ببرد

    پرتاب می‌کند:
        ApiMappingError : خروجی با قرارداد نخواند
    """
    errors: list[str] = []
    if not isinstance(data, dict):
        raise ApiMappingError("LLM output for Step 2 is not a JSON object.")

    clarifications = _string_list(data.get("clarifications"), "clarifications", errors)

    index = operation_index(services)
    by_operation_id = operation_ids(services)

    known_ids = [str(case.get("id", "")) for case in test_cases]
    mappings: list[ApiMapping] = []
    seen: set[str] = set()

    raw_mappings = data.get("mappings")
    if not isinstance(raw_mappings, list) or not raw_mappings:
        errors.append("'mappings' must be a non-empty array.")
        raw_mappings = []

    for position, raw in enumerate(raw_mappings):
        where = f"mappings[{position}]"
        if not isinstance(raw, dict):
            errors.append(f"{where}: expected an object.")
            continue

        case_id = _clean(raw.get("test_case_id"))
        if not case_id:
            errors.append(f"{where}: 'test_case_id' is missing or empty.")
        elif case_id not in known_ids:
            errors.append(f"{where}: unknown test_case_id {case_id!r}.")
        elif case_id in seen:
            errors.append(f"{where}: duplicate mapping for {case_id!r}.")
        if case_id:
            seen.add(case_id)

        confidence = _clean(raw.get("confidence")).lower()
        if confidence not in _VALID_CONFIDENCE:
            errors.append(
                f"{where}: 'confidence' must be one of {_VALID_CONFIDENCE}, "
                f"got {raw.get('confidence')!r}."
            )

        reason = _clean(raw.get("reason"))
        if not reason:
            errors.append(f"{where}: 'reason' is missing or empty.")

        raw_api = raw.get("api")
        api: MappedApi | None = None
        if raw_api is not None:
            resolved = _resolve_operation(raw_api, index, by_operation_id)
            if resolved is None:
                errors.append(
                    f"{where}: 'api' does not match any operation discovered from "
                    f"Swagger: {raw_api!r}."
                )
            else:
                api = MappedApi(
                    method=resolved.method.upper(),
                    path=resolved.path,
                    operation_id=resolved.operation_id,
                )

        mappings.append(
            ApiMapping(
                test_case_id=case_id,
                api=api,
                confidence=confidence if confidence in _VALID_CONFIDENCE else "low",
                reason=reason,
                clarification=_clean(raw.get("clarification")),
            )
        )

    if not errors:
        unmapped = [case_id for case_id in known_ids if case_id not in seen]
        if unmapped:
            errors.append(
                "no mapping was returned for test case(s): " + ", ".join(unmapped)
            )

    if errors:
        raise ApiMappingError(
            "LLM output does not match the required Step 2 mapping format:\n  - "
            + "\n  - ".join(errors)
        )

    order = {case_id: position for position, case_id in enumerate(known_ids)}
    mappings.sort(key=lambda mapping: order.get(mapping["test_case_id"], 0))
    return mappings, clarifications


# ── استخراجِ ورودیِ قدم اول ──────────────────────────────────────────────────

def extract_test_cases(step1_result: Any) -> list[dict]:
    """تست‌کیس‌ها را از نتیجه‌ی قدم اول بیرون می‌کشد.

    هم نتیجه‌ی کاملِ قدم اول و هم یک لیستِ خامِ تست‌کیس پذیرفته می‌شود.

    پرتاب می‌کند:
        ApiMappingError : ساختار نامعتبر باشد یا هیچ تست‌کیسی نداشته باشد
    """
    if isinstance(step1_result, list):
        cases: object = step1_result
    elif isinstance(step1_result, dict):
        cases = step1_result.get("test_cases")
    else:
        raise ApiMappingError("Step 1 result must be a JSON object or an array.")

    if not isinstance(cases, list) or not cases:
        raise ApiMappingError("Step 1 result does not contain any test case.")

    test_cases: list[dict] = []
    seen: set[str] = set()
    for index, case in enumerate(cases):
        if not isinstance(case, dict):
            raise ApiMappingError(f"test_cases[{index}] is not an object.")
        case_id = str(case.get("id") or "").strip()
        if not case_id:
            raise ApiMappingError(f"test_cases[{index}] has no 'id'.")
        if case_id in seen:
            raise ApiMappingError(f"duplicate test case id {case_id!r}.")
        seen.add(case_id)
        test_cases.append(case)
    return test_cases


def build_result(
    services: list[DiscoveredService],
    mappings: list[ApiMapping],
    clarifications: list[str],
) -> Step2Result:
    """نتیجه‌ی نهاییِ ساختاریافته‌ی قدم دوم را می‌سازد."""
    return Step2Result(
        services=[service.to_dict() for service in services],
        mappings=mappings,
        clarifications=clarifications,
    )


# ── قراردادِ فشرده‌ی قدم ۲ → قدم ۳ ──────────────────────────────────────────

def _catalog_index(
    step2_result: dict,
) -> dict[tuple[str, str], tuple[str, dict[str, Any]]]:
    """(متد، مسیرِ نرمال‌شده) → (نامِ سرویس، تعریفِ کاملِ عملیات)."""
    index: dict[tuple[str, str], tuple[str, dict[str, Any]]] = {}
    for service in step2_result.get("services") or []:
        if not isinstance(service, dict):
            continue
        name = _clean(service.get("name"))
        for api in service.get("apis") or []:
            if not isinstance(api, dict):
                continue
            key = operation_key(_clean(api.get("method")), _clean(api.get("path")))
            index.setdefault(key, (name, api))
    return index


def compact_step2_result(step2_result: Any) -> Step3Contract:
    """نتیجه‌ی قدم دوم را به قراردادِ فشرده‌ی قدم سوم تبدیل می‌کند.

    کاتالوگِ کاملِ کشف‌شده اینجا **حذف** می‌شود: فقط نگاشت‌ها می‌مانند، و از
    کاتالوگ تنها تعریفِ همان عملیات‌هایی که نگاشتی به آن‌ها اشاره کرده باقی
    می‌ماند. این همان چیزی است که جلوی بزرگ‌شدنِ پرامپتِ قدم سوم (و خطای
    «Request Entity Too Large») را می‌گیرد.

    نگاشتِ حل‌نشده حل‌نشده می‌ماند: هیچ API ای حدس زده نمی‌شود.

    پرتاب می‌کند:
        ApiMappingError : ورودی یک شیءِ JSON نباشد
    """
    if not isinstance(step2_result, dict):
        raise ApiMappingError("Step 2 result must be a JSON object.")

    index = _catalog_index(step2_result)
    mappings: list[CompactMapping] = []

    for raw in step2_result.get("mappings") or []:
        if not isinstance(raw, dict):
            continue

        api = raw.get("api") if isinstance(raw.get("api"), dict) else None
        method = path = operation_id = ""
        service_name = ""
        operation: dict[str, Any] | None = None

        if api is not None:
            method = _clean(api.get("method")).upper()
            path = _clean(api.get("path"))
            operation_id = _clean(api.get("operation_id"))
            found = index.get(operation_key(method, path))
            if found is not None:
                service_name, operation = found

        mappings.append(
            CompactMapping(
                test_case_id=_clean(raw.get("test_case_id")),
                service=service_name,
                method=method,
                path=path,
                operation_id=operation_id,
                confidence=_clean(raw.get("confidence")),
                reason=_clean(raw.get("reason")),
                clarification=_clean(raw.get("clarification")),
                operation=operation,
            )
        )

    clarifications = [
        item.strip()
        for item in step2_result.get("clarifications") or []
        if isinstance(item, str) and item.strip()
    ]

    return Step3Contract(mappings=mappings, clarifications=clarifications)


# ── عاملِ نگاشت ──────────────────────────────────────────────────────────────

def _case_id(test_case: dict) -> str:
    """شناسه‌ی تست‌کیس با همان قاعده‌ای که اعتبارسنجی به‌کار می‌برد."""
    return _clean(test_case.get("id"))


def _cases_with_ids(test_cases: list[dict], case_ids: list[str]) -> list[dict]:
    """تست‌کیس‌های مشخص‌شده، به ترتیبِ اصلی — برای تلاشِ دومِ محدود."""
    wanted = set(case_ids)
    return [case for case in test_cases if _case_id(case) in wanted]


def _batches(test_cases: list[dict], size: int) -> list[list[dict]]:
    """تست‌کیس‌ها را به دسته‌های پیوسته و بدونِ هم‌پوشانی می‌شکند.

    ترتیبِ دسته‌ها و درونِ هر دسته همان ترتیبِ ورودی است؛ پس چسباندنِ
    نگاشت‌ها به همان ترتیب، دقیقاً ترتیبِ اصلی را می‌دهد.
    """
    return [test_cases[start : start + size] for start in range(0, len(test_cases), size)]


def _malformed_json_message(
    exc: JsonExtractionError,
    raw: object,
    attempts: int,
) -> str:
    """خطای JSON را با علتِ درست و تعدادِ تلاش‌ها گزارش می‌کند.

    بریدگی قبلاً جداگانه بررسی شده است؛ پس رسیدن به این‌جا یعنی پاسخ از نظرِ
    ارائه‌دهنده «بریده» نبوده. ذکرِ صریحِ finish_reason جلوی این اشتباه را
    می‌گیرد که یک خطای شکل‌دهی دوباره به سقفِ توکن نسبت داده شود.
    """
    finish_reason = getattr(raw, "finish_reason", "") or "not reported"
    return (
        f"{exc}\n\n"
        "The response was not truncated — the provider did not report "
        f"finish_reason='length' (finish_reason={finish_reason!r}). This is "
        "malformed model output, not an output-token-limit failure. "
        f"{attempts} attempt(s) were made; the last response was also not valid "
        "JSON. No mapping from it was used."
    )


def _merge_mappings(
    mappings: list[ApiMapping],
    retried: list[ApiMapping],
    test_cases: list[dict],
) -> list[ApiMapping]:
    """نگاشت‌های تلاشِ دوم را جای نگاشت‌های قبلی می‌گذارد، به ترتیبِ اصلی."""
    by_id = {mapping["test_case_id"]: mapping for mapping in mappings}
    for mapping in retried:
        by_id[mapping["test_case_id"]] = mapping
    return [by_id[_case_id(case)] for case in test_cases if _case_id(case) in by_id]


class ApiMappingAgent:
    """تست‌کیس‌ها را به عملیات‌های کشف‌شده نگاشت می‌کند.

    تنها وظیفه‌ی LLM اینجا «فهمِ معنا و انتخابِ عملیات» است؛ ساختارِ Swagger از
    قبل به‌صورتِ قطعی استخراج شده و مدل اجازه‌ی افزودن به آن را ندارد.

    حجمِ پرامپت با یک فیلترِ قطعیِ ارتباط کم می‌شود (api_relevance)، ولی
    اعتبارسنجی و مسیرِ «حل‌نشده» همیشه در برابرِ کاتالوگِ کاملِ کشف‌شده‌اند.
    """

    name = "api_mapping"

    def __init__(
        self,
        debug_config: DebugConfig | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        prompt_path: Path | str | None = None,
        batch_size: int | None = None,
    ) -> None:
        self._log = (debug_config or DebugConfig.off()).get_logger(self.name)
        self._prompt_path = Path(prompt_path) if prompt_path else _PROMPT_PATH
        self._temperature = temperature
        self._explicit_max_tokens = max_tokens
        # None یعنی «مقدارِ مشترکِ پروژه»؛ عددِ صریح همیشه برنده است.
        self._max_tokens = LLM_MAX_OUTPUT_TOKENS if max_tokens is None else max_tokens
        self._enable_thinking = API_MAPPING_ENABLE_THINKING
        # هر فراخوانی حداکثر این تعداد تست‌کیس می‌گیرد؛ پاسخِ هر دسته مستقل از
        # تعدادِ کلِ تست‌کیس‌ها زیرِ سقفِ توکن می‌ماند.
        self._batch_size = DEFAULT_MAPPING_BATCH_SIZE if batch_size is None else batch_size
        if self._batch_size < 1:
            raise ValueError("batch_size must be at least 1.")

    def map_test_cases(
        self,
        test_cases: list[dict],
        services: list[DiscoveredService],
        user_id: str,
        postman_evidence: str = "",
    ) -> tuple[list[ApiMapping], list[str]]:
        """(نگاشت‌ها، ابهام‌های گزارش‌شده) را برمی‌گرداند.

        ``postman_evidence`` بلوکِ آماده‌ی postman_evidence.render_postman_evidence
        است؛ در همه‌ی فراخوانی‌ها (هر دسته و تلاشِ دوم) همان یک بلوک می‌رود و ""
        یعنی پیامِ قبلی، بدونِ تغییر.

        نگاشت در برابرِ نامزدهای مرتبط انجام می‌شود تا پرامپت کوچک بماند، ولی:

          * اعتبارسنجی همیشه در برابرِ کاتالوگِ کاملِ کشف‌شده است؛
          * اگر فیلتر چیزی کم نکرده باشد، هیچ مسیرِ دومی وجود ندارد؛
          * اگر چیزی کم کرده باشد و چند تست‌کیس با نامزدها قطعی نشده باشند،
            فقط همان‌ها یک بار دیگر در برابرِ کاتالوگِ کامل بررسی می‌شوند.

        تست‌کیس‌ها به دسته‌های کوچک (``batch_size``) شکسته می‌شوند تا حجمِ
        پاسخِ هر فراخوانی با تعدادِ کلِ تست‌کیس‌ها رشد نکند و از سقفِ توکنِ
        خروجی رد نشود. نگاشت‌ها به ترتیبِ اصلی و بدونِ تکرار چسبانده می‌شوند؛
        هیچ تست‌کیسی حذف نمی‌شود، چون اعتبارسنجیِ هر دسته حضورِ همه‌ی اعضای
        همان دسته را الزام می‌کند.

        پس فیلتر هیچ تست‌کیسی را بی‌صدا رها نمی‌کند — بدترین حالتش یک فراخوانیِ
        دومیِ LLM برای همان تست‌کیس‌های حل‌نشده است.

        اگر پاسخ از نظرِ ارائه‌دهنده بریده نباشد ولی JSONِ معتبر هم نباشد،
        همان دسته یک بارِ محدود (``MALFORMED_JSON_RETRIES``) با یادآوریِ
        قراردادِ JSON دوباره درخواست می‌شود؛ اگر تلاشِ دوم هم نامعتبر باشد،
        کلِ عملیات با خطای صریح شکست می‌خورد.
        """
        # ورودیِ خالی نباید «نتیجه‌ی خالیِ موفق» بدهد؛ در مسیرِ عادی
        # extract_test_cases این را از قبل رد می‌کند و این بررسی همان قرارداد
        # را برای فراخوانیِ مستقیم هم نگه می‌دارد.
        if not test_cases:
            raise ApiMappingError("No test case was provided for API mapping.")

        selection = select_candidates(test_cases, services)
        self._log.info(
            "فیلترِ قطعیِ ارتباطِ API",
            total_operations=selection.total_apis,
            candidate_operations=selection.candidate_apis,
            filtered=selection.filtered,
        )

        batches = _batches(test_cases, self._batch_size)
        self._log.info(
            "نگاشت در دسته‌های محدود",
            test_cases=len(test_cases),
            batches=len(batches),
            batch_size=self._batch_size,
        )

        mappings: list[ApiMapping] = []
        clarifications: list[str] = []

        for number, batch in enumerate(batches, start=1):
            try:
                batch_mappings, batch_clarifications = self._map_batch(
                    batch, selection, services, user_id, postman_evidence
                )
            except ApiMappingError as exc:
                if len(batches) == 1:
                    raise
                first = (number - 1) * self._batch_size + 1
                last = first + len(batch) - 1
                raise ApiMappingError(
                    f"{exc}\n\nMapping failed for test cases {first}-{last} of "
                    f"{len(test_cases)} (batch {number} of {len(batches)}, "
                    f"batch size {self._batch_size})."
                ) from exc

            mappings.extend(batch_mappings)
            clarifications.extend(batch_clarifications)

        # چسباندنِ دسته‌ها باید دقیقاً ترتیبِ ورودی را بدهد. این بررسی یک
        # تورِ ایمنی است: هرگونه گم‌شدن/تکرار/جابه‌جایی پیش از بازگشت دیده شود.
        expected = [_case_id(case) for case in test_cases]
        actual = [mapping["test_case_id"] for mapping in mappings]
        if actual != expected:
            raise ApiMappingError(
                "Internal error: batched mapping returned "
                f"{len(actual)} mapping(s) for {len(expected)} test case(s), or "
                "changed their order. No partial result can be used."
            )
        return mappings, clarifications

    def _map_batch(
        self,
        test_cases: list[dict],
        selection: RelevanceSelection,
        services: list[DiscoveredService],
        user_id: str,
        postman_evidence: str = "",
    ) -> tuple[list[ApiMapping], list[str]]:
        """یک دسته را نگاشت می‌کند، با همان قاعده‌ی تلاشِ دومِ محدود."""
        try:
            mappings, clarifications = self._map_once(
                test_cases, selection.services, services, user_id, postman_evidence
            )

            unresolved = [m["test_case_id"] for m in mappings if m["api"] is None]
            if not selection.filtered or not unresolved:
                return mappings, clarifications

            self._log.info(
                "بررسیِ دوباره‌ی تست‌کیس‌های حل‌نشده در برابرِ کاتالوگِ کامل",
                test_cases=unresolved,
            )
            retry_mappings, retry_clarifications = self._map_once(
                _cases_with_ids(test_cases, unresolved), services, services, user_id, postman_evidence
            )
            return (
                _merge_mappings(mappings, retry_mappings, test_cases),
                list(clarifications) + list(retry_clarifications),
            )
        except ApiMappingError as exc:
            msg = str(exc).lower()
            is_token_limit = (
                "output token limit" in msg
                or "reached an output limit" in msg
            )
            if not is_token_limit or len(test_cases) <= 1:
                raise

        mid = max(1, len(test_cases) // 2)
        left, right = test_cases[:mid], test_cases[mid:]
        self._log.warning(
            "نگاشت batch به‌خاطر truncation شکست خورد — تقسیم تطبیقی",
            test_cases=len(test_cases),
            left=len(left),
            right=len(right),
        )
        left_mappings, left_clarifications = self._map_batch(
            left, selection, services, user_id, postman_evidence
        )
        right_mappings, right_clarifications = self._map_batch(
            right, selection, services, user_id, postman_evidence
        )
        merged = {m["test_case_id"]: m for m in [*left_mappings, *right_mappings]}
        ordered = [merged[_case_id(case)] for case in test_cases if _case_id(case) in merged]
        return ordered, [*left_clarifications, *right_clarifications]

    def _map_once(
        self,
        test_cases: list[dict],
        candidates: list[DiscoveredService],
        full_catalog: list[DiscoveredService],
        user_id: str,
        postman_evidence: str = "",
    ) -> tuple[list[ApiMapping], list[str]]:
        """یک نگاشت؛ فقط JSONِ نامعتبر یک بارِ محدود دوباره درخواست می‌شود.

        «بریده‌شدگی» دوباره تلاش نمی‌شود: دوباره فرستادنِ همان درخواست آن را
        درست نمی‌کند و تصمیم درباره‌ی آن باید صریح بماند. «JSONِ نامعتبر» —
        با finish_reason غیرِ length — یک بار با همان تست‌کیس‌ها و همان
        نامزدها و با یادآوریِ قراردادِ JSON دوباره درخواست می‌شود. پاسخِ
        نامعتبر هرگز ترمیم یا پذیرفته نمی‌شود و هیچ نتیجه‌ای از آن ساخته
        نمی‌شود؛ پاسخِ تلاشِ دوم هم باید کلِ دسته را پوشش دهد و از همان
        اعتبارسنجیِ سخت‌گیرانه بگذرد.
        """
        system_prompt, user_message = build_prompt(
            self._prompt_path, test_cases, candidates, postman_evidence
        )
        self._log.info(
            "شروع نگاشتِ تست‌کیس به API",
            user_id=user_id,
            test_cases=len(test_cases),
            operations=sum(len(service.apis) for service in candidates),
        )
        self._log.trace(
            "prompt نگاشت ساخته شد",
            system_chars=len(system_prompt),
            user_chars=len(user_message),
        )

        caps = [self._max_tokens]
        if (
            self._explicit_max_tokens is None
            and API_MAPPING_STAGED_MAX_OUTPUT_TOKENS > self._max_tokens
            and API_MAPPING_STAGED_MAX_OUTPUT_TOKENS not in caps
        ):
            caps.append(API_MAPPING_STAGED_MAX_OUTPUT_TOKENS)

        llm = LLMClient(user_id=user_id, agent_name=self.name)
        malformed_attempts = 1 + MALFORMED_JSON_RETRIES
        last_truncation: str | None = None

        for cap in caps:
            for attempt in range(1, malformed_attempts + 1):
                message = user_message
                if attempt > 1:
                    message = f"{user_message}\n\n{_MALFORMED_JSON_RETRY_SUFFIX}"

                raw = llm.chat(
                    user_message=message,
                    system_prompt=system_prompt,
                    temperature=self._temperature,
                    max_tokens=cap,
                    enable_thinking=self._enable_thinking,
                )
                self._log.trace(
                    "پاسخ LLM دریافت شد",
                    attempt=attempt,
                    max_tokens=cap,
                    response_chars=len(raw or ""),
                )

                truncated = truncation_message(raw)
                if truncated:
                    last_truncation = truncated
                    self._log.warning(
                        "پاسخِ LLM بریده شد — تلاش با سقف بالاتر یا split در صورت امکان",
                        finish_reason="length",
                        max_tokens=cap,
                        next_cap=caps[caps.index(cap) + 1] if cap != caps[-1] else None,
                        response_chars=len(raw or ""),
                        reasoning_tokens=getattr(raw, "reasoning_tokens", None),
                    )
                    break

                last_truncation = None
                try:
                    data = extract_json_object(raw)
                except JsonExtractionError as exc:
                    if attempt < malformed_attempts:
                        self._log.warning(
                            "پاسخِ نگاشت JSON معتبر نبود — تلاشِ دوباره",
                            attempt=attempt,
                            max_attempts=malformed_attempts,
                            finish_reason=(
                                getattr(raw, "finish_reason", "") or "not reported"
                            ),
                            response_chars=len(raw or ""),
                            test_cases=len(test_cases),
                        )
                        continue
                    raise ApiMappingError(
                        _malformed_json_message(exc, raw, malformed_attempts)
                    ) from exc

                return validate_mapping_payload(
                    data, test_cases=test_cases, services=full_catalog
                )

            if not last_truncation:
                break

        if last_truncation:
            self._log.error(
                "پاسخِ LLM بریده شد", finish_reason="length", caps_tried=caps
            )
            cap_note = (
                f" Output caps tried: {', '.join(str(c) for c in caps)}."
                if len(caps) > 1
                else ""
            )
            raise ApiMappingError(f"{last_truncation}{cap_note}")

        # هر مسیرِ بالا یا برمی‌گرداند یا خطا می‌دهد؛ این فقط یک تورِ ایمنی است.
        raise ApiMappingError(
            "Internal error: the mapping loop ended without a result."
        )


class Step2ApiMappingGenerator:
    """قدم دوم: کشفِ API از Swagger و نگاشتِ تست‌کیس‌های قدم اول به آن‌ها.

    پارامترها:
        debug_config : تنظیماتِ لاگِ پروژه
        temperature  : دمای LLM — صفر، چون انتخابِ عملیات باید تکرارپذیر باشد
        max_tokens   : سقفِ توکنِ پاسخ (None یعنی مقدارِ مشترکِ LLM_MAX_OUTPUT_TOKENS)
        batch_size   : حداکثر تست‌کیس در هر فراخوانیِ LLM (None یعنی مقدارِ پیش‌فرض)
        prompt_path  : مسیرِ فایلِ پرامپت (برای تست قابلِ جایگزینی است)
        session      : نشستِ HTTP برای دریافتِ سند (برای تست قابلِ جایگزینی است)
    """

    name = "step2_api_mapping"

    def __init__(
        self,
        debug_config: DebugConfig | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        prompt_path: Path | str | None = None,
        session: Any = None,
        batch_size: int | None = None,
    ) -> None:
        self._log = (debug_config or DebugConfig.off()).get_logger(self.name)
        self._discovery_session = session
        self._agent = ApiMappingAgent(
            debug_config=debug_config,
            temperature=temperature,
            max_tokens=max_tokens,
            prompt_path=prompt_path,
            batch_size=batch_size,
        )

    def generate(
        self,
        step1_result: Any,
        service_sources: list[str],
        user_id: str,
        *,
        snapshot_keys: list[str] | None = None,
        postman_evidence: PostmanEvidence | None = None,
    ) -> Step2Result:
        """نتیجه‌ی کاملِ قدم دوم را می‌سازد.

        ``postman_evidence`` شاهدِ ساختاریافته‌ی Postman است (SourceSelection.postman).
        بلوکِ محدودش به پرامپتِ نگاشت می‌رود و نسخه‌ی کاملش، فقط وقتی شاهدی هست،
        در کلیدِ افزوده‌ی ``postman_evidence``ِ نتیجه می‌آید. None یا خالی یعنی
        همان پرامپت و همان نتیجه‌ی قبلی.

        منبعِ کشف یکی از این دو است:

          * ``snapshot_keys`` — مسیرِ عادیِ ویزارد: از فایل‌های محلیِ
            ``data/swagger/`` خوانده می‌شود و **هیچ درخواستی به شبکه زده
            نمی‌شود**؛
          * ``service_sources`` — مسیرِ قبلی (URL یا مسیرِ فایل). برای صفحه‌ی
            مستقل و برای تازه‌سازیِ snapshot در آینده دست‌نخورده مانده است.

        پرتاب می‌کند:
            ValueError      : ورودیِ خالی باشد
            ApiMappingError : سرویسی کشف نشود یا نگاشت با قرارداد نخواند
        """
        test_cases = extract_test_cases(step1_result)

        if snapshot_keys:
            self._log.info(
                "شروع کشفِ API از snapshotهای محلی",
                user_id=user_id,
                snapshots=len(snapshot_keys),
            )
            services, load_errors = load_snapshots(snapshot_keys)
        else:
            sources = [source.strip() for source in service_sources if source.strip()]
            if not sources:
                raise ValueError("No Swagger source was provided — nothing to discover.")

            self._log.info("شروع کشفِ API", user_id=user_id, sources=len(sources))
            services, load_errors = discover_services(
                sources, session=self._discovery_session
            )

        if not services:
            raise ApiMappingError(
                "No Swagger document could be loaded:\n  - " + "\n  - ".join(load_errors)
            )

        # هیچ fallbackِ سطحِ تسک اینجا اعمال نمی‌شود: قراردادِ احراز هویت فقط از
        # خودِ سند می‌آید. رفتارِ اعتبارنامه‌ی هر تست‌کیس جداگانه در Step 1
        # (``auth_intent``) ثبت شده و Step 4 آن را با همین قرارداد ترکیب می‌کند.
        operations = sum(len(service.apis) for service in services)
        self._log.info(
            "کشفِ API کامل شد",
            services=len(services),
            operations=operations,
            load_errors=len(load_errors),
        )

        # بدونِ شاهد، همان فراخوانیِ قبلی (همان امضا) — سازگار با هر جایگزینِ
        # map_test_cases؛ با شاهد، فقط به‌صورتِ آرگومانِ نام‌دار.
        # تطبیقِ مشورتیِ Postman با عملیاتِ همین سرویس‌های انتخاب‌شده — پیش از نگاشت،
        # فقط برای پرامپت و نتیجه؛ نامزدها و اعتبارسنجیِ نگاشت را عوض نمی‌کند.
        matches = match_postman_to_swagger(postman_evidence, services)
        evidence_text = render_postman_evidence(postman_evidence, matches=matches or None)
        if evidence_text:
            mappings, clarifications = self._agent.map_test_cases(
                test_cases, services, user_id, postman_evidence=evidence_text
            )
        else:
            mappings, clarifications = self._agent.map_test_cases(test_cases, services, user_id)

        counts = Counter(
            mapping["confidence"] for mapping in mappings if mapping["api"]
        )
        self._log.info(
            "نگاشت کامل شد",
            total=len(mappings),
            mapped=sum(1 for mapping in mappings if mapping["api"]),
            high=counts.get("high", 0),
            medium=counts.get("medium", 0),
        )
        if any(mapping["api"] is None for mapping in mappings):
            self._log.warning(
                "برخی تست‌کیس‌ها نگاشت نشدند — برای بازبینیِ انسانی گزارش شدند",
                unmapped=sum(1 for mapping in mappings if mapping["api"] is None),
            )

        result = build_result(services, mappings, list(load_errors) + clarifications)
        result["host_resolution"] = resolve_hosts(
            step1_result, result["mappings"], result["services"]
        )
        review = result["host_resolution"]["issue_review"]
        self._log.info(
            "میزبانِ تست‌کیس‌ها تعیین شد",
            issue_review=review["status"],
            not_resolved=sum(
                1
                for item in result["host_resolution"]["selections"]
                if item["host_status"] != HOST_RESOLVED
            ),
        )
        if postman_evidence is not None and not postman_evidence.empty:
            # کلیدِ افزوده: نه Swagger است، نه بر نگاشت یا میزبان اثر می‌گذارد.
            evidence_dict = postman_evidence.to_dict()
            evidence_dict["matches"] = [match.to_dict() for match in matches]
            result["postman_evidence"] = evidence_dict
        return result


__all__ = [
    "API_MAPPING_ENABLE_THINKING",
    "API_MAPPING_STAGED_MAX_OUTPUT_TOKENS",
    "DEFAULT_MAPPING_BATCH_SIZE",
    "MALFORMED_JSON_RETRIES",
    "ApiMapping",
    "ApiMappingAgent",
    "ApiMappingError",
    "CompactMapping",
    "MappedApi",
    "Step2ApiMappingGenerator",
    "Step2Result",
    "Step3Contract",
    "SwaggerLoadError",
    "build_prompt",
    "build_result",
    "compact_step2_result",
    "extract_test_cases",
    "render_prompt",
    "split_prompt",
    "validate_mapping_payload",
]
