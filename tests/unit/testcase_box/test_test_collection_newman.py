from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field

from src.testcase_box.storage import BoxStore


@dataclass
class _FakeStats:
    requests_executed: int = 1
    assertions_total: int = 2
    assertions_failed: int = 0


@dataclass
class _FakeArtifacts:
    html_report: str = ""
    json_report: str = ""
    stdout_log: str = ""
    stderr_log: str = ""
    result_json: str = ""


@dataclass
class _FakeResult:
    status: str = "PASS"
    error_message: str = ""
    error_kind: str = ""
    stats: _FakeStats = field(default_factory=_FakeStats)
    artifacts: _FakeArtifacts = field(default_factory=_FakeArtifacts)


def test_run_test_collection_with_newman_runs_records_with_collection(tmp_path, monkeypatch):
    import ui.box_app as box_app

    db = tmp_path / "box.sqlite3"
    monkeypatch.setattr(box_app, "DB_PATH", db)

    with BoxStore.open(db) as store:
        store.add_postman_collection_to_collection(
            title="Imported",
            collection={"info": {"name": "Imported"}, "item": []},
            source_ref="postman:imported",
        )
        lib = store.upsert_test_library_record(
            source_kind="SINGLE_ISSUE_WIZARD",
            source_ref="wf1",
            title="Lib run",
            status="COMPLETED",
            summary={"workflow_run_id": "wf1"},
            collection={"info": {"name": "Lib"}, "item": []},
        )
        store.add_test_library_record_to_collection(lib.id)
        records = store.list_test_collection_records()

    calls = []

    class _FakeEngine:
        def run(self, request):
            calls.append(request)
            out = request.output_dir
            out.mkdir(parents=True, exist_ok=True)
            html = out / "newman-report.html"
            html.write_text("<html>ok</html>", encoding="utf-8")
            return _FakeResult(artifacts=_FakeArtifacts(html_report=str(html)))

    class _FakeToken:
        value = "test-access-token"

    class _FakeTokenProvider:
        def fetch(self):
            return _FakeToken()

    monkeypatch.setattr("src.test_execution.newman.NewmanExecutionEngine", _FakeEngine)
    monkeypatch.setattr("src.auth.TokenProvider", _FakeTokenProvider)

    results = box_app._run_test_collection_with_newman(records)

    assert len(results) == 2
    assert all(r["status"] == "PASS" for r in results)
    assert {r["origin"] for r in results} == {"postman", "test records"}
    assert len(calls) == 2
    assert all(c.access_token == "test-access-token" for c in calls)


def test_run_test_collection_with_newman_skips_missing_collection(tmp_path, monkeypatch):
    import ui.box_app as box_app

    db = tmp_path / "box.sqlite3"
    monkeypatch.setattr(box_app, "DB_PATH", db)

    with BoxStore.open(db) as store:
        rec = store.upsert_test_library_record(
            source_kind="SINGLE_ISSUE_WIZARD",
            source_ref="wf2",
            title="No collection",
            status="COMPLETED",
            summary={"workflow_run_id": "wf2"},
            collection=None,
        )
        store.add_test_library_record_to_collection(rec.id)
        records = store.list_test_collection_records()

    monkeypatch.setattr(
        "src.test_execution.newman.NewmanExecutionEngine",
        lambda: (_ for _ in ()).throw(AssertionError("should not run")),
    )

    results = box_app._run_test_collection_with_newman(records)

    assert len(results) == 1
    assert results[0]["status"] == "SKIPPED"
    assert "No Postman collection" in results[0]["message"]


def test_generated_batch_collection_can_be_rerun_with_newman(tmp_path, monkeypatch):
    from types import SimpleNamespace

    import ui.box_app as box_app
    from src.testcase_box.test_library import record_batch_execution

    db = tmp_path / "box.sqlite3"
    monkeypatch.setattr(box_app, "DB_PATH", db)
    collection = {
        "info": {"name": "Batch generated"},
        "item": [{"name": "Check", "request": {"method": "GET", "url": "https://example.test"}}],
    }
    path = tmp_path / "collection.json"
    path.write_text(json.dumps(collection), encoding="utf-8")
    record_batch_execution(
        SimpleNamespace(
            id="batch-execution", batch_id="batch-1", issue_key="DEMO-1",
            status="PASS", collection_path=str(path),
        ),
        box_db_path=db,
    )
    with BoxStore.open(db) as store:
        source = store.list_test_library_records()[0]
        copied = store.add_test_library_record_to_collection(source.id)
    seen = []

    class Engine:
        def run(self, request):
            seen.append(json.loads(request.collection_path.read_text(encoding="utf-8")))
            return _FakeResult()

    monkeypatch.setattr("src.test_execution.newman.NewmanExecutionEngine", Engine)
    monkeypatch.setattr("src.auth.TokenProvider", _FakeTokenProvider)
    results = box_app._run_test_collection_with_newman([copied])
    assert len(results) == 1
    assert results[0]["status"] == "PASS"
    assert len(seen) == 1
    assert seen[0]["item"] == collection["item"]


def _seed_two_collections(tmp_path, monkeypatch):
    db = tmp_path / "box.sqlite3"
    monkeypatch.setattr(box_app_module(), "DB_PATH", db)
    with BoxStore.open(db) as store:
        ids = []
        for name in ("first", "second"):
            record = store.add_postman_collection_to_collection(
                title=name,
                collection={"info": {"name": name}, "item": []},
                source_ref=f"postman:{name}",
            )
            ids.append(record.id)
        records = store.list_test_collection_records()
    return db, records, ids


def box_app_module():
    import ui.box_app as box_app

    return box_app


class _FakeToken:
    value = "test-access-token"


class _FakeTokenProvider:
    def fetch(self):
        return _FakeToken()


def _persisted_statuses(db):
    paths = list((db.parent / "test_collection_runs").glob("*/run_record.json"))
    assert len(paths) == 1
    raw = json.loads(paths[0].read_text(encoding="utf-8"))
    return [item["status"] for item in raw["items"]]


def test_stop_before_start_marks_every_collection_cancelled(tmp_path, monkeypatch):
    box_app = box_app_module()
    db, records, _ = _seed_two_collections(tmp_path, monkeypatch)

    def _no_token_provider():
        raise AssertionError("token must not be fetched when stopping before start")

    monkeypatch.setattr("src.auth.TokenProvider", _no_token_provider)
    monkeypatch.setattr(
        "src.test_execution.newman.NewmanExecutionEngine",
        lambda: (_ for _ in ()).throw(AssertionError("engine must not run")),
    )

    event = threading.Event()
    event.set()
    snapshots = []
    results = box_app._run_test_collection_with_newman(
        records,
        cancel_event=event,
        on_item=lambda snapshot, done, total: snapshots.append([i["status"] for i in snapshot]),
    )

    assert [item["status"] for item in results] == ["CANCELLED", "CANCELLED"]
    assert "Stopped by user" in results[0]["message"]
    assert snapshots == [["CANCELLED", "CANCELLED"]]
    assert _persisted_statuses(db) == ["CANCELLED", "CANCELLED"]


def test_stop_mid_run_marks_remaining_collections_cancelled(tmp_path, monkeypatch):
    box_app = box_app_module()
    db, records, ids = _seed_two_collections(tmp_path, monkeypatch)
    calls = []

    class _StoppingEngine:
        def run(self, request, cancel_event=None):
            calls.append(request)
            assert cancel_event is not None
            cancel_event.set()
            return _FakeResult()

    monkeypatch.setattr("src.test_execution.newman.NewmanExecutionEngine", _StoppingEngine)
    monkeypatch.setattr("src.auth.TokenProvider", _FakeTokenProvider)

    snapshots = []
    results = box_app._run_test_collection_with_newman(
        records,
        cancel_event=threading.Event(),
        on_item=lambda snapshot, done, total: snapshots.append([i["status"] for i in snapshot]),
    )

    assert len(calls) == 1
    assert [item["status"] for item in results] == ["PASS", "CANCELLED"]
    assert {item["id"] for item in results} == set(ids)
    assert snapshots == [["PASS"], ["PASS", "CANCELLED"]]
    assert _persisted_statuses(db) == ["PASS", "CANCELLED"]


def test_engine_cancelled_result_is_displayed_as_cancelled(tmp_path, monkeypatch):
    box_app = box_app_module()
    _, records, _ = _seed_two_collections(tmp_path, monkeypatch)
    records = records[:1]

    class _CancellingEngine:
        def run(self, request, cancel_event=None):
            cancel_event.set()
            return _FakeResult(
                status="ERROR",
                error_message="The Newman run was cancelled.",
                error_kind="PROCESS_CANCELLED",
            )

    monkeypatch.setattr("src.test_execution.newman.NewmanExecutionEngine", _CancellingEngine)
    monkeypatch.setattr("src.auth.TokenProvider", _FakeTokenProvider)

    results = box_app._run_test_collection_with_newman(records, cancel_event=threading.Event())

    assert len(results) == 1
    assert results[0]["status"] == "CANCELLED"


def test_run_all_job_registry_starts_one_job_and_stop_sets_event(tmp_path, monkeypatch):
    box_app = box_app_module()
    _, records, _ = _seed_two_collections(tmp_path, monkeypatch)
    monkeypatch.setattr(box_app, "_TC_RUN_JOBS", {})
    seen = {}

    def _fake_run(record_list, *, cancel_event=None, on_item=None):
        seen["event"] = cancel_event
        cancel_event.wait(timeout=5)
        return [{"id": rec.id, "status": "CANCELLED"} for rec in record_list]

    monkeypatch.setattr(box_app, "_run_test_collection_with_newman", _fake_run)

    assert box_app._tc_stop_run_job() is False
    assert box_app._tc_start_run_job(records) is True
    assert box_app._tc_start_run_job(records) is False
    assert box_app._tc_stop_run_job() is True

    state = box_app._tc_job_state()
    thread = state["thread"]
    thread.join(timeout=5)
    assert not thread.is_alive()
    assert seen["event"].is_set()
    state = box_app._tc_job_state()
    assert state["done"] is True
    assert state["stop_requested"] is True
    assert state["results"][0]["status"] == "CANCELLED"
