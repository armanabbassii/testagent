import json
from unittest.mock import Mock

import pytest

from src.batch_testing.jira_report import (
    build_result_comment,
    choose_transition,
    publish_batch_execution,
    sync_execution_to_jira,
)
from src.task_sources.jira.errors import JiraResponseError


def payload(total=1, failed=0):
    return {
        "status": "FAIL" if failed else "PASS",
        "stats": {
            "requests_executed": total,
            "assertions_total": total,
            "assertions_failed": failed,
        },
        "requests": [
            {"executed": True, "completed": True, "assertions": [{"passed": n >= failed}]}
            for n in range(total)
        ],
    }


def test_comment_matches_user_pass_example():
    assert build_result_comment(payload()) == (
        "موارد تست تسک، بررسی شد.\n"
        "— ثبت‌شده توسط دستیار هوش مصنوعی تست نرم افزار\n\n"
        "Requests: 1 | Assertions: 1 | Failed assertions: 0\n\nPassed test cases: 1"
    )


def test_comment_matches_user_fail_example():
    assert build_result_comment(payload(22, 4)) == (
        "موارد تست تسک، بررسی شد.\n"
        "— ثبت‌شده توسط دستیار هوش مصنوعی تست نرم افزار\n\n"
        "4 assertion(s) failed.\n\n"
        "Requests: 22 | Assertions: 22 | Failed assertions: 4\n\n"
        "Passed test cases: 18\n\nTest case results (from result.json)"
    )


def fake_writer():
    writer = Mock()
    writer.board_columns.return_value = [
        ("  PO Check (Done) ", frozenset({"done"})),
        ("doing", frozenset({"doing"})),
    ]
    writer.status_id.return_value = "test"
    writer.transitions.return_value = [
        {"id": "21", "to": {"id": "done"}},
        {"id": "31", "to": {"id": "doing"}},
    ]
    writer.existing_comment_bodies.return_value = []
    writer.post_comment.return_value = {"id": "comment"}
    writer.upload_attachment.return_value = {"id": "attachment"}
    writer.apply_transition.return_value = True
    return writer


def sync(tmp_path, writer, *, execution_id="execution-1", passed=True, before_write=None):
    path = tmp_path / "result.json"
    if not path.exists():
        path.write_text(json.dumps(payload()), encoding="utf-8")
    return sync_execution_to_jira(
        writer, board_id=7, issue_key="DEMO-1", execution_id=execution_id,
        result_path=path, passed=passed, before_write=before_write,
    )


@pytest.mark.parametrize(("passed", "transition"), [(True, "21"), (False, "31")])
def test_all_three_operations_for_pass_and_nonpass(tmp_path, passed, transition):
    writer = fake_writer()
    report = sync(tmp_path, writer, passed=passed)
    assert report.ok and report.comment_posted and report.attachment_uploaded
    writer.apply_transition.assert_called_once_with("DEMO-1", transition)
    assert "Batch execution: execution-1" in writer.post_comment.call_args.args[1]
    writer.upload_attachment.assert_called_once_with("DEMO-1", tmp_path / "result.json")


def test_repeated_delivery_does_not_duplicate_successful_writes(tmp_path):
    writer = fake_writer()
    sync(tmp_path, writer)
    sync(tmp_path, writer)
    assert writer.post_comment.call_count == 1
    assert writer.upload_attachment.call_count == 1
    assert writer.apply_transition.call_count == 1


def test_new_execution_with_same_counts_still_gets_comment(tmp_path):
    writer = fake_writer()
    sync(tmp_path, writer)
    old_comment = writer.post_comment.call_args.args[1]
    writer.existing_comment_bodies.return_value = [old_comment]
    sync(tmp_path, writer, execution_id="execution-2")
    assert writer.post_comment.call_count == 2


@pytest.mark.parametrize("operation", ["post_comment", "upload_attachment", "apply_transition"])
def test_jira_failure_does_not_block_other_operations(tmp_path, operation):
    writer = fake_writer()
    getattr(writer, operation).side_effect = RuntimeError("do not log secret details")
    report = sync(tmp_path, writer)
    assert not report.ok
    assert len(report.errors) == 1
    assert "secret" not in str(report.errors)
    writer.post_comment.assert_called_once()
    writer.upload_attachment.assert_called_once()
    writer.apply_transition.assert_called_once()


def test_missing_transition_warns_instead_of_silent_success(tmp_path):
    writer = fake_writer()
    writer.transitions.return_value = []
    report = sync(tmp_path, writer)
    assert "transition selection: JiraResponseError" in report.errors
    writer.apply_transition.assert_not_called()
    assert report.comment_posted and report.attachment_uploaded


def test_ambiguous_transition_is_not_guessed():
    with pytest.raises(JiraResponseError):
        choose_transition(
            [{"id": "1", "to": {"id": "done"}}, {"id": "2", "to": {"id": "done"}}],
            frozenset({"done"}),
        )


def test_already_in_column_does_not_transition(tmp_path):
    writer = fake_writer()
    writer.status_id.return_value = "done"
    assert sync(tmp_path, writer).ok
    writer.apply_transition.assert_not_called()


@pytest.mark.parametrize("text", ["bad json", "{}", "[]"])
def test_invalid_result_never_posts_fabricated_zero_summary(tmp_path, text):
    (tmp_path / "result.json").write_text(text, encoding="utf-8")
    writer = fake_writer()
    assert sync(tmp_path, writer).skipped_reason
    assert not writer.mock_calls


def test_lease_fence_prevents_writes(tmp_path):
    writer = fake_writer()
    fence = Mock(side_effect=RuntimeError("lease lost"))
    with pytest.raises(RuntimeError, match="lease lost"):
        sync(tmp_path, writer, before_write=fence)
    writer.post_comment.assert_not_called()
    writer.upload_attachment.assert_not_called()
    writer.apply_transition.assert_not_called()


def test_disabled_default_hook_never_creates_client(monkeypatch):
    from src import config
    from src.batch_testing import jira_report

    monkeypatch.setattr(config, "JIRA_WRITES_ENABLED", False)
    factory = Mock(side_effect=AssertionError("network forbidden"))
    monkeypatch.setattr(jira_report.JiraWriteClient, "from_config", factory)
    publish_batch_execution(Mock(), Mock(), Mock())
    factory.assert_not_called()


def test_default_hook_rejects_artifact_path_outside_attempt(monkeypatch, tmp_path):
    from src import config
    from src.batch_testing import jira_report

    monkeypatch.setattr(config, "JIRA_WRITES_ENABLED", True)
    factory = Mock()
    monkeypatch.setattr(jira_report.JiraWriteClient, "from_config", factory)
    batch = Mock(id="batch-1", artifact_root=str(tmp_path))
    execution = Mock(
        batch_id=batch.id, issue_key="DEMO-1", attempt=1,
        artifact_dir=str(tmp_path / "outside"),
        newman_result_path=str(tmp_path / "outside" / "result.json"),
    )
    publish_batch_execution(batch, execution, Mock())
    factory.assert_not_called()


def test_default_hook_uses_persisted_newman_status_and_closes_session(monkeypatch, tmp_path):
    from src import config
    from src.batch_testing import jira_report

    monkeypatch.setattr(config, "JIRA_WRITES_ENABLED", True)
    batch = Mock(id="batch-1", artifact_root=str(tmp_path), board_id=7)
    directory = tmp_path / batch.id / "DEMO-1" / "execution_1"
    run_dir = directory / "newman" / "run-1"
    run_dir.mkdir(parents=True)
    path = run_dir / "result.json"
    path.write_text(json.dumps(payload()), encoding="utf-8")
    execution = Mock(
        id="exec-1", batch_id=batch.id, issue_key="DEMO-1", attempt=1,
        artifact_dir=str(directory), newman_run_dir=str(run_dir),
        newman_result_path=str(path), newman_status="PASS",
    )
    writer = fake_writer()
    monkeypatch.setattr(jira_report.JiraWriteClient, "from_config", lambda: writer)
    fence = Mock()
    publish_batch_execution(batch, execution, fence)
    writer.apply_transition.assert_called_once_with("DEMO-1", "21")
    assert fence.call_count == 3
    writer.close.assert_called_once()


def test_failed_operation_is_reported_in_journal(tmp_path):
    writer = fake_writer()
    writer.upload_attachment.side_effect = RuntimeError("unavailable")
    sync(tmp_path, writer)
    journal = json.loads((tmp_path / "jira_sync.json").read_text(encoding="utf-8"))
    assert journal["execution_id"] == "execution-1"
    assert journal["comment_posted"] is True
    assert journal["attachment_uploaded"] is False
    assert journal["errors"] == ["attachment: RuntimeError"]
