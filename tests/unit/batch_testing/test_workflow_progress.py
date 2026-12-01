import json
from types import SimpleNamespace

from src.batch_testing.executor import _write_workflow_progress
from src.token_usage import TokenUsage
from ui.workflow import WorkflowState


def test_live_snapshot_is_numeric_and_execution_scoped(tmp_path):
    state = WorkflowState()
    state.usage[1] = TokenUsage(calls=1, prompt_tokens=7, completion_tokens=3, total_tokens=10)
    request = SimpleNamespace(execution_id="run-1")
    _write_workflow_progress(request, tmp_path, state)
    saved = json.loads((tmp_path / "workflow_progress.json").read_text(encoding="utf-8"))
    assert saved == {
        "execution_id": "run-1",
        "token_usage": {"1": {
            "calls": 1, "prompt_tokens": 7, "completion_tokens": 3,
            "total_tokens": 10, "cached_tokens": None,
        }},
    }
    state.usage[1] = TokenUsage(calls=2, total_tokens=20)
    _write_workflow_progress(request, tmp_path, state)
    assert not (tmp_path / "workflow_progress.tmp").exists()
    assert json.loads((tmp_path / "workflow_progress.json").read_text())["token_usage"]["1"]["total_tokens"] == 20
