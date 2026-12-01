"""
config.py — بارگذاری تنظیمات از فایل .env
"""
import os

# همان قاعده‌ی قبلی (ENV_FILE، پیش‌فرض «.env» نسبت به پوشه‌ی جاری)؛ با هر import/reload دوباره.
from src.env_loader import load_env

env_file = load_env()


def _require(key: str, default: str | None = None) -> str:
    value = os.getenv(key, default)
    if value is None or value == "":
        raise EnvironmentError(
            f"Required environment variable '{key}' is not set."
        )

    return value


def _env_bool(key: str, default: bool) -> bool:
    """خواندنِ سخت‌گیرانه‌ی یک بولین از محیط.

    مقدارِ نبوده/خالی ``default`` را برمی‌گرداند. مقدارِ ناشناخته خطاست تا
    هرگز به «خاموش» تعبیر نشود — این برای امنیتِ SSL مهم است: یک غلطِ تایپی
    نباید بی‌صدا تأییدِ گواهی را خاموش کند.
    """
    raw = os.getenv(key)
    if raw is None or not raw.strip():
        return default
    value = raw.strip().lower()
    if value in ("true", "1", "yes"):
        return True
    if value in ("false", "0", "no"):
        return False
    raise ValueError(
        f"Invalid boolean value for '{key}': {raw!r} — use true or false."
    )

# ── LLM ──────────────────────────────────────────────────────────────────────
LLM_BASE_URL: str = _require("LLM_BASE_URL")
LLM_MODEL: str = _require("LLM_MODEL")
LLM_API_KEY: str = _require("LLM_API_KEY")

# تأییدِ گواهیِ SSL فقط برای درخواست‌های LLM.
# پیش‌فرض true است تا رفتارِ قبلی دست‌نخورده بماند. اگر صریحاً false شود،
# ترافیکِ LLM در برابر حمله‌ی man-in-the-middle محافظت نمی‌شود و این فقط
# یک راهِ عیب‌یابیِ موقت است. Embedding از این تنظیم اثر نمی‌گیرد.
LLM_SSL_VERIFY: bool = _env_bool("LLM_SSL_VERIFY", default=True)

# سقفِ توکنِ خروجی — یک مقدارِ مشترک برای قدم‌های جریانِ test_case_generator
# (به‌جز قدم اول، Task Analysis، که هیچ سقفی نمی‌فرستد؛ پایین‌تر را ببینید)
# تا هر generator عددِ سرخودِ خودش را نداشته باشد.
#
# چرا ۸۱۹۲:
#   * مشاهده‌ی واقعی روی همین سرویس: پاسخِ قدم دوم با سقفِ ۴۰۹۶ دقیقاً روی
#     ۴۰۹۶ توکن تمام شد (finish_reason="length") و JSON نیمه‌کاره ماند. ۸۱۹۲
#     دو برابرِ همان سقف است — حاشیه‌ی کافی برای همان پاسخ.
#   * اندازه‌ی واقعیِ خروجی: هر نگاشتِ تست‌کیس↔API (شناسه + متد/مسیر/
#     operation_id + اطمینان + دلیل + ابهام) حدودِ ۱۵۰–۲۵۰ توکن است. برای
#     جریان‌های معمولی (چند ده تست‌کیس) به‌علاوه‌ی مقدمه و بلوکِ clarifications،
#     ۸۱۹۲ با حاشیه‌ی محسوس کافی است.
#   * همین عدد از قبل در قدم سوم استفاده می‌شد؛ یکسان‌کردنِ مقدارها رفتارِ قدم
#     سوم را عوض نمی‌کند و فقط سقفِ قدم‌های اول و دوم را بالا می‌برد.
#   * سقفِ واقعیِ خروجیِ مدل از این‌جا قابلِ تشخیص نیست: پروژه هیچ جدولِ
#     ظرفیتِ مدل/ارائه‌دهنده ندارد و LLM_MODEL ممکن است نامِ مستعارِ یک
#     gateway باشد. پذیرفته‌شدنِ یک عددِ بزرگ در درخواست هم ثابت نمی‌کند که
#     مدل واقعاً آن‌قدر تولید می‌کند (gateway ممکن است بی‌صدا آن را کم کند).
#     پس هیچ سقفِ بالایی این‌جا اعمال نمی‌شود و عددِ پیکربندی‌شده دست‌نخورده
#     فرستاده می‌شود.
#
# این سقف با کاهشِ حجمِ پرامپت (فیلترِ قطعیِ ارتباط در قدم دوم) هم‌راستاست:
# پرامپتِ کوچک‌تر یعنی مقدمه‌چینیِ کمتر و خروجیِ کوتاه‌تر.
#
# قدم دوم تست‌کیس‌ها را در دسته‌های کوچک نگاشت می‌کند (api_mapping)، پس این
# عدد سقفِ «هر فراخوانی» است، نه سقفِ کلِ جریان؛ افزایشِ تعدادِ تست‌کیس‌ها
# دیگر یک پاسخِ واحد را از این سقف رد نمی‌کند.
DEFAULT_LLM_MAX_OUTPUT_TOKENS = 8192


def _env_optional_positive_int(key: str) -> int | None:
    """خواندنِ سخت‌گیرانه‌ی یک عددِ صحیحِ مثبتِ اختیاری از محیط.

    مقدارِ نبوده/خالی ``None`` را برمی‌گرداند. هر مقدارِ دیگری که عددِ
    صحیحِ بزرگ‌تر از صفر نباشد خطاست — مقدارِ غلط نباید بی‌صدا به یک سقفِ
    دیگر (یا به «بدونِ سقف») تبدیل شود.
    """
    raw = os.getenv(key)
    if raw is None or not raw.strip():
        return None
    value = raw.strip()
    if not value.isascii() or not value.isdigit() or int(value) < 1:
        raise ValueError(
            f"Invalid value for '{key}': {raw!r} — use a positive whole number "
            "of tokens (for example 8192)."
        )
    return int(value)


def _env_positive_int(key: str, default: int) -> int:
    """مثلِ ``_env_optional_positive_int``، ولی مقدارِ نبوده/خالی ``default`` است."""
    value = _env_optional_positive_int(key)
    return default if value is None else value


LLM_MAX_OUTPUT_TOKENS: int = _env_positive_int(
    "LLM_MAX_OUTPUT_TOKENS", DEFAULT_LLM_MAX_OUTPUT_TOKENS
)

# قدم اول (Task Analysis) از هیچ‌کدام از این تنظیم‌ها استفاده نمی‌کند: برنامه
# برای آن هیچ سقفِ توکنِ خروجی‌ای نمی‌فرستد (کلیدِ max_tokens از درخواست حذف
# می‌شود) و فقط سقف‌های خودِ ارائه‌دهنده/مدل/context/gateway برقرارند.
# LLM_MAX_OUTPUT_TOKENS_TASK_ANALYSIS دیگر خوانده نمی‌شود.

# ── Swagger snapshot refresh ──────────────────────────────────────────────────
# تعریف و پیش‌فرض‌ها در src/swagger_settings.py است (مستقل از LLM، برای همگام‌سازیِ روزانه)؛
# همان نام‌ها این‌جا هم برای سازگاری در دسترس‌اند.
from src.swagger_settings import (  # noqa: E402, F401 — re-export
    SWAGGER_CONNECT_TIMEOUT_SECONDS,
    SWAGGER_READ_TIMEOUT_SECONDS,
)

# ── Jira (اختیاری — ورودیِ تسک از یک issue در قدمِ اول) ──────────────────────
# همه اختیاری‌اند: بدونِ آن‌ها ویزارد با توصیفِ دستی کار می‌کند و فقط دریافتِ
# issue خطای روشنِ پیکربندی می‌دهد. اعتبارسنجی و خواندنِ مقدارها در
# src/task_sources/jira/settings.py است (لحظه‌ی استفاده، نه لحظه‌ی import).
#   JIRA_AUTH_METHOD  adfs (پیش‌فرض: SAML 2.0 + فرمِ ADFS با نام کاربری/رمز) | pat
#   JIRA_SSO_URL      رمز فقط به همین میزبانِ ADFS فرستاده می‌شود
#   JIRA_TOKEN        Personal Access Token — فقط برای JIRA_AUTH_METHOD=pat
#   JIRA_CA_BUNDLE    فایلِ PEM برای تأییدِ گواهی (jira.dotin.ir زنجیره‌ی ناقص
#                     می‌فرستد)؛ خالی = همان پیش‌فرضِ certifi. تأیید هرگز خاموش نمی‌شود.
JIRA_BASE_URL: str = os.getenv("JIRA_BASE_URL", "")
JIRA_SSO_URL: str = os.getenv("JIRA_SSO_URL", "")
JIRA_AUTH_METHOD: str = os.getenv("JIRA_AUTH_METHOD", "adfs")
JIRA_USERNAME: str = os.getenv("JIRA_USERNAME", "")
JIRA_PASSWORD: str = os.getenv("JIRA_PASSWORD", "")
JIRA_TOKEN: str = os.getenv("JIRA_TOKEN", "")
JIRA_CA_BUNDLE: str = os.getenv("JIRA_CA_BUNDLE", "")
JIRA_CONNECT_TIMEOUT_SECONDS: float = float(os.getenv("JIRA_CONNECT_TIMEOUT_SECONDS", "10"))
JIRA_READ_TIMEOUT_SECONDS: float = float(os.getenv("JIRA_READ_TIMEOUT_SECONDS", "60"))
# سقفِ حجمِ هر پیوست (بایت) و سقفِ متنِ استخراج‌شده از هر پیوست (کاراکتر).
JIRA_MAX_ATTACHMENT_BYTES: int = int(os.getenv("JIRA_MAX_ATTACHMENT_BYTES", str(10 * 1024 * 1024)))
JIRA_MAX_ATTACHMENT_CHARS: int = int(os.getenv("JIRA_MAX_ATTACHMENT_CHARS", "100000"))
# بودجه‌ی کلِ متنِ پیوست‌های یک issue (کاراکتر، به ترتیبِ پیوست‌ها در Jira). بدونِ آن
# چند پیوستِ بزرگ می‌توانستند یک تسکِ کوچک را به درخواستی چندصدهزار کاراکتری
# تبدیل کنند. Description و Commentها هرگز در این بودجه حساب یا بریده نمی‌شوند.
JIRA_MAX_TOTAL_ATTACHMENT_CHARS: int = int(os.getenv("JIRA_MAX_TOTAL_ATTACHMENT_CHARS", "200000"))
# تنها مسیر نوشتنِ Jira (کامنت/transition/اتچمنتِ نتیجه‌ی Batch) با این فلگ باز می‌شود.
# بقیه‌ی کد عمداً فقط GET میفرستد؛ پیشفرض خاموش است تا نوشتنِ ناخواسته ممکن نباشد.
JIRA_WRITES_ENABLED: bool = _env_bool("JIRA_WRITES_ENABLED", False)

# ── Podium access token (اختیاری — فقط برای اجرای Newman در Batch) ─────────────
# توکنِ دسترسی با POST {"refreshToken": ...} به PODIUM_TOKEN_REFRESH_URL گرفته
# می‌شود؛ فقط در حافظه می‌ماند و در زمانِ اجرا به Newman داده می‌شود. اعتبارسنجی
# در src/auth/token_provider.py است (لحظه‌ی استفاده، نه لحظه‌ی import).
#   PODIUM_TOKEN_REFRESH_URL  فقط https:// — تأییدِ گواهی هرگز خاموش نمی‌شود
#   PODIUM_REFRESH_TOKEN      ثابت؛ result.refreshToken ِ پاسخ هرگز جایش نمی‌نشیند
#   PODIUM_TOKEN_CA_BUNDLE    فایلِ PEM برای تأییدِ گواهی؛ خالی = پیش‌فرضِ certifi
#   PODIUM_TOKEN_ALLOW_INSECURE_HTTP  فقط "true" یک آدرسِ http:// را می‌پذیرد — فقط برای
#                             Devِ ایزوله‌ی تأییدشده (HTTP رمزگذاری ندارد)؛ خامِ اینجا،
#                             اعتبارسنجیِ سخت‌گیرانه در token_provider (مقدارِ نامعتبر = خطا)
PODIUM_TOKEN_REFRESH_URL: str = os.getenv("PODIUM_TOKEN_REFRESH_URL", "")
PODIUM_REFRESH_TOKEN: str = os.getenv("PODIUM_REFRESH_TOKEN", "")
PODIUM_TOKEN_CA_BUNDLE: str = os.getenv("PODIUM_TOKEN_CA_BUNDLE", "")
PODIUM_TOKEN_ALLOW_INSECURE_HTTP: str = os.getenv("PODIUM_TOKEN_ALLOW_INSECURE_HTTP", "")
PODIUM_TOKEN_CONNECT_TIMEOUT_SECONDS: float = float(
    os.getenv("PODIUM_TOKEN_CONNECT_TIMEOUT_SECONDS", "10")
)
PODIUM_TOKEN_READ_TIMEOUT_SECONDS: float = float(
    os.getenv("PODIUM_TOKEN_READ_TIMEOUT_SECONDS", "30")
)

# ── Embedding ─────────────────────────────────────────────────────────────────
EMBEDDING_BASE_URL: str = _require("EMBEDDING_BASE_URL")
EMBEDDING_MODEL: str = _require("EMBEDDING_MODEL")
EMBEDDING_API_KEY: str = _require("EMBEDDING_API_KEY")

# ── Custom Headers ────────────────────────────────────────────────────────────
CLIENT_ID: str = _require("CLIENT_ID")

# ── Checkpointer ──────────────────────────────────────────────────────────────
# backend: sqlite (توسعه/تست/single-node) | redis (production/multi-node)
CHECKPOINTER_BACKEND: str = os.getenv("CHECKPOINTER_BACKEND", "sqlite")
CHECKPOINTER_SQLITE_PATH: str = os.getenv("CHECKPOINTER_SQLITE_PATH", "checkpoints.db")

# ── Redis Checkpointer ────────────────────────────────────────────────────────
# credentials (username/password) باید داخل URL باشند:
#   redis://localhost:6379                        بدون احراز هویت
#   redis://:password@localhost:6379              فقط password
#   redis://username:password@localhost:6379      username + password
#   redis://username:@localhost:6379              فقط username
REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379")

# ── Observability (LangFuse) ────────────────────────────────────────────────────────
LANGFUSE_ENABLED: bool = os.getenv("LANGFUSE_ENABLED", "false").lower() in ("true", "1", "yes")
LANGFUSE_PUBLIC_KEY: str = os.getenv("LANGFUSE_PUBLIC_KEY", "")
LANGFUSE_SECRET_KEY: str = os.getenv("LANGFUSE_SECRET_KEY", "")
LANGFUSE_HOST: str = os.getenv("LANGFUSE_HOST", "http://localhost:3000")