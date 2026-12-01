"""Regression coverage for the unified Newman Runs page.

The change must be strictly additive: every original Runnable Collection
column, detail and action stays available while Newman execution information
is derived from persisted run records.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

streamlit = pytest.importorskip("streamlit")

from streamlit.testing.v1 import AppTest  # noqa: E402

from src.testcase_box.storage import BoxStore  # noqa: E402
from ui import box_app  # noqa: E402
from ui import box_runs  # noqa: E402

_PAGE = "from ui import box_app\nbox_app.render_runs_page()\n"
_HISTORY_PAGE = "from ui import box_app\nbox_app.render_run_history_page()\n"

_EXPECTED_COLUMNS = [
    "Title",
    "Source",
    "Status",
    "Has Postman",
    "ID",
    "Source Record",
    "Batch/Run",
    "Origin",
    "Updated",
    "Last Run Status",
    "Last Run At",
    "Run",
    "Delete",
    "Download Postman",
]


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(box_app, "DB_PATH", tmp_path / "box.sqlite3")


def _seed(tmp_path, *, same_title: bool = False):
    """Create one imported and one copied collection plus a Test Record."""
    db = box_app.DB_PATH
    with BoxStore.open(db) as store:
        imported = store.add_postman_collection_to_collection(
            title="Imported",
            collection={"info": {"name": "Imported"}, "item": []},
            summary={"filename": "imported.json"},
            source_ref="postman:imported",
        )
        lib = store.upsert_test_library_record(
            source_kind="SINGLE_ISSUE_WIZARD",
            source_ref="wf1",
            title="Imported" if same_title else "Library run",
            status="COMPLETED",
            summary={"workflow_run_id": "wf1"},
            collection={"info": {"name": "Library"}, "item": []},
        )
        copied = store.add_test_library_record_to_collection(lib.id)
    return db, imported, copied, lib.id


def _persist_run(db: Path, items: list[dict], *, stamp: str = "20200102T030405Z") -> Path:
    root = db.parent / "test_collection_runs" / stamp
    root.mkdir(parents=True, exist_ok=True)
    record = {
        "schema": "test_collection_newman_run.v1",
        "created_at": stamp,
        "run_dir": str(root),
        "items": items,
    }
    (root / "run_record.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return root


def _run_item(record_id: int, status: str = "PASS") -> dict:
    return {
        "id": record_id,
        "title": "Imported",
        "origin": "postman",
        "status": status,
        "message": "",
        "run_id": "20200102T030405Z",
        "started_at": "2020-01-02T03:04:05+00:00",
        "finished_at": "2020-01-02T03:04:09+00:00",
        "duration_ms": 4000,
        "stats": {
            "requests_executed": 1,
            "assertions_total": 2,
            "assertions_failed": 0,
        },
        "artifacts": {
            "html_report": "",
            "json_report": "",
            "stdout_log": "",
            "stderr_log": "",
            "result_json": "",
        },
        "errors": [],
        "skip_reason": "",
        "logs": {"stdout": "newman ok", "stderr": ""},
    }


def _request(
    index: int,
    *,
    passed: bool = True,
    executed: bool = True,
    skipped: bool = False,
    completed: bool = True,
    assertions: list[dict] | None = None,
    errors: list[dict] | None = None,
    method: str = "GET",
    url: str = "http://example.test/api",
    status_code: int | None = 200,
    response_time_ms: int | None = 12,
    skip_reason: str = "",
) -> dict:
    if assertions is None:
        assertions = [{"name": "Status code is 200", "passed": passed, "skipped": False}]
    return {
        "index": index,
        "name": f"TC-{index:03d}",
        "method": method,
        "url": url,
        "status_code": status_code,
        "status_text": "OK" if status_code == 200 else "",
        "response_time_ms": response_time_ms,
        "assertions": assertions,
        "errors": errors or [],
        "executed": executed,
        "skipped": skipped,
        "skip_reason": skip_reason,
        "completed": completed,
    }


def _persist_run_with_result(
    db: Path, item: dict, requests: list[dict], *, stamp: str = "20200102T030405Z"
) -> Path:
    root = db.parent / "test_collection_runs" / stamp
    root.mkdir(parents=True, exist_ok=True)
    result_path = root / f"result_{item['id']}.json"
    result_path.write_text(
        json.dumps({"requests": requests}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    item["artifacts"]["result_json"] = str(result_path)
    return _persist_run(db, [item], stamp=stamp)


def _rendered(app: AppTest) -> str:
    found = []

    def walk(node):
        proto = getattr(node, "proto", None)
        if proto is not None:
            found.append(str(proto))
        for child in (getattr(node, "children", None) or {}).values():
            walk(child)

    walk(app.main)
    return "\n".join(found)


def _app() -> AppTest:
    return AppTest.from_string(_PAGE, default_timeout=60).run()


def _history_app() -> AppTest:
    return AppTest.from_string(_HISTORY_PAGE, default_timeout=60).run()


def _select_details(app: AppTest, record_id: int) -> AppTest:
    app.session_state["box_test_collection_selected"] = record_id
    return app.run()


def _collection_table(app: AppTest):
    return next(
        frame.value
        for frame in app.dataframe
        if "Last Run Status" in frame.value.columns
    )


def _row_index(app: AppTest, record_id: int) -> int:
    table = _collection_table(app)
    matches = table.index[table["ID"] == record_id].tolist()
    assert len(matches) == 1
    return int(matches[0])


class TestUnifiedStructure:
    def test_summary_and_all_fourteen_columns_without_tabs(self, tmp_path):
        db, _, _, _ = _seed(tmp_path)
        _persist_run(db, [_run_item(1)])
        app = _app()
        assert not app.exception
        assert [tab.label for tab in app.tabs] == []
        assert len(app.metric) == 4
        table = _collection_table(app)
        assert list(table.columns) == _EXPECTED_COLUMNS
        assert len(table) == 2

    def test_run_history_is_a_standalone_page(self, tmp_path):
        db, imported, _, _ = _seed(tmp_path)
        _persist_run(db, [_run_item(imported.id)])
        app = AppTest.from_string(_HISTORY_PAGE, default_timeout=60).run()
        assert not app.exception
        assert "Run History" in app.title[0].value
        assert "Newman run report - Runnable Collection" in _rendered(app)
        assert not app.tabs

    def test_original_columns_keep_their_sources(self, tmp_path):
        db, _, _, _ = _seed(tmp_path)
        app = _app()
        assert not app.exception
        table = _collection_table(app)
        row = table.iloc[0]
        with BoxStore.open(db) as store:
            record = store.list_test_collection_records()[0]
        assert row["Title"] == record.title
        assert row["Source"] == record.source_kind
        assert row["Status"] == record.status
        assert row["Has Postman"] == ("Yes" if record.collection else "No")
        assert row["ID"] == record.id
        assert row["Origin"] == ("postman" if record.origin == "POSTMAN" else "test records")


class TestExecutionColumns:
    def test_last_run_is_matched_by_id_not_by_title(self, tmp_path):
        db, imported, copied, _ = _seed(tmp_path, same_title=True)
        _persist_run(db, [_run_item(copied.id, "FAIL")])
        app = _app()
        assert not app.exception
        table = _collection_table(app)
        by_id = {int(row["ID"]): row for _, row in table.iterrows()}
        assert by_id[imported.id]["Last Run Status"] == "NOT RUN"
        assert by_id[imported.id]["Last Run At"] == "—"
        assert by_id[copied.id]["Last Run Status"] == "FAIL"
        # The lifecycle status is untouched by Newman execution status.
        with BoxStore.open(db) as store:
            assert by_id[copied.id]["Status"] == store.get_test_collection_record(copied.id).status

    def test_last_run_at_uses_persisted_timestamp_not_updated_at(self, tmp_path):
        db, imported, _, _ = _seed(tmp_path)
        _persist_run(db, [_run_item(imported.id)])
        app = _app()
        assert not app.exception
        table = _collection_table(app)
        row = table[table["ID"] == imported.id].iloc[0]
        assert row["Last Run At"] == "2020-01-02 03:04:09 UTC"
        assert row["Updated"] != row["Last Run At"]

    def test_run_states_include_skipped_running_and_cancelled(self, tmp_path):
        assert box_runs.collection_run_state(None) == "NOT RUN"
        assert box_runs.collection_run_state({"status": "SKIPPED"}) == "SKIPPED"
        assert box_runs.collection_run_state({"status": "RUNNING"}) == "RUNNING"
        assert box_runs.collection_run_state({"status": "CANCELLED"}) == "CANCELLED"
        assert box_runs.collection_run_state({"status": "weird"}) == "NOT RUN"


class TestPassedTestCaseCount:
    def test_counts_only_executed_cases_with_all_non_skipped_assertions_passed(self):
        requests = [
            _request(0),
            _request(1, passed=False),
            _request(2, executed=False, skipped=True),
            _request(3, assertions=[]),
            _request(
                4,
                assertions=[{"name": "guard", "passed": False, "skipped": True}],
            ),
            _request(5, errors=[{"kind": "network", "message": "timeout"}]),
            _request(6, completed=False),
            _request(
                7,
                assertions=[
                    {"name": "guard", "passed": False, "skipped": True},
                    {"name": "Status code is 200", "passed": True, "skipped": False},
                ],
            ),
        ]
        assert box_runs.passed_test_case_count_from_result({"requests": requests}) == 2

    def test_missing_or_malformed_artifact_returns_none(self, tmp_path):
        assert box_runs.passed_test_case_count_from_result({"stats": {}}) is None
        assert box_runs.passed_test_case_count({}) is None
        missing = tmp_path / "missing.json"
        assert (
            box_runs.passed_test_case_count(
                {"artifacts": {"result_json": str(missing)}}
            )
            is None
        )
        malformed = tmp_path / "malformed.json"
        malformed.write_text("{", encoding="utf-8")
        assert (
            box_runs.passed_test_case_count(
                {"artifacts": {"result_json": str(malformed)}}
            )
            is None
        )

    def test_report_table_and_expander_show_passed_test_cases(self, tmp_path):
        db, imported, _, _ = _seed(tmp_path)
        item = _run_item(imported.id)
        _persist_run_with_result(
            db,
            item,
            [
                _request(0),
                _request(1, passed=False),
                _request(2, executed=False, skipped=True),
            ],
        )
        app = _history_app()
        assert not app.exception
        table = next(
            frame.value
            for frame in app.dataframe
            if "Passed test cases" in frame.value.columns
        )
        assert table.iloc[0]["Passed test cases"] == 1
        assert "Passed test cases: 1" in _rendered(app)

    def test_report_table_uses_dash_without_result_artifact(self, tmp_path):
        db, imported, _, _ = _seed(tmp_path)
        _persist_run(db, [_run_item(imported.id)])
        app = _history_app()
        assert not app.exception
        table = next(
            frame.value
            for frame in app.dataframe
            if "Passed test cases" in frame.value.columns
        )
        assert table.iloc[0]["Passed test cases"] == "—"

    def test_report_table_counts_cancelled_items(self, tmp_path):
        db, imported, copied, _ = _seed(tmp_path)
        _persist_run(
            db, [_run_item(imported.id, "PASS"), _run_item(copied.id, "CANCELLED")]
        )
        app = _history_app()
        assert not app.exception
        table = next(
            frame.value
            for frame in app.dataframe
            if "Passed test cases" in frame.value.columns
        )
        assert table.iloc[0]["CANCELLED"] == 1
        assert table.iloc[0]["PASS"] == 1


class TestRunAllStopControl:
    def test_run_all_and_stop_buttons_are_beside_each_other(self, tmp_path):
        _seed(tmp_path)
        app = _app()
        assert not app.exception
        by_key = {button.key: button for button in app.button if button.key}
        run = by_key["box_test_collection_run_newman"]
        stop = by_key["box_test_collection_stop_newman"]
        assert run.label == "Run all with Newman"
        assert stop.label == "Stop Running"
        assert run.proto.disabled is False
        assert stop.proto.disabled is True

    def test_stop_is_enabled_and_run_is_disabled_while_job_is_active(
        self, tmp_path, monkeypatch
    ):
        _seed(tmp_path)
        monkeypatch.setattr(
            box_app,
            "_tc_job_state",
            lambda: {
                "done": False,
                "done_count": 1,
                "total": 2,
                "stop_requested": False,
            },
        )
        app = _app()
        assert not app.exception
        by_key = {button.key: button for button in app.button if button.key}
        assert by_key["box_test_collection_run_newman"].proto.disabled is True
        assert by_key["box_test_collection_stop_newman"].proto.disabled is False

    def test_clicking_stop_requests_cancellation(self, tmp_path, monkeypatch):
        _seed(tmp_path)
        calls = []
        monkeypatch.setattr(
            box_app,
            "_tc_job_state",
            lambda: {
                "done": False,
                "done_count": 1,
                "total": 2,
                "stop_requested": False,
            },
        )
        monkeypatch.setattr(box_app, "_tc_stop_run_job", lambda: calls.append(True) or True)
        app = _app()
        app.button(key="box_test_collection_stop_newman").click().run()
        assert not app.exception
        assert calls == [True]

    def test_clicking_run_all_starts_a_background_job(self, tmp_path, monkeypatch):
        _seed(tmp_path)
        calls = []
        monkeypatch.setattr(
            box_app, "_tc_start_run_job", lambda records: calls.append(records) or True
        )
        app = _app()
        app.button(key="box_test_collection_run_newman").click().run()
        assert not app.exception
        assert len(calls) == 1
        assert {record.id for record in calls[0]}


class TestIndividualRun:
    def test_run_action_targets_one_collection_only(self, tmp_path, monkeypatch):
        db, imported, _, _ = _seed(tmp_path)
        calls = []

        def fake_run(records, *, record_ids=None, **_kwargs):
            calls.append(([r.id for r in records], record_ids))
            return []

        monkeypatch.setattr(box_app, "_run_test_collection_with_newman", fake_run)
        app = _app()
        app.session_state["box_tc_run_btn"] = {
            "row": _row_index(app, imported.id),
            "label": "Run",
        }
        app.run()
        assert not app.exception
        assert calls == [([imported.id], {imported.id})]

    def test_run_action_is_ignored_without_postman_artifact(self, tmp_path, monkeypatch):
        db = box_app.DB_PATH
        with BoxStore.open(db) as store:
            lib = store.upsert_test_library_record(
                source_kind="SINGLE_ISSUE_WIZARD",
                source_ref="wf-empty",
                title="No artifact",
                status="COMPLETED",
                summary={},
                collection=None,
            )
            store.add_test_library_record_to_collection(lib.id)
        calls = []

        def fake_run(records, *, record_ids=None, **_kwargs):
            calls.append(records)

        monkeypatch.setattr(box_app, "_run_test_collection_with_newman", fake_run)
        app = _app()
        app.session_state["box_tc_run_btn"] = {"row": _row_index(app, lib.id), "label": "—"}
        app.run()
        assert not app.exception
        assert calls == []
        assert any("No valid Postman artifact" in i.value for i in app.info)


class TestResultJsonTable:
    def test_request_table_rows_flatten_result_json(self):
        rows = box_runs.request_table_rows(
            {
                "requests": [
                    _request(0, method="POST", url="http://example.test/export"),
                    _request(1, passed=False),
                    _request(2, skipped=True, executed=False, skip_reason="no dependency"),
                    _request(3, errors=[{"message": "network down"}]),
                    _request(4, assertions=[]),
                    _request(5, executed=False, completed=False),
                ]
            }
        )
        assert len(rows) == 6
        assert rows[0]["Test case"] == "TC-000"
        assert rows[0]["Method"] == "POST"
        assert rows[0]["URL"] == "http://example.test/export"
        assert rows[0]["HTTP"] == "200 OK"
        assert rows[0]["Time (ms)"] == 12
        assert rows[0]["Assertions"] == "1/1"
        assert rows[0]["Result"] == "PASS"
        assert rows[1]["Result"] == "FAIL"
        assert rows[1]["Assertions"] == "0/1"
        assert rows[2]["Result"] == "SKIPPED"
        assert rows[2]["Skip reason"] == "no dependency"
        assert rows[3]["Result"] == "ERROR"
        assert rows[4]["Result"] == "UNVERIFIED"
        assert rows[5]["Result"] == "NOT RUN"

    def test_run_history_shows_request_table_per_run(self, tmp_path):
        db, imported, _, _ = _seed(tmp_path)
        _persist_run_with_result(
            db,
            _run_item(imported.id),
            [_request(0), _request(1, passed=False)],
        )
        app = _history_app()
        assert not app.exception
        table = next(
            frame.value
            for frame in app.dataframe
            if "Test case" in frame.value.columns and "Result" in frame.value.columns
        )
        assert list(table["Result"]) == ["PASS", "FAIL"]
        assert "Test case results (from result.json)" in _rendered(app)

    def test_missing_result_json_does_not_add_request_table(self, tmp_path):
        db, imported, _, _ = _seed(tmp_path)
        _persist_run(db, [_run_item(imported.id)])
        app = _history_app()
        assert not app.exception
        assert not [
            frame
            for frame in app.dataframe
            if "Test case" in frame.value.columns and "Result" in frame.value.columns
        ]


class TestDetailsAndNavigation:
    def test_existing_details_and_new_execution_section_are_preserved(self, tmp_path):
        db, imported, _, _ = _seed(tmp_path)
        _persist_run(db, [_run_item(imported.id)])
        app = _app()
        app = _select_details(app, imported.id)
        assert not app.exception
        labels = [expander.label for expander in app.expander]
        assert "Postman output / collection" in labels
        assert "Latest Newman Execution" in labels
        rendered = _rendered(app)
        assert "Run ID" in rendered
        assert "2020-01-02 03:04:09 UTC" in rendered
        assert "newman ok" in rendered
        assert not [b for b in app.button if b.label == "View Run Details"]

    def test_view_run_details_links_to_run_history_with_run_id(self, tmp_path):
        db, imported, _, _ = _seed(tmp_path)
        _persist_run(db, [_run_item(imported.id)])
        app = _app()
        app = _select_details(app, imported.id)
        rendered = _rendered(app)
        assert "View Run Details" in rendered
        assert "page_script_hash:" in rendered
        assert "query_string: \"run_id=20200102T030405Z\"" in rendered
        assert not app.exception

    def test_run_history_page_consumes_query_param_and_selects_run(self, tmp_path):
        db, imported, _, _ = _seed(tmp_path)
        _persist_run(db, [_run_item(imported.id)])
        app = AppTest.from_string(_HISTORY_PAGE, default_timeout=60).run()
        assert not app.exception
        app.query_params["run_id"] = "20200102T030405Z"
        app = app.run()
        assert not app.exception
        assert box_runs.FOCUS_COLLECTION_RUN_KEY not in app.session_state
        assert app.session_state["box_collection_runs_pick"].startswith("20200102T030405Z")


class TestNonDestructiveBehavior:
    def test_delete_keeps_test_records_and_historical_runs(self, tmp_path):
        db, imported, copied, lib_id = _seed(tmp_path)
        root = _persist_run(db, [_run_item(imported.id), _run_item(copied.id, "SKIPPED")])
        app = _app()
        app.session_state["box_tc_delete_btn"] = {
            "row": _row_index(app, copied.id),
            "label": "Delete",
        }
        app.run()
        assert not app.exception
        with BoxStore.open(db) as store:
            remaining = {r.id for r in store.list_test_collection_records()}
            assert imported.id in remaining
            assert copied.id not in remaining
            assert store.get_test_library_record(lib_id).id == lib_id
            assert store.get_test_library_record(lib_id).title == "Library run"
        assert (root / "run_record.json").is_file()
