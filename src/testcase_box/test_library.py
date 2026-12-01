"""??? ???????? Test Library ???? wizard ???issue ? ????? Batch.

??? ????? ??? ?????/??? ?? ????? ??????? ???? ?? UI/runner ????? ??????.
????? ?? Box DB best-effort ??? ?? ???? ???? ???? ?? ?????.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from src.testcase_box.db import DEFAULT_DB_PATH
from src.testcase_box.models import (
    TEST_LIBRARY_SOURCE_BATCH,
    TEST_LIBRARY_SOURCE_SINGLE_ISSUE,
)
from src.testcase_box.storage import BoxStore

logger = logging.getLogger(__name__)

MAX_COLLECTION_BYTES = 2_000_000


def _safe_read_json(path: str | Path | None) -> dict[str, Any] | None:
    if not path:
        return None
    try:
        candidate = Path(path)
        if not candidate.exists() or not candidate.is_file():
            return None
        if candidate.stat().st_size > MAX_COLLECTION_BYTES:
            return None
        payload = json.loads(candidate.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None
    return payload if isinstance(payload, dict) else None


def _batch_collection(execution: Any) -> tuple[dict[str, Any] | None, str]:
    """Only import a collection, never a Newman report/result as collection data."""
    for field in ("collection_path", "request_collection_path"):
        path = getattr(execution, field, None)
        payload = _safe_read_json(path)
        if (
            payload is not None
            and isinstance(payload.get("info"), dict)
            and isinstance(payload.get("item"), list)
        ):
            return payload, str(path)
    return None, ""


def record_wizard_run(
    *,
    box_db_path: Path | str = DEFAULT_DB_PATH,
    run_id: str,
    status: str,
    title: str,
    summary: dict[str, Any] | None = None,
    collection: dict[str, Any] | None = None,
) -> None:
    """???/??????????? ?? ????? ???? ???? ?? ????? wizard ???issue (best-effort)."""
    source_ref = str(run_id).strip()
    if not source_ref:
        return
    payload = dict(summary or {})
    payload.setdefault("workflow_run_id", source_ref)
    try:
        with BoxStore.open(box_db_path) as store:
            store.upsert_test_library_record(
                source_kind=TEST_LIBRARY_SOURCE_SINGLE_ISSUE,
                source_ref=source_ref,
                title=title,
                status=status,
                summary=payload,
                collection=collection,
            )
    except Exception:  # noqa: BLE001
        logger.warning("Failed to record wizard test library entry", exc_info=True)


def record_wizard_step(
    *,
    box_db_path: Path | str = DEFAULT_DB_PATH,
    run_id: str,
    step: int,
    sequence: int | None = None,
    status: str,
    title: str,
    summary: dict[str, Any] | None = None,
    collection: dict[str, Any] | None = None,
) -> None:
    """??????? ??????: ????? wizard ?? ??????? ?? ????? ??????? ?? run ??? ??????."""
    payload = dict(summary or {})
    payload.setdefault("last_step", int(step))
    payload.setdefault("last_status", status)
    if sequence is not None:
        payload.setdefault("last_sequence", int(sequence))
    record_wizard_run(
        box_db_path=box_db_path,
        run_id=run_id,
        status=status,
        title=title,
        summary=payload,
        collection=collection,
    )


def record_batch_execution(
    execution: Any,
    *,
    box_db_path: Path | str = DEFAULT_DB_PATH,
) -> None:
    """ثبت/به‌روزرسانی رکورد اجرای Batch در Test Library (best-effort)."""
    try:
        execution_id = str(getattr(execution, "id", "") or "").strip()
        if not execution_id:
            return
        batch_id = str(getattr(execution, "batch_id", "") or "").strip()
        issue_key = str(getattr(execution, "issue_key", "") or "").strip()
        attempt = getattr(execution, "attempt", None)
        status = str(getattr(execution, "status", "") or "UNKNOWN").strip() or "UNKNOWN"
        title = issue_key or execution_id
        if batch_id:
            title = f"{issue_key or 'Batch issue'} [{batch_id[:8]}]"
        collection, collection_path = _batch_collection(execution)
        summary: dict[str, Any] = {
            "batch_id": batch_id,
            "issue_key": issue_key,
            "execution_id": execution_id,
            "attempt": attempt,
            "status": status,
            "review_status": getattr(execution, "review_status", None),
            "error_kind": getattr(execution, "error_kind", None),
            "error_stage": getattr(execution, "error_stage", None),
            "error_message": getattr(execution, "error_message", None),
            "trigger": getattr(execution, "trigger", None),
            "phase": getattr(execution, "phase", None),
            "started_at": getattr(execution, "started_at", None),
            "finished_at": getattr(execution, "finished_at", None),
            "updated_at": getattr(execution, "updated_at", None),
            "duration_ms": getattr(execution, "duration_ms", None),
            "artifact_dir": getattr(execution, "artifact_dir", None),
            "newman_report_path": getattr(execution, "newman_report_path", None),
            "request_collection_path": getattr(execution, "request_collection_path", None),
            "collection_path": collection_path or getattr(execution, "collection_path", None),
            "newman_result_path": getattr(execution, "newman_result_path", None),
            "newman_run_id": getattr(execution, "newman_run_id", None),
            "newman_status": getattr(execution, "newman_status", None),
        }
        with BoxStore.open(box_db_path) as store:
            store.upsert_test_library_record(
                source_kind=TEST_LIBRARY_SOURCE_BATCH,
                source_ref=execution_id,
                title=title,
                status=status,
                summary=summary,
                collection=collection,
            )
    except Exception:  # noqa: BLE001
        logger.warning("Failed to record batch test library entry", exc_info=True)


def repair_batch_execution_collections(
    executions: Iterable[Any], *, box_db_path: Path | str = DEFAULT_DB_PATH
) -> tuple[int, int]:
    """Fill missing collections in existing records/copies without changing run history."""
    records_repaired = copies_repaired = 0
    with BoxStore.open(box_db_path) as store:
        for execution in executions:
            collection, path = _batch_collection(execution)
            execution_id = str(getattr(execution, "id", "") or "").strip()
            if collection is None or not execution_id:
                continue
            records, copies = store.restore_batch_execution_collection(
                execution_id, collection, collection_path=path
            )
            records_repaired += records
            copies_repaired += copies
    return records_repaired, copies_repaired


__all__ = [
    "record_batch_execution", "record_wizard_run", "record_wizard_step",
    "repair_batch_execution_collections",
]
