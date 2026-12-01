"""Source filtering in Test Records must not hide persisted Batch executions."""

import json
from types import SimpleNamespace

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from src.testcase_box.models import (  # noqa: E402
    TEST_LIBRARY_SOURCE_BATCH,
    TEST_LIBRARY_SOURCE_SINGLE_ISSUE,
)
from src.testcase_box.storage import BoxStore  # noqa: E402
from ui import box_app  # noqa: E402

PAGE = "from ui import box_app\nbox_app.render_test_library_page()\n"


@pytest.fixture
def db(monkeypatch, tmp_path):
    path = tmp_path / "box.sqlite3"
    monkeypatch.setattr(box_app, "DB_PATH", path)
    with BoxStore.open(path) as store:
        for kind, title, status in (
            (TEST_LIBRARY_SOURCE_SINGLE_ISSUE, "Wizard record", "COMPLETED"),
            (TEST_LIBRARY_SOURCE_BATCH, "Batch pass", "PASS"),
            (TEST_LIBRARY_SOURCE_BATCH, "Batch fail", "FAIL"),
        ):
            store.upsert_test_library_record(
                source_kind=kind, source_ref=title, title=title, status=status
            )
    return path


def titles(app):
    assert not app.exception
    return set(app.dataframe[0].value["Title"])


def test_default_all_shows_wizard_and_batch_records(db):
    app = AppTest.from_string(PAGE, default_timeout=30).run()
    assert app.selectbox(key="box_test_library_source").value == "All"
    assert titles(app) == {"Wizard record", "Batch pass", "Batch fail"}


def test_source_selection_and_status_filter_work_together(db):
    app = AppTest.from_string(PAGE, default_timeout=30).run()
    app.selectbox(key="box_test_library_source").select("Batch Tests").run()
    assert titles(app) == {"Batch pass", "Batch fail"}
    app.text_input(key="box_test_library_status").set_value("pass").run()
    assert titles(app) == {"Batch pass"}
    app.text_input(key="box_test_library_status").set_value("").run()
    app.selectbox(key="box_test_library_source").select("Single-Issue Wizard").run()
    assert titles(app) == {"Wizard record"}
    app.selectbox(key="box_test_library_source").select("All").run()
    assert titles(app) == {"Wizard record", "Batch pass", "Batch fail"}


def test_source_filter_applies_before_recent_records_limit(db):
    with BoxStore.open(db) as store:
        for number in range(301):
            store.upsert_test_library_record(
                source_kind=TEST_LIBRARY_SOURCE_BATCH,
                source_ref=f"new-batch-{number}",
                title=f"Recent batch {number}",
                status="PASS",
            )
    app = AppTest.from_string(PAGE, default_timeout=30).run()
    app.selectbox(key="box_test_library_source").select("Single-Issue Wizard").run()
    assert titles(app) == {"Wizard record"}


def test_no_matching_status_keeps_source_filter_available(db):
    app = AppTest.from_string(PAGE, default_timeout=30).run()
    app.selectbox(key="box_test_library_source").select("Batch Tests").run()
    app.text_input(key="box_test_library_status").set_value("MISSING").run()
    assert not app.exception
    assert not app.dataframe
    assert any("No Test Records match" in item.value for item in app.info)
    assert app.selectbox(key="box_test_library_source").value == "Batch Tests"


def test_generated_batch_collection_shows_has_postman_yes(db, tmp_path):
    from src.testcase_box.test_library import record_batch_execution

    path = tmp_path / "collection.json"
    path.write_text(
        json.dumps({"info": {"name": "Generated batch"}, "item": []}), encoding="utf-8"
    )
    record_batch_execution(
        SimpleNamespace(
            id="generated-execution", issue_key="DEMO-9", status="PASS",
            collection_path=str(path),
        ),
        box_db_path=db,
    )
    app = AppTest.from_string(PAGE, default_timeout=30).run()
    app.selectbox(key="box_test_library_source").select("Batch Tests").run()
    assert not app.exception
    table = app.dataframe[0].value
    assert table.loc[table["Title"] == "DEMO-9", "Has Postman"].tolist() == ["Yes"]
