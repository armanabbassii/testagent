"""
src/batch_testing/jira_report.py — نوشتنِ خلاصهٔ Newman روی issueهای Jira

پس از آنکه اجرا در BatchStore تثبیت شد، خلاصهٔ همان ``result.json`` که در Run
History نمایش داده میشود بهعنوان کامنت روی تسک میرود، ``result.json`` پیوست میشود
و تسک بسته به نتیجهٔ Newman به ستون ``PO Check (Done)`` یا ``Doing`` منتقل میشود.
ستونها بهصورت پویا از پیکربندیِ بُرد خوانده و transition مناسبِ همان issue انتخاب
میشود؛ هیچ transition ID ثابتی در کد وجود ندارد.

همهٔ نوشتها best-effortاند: خطای Jira وضعیتِ اجرای Batch را تغییر نمیدهد، ولی
گزارش میشود تا بیصدا نماند.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from src.batch_testing.discovery import normalize_name
from src.task_sources.jira.errors import JiraResponseError
from src.task_sources.jira.write import JiraWriteClient

LOGGER = logging.getLogger("batch_testing.jira_report")

PASS_COLUMN = "PO Check (Done)"
FAIL_COLUMN = "Doing"
CAPTION = "Test case results (from result.json)"


@dataclass(frozen=True)
class JiraSyncReport:
    comment_posted: bool = False
    attachment_uploaded: bool = False
    transition_id: str = ""
    skipped_reason: str = ""
    errors: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.errors and not self.skipped_reason


def _integer(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _requests(result: dict[str, Any]) -> list[dict[str, Any]]:
    items = result.get("requests")
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, dict)]


def _effective_assertions(request: dict[str, Any]) -> list[dict[str, Any]]:
    items = request.get("assertions")
    if not isinstance(items, list):
        return []
    return [
        item
        for item in items
        if isinstance(item, dict) and not item.get("skipped")
    ]


def passed_test_case_count(result: dict[str, Any]) -> int | None:
    """همان سنجش Run History: درخواستِ اجراشده با حداقل یک assertionِ Pass."""
    requests = _requests(result)
    if not requests and not isinstance(result.get("requests"), list):
        return None
    count = 0
    for request in requests:
        if not request.get("executed") or request.get("skipped"):
            continue
        if "completed" in request and not request.get("completed"):
            continue
        if request.get("errors"):
            continue
        assertions = _effective_assertions(request)
        if assertions and all(item.get("passed") is True for item in assertions):
            count += 1
    return count


def result_counts(result: dict[str, Any]) -> dict[str, int | None]:
    """اعدادِ کامنت — تحلیلِ result.json نه مقدارِ دلخواهِ دیگری."""
    stats = result.get("stats") if isinstance(result.get("stats"), dict) else {}
    requests = _requests(result)
    all_assertions = [item for request in requests for item in _effective_assertions(request)]
    return {
        "requests_executed": _integer(stats.get("requests_executed"))
        if _integer(stats.get("requests_executed")) is not None
        else sum(1 for request in requests if request.get("executed")),
        "assertions_total": _integer(stats.get("assertions_total"))
        if _integer(stats.get("assertions_total")) is not None
        else len(all_assertions),
        "assertions_failed": _integer(stats.get("assertions_failed"))
        if _integer(stats.get("assertions_failed")) is not None
        else sum(1 for item in all_assertions if item.get("passed") is not True),
        "passed_test_cases": passed_test_case_count(result),
    }


def load_result_payload(path: Path | str) -> dict[str, Any] | None:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError):
        return None
    return (
        payload
        if isinstance(payload, dict)
        and isinstance(payload.get("stats"), dict)
        and isinstance(payload.get("requests"), list)
        else None
    )


def build_result_comment(result: dict[str, Any]) -> str:
    """متنِ دقیقِ کامنت — همان فیلدهای نمایشدادهشده در Run History."""
    counts = result_counts(result)
    requests = counts["requests_executed"]
    assertions = counts["assertions_total"]
    failed = counts["assertions_failed"]
    passed = counts["passed_test_cases"]

    lines: list[str] = [
        "موارد تست تسک، بررسی شد.",
        "— ثبت‌شده توسط دستیار هوش مصنوعی تست نرم افزار",
        "",
    ]
    if failed:
        lines.append(f"{failed} assertion(s) failed.")
        lines.append("")
    lines.append(
        f"Requests: {requests if requests is not None else ''} | "
        f"Assertions: {assertions if assertions is not None else ''} | "
        f"Failed assertions: {failed if failed is not None else ''}"
    )
    lines.append("")
    lines.append(f"Passed test cases: {passed if passed is not None else '—'}")
    if result.get("error_message") and not failed:
        lines.extend(["", str(result["error_message"])])
    if failed and _requests(result):
        lines.append("")
        lines.append(CAPTION)
    return "\n".join(lines)


def resolve_column_status_ids(
    writer: JiraWriteClient, board_id: int, column_name: str
) -> frozenset[str]:
    """ستونِ بُرد را دقیقاً (بدون حساسیت به حروف/فاصله) پیدا میکند."""
    wanted = normalize_name(column_name)
    matches = [
        (name, status_ids)
        for name, status_ids in writer.board_columns(board_id)
        if normalize_name(name) == wanted
    ]
    if len(matches) != 1:
        raise JiraResponseError(
            f"Board {board_id} has {len(matches)} columns matching {column_name!r}; "
            "exactly one is required for the Jira transition."
        )
    if not matches[0][1]:
        raise JiraResponseError("The target board column has no statuses.")
    return matches[0][1]


def choose_transition(
    transitions: list[dict[str, Any]],
    status_ids: frozenset[str],
    *,
    current_status_id: str = "",
) -> str:
    """اولین transitionای که به status ستونِ هدف میرود."""
    if current_status_id and current_status_id in status_ids:
        return ""
    candidates: list[tuple[str, str]] = []
    for transition in transitions:
        target = transition.get("to")
        if not isinstance(target, dict) or str(target.get("id") or "") not in status_ids:
            continue
        transition_id = str(transition.get("id") or "")
        if transition_id:
            candidates.append((transition_id, str(transition.get("name") or "")))
    if len(candidates) != 1:
        raise JiraResponseError(
            f"Expected one available transition into the target column, got {len(candidates)}."
        )
    return candidates[0][0]


def sync_execution_to_jira(
    writer: JiraWriteClient,
    *,
    board_id: int,
    issue_key: str,
    execution_id: str,
    result_path: Path | str,
    passed: bool,
    before_write: Callable[[], None] | None = None,
) -> JiraSyncReport:
    """کامنت + اتچمنت + transitionِbest-effort برای یک اجرای تثبیتشده."""
    result = load_result_payload(result_path)
    if result is None:
        return JiraSyncReport(skipped_reason="result.json is missing or malformed")

    journal = Path(result_path).parent / "jira_sync.json"
    previous: dict[str, Any] = {}
    if journal.exists():
        try:
            previous = json.loads(journal.read_text(encoding="utf-8"))
            if not isinstance(previous, dict) or previous.get("execution_id") != execution_id:
                previous = {}
        except (OSError, ValueError):
            return JiraSyncReport(errors=("sync journal is unreadable; refusing duplicate writes",))
    errors: list[str] = []
    comment_posted = bool(previous.get("comment_posted"))
    attachment_uploaded = bool(previous.get("attachment_uploaded"))
    transition_id = str(previous.get("transition_id") or "")

    def save() -> None:
        report = JiraSyncReport(
            comment_posted=comment_posted,
            attachment_uploaded=attachment_uploaded,
            transition_id=transition_id,
            errors=tuple(errors),
        )
        temporary = journal.with_suffix(".tmp")
        temporary.write_text(
            json.dumps({"execution_id": execution_id, **asdict(report)}, indent=2),
            encoding="utf-8",
        )
        temporary.replace(journal)

    def attempt(label: str, action: Any, *, write: bool = False) -> Any:
        # Ownership errors must escape, rather than becoming Jira best-effort warnings.
        if write and before_write is not None:
            before_write()
        try:
            return action()
        except Exception as exc:  # noqa: BLE001 — best-effort، وضعیتِ اجرا دستنخورده میماند
            errors.append(f"{label}: {type(exc).__name__}")
            LOGGER.warning("Jira %s failed for %s (%s)", label, issue_key, type(exc).__name__)
            return None

    comment = build_result_comment(result) + f"\n\nBatch execution: {execution_id}"
    if not comment_posted:
        already = attempt("comment lookup", lambda: writer.existing_comment_bodies(issue_key))
        if already is not None and comment in already:
            comment_posted = True  # از اجرای قبلی هست؛ دوباره نمینویسیم
        elif already is not None and attempt(
            "comment", lambda: writer.post_comment(issue_key, comment), write=True
        ) is not None:
            comment_posted = True
        save()

    column = PASS_COLUMN if passed else FAIL_COLUMN
    status_ids = attempt(
        "column lookup", lambda: resolve_column_status_ids(writer, board_id, column)
    )
    if status_ids and not transition_id:
        transitions = attempt("transition lookup", lambda: writer.transitions(issue_key))
        current = attempt("status lookup", lambda: writer.status_id(issue_key))
        if transitions is not None and current:
            target = attempt(
                "transition selection",
                lambda: choose_transition(
                    transitions, status_ids, current_status_id=str(current)
                ),
            )
            if target:
                if attempt(
                    "transition", lambda: writer.apply_transition(issue_key, target), write=True
                ):
                    transition_id = target
                    save()
        elif current == "":
            errors.append("status lookup: issue status is unknown")

    if not attachment_uploaded and attempt(
        "attachment", lambda: writer.upload_attachment(issue_key, result_path), write=True
    ):
        attachment_uploaded = True
    save()

    return JiraSyncReport(
        comment_posted=comment_posted,
        attachment_uploaded=attachment_uploaded,
        transition_id=transition_id,
        errors=tuple(errors),
    )


def publish_batch_execution(batch: Any, execution: Any, before_write: Callable[[], None]) -> None:
    """Default runner hook. No network or credentials are touched while disabled."""
    from src import config
    from src.batch_testing.artifacts import execution_artifacts

    if not config.JIRA_WRITES_ENABLED or not execution.newman_result_path:
        return
    artifacts = execution_artifacts(batch, execution)
    path = next((item.path for item in artifacts if item.name == "result.json"), None)
    if path is None or path != Path(execution.newman_result_path).resolve():
        LOGGER.warning("Jira sync skipped for %s: invalid result artifact path", execution.issue_key)
        return
    writer = JiraWriteClient.from_config()
    try:
        report = sync_execution_to_jira(
            writer,
            board_id=batch.board_id,
            issue_key=execution.issue_key,
            execution_id=execution.id,
            result_path=path,
            passed=execution.newman_status == "PASS",
            before_write=before_write,
        )
    finally:
        writer.close()
    if not report.ok:
        LOGGER.warning(
            "Jira sync incomplete for %s: %s",
            execution.issue_key, report.skipped_reason or ", ".join(report.errors),
        )


__all__ = [
    "CAPTION",
    "FAIL_COLUMN",
    "PASS_COLUMN",
    "JiraSyncReport",
    "build_result_comment",
    "choose_transition",
    "load_result_payload",
    "passed_test_case_count",
    "resolve_column_status_ids",
    "result_counts",
    "sync_execution_to_jira",
]
