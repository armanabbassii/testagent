"""
src/task_sources/jira/write.py — تنها مسیرِ نوشتنِ صریحِ Jira

جدا از JiraClientِ فقطخواندنی است و فقط وقتی ساخته میشود که
``JIRA_WRITES_ENABLED=true`` باشد. همان نشست/احرازِ JiraClient را به کار میگیرد،
پس خطاهای تایپدار، re-authِ تکبار و ممنوعیتِ ارسال به میزبانِ دیگر دستنخوردهاند.
کاری که اینجا میشود تنها سه موردِ لازمِ Batch است: کامنت، transition و اتچمنت.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.task_sources.jira.agile import board_configuration
from src.task_sources.jira.client import API, JiraClient
from src.task_sources.jira.errors import JiraResponseError, JiraWriteDisabledError
from src.task_sources.jira.settings import JiraSettings

ATTACHMENT_HEADER = "X-Atlassian-Token"


class JiraWriteClient:
    """کلاینتِ نوشتنِ نتیجهٔ Batch — خاموش پیشفرض، با نشستِ JiraClient."""

    def __init__(self, client: JiraClient) -> None:
        self._client = client
        if not client.settings.writes_enabled:
            raise JiraWriteDisabledError(
                "Jira writes are disabled; set JIRA_WRITES_ENABLED=true to allow "
                "batch result comments, transitions and attachments."
            )

    @classmethod
    def from_config(cls) -> JiraWriteClient:
        """کلاینتِ تازهای از تنظیماتِ محیط — پیش از ساختن، فلگ را بررسی میکند."""
        settings = JiraSettings.from_config().validate()
        return cls(JiraClient(settings))

    # ── خواندنِ لازم برای نگاشت ──────────────────────────────────────────────
    def status_id(self, issue_key: str) -> str:
        body = self._client.issue(issue_key, fields="status")
        status = body.get("fields", {}).get("status")
        return str(status.get("id") or "") if isinstance(status, dict) else ""

    def transitions(self, issue_key: str) -> list[dict[str, Any]]:
        body = self._client.get_json(f"{API}/issue/{issue_key}/transitions")
        items = body.get("transitions") if isinstance(body, dict) else None
        if not isinstance(items, list):
            raise JiraResponseError(
                f"Jira returned a malformed transition list for {issue_key}."
            )
        return [item for item in items if isinstance(item, dict)]

    def board_columns(self, board_id: int) -> list[tuple[str, frozenset[str]]]:
        return [
            (column.name, column.status_ids)
            for column in board_configuration(self._client, board_id).columns
        ]

    def existing_comment_bodies(self, issue_key: str) -> list[str]:
        return [str(item.get("body") or "") for item in self._client.comments(issue_key)]

    # ── نوشتن ─────────────────────────────────────────────────────────────────
    def post_comment(self, issue_key: str, body: str) -> dict[str, Any]:
        response = self._write(
            "POST", f"{API}/issue/{issue_key}/comment", json={"body": body}
        )
        try:
            created = self._client._decode(response)
        finally:
            response.close()
        if not isinstance(created, dict) or not created.get("id"):
            raise JiraResponseError(f"Jira did not confirm the comment on {issue_key}.")
        return created

    def apply_transition(self, issue_key: str, transition_id: str) -> bool:
        response = self._write(
            "POST",
            f"{API}/issue/{issue_key}/transitions",
            json={"transition": {"id": str(transition_id)}},
        )
        response.close()
        return True

    def upload_attachment(self, issue_key: str, path: Path | str) -> dict[str, Any]:
        source = Path(path)
        if source.stat().st_size > self._client.settings.max_attachment_bytes:
            raise JiraResponseError("The result attachment exceeds JIRA_MAX_ATTACHMENT_BYTES.")
        data = source.read_bytes()
        response = self._write(
            "POST",
            f"{API}/issue/{issue_key}/attachments",
            files={"file": (source.name, data, "application/json")},
            headers={ATTACHMENT_HEADER: "no-check"},
        )
        try:
            created = self._client._decode(response)
        finally:
            response.close()
        items = created if isinstance(created, list) else None
        if not items or not isinstance(items[0], dict) or not items[0].get("id"):
            raise JiraResponseError(f"Jira did not confirm the attachment on {issue_key}.")
        return items[0]

    def _write(self, method: str, path: str, **kwargs: Any) -> Any:
        if not self._client.settings.writes_enabled:
            raise JiraWriteDisabledError("Jira writes are disabled.")
        return self._client._authenticated_request(method, path, **kwargs)

    def close(self) -> None:
        self._client.session.close()


__all__ = ["JiraWriteClient"]
