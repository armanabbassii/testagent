"""
task_condenser.py — کاهشِ ایمنِ ورودیِ خیلی大的 Step 1

وقتی متنِ تسک خیلی بزرگ باشد (مثلاً ۱۷۰٬۰۰۰ کاراکتر)، ارسالِ یکبارهٔ آن به LLM Step 1
هم پرامپت را از ظرفیتِ gateway خارج میکند و هم زمانِ پاسخ را طولانی میکند.
این ماژول متن اصلی را بر اساسِ سرصفحههای موجود (Description / Comment /
Attachment) به قطعههای کوچکتر میشکند، از همان کلاینتِ Step 1 میخواهد هر قطعه را
به حقایق قابلِ تست تبدیل کند، خروجی را سختگیرانه اعتبارسنجی میکند و متنِ فشردهای
برای تحلیل میسازد.

اصلِ مهم: منابعِ اصلی (``sources``) جایگزین نمیشوند. فقط متنی که Step 1 میبیند
کوچک میشود؛ شاهدِ تصمیمهای محیطی همچنان در برابر متنِ اصلی سنجیده میشود. اگر
فشردهسازی نامعتبر یا غیرقابلِ اعتماد باشد، خطای صریح میدهد — ورودیِ بزرگ بیصدا
ارسال نمیشود و حقایق بیصدا حذف نمیشوند.
"""

from __future__ import annotations

import re
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from src.agents.test_case_generator.json_output import extract_json_object
from src.llm_client import truncation_message
from src.task_sources.sources import (
    MANUAL_DESCRIPTION_LABEL,
    SOURCE_ATTACHMENT,
    SOURCE_COMMENT,
    SOURCE_DESCRIPTION,
)

class TaskCondensationError(RuntimeError):
    """فشردهساز نتوانست متنی معتبر و قابلِ اعتماد بسازد."""


# آستانهٔ شروعِ فشردهسازی. زیرِ آن، پیامِ Step 1 دقیقاً همان پیامِ قبلی است.
CONDENSE_TRIGGER_CHARS = 40_000
# سقفِ متنِ هر قطعه. ۱۲٬۰۰۰ کاراکتر هم ورودیِ کوچکتری میسازد و هم از هر
# قطعه خروجیِ کوتاهتری میطلبد — تجربهٔ واقعی با ۱۸٬۰۰۰ کاراکتر به truncationِ
# خروجیِ فشردهساز در قطعهٔ ۶ ختم شد.
CONDENSE_CHUNK_CHARS = 12_000
# تعداد و طولِ حقایق در هر قطعه. تجربهٔ واقعی نشان داد مدل گاهی حقیقتِ ۵۱۳کاراکتری
# میسازد حتی وقتی سقف ۴۰۰ است و هنگامِ تصحیح فقط ~۱۵٪ آنرا کوتاه میکند (۴۹۶ ← ۵۱۳،
# ۴۳۶ ← ۵۱۳) — یعنی تصحیح نمیتوانست آنرا زیرِ ۴۰۰ بیاورد و کلِ Step 1 شکست میخورد.
# سقف ۶۰۰ آن حقیقتِ ۵۱۳کاراکتری را همان بارِ اول میپذیرد و با ۲ حقیقت در هر قطعه
# (برای تسکِ ۲۰قطعهای) هنوز زیرِ cap نهایی ۳۶هزار میماند: ۶۰۰+۱۲۰ هزینهٔ هر حقیقت،
# ۲۰ قطعه → ۱۴٬۴۰۰، بودجه ۳۰٬۵۰۰ → ۲ حقیقت. هیچ حقیقتِ بلندتری بیصدا کوتاه نمیشود؛
# اگر مدل از ۶۰۰ هم تجاوز کرد، پرامپتِ تصحیحِ جداگانه صریحاً خطا میدهد.
CONDENSE_MAX_FACTS_PER_CHUNK = 4
CONDENSE_MAX_FACT_CHARS = 600
# سقفِ نهاییِ متنی که به جای توصیفِ تسک واردِ پرامپتِ Step 1 میشود. ۶۰هزار با
# ۲۰ قطعه، ۲ حقیقت/قطعه و حقیقتِ ۱۲۰۰کاراکتری هم زیرِ cap میماند (حدود ۲۰هزار) —
# پس auto-compaction هیچگاه مجبور به حذفِ بیصدا نمیشود.
CONDENSED_TASK_CHAR_CAP = 60_000
# سقفِ خروجیِ هر فراخوانیِ فشردهساز — کمتر از سقفِ قبلی ۲۰۴۸ تا همان gateway
# حتی با پاسخِ طولانیِ مدل زودتر متوقف نشود.
CONDENSE_MAX_OUTPUT_TOKENS = 1_024
# اگر پاسخ بریده شد، یکبار با نصفِ حقایق و نصفِ طولِ حقیقت تکرار میکنیم. اگر هم
# پاسخ معتبر نبود (مثلاً حقیقت بلندتر از سقف)، یکبار با یادداشتِ تصحیحِ صریح و
# همان بودجه تکرار میکنیم. هر دو حالت در متنِ فشرده ثبت میشود، بیصدا نیست.
CONDENSE_RETRY_FACT_DIVISOR = 2
CONDENSE_RETRY_CHAR_DIVISOR = 2
# سقفِ جملاتِ محیطیِ عیناً حفظشده. محیط نباید در فشردهسازی تغییر کند.
CONDENSE_ENVIRONMENT_CHAR_CAP = 4_000

_PROMPT_PATH = Path(__file__).parent / "prompts" / "step1_task_condense.md"
# تصحیحِ پاسخِ نامعتبر نباید دوباره متنِ ۱۲هزارکاراکتریِ قطعه را بفرستد — تجربهٔ
# واقعی نشان داد مدل در آن حالت حقیقتِ ۵۱۳کاراکتری را به ۱۰۱۶ کاراکتر طولانیتر
# میکند (دو حقیقت را ادغام مینکند). این پرامپت فقط JSONِ ردشدهرا کوتاه میکند.
_CORRECTION_PROMPT_PATH = (
    Path(__file__).parent / "prompts" / "step1_task_condense_correction.md"
)
_PLACEHOLDER_RE = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")
_INPUT_SECTION_RE = re.compile(
    r"^={3,}[ \t]*\nINPUT[ \t]*\n={3,}[ \t]*\n", re.MULTILINE
)

_DESCRIPTION_RE = re.compile(r"^##\s+Description\b", re.IGNORECASE)
_COMMENTS_RE = re.compile(r"^##\s+Comments\b", re.IGNORECASE)
_ATTACHMENTS_RE = re.compile(r"^##\s+Attachments\b", re.IGNORECASE)
_COMMENT_RE = re.compile(r"^###\s+Comment\s+(\d+)\b", re.IGNORECASE)
_ATTACHMENT_RE = re.compile(
    r"^###\s+Attachment:\s*(.+?)(?:\s+\([^)]*\))?\s*$", re.IGNORECASE
)
_NOT_PROCESSED_RE = re.compile(r"^###\s+Attachments not processed\b", re.IGNORECASE)
_ENVIRONMENT_RE = re.compile(
    r"\bvdi\b|وی ?دی ?آی|غیر ?vdi|non[- ]?vdi|normal environment|محیطِ? عادی",
    re.IGNORECASE,
)
_TERMINATOR_RE = re.compile(r"(?<=[.!?؟。])\s+|\n+")
# تعداد جملاتِ قبل/بعدِ جملۀ محیطی که برای تشخیصِ scope حفظ میشود. جملاتی مثل
# «باید در VDI تست شود» بهتنهایی نمیدانند کدام سرویس را توصیف میکنند.
_ENVIRONMENT_CONTEXT_SENTENCES = 2
# هزینهٔ رندeringِ یک خطِ «Context» در محاسبهٔ بودجهٔ شواهد محیطی.
_CONTEXT_LINE_OVERHEAD = 52

_VALID_KINDS = frozenset(
    {
        "requirement",
        "constraint",
        "environment",
        "api",
        "variable",
        "clarification",
        "example",
    }
)
_FACT_KEYS = frozenset({"source", "kind", "text"})
_NOTES_LABEL = "Task notes"
_NOTES_TYPE = "note"

ChatFunction = Callable[[str, str, int, int], str]


@dataclass(frozen=True)
class TaskChunk:
    """یک قطعهٔ متنِ یک منبعِ مشخص از تسک."""

    label: str  # همان برچسبی که مدل Step 1 در منابع میبیند
    source_type: str
    text: str


@dataclass(frozen=True)
class CondensedFact:
    """یک حقیقتِ معتبرشده که از یک قطعه استخراج شده است."""

    source: str
    kind: str
    text: str


@dataclass
class EnvironmentEvidence:
    """جملۀ محیطیِ عیناً حفظشده بههمراهِ متنِ اطرافش برای تعیینِ scope.

    ``sentence`` تنها چیزی است که Step 1 باید بهعنوانِ ``evidence`` نقل کند.
    ``before``/``after`` جملاتِ مجاور همان منبعاند و فقط کمک میکنند تشخیص دهد
    جمله مربوط به کل تسک است یا به یک سرویس/قابلیت مشخص.
    """

    label: str
    sentence: str
    before: str = ""
    after: str = ""


@dataclass(frozen=True)
class CondensedTask:
    """نتیجهٔ فشردهساز — ``text`` همان چیزی است که Step 1 میبیند."""

    text: str
    original_chars: int
    condensed: bool
    chunks: int
    facts: int
    # تعداد قطعاتی که پاسخِ اولشان بریده شد و با بودجهٔ کوچکتر تکرار شدند.
    retried_chunks: int = 0


def _new_section(
    sections: list[tuple[str, str, list[str]]], label: str, source_type: str
) -> None:
    sections.append((label, source_type, []))


def _split_long_text(text: str, limit: int) -> list[str]:
    """برش بر مرزِ خط؛ خطِ非常大 را هم بدونِ ازدستدادنِ نویسه میشکند."""
    parts: list[str] = []
    current: list[str] = []
    size = 0
    for line in text.splitlines(keepends=True):
        length = len(line)
        if length > limit:
            if current:
                parts.append("".join(current))
                current, size = [], 0
            parts.extend(line[start : start + limit] for start in range(0, length, limit))
            continue
        if current and size + length > limit:
            parts.append("".join(current))
            current, size = [], 0
        current.append(line)
        size += length
    if current:
        parts.append("".join(current))
    return [part.strip() for part in parts if part.strip()]


def split_task_chunks(text: str, chunk_chars: int = CONDENSE_CHUNK_CHARS) -> list[TaskChunk]:
    """متنِ ساختاریافتهٔ تسک را به قطعههای کوچکِ source-aware میشکند.

    متنِ دستیِ بدونِ سرصفحهٔ مشخص، یک منبعِ ``Task description`` محسوب میشود.
    سرصفحههای ``# Task``، ``Source:`` و راهنمای خواندن وقتی متن ساختاریافته است
    حذف میشوند چون شاهدِ تصمیمِ محیطی نیستند و نیازمندی هم ندارند.
    """
    if chunk_chars < 1:
        raise TaskCondensationError("chunk_chars must be a positive integer.")
    lines = text.splitlines(keepends=True)
    structured = any(
        _DESCRIPTION_RE.match(line.strip())
        or _COMMENT_RE.match(line.strip())
        or _ATTACHMENT_RE.match(line.strip())
        for line in lines
    )
    sections: list[tuple[str, str, list[str]]] = []
    for line in lines:
        stripped = line.strip()
        comment = _COMMENT_RE.match(stripped)
        if comment:
            _new_section(sections, f"Comment {comment.group(1)}", SOURCE_COMMENT)
            continue
        attachment = _ATTACHMENT_RE.match(stripped)
        if attachment:
            _new_section(sections, f"Attachment: {attachment.group(1)}", SOURCE_ATTACHMENT)
            continue
        if _DESCRIPTION_RE.match(stripped):
            _new_section(sections, "Description", SOURCE_DESCRIPTION)
            continue
        if _COMMENTS_RE.match(stripped) or _ATTACHMENTS_RE.match(stripped):
            sections.append((_NOTES_LABEL, _NOTES_TYPE, []))
            continue
        if _NOT_PROCESSED_RE.match(stripped):
            if not sections or sections[-1][0] != _NOTES_LABEL:
                sections.append((_NOTES_LABEL, _NOTES_TYPE, []))
            sections[-1][2].append(line)
            continue
        if not sections:
            if structured:
                stripped_lower = stripped.lower()
                if (
                    stripped.startswith("# Task ")
                    or stripped_lower.startswith("source: ")
                    or stripped_lower.startswith("how to read this task:")
                ):
                    continue
                _new_section(sections, "Description", SOURCE_DESCRIPTION)
            else:
                _new_section(sections, MANUAL_DESCRIPTION_LABEL, SOURCE_DESCRIPTION)
        sections[-1][2].append(line)

    chunks: list[TaskChunk] = []
    for label, source_type, section_lines in sections:
        content = "".join(section_lines).strip()
        if not content:
            continue
        for part in _split_long_text(content, chunk_chars):
            chunks.append(TaskChunk(label=label, source_type=source_type, text=part))
    return chunks


def _split_prompt(template_text: str) -> tuple[str, str]:
    matches = list(_INPUT_SECTION_RE.finditer(template_text))
    if not matches:
        raise TaskCondensationError(
            "Condense prompt has no INPUT section — expected 'INPUT' between '====' lines."
        )
    match = matches[-1]
    system_prompt = template_text[: match.start()].strip()
    user_template = template_text[match.end() :].strip()
    if not system_prompt or not user_template:
        raise TaskCondensationError("Condense prompt has an empty system prompt or INPUT.")
    return system_prompt, user_template


def _render(template: str, values: dict[str, str]) -> str:
    """جایگذاری تکپاس — متنِ تسک نباید دوباره بهعنوانِ placeholder خوانده شود."""
    return _PLACEHOLDER_RE.sub(lambda match: values.get(match.group(1), match.group(0)), template)


def build_condense_prompt(
    chunk: TaskChunk,
    number: int,
    total: int,
    max_facts: int,
    max_fact_chars: int,
    prompt_path: Path | str = _PROMPT_PATH,
    *,
    retry: bool = False,
    correction: str = "",
    rejected_answer: str = "",
) -> tuple[str, str]:
    """(system prompt، پیامِ کاربر) برای فشردهسازیِ یک قطعه.

    ``retry=True`` یعنی پاسخِ اول بریده شده و فقط همان چیزهایی را که حتماً باید
    بماند میخواهیم؛ هم شمارهٔ حقایق و هم طولشان کمتر شده است. ``correction`` یعنی
    پاسخ بریده نشده ولی اعتبارسنجی را رد شده است؛ در این حالت همان بودجه حفظ
    میشود و فقط خطای مشخصشده تصحیح میگردد. تصحیح از پرامپتِ جداگانهٔ تعمیر استفاده
    میکند تا متنِ قطعه دوباره فرستاده نشود و مدل نتواند حقیقت را طولانیتر کند.
    """
    if correction:
        system_template, user_template = _split_prompt(
            _CORRECTION_PROMPT_PATH.read_text(encoding="utf-8")
        )
        values = {
            "max_fact_chars": str(max_fact_chars),
            "target_fact_chars": str(int(max_fact_chars * 0.7)),
            "correction": correction[:1_000],
            "rejected_answer": rejected_answer[:8_000],
        }
        return _render(system_template, values), _render(user_template, values)

    system_template, user_template = _split_prompt(
        Path(prompt_path).read_text(encoding="utf-8")
    )
    if retry:
        retry_note = (
            "Your previous answer was truncated. Return only the strongest facts, "
            "with the tighter limits above. Do not explain this note.\n"
        )
    else:
        retry_note = ""
    values = {
        "chunk_label": chunk.label,
        "chunk_number": str(number),
        "chunk_total": str(total),
        "chunk_text": chunk.text,
        "max_facts": str(max_facts),
        "max_fact_chars": str(max_fact_chars),
        "retry_note": retry_note,
    }
    return _render(system_template, values), _render(user_template, values)


def validate_facts(
    raw: str,
    *,
    expected_source: str,
    chunk_number: int,
    max_facts: int,
    max_fact_chars: int,
) -> list[CondensedFact]:
    """خروجیِ JSON فشردهساز را سختگیرانه بررسی میکند — هیچ چیز بریده نمیشود."""
    try:
        data = extract_json_object(raw)
    except ValueError as exc:
        raise TaskCondensationError(
            f"Condense chunk {chunk_number}: invalid LLM JSON ({exc})."
        ) from exc
    if set(data) != {"facts"}:
        raise TaskCondensationError(
            f"Condense chunk {chunk_number}: expected only the key 'facts', "
            f"got {sorted(data)}."
        )
    raw_facts = data["facts"]
    if not isinstance(raw_facts, list):
        raise TaskCondensationError(
            f"Condense chunk {chunk_number}: 'facts' must be an array."
        )
    if len(raw_facts) > max_facts:
        raise TaskCondensationError(
            f"Condense chunk {chunk_number}: {len(raw_facts)} facts exceeded the "
            f"limit of {max_facts}. Nothing was dropped automatically."
        )
    facts: list[CondensedFact] = []
    for index, item in enumerate(raw_facts, start=1):
        where = f"Condense chunk {chunk_number}, fact {index}"
        if not isinstance(item, dict):
            raise TaskCondensationError(f"{where}: expected an object.")
        if set(item) != _FACT_KEYS:
            raise TaskCondensationError(f"{where}: expected exactly {sorted(_FACT_KEYS)}.")
        source = item["source"]
        if source != expected_source:
            raise TaskCondensationError(
                f"{where}: source must be exactly {expected_source!r}."
            )
        kind = item["kind"]
        if kind not in _VALID_KINDS:
            raise TaskCondensationError(f"{where}: unknown kind {kind!r}.")
        text = item["text"]
        if not isinstance(text, str) or not text.strip():
            raise TaskCondensationError(f"{where}: 'text' is missing or empty.")
        for compacted in compact_fact_text(text.strip(), max_fact_chars):
            facts.append(CondensedFact(source=source, kind=kind, text=compacted))
    # ``max_facts`` limits what the MODEL returns (checked above). Mechanical
    # compaction of an overlong fact can legitimately produce more pieces than
    # the model returned — that is lossless and must not fail the step. The
    # final rendered size is bounded separately by ``condense_task``'s cap.
    return facts


def _fact_count(raw: str) -> int | None:
    """تعداد حقایقِ یک پاسخِ ردشده، برای جلوگیری از حذفِ بیصدا در تصحیح."""
    try:
        data = extract_json_object(raw)
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    facts = data.get("facts")
    return len(facts) if isinstance(facts, list) else None


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in _TERMINATOR_RE.split(text) if part.strip()]


def compact_fact_text(text: str, max_fact_chars: int) -> list[str]:
    """Break an oversized fact into deterministic pieces without dropping content.

    The condenser must not silently truncate a requirement, and experience shows
    asking the model to "shorten" a 795-char fact often makes it longer or still
    too long. Instead we preserve the full text and split it mechanically on
    sentence/word boundaries. Every returned piece is <= max_fact_chars.
    """
    clean = " ".join(str(text).split())
    if not clean:
        return []
    if len(clean) <= max_fact_chars:
        return [clean]

    pieces: list[str] = []
    # Prefer sentence boundaries, then whitespace, then a hard cut.
    atoms = [part.strip() for part in _TERMINATOR_RE.split(clean) if part.strip()]
    if not atoms:
        atoms = [clean]

    current = ""
    for atom in atoms:
        chunks = [atom]
        while chunks:
            chunk = chunks.pop(0).strip()
            if not chunk:
                continue
            if len(chunk) > max_fact_chars:
                split_at = chunk.rfind(" ", 0, max_fact_chars)
                if split_at < max(40, max_fact_chars // 3):
                    split_at = max_fact_chars
                head, tail = chunk[:split_at].rstrip(), chunk[split_at:].lstrip()
                if head:
                    pieces.extend(compact_fact_text(head, max_fact_chars) if len(head) > max_fact_chars else [head])
                if tail:
                    chunks.insert(0, tail)
                continue
            candidate = f"{current} {chunk}".strip() if current else chunk
            if len(candidate) <= max_fact_chars:
                current = candidate
            else:
                if current:
                    pieces.append(current)
                current = chunk
    if current:
        pieces.append(current)

    # Final safety: never return an oversized piece.
    final: list[str] = []
    for piece in pieces:
        if len(piece) <= max_fact_chars:
            final.append(piece)
        else:
            for i in range(0, len(piece), max_fact_chars):
                part = piece[i : i + max_fact_chars].strip()
                if part:
                    final.append(part)
    return final


def _environment_sentences(
    chunks: list[TaskChunk], cap: int
) -> tuple[list[EnvironmentEvidence], bool]:
    """جملاتِ محیطی را عیناً نگه میدارد و متنِ اطرافشان را هم برای scope اضافه میکند.

    بدونِ جملۀ قبل/بعد، Step 1 نمیتواند بفهمد «باید در VDI تست شود» مربوط به
    یک سرویس است یا کل تسک؛ در آن حالت تمامِ جملات را task-wide ثبت میکند و Step 4
    با تعارضِ normal/vdi متوقف میشود. بنابراین متنِ مجاور (غیرقابلِ نقل) هم حفظ
    میشود. بودجهٔ جملاتِ شاهد اولویت دارد: اگر جا کم باشد، متنِ اطراف حذف میشود،
    نه خودِ شاهد — مثلِ قبل، حذفِ شاهد بصورتِ پرچمِ ``omitted`` اعلام میشود.
    """
    candidates: list[EnvironmentEvidence] = []
    seen: set[str] = set()
    for chunk in chunks:
        if chunk.source_type == _NOTES_TYPE:
            continue
        sentences = _sentences(chunk.text)
        for index, sentence in enumerate(sentences):
            if not _ENVIRONMENT_RE.search(sentence) or sentence in seen:
                continue
            seen.add(sentence)
            candidates.append(
                EnvironmentEvidence(
                    label=chunk.label,
                    sentence=sentence,
                    before=" ".join(
                        sentences[max(0, index - _ENVIRONMENT_CONTEXT_SENTENCES) : index]
                    ),
                    after=" ".join(
                        sentences[index + 1 : index + 1 + _ENVIRONMENT_CONTEXT_SENTENCES]
                    ),
                )
            )

    # مرحلهٔ اول: همهٔ شواهدی که جای میگیرند، بدونِ متنِ اطراف.
    accepted: list[tuple[EnvironmentEvidence, EnvironmentEvidence]] = []
    used = 0
    omitted = False
    for candidate in candidates:
        length = len(candidate.sentence) + len(candidate.label) + 8
        if used + length > cap:
            omitted = True
            continue
        kept = EnvironmentEvidence(candidate.label, candidate.sentence)
        accepted.append((candidate, kept))
        used += length

    # مرحلهٔ دوم: متنِ اطراف از بودجهٔ باقیمانده، بدونِ خارج کردنِ هیچ شاهدی.
    for candidate, kept in accepted:
        for field in ("before", "after"):
            context = getattr(candidate, field)
            length = _CONTEXT_LINE_OVERHEAD + len(context)
            if context and used + length <= cap:
                setattr(kept, field, context)
                used += length
    return [kept for _, kept in accepted], omitted


def _bullet(label: str, kind: str, text: str) -> list[str]:
    lines = text.splitlines() or [text]
    first = f"- [{label}; {kind}] {lines[0]}"
    return [first] + [f"  {line}" for line in lines[1:]]


def render_condensed_task(
    chunks: list[TaskChunk],
    facts_by_chunk: list[list[CondensedFact]],
    original_chars: int,
    environment_cap: int = CONDENSE_ENVIRONMENT_CHAR_CAP,
    retried_chunks: int = 0,
) -> tuple[str, bool]:
    """متنِ نهاییِ Step 1 و این که جملۀ محیطیای حذف شده است یا خیر."""
    groups: OrderedDict[str, list[tuple[str, CondensedFact]]] = OrderedDict(
        (heading, []) for heading in ("Description", "Comments", "Attachments", _NOTES_LABEL)
    )
    for chunk, facts in zip(chunks, facts_by_chunk, strict=True):
        heading = (
            "Description"
            if chunk.source_type == SOURCE_DESCRIPTION
            else "Comments"
            if chunk.source_type == SOURCE_COMMENT
            else "Attachments"
            if chunk.source_type == SOURCE_ATTACHMENT
            else _NOTES_LABEL
        )
        groups[heading].extend((chunk.label, fact) for fact in facts)

    lines = [
        "# Task (condensed for Step 1)",
        "",
        "The original task was too large for one Step 1 call. It was condensed into "
        "the facts below; nothing here may be treated as an inferred rule. The "
        "application keeps the original sources for evidence validation, so quote "
        "an environment sentence only when it appears verbatim below.",
        "",
    ]
    for heading, items in groups.items():
        lines += [f"## {heading}", ""]
        if not items:
            lines += ["(No relevant fact was extracted.)", ""]
            continue
        for label, fact in items:
            lines += _bullet(label, fact.kind, fact.text)
        lines.append("")

    environment, omitted_environment = _environment_sentences(chunks, environment_cap)
    lines += ["## Environment evidence (verbatim from the original task)", ""]
    if not environment:
        lines.append("(No explicit VDI / normal-environment sentence was found.)")
    else:
        lines += [
            "For each item, quote ONLY the sentence on the `- [label; environment]` "
            "line as `evidence`. `Context before` / `Context after` are the "
            "surrounding sentences from the same source: use them to decide "
            "`scope` (task vs service), but never copy them into `evidence`.",
            "",
        ]
        for item in environment:
            lines += _bullet(item.label, "environment", item.sentence)
            if item.before:
                lines.append(f"  Context before (do not quote): {item.before}")
            if item.after:
                lines.append(f"  Context after (do not quote): {item.after}")
    if omitted_environment:
        lines += [
            "",
            "Some verbatim environment sentences did not fit the condensation "
            "budget; the original sources are still available to the application.",
        ]
    lines += [
        "",
        "## Condensation metadata",
        "",
        f"- Original task characters: {original_chars}",
        f"- Source parts: {len(chunks)}",
        f"- Extracted facts: {sum(len(facts) for facts in facts_by_chunk)}",
        f"- Parts re-condensed after an invalid or truncated answer: {retried_chunks}",
        "",
    ]
    if retried_chunks:
        lines += [
            "Some parts needed a second pass because the first answer was truncated "
            "or violated the fact contract. The corrected answer was validated with "
            "the same strict rules; the original sources are still kept by the "
            "application.",
            "",
        ]
    return "\n".join(lines).rstrip() + "\n", omitted_environment


def _effective_fact_budget(chunks: int, max_facts: int, fact_chars: int, cap: int) -> int:
    """سقفِ پویای حقایقِ هر قطعه تا بدترین حالتِ رندering زیرِ cap بماند."""
    if chunks < 1:
        return max_facts
    reserved = 1_500 + CONDENSE_ENVIRONMENT_CHAR_CAP
    per_fact = fact_chars + 120
    available = max(0, cap - reserved)
    budget = available // (chunks * per_fact)
    return max(1, min(max_facts, budget))


def condense_task(
    task_description: str,
    chat: ChatFunction,
    *,
    trigger_chars: int = CONDENSE_TRIGGER_CHARS,
    chunk_chars: int = CONDENSE_CHUNK_CHARS,
    max_facts: int = CONDENSE_MAX_FACTS_PER_CHUNK,
    fact_chars: int = CONDENSE_MAX_FACT_CHARS,
    cap: int = CONDENSED_TASK_CHAR_CAP,
    environment_cap: int = CONDENSE_ENVIRONMENT_CHAR_CAP,
    prompt_path: Path | str = _PROMPT_PATH,
) -> CondensedTask:
    """فقط برای تسکهای非常大: متنِ فشرده و معتبر برای Step 1 میسازد.

    ``chat`` همان مسیرِ فراخوانیِ Step 1 است و چهار آرگومانِ
    (system prompt، user message، شمارهٔ قطعه، تعدادِ قطعات) میگیرد تا عیب‌یابی
    همان مرحلهٔ ``condense`` را ببیند.
    """
    original = (task_description or "").strip()
    original_chars = len(original)
    if original_chars <= trigger_chars:
        return CondensedTask(
            text=original,
            original_chars=original_chars,
            condensed=False,
            chunks=0,
            facts=0,
        )
    chunks = split_task_chunks(original, chunk_chars)
    if not chunks:
        raise TaskCondensationError("Large task produced no condensable source part.")
    max_fact_chars = min(fact_chars, cap // 4)
    budget = _effective_fact_budget(len(chunks), max_facts, max_fact_chars, cap)
    retry_facts = max(1, budget // CONDENSE_RETRY_FACT_DIVISOR)
    retry_chars = max(80, max_fact_chars // CONDENSE_RETRY_CHAR_DIVISOR)
    facts_by_chunk: list[list[CondensedFact]] = []
    retried_chunks = 0
    for number, chunk in enumerate(chunks, start=1):
        used_facts, used_chars = budget, max_fact_chars
        system_prompt, user_message = build_condense_prompt(
            chunk, number, len(chunks), used_facts, used_chars, prompt_path
        )
        raw = chat(system_prompt, user_message, number, len(chunks))
        retried_for_truncation = False
        if truncation_message(raw):
            retried_chunks += 1
            retried_for_truncation = True
            retry_prompt, retry_message = build_condense_prompt(
                chunk,
                number,
                len(chunks),
                retry_facts,
                retry_chars,
                prompt_path,
                retry=True,
            )
            raw = chat(retry_prompt, retry_message, number, len(chunks))
            used_facts, used_chars = retry_facts, retry_chars
            if truncation_message(raw):
                raise TaskCondensationError(
                    f"Condense chunk {number} reached the provider output limit even "
                    f"with {retry_facts} facts of at most {retry_chars} characters; "
                    "no partial facts were used."
                )
        try:
            facts = validate_facts(
                raw,
                expected_source=chunk.label,
                chunk_number=number,
                max_facts=used_facts,
                max_fact_chars=used_chars,
            )
        except TaskCondensationError as exc:
            # یک بار تصحیح برای پاسخی که بریده نشده ولی قرارداد حقایق را رد کرده است.
            # اگر خودِ این تلاش هم ناشی از truncation باشد، جلوتر خطای صریح میدهیم.
            if retried_for_truncation:
                raise
            retried_chunks += 1
            correction = str(exc)
            first_count = _fact_count(raw)
            correction_prompt, correction_message = build_condense_prompt(
                chunk,
                number,
                len(chunks),
                used_facts,
                used_chars,
                prompt_path,
                correction=correction,
                rejected_answer=raw,
            )
            raw = chat(correction_prompt, correction_message, number, len(chunks))
            if truncation_message(raw):
                raise TaskCondensationError(
                    f"Condense chunk {number}: corrected answer was truncated; "
                    "no partial facts were used. First answer was rejected because: "
                    f"{correction}"
                )
            try:
                facts = validate_facts(
                    raw,
                    expected_source=chunk.label,
                    chunk_number=number,
                    max_facts=used_facts,
                    max_fact_chars=used_chars,
                )
            except TaskCondensationError as second_exc:
                raise TaskCondensationError(
                    f"Condense chunk {number}: corrected answer is still invalid "
                    f"({second_exc}). First answer was rejected because: {correction}"
                ) from second_exc
            if (
                first_count is not None
                and first_count <= used_facts
                and len(facts) < first_count
            ):
                raise TaskCondensationError(
                    f"Condense chunk {number}: corrected answer dropped facts "
                    f"({first_count} -> {len(facts)}); no partial facts were used."
                )
        facts_by_chunk.append(facts)
    total_facts = sum(len(facts) for facts in facts_by_chunk)
    if total_facts == 0:
        raise TaskCondensationError(
            "Condensation produced no facts; an empty task was not sent to Step 1."
        )
    text, _ = render_condensed_task(
        chunks, facts_by_chunk, original_chars, environment_cap, retried_chunks
    )
    if len(text) > cap:
        raise TaskCondensationError(
            f"Condensed task is {len(text)} characters, above the cap of {cap}. "
            "Nothing was truncated silently; reduce the task or raise the cap."
        )
    return CondensedTask(
        text=text,
        original_chars=original_chars,
        condensed=True,
        chunks=len(chunks),
        facts=total_facts,
        retried_chunks=retried_chunks,
    )


__all__ = [
    "CONDENSE_CHUNK_CHARS",
    "CONDENSED_TASK_CHAR_CAP",
    "CONDENSE_ENVIRONMENT_CHAR_CAP",
    "CONDENSE_MAX_FACT_CHARS",
    "CONDENSE_MAX_FACTS_PER_CHUNK",
    "CONDENSE_MAX_OUTPUT_TOKENS",
    "CONDENSE_RETRY_CHAR_DIVISOR",
    "CONDENSE_RETRY_FACT_DIVISOR",
    "CONDENSE_TRIGGER_CHARS",
    "CondensedFact",
    "CondensedTask",
    "EnvironmentEvidence",
    "TaskChunk",
    "TaskCondensationError",
    "build_condense_prompt",
    "condense_task",
    "render_condensed_task",
    "split_task_chunks",
    "validate_facts",
]
