from __future__ import annotations

from types import SimpleNamespace

from src.testcase_box.models import (
    TEST_LIBRARY_SOURCE_BATCH,
    TEST_LIBRARY_SOURCE_SINGLE_ISSUE,
)
from src.testcase_box.storage import BoxStore
from src.testcase_box.test_library import (
    record_batch_execution,
    record_wizard_run,
    record_wizard_step,
)


def test_upsert_and_list_test_library_records(tmp_path):
    db = tmp_path / "box.sqlite3"
    with BoxStore.open(db) as store:
        rec = store.upsert_test_library_record(
            source_kind=TEST_LIBRARY_SOURCE_SINGLE_ISSUE,
            source_ref="wf1:step:1:seq:1",
            title="Step 1: Login",
            status="COMPLETED",
            summary={"step": 1, "workflow_run_id": "wf1"},
            collection={"info": {"name": "col"}},
        )
        assert rec.id > 0
        assert rec.collection == {"info": {"name": "col"}}

        updated = store.upsert_test_library_record(
            source_kind=TEST_LIBRARY_SOURCE_SINGLE_ISSUE,
            source_ref="wf1:step:1:seq:1",
            title="Step 1: Login updated",
            status="FAILED",
            summary={"step": 1, "error": "boom"},
            collection=None,
        )
        assert updated.id == rec.id
        assert updated.status == "FAILED"
        assert updated.title == "Step 1: Login updated"
        assert updated.collection is None

        store.upsert_test_library_record(
            source_kind=TEST_LIBRARY_SOURCE_BATCH,
            source_ref="exec-1",
            title="ISSUE-1 [batch]",
            status="PASS",
            summary={"issue_key": "ISSUE-1"},
        )

        all_records = store.list_test_library_records()
        assert len(all_records) == 2
        wizard_only = store.list_test_library_records(
            source_kind=TEST_LIBRARY_SOURCE_SINGLE_ISSUE
        )
        assert len(wizard_only) == 1
        assert wizard_only[0].source_kind == TEST_LIBRARY_SOURCE_SINGLE_ISSUE


def test_record_wizard_run_is_single_record_per_run(tmp_path):
    db = tmp_path / "box.sqlite3"
    record_wizard_run(
        box_db_path=db,
        run_id="wf-123",
        status="COMPLETED",
        title="My task",
        summary={
            "workflow_run_id": "wf-123",
            "last_step": 1,
            "last_status": "COMPLETED",
            "steps": {"1": {"status": "COMPLETED", "error": ""}},
        },
    )
    record_wizard_run(
        box_db_path=db,
        run_id="wf-123",
        status="COMPLETED",
        title="My task",
        summary={
            "workflow_run_id": "wf-123",
            "last_step": 4,
            "last_status": "COMPLETED",
            "steps": {
                "1": {"status": "COMPLETED", "error": ""},
                "4": {"status": "COMPLETED", "error": ""},
            },
            "has_postman_collection": True,
        },
        collection={"info": {"name": "generated"}},
    )

    with BoxStore.open(db) as store:
        records = store.list_test_library_records(
            source_kind=TEST_LIBRARY_SOURCE_SINGLE_ISSUE
        )
    assert len(records) == 1
    rec = records[0]
    assert rec.source_ref == "wf-123"
    assert rec.status == "COMPLETED"
    assert rec.title == "My task"
    assert rec.collection == {"info": {"name": "generated"}}
    assert rec.summary["last_step"] == 4
    assert rec.summary["steps"]["4"]["status"] == "COMPLETED"


def test_record_wizard_step_backward_compat_writes_run_record(tmp_path):
    db = tmp_path / "box.sqlite3"
    record_wizard_step(
        box_db_path=db,
        run_id="wf-123",
        step=4,
        sequence=2,
        status="COMPLETED",
        title="Step 4: Postman",
        summary={"task_description": "desc"},
        collection={"info": {"name": "generated"}},
    )
    with BoxStore.open(db) as store:
        records = store.list_test_library_records()
    assert len(records) == 1
    rec = records[0]
    assert rec.source_kind == TEST_LIBRARY_SOURCE_SINGLE_ISSUE
    assert rec.source_ref == "wf-123"
    assert rec.status == "COMPLETED"
    assert rec.collection == {"info": {"name": "generated"}}
    assert rec.summary["workflow_run_id"] == "wf-123"
    assert rec.summary["last_step"] == 4


def test_record_batch_execution_helper(tmp_path):
    db = tmp_path / "box.sqlite3"
    execution = SimpleNamespace(
        id="exec-123",
        batch_id="batch-abc",
        issue_key="PODIUM-1",
        attempt=1,
        status="FAIL",
        review_status="NEEDS_REVIEW",
        error_kind="NEWMAN",
        error_stage="newman",
        error_message="failed",
        trigger="INITIAL",
        phase="DONE",
        started_at="2026-01-01T00:00:00Z",
        finished_at="2026-01-01T00:01:00Z",
        updated_at="2026-01-01T00:01:00Z",
        duration_ms=60000,
        artifact_dir="/tmp/art",
        newman_report_path=None,
        request_collection_path=None,
    )
    record_batch_execution(execution, box_db_path=db)
    with BoxStore.open(db) as store:
        records = store.list_test_library_records(
            source_kind=TEST_LIBRARY_SOURCE_BATCH
        )
    assert len(records) == 1
    rec = records[0]
    assert rec.source_ref == "exec-123"
    assert rec.status == "FAIL"
    assert rec.summary["issue_key"] == "PODIUM-1"
    assert rec.summary["batch_id"] == "batch-abc"


def test_add_test_library_record_to_collection_is_idempotent(tmp_path):
    db = tmp_path / "box.sqlite3"
    with BoxStore.open(db) as store:
        rec = store.upsert_test_library_record(
            source_kind=TEST_LIBRARY_SOURCE_SINGLE_ISSUE,
            source_ref="wf1",
            title="Run 1",
            status="COMPLETED",
            summary={"last_step": 5, "workflow_run_id": "wf1"},
            collection={"info": {"name": "col"}},
        )
        c1 = store.add_test_library_record_to_collection(rec.id)
        c2 = store.add_test_library_record_to_collection(rec.id)
        assert c1.id == c2.id
        assert c1.source_record_id == rec.id
        assert c1.title == "Run 1"
        assert c1.collection == {"info": {"name": "col"}}
        items = store.list_test_collection_records()
        assert len(items) == 1
        assert items[0].source_ref == "wf1"
        assert items[0].origin == "TEST_LIBRARY"


def test_add_postman_collection_to_collection(tmp_path):
    db = tmp_path / "box.sqlite3"
    with BoxStore.open(db) as store:
        rec = store.add_postman_collection_to_collection(
            title="My Postman",
            collection={"info": {"name": "My Postman"}, "item": []},
            summary={"filename": "my.postman_collection.json"},
            source_ref="postman:my.postman_collection.json:My Postman",
        )
        assert rec.origin == "POSTMAN"
        assert rec.source_record_id is None
        assert rec.source_kind == "POSTMAN_COLLECTION"
        assert rec.collection["info"]["name"] == "My Postman"
        items = store.list_test_collection_records()
        assert len(items) == 1
        assert items[0].origin == "POSTMAN"


def test_delete_test_collection_record(tmp_path):
    db = tmp_path / "box.sqlite3"
    with BoxStore.open(db) as store:
        rec = store.add_postman_collection_to_collection(
            title="To delete",
            collection={"info": {"name": "To delete"}, "item": []},
            source_ref="postman:delete-me",
        )
        assert store.delete_test_collection_record(rec.id) is True
        assert store.list_test_collection_records() == []
        assert store.delete_test_collection_record(rec.id) is False
