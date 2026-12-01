from unittest.mock import Mock

import pytest
import requests

from src.task_sources.jira import JiraClient, JiraWriteBlockedError, JiraWriteDisabledError
from src.task_sources.jira.errors import JiraPermissionError, JiraResponseError
from src.task_sources.jira.write import JiraWriteClient
from tests.unit.task_sources.fake_jira import FakeJira, make_response, pat_settings


def writer_with_response(body=None, status=200):
    session = requests.Session()
    session.request = Mock(return_value=make_response("https://jira.test/write", status, body=body))
    client = JiraClient(pat_settings(writes_enabled=True), session=session)
    client.identity = {"name": "test.user"}
    return JiraWriteClient(client), session


def test_disabled_writer_never_sends():
    server = FakeJira()
    with pytest.raises(JiraWriteDisabledError):
        JiraWriteClient(JiraClient(pat_settings(), session=server.session()))
    assert not server.calls


def test_read_client_remains_read_only_even_when_writes_enabled():
    server = FakeJira()
    client = JiraClient(pat_settings(writes_enabled=True), session=server.session())
    with pytest.raises(JiraWriteBlockedError):
        client._request("POST", "/rest/api/2/issue/DEMO-1/comment")
    assert not server.calls


def test_comment_uses_json_and_keeps_tls_and_redirect_guards():
    writer, session = writer_with_response({"id": "123"})
    assert writer.post_comment("DEMO-1", "summary")["id"] == "123"
    args, kwargs = session.request.call_args
    assert args == ("POST", "https://jira.test/rest/api/2/issue/DEMO-1/comment")
    assert kwargs["json"] == {"body": "summary"}
    assert kwargs["verify"] is True
    assert kwargs["allow_redirects"] is False
    assert kwargs["timeout"] == (10, 60)


def test_transition_handles_empty_204_response():
    writer, session = writer_with_response(status=204)
    assert writer.apply_transition("DEMO-1", "42")
    assert session.request.call_args.kwargs["json"] == {"transition": {"id": "42"}}


def test_upload_uses_json_multipart_and_xsrf_header(tmp_path):
    path = tmp_path / "result.json"
    path.write_text('{"status":"PASS"}', encoding="utf-8")
    writer, session = writer_with_response([{"id": "55"}])
    assert writer.upload_attachment("DEMO-1", path)["id"] == "55"
    kwargs = session.request.call_args.kwargs
    assert kwargs["headers"] == {"X-Atlassian-Token": "no-check"}
    assert kwargs["files"]["file"] == ("result.json", path.read_bytes(), "application/json")


def test_write_permission_failure_is_explicit():
    writer, _ = writer_with_response({"errorMessages": ["Denied"]}, 403)
    with pytest.raises(JiraPermissionError):
        writer.post_comment("DEMO-1", "summary")


def test_write_cannot_send_session_to_another_host():
    writer, session = writer_with_response({})
    with pytest.raises(JiraResponseError):
        writer._write("POST", "https://evil.test/comment")
    session.request.assert_not_called()


def test_adfs_expired_session_is_reauthenticated(monkeypatch):
    server = FakeJira()
    from tests.unit.task_sources.fake_jira import adfs_settings

    client = JiraClient(adfs_settings(writes_enabled=True), session=server.session())
    client.authenticate()
    server.expire_sessions()
    # Fake Jira's comment response is read-shaped; test the shared write transport itself.
    JiraWriteClient(client)._write("POST", "/rest/api/2/issue/DEMO-1/comment", json={"body": "x"})
    assert server.sign_ins == 2


def test_oversize_upload_is_rejected_before_network(tmp_path):
    path = tmp_path / "result.json"
    path.write_bytes(b"x" * 20)
    server = FakeJira()
    client = JiraClient(
        pat_settings(writes_enabled=True, max_attachment_bytes=10), session=server.session()
    )
    with pytest.raises(JiraResponseError, match="exceeds"):
        JiraWriteClient(client).upload_attachment("DEMO-1", path)
    assert not server.calls
