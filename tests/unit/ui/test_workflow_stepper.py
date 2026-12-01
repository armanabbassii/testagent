from pathlib import Path
from types import SimpleNamespace

import pytest

from src.token_usage import TokenUsage
from ui.batch_workflow import execution_workflow, idle_workflow
from ui.workflow_sidebar import step_visual_status


@pytest.mark.parametrize(("status", "current", "expected"), [
    ("available", None, "pending"), ("locked", None, "locked"),
    ("running", 2, "active"), ("completed", None, "completed"),
    ("auto_completed", None, "completed"), ("failed", 2, "failed"),
    ("blocked", 2, "failed"), ("stale", None, "stale"),
])
def test_shared_status_mapping(status, current, expected):
    assert step_visual_status(status, 2, current) == expected


def test_idle_has_no_active_step_and_zero_progress():
    state = idle_workflow()
    assert state["current"] is None
    assert state["completed"] == 0 and state["progress"] == 0
    assert state["idle"] and not any(state["usages"].values())
    assert "Ready to run" in state["progress_text"]


@pytest.mark.parametrize(("phase", "completed"), [
    ("jira_fetch", 0), ("step1", 0), ("step2", 1), ("step3", 2),
    ("step4", 3), ("step5", 4), ("newman", 5),
])
def test_running_step_is_not_counted_as_completed(phase, completed):
    state = execution_workflow(
        SimpleNamespace(id="execution", phase=phase, status="RUNNING", error_stage=""), {}
    )
    assert state["completed"] == completed
    assert state["progress"] == completed / 5


def test_failed_step_stays_failed_and_does_not_inflate_progress():
    usage = TokenUsage(calls=1, total_tokens=53)
    state = execution_workflow(
        SimpleNamespace(id="failed", phase="step3", status="ERROR", error_stage="step3"),
        {3: usage},
    )
    assert state["statuses"][2] == (3, "failed")
    assert state["completed"] == 2
    assert state["usages"][3].total_tokens == 53
    assert state["current"] is None


def test_scoped_stylesheet_has_the_requested_grid_and_no_global_selectors():
    stylesheet = Path("ui/assets/workflow_stepper.css").read_text(encoding="utf-8")
    for spec in (
        "grid-template-columns: 24px 14px minmax(0, 1fr)",
        "column-gap: 8px", "min-height: 48px", "font-size: 12px",
        "font-weight: 600", "border-radius: 6px", "#007BBD", "#E1EFF8",
        "#168B76", "#929BA5", "white-space: normal", "overflow: visible",
    ):
        assert spec in stylesheet
    assert 'section[data-testid="stSidebar"]' not in stylesheet
    assert "body" not in stylesheet
