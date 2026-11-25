from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace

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

    monkeypatch.setattr("src.test_execution.newman.NewmanExecutionEngine", _FakeEngine)

    results = box_app._run_test_collection_with_newman(records)

    assert len(results) == 2
    assert all(r["status"] == "PASS" for r in results)
    assert {r["origin"] for r in results} == {"postman", "test library"}
    assert len(calls) == 2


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
