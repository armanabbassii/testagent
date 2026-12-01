"""Pure execution-specific sidebar view models; never mutate stored executions."""

from __future__ import annotations

from typing import Any

from src.token_usage import TokenUsage
from ui.workflow import STEP_COUNT, STATUS_AVAILABLE, STATUS_COMPLETED, STATUS_FAILED, STATUS_RUNNING

PHASE_STEP = {
    "jira_fetch": 1, "step1": 1, "step2": 2, "step3": 3, "step4": 4,
    "step5": 5, "newman": 5, "finalize": 5, "done": 5,
}


def idle_workflow() -> dict[str, Any]:
    return {
        "statuses": [(step, STATUS_AVAILABLE) for step in range(1, STEP_COUNT + 1)],
        "current": None, "completed": 0, "progress": 0.0,
        "progress_text": "Ready to run · 0 of 5 completed · 0%",
        "usages": {step: None for step in range(1, STEP_COUNT + 1)},
        "executed": set(), "errors": set(), "idle": True, "execution_id": None,
    }


def execution_workflow(execution: Any, usages: dict[int, TokenUsage]) -> dict[str, Any]:
    state = idle_workflow()
    phase = execution.phase
    step = PHASE_STEP.get(phase, 0)
    running = execution.status in ("QUEUED", "RUNNING")
    failed = execution.status in ("FAIL", "ERROR", "INTERRUPTED", "NOT_EXECUTED", "CANCELLED")
    error_step = PHASE_STEP.get(execution.error_stage, step or 1) if failed else None
    # A running step has started, not completed. Newman starts only after Step 5.
    completed = STEP_COUNT if phase in ("newman", "done") else max(0, step - 1)
    if failed and error_step:
        completed = min(completed, error_step - 1)
    current = (step or 1) if running else None
    statuses = []
    for number in range(1, STEP_COUNT + 1):
        status = (
            STATUS_FAILED if number == error_step else
            STATUS_RUNNING if number == current else
            STATUS_COMPLETED if number <= completed else STATUS_AVAILABLE
        )
        statuses.append((number, status))
    state.update(
        statuses=statuses, current=current, completed=completed,
        progress=completed / STEP_COUNT,
        progress_text=(
            (f"Step {current} of 5 · " if current else "Finished · ")
            + f"{completed} of 5 completed · {completed * 20}%"
        ),
        usages={number: usages.get(number) for number in range(1, STEP_COUNT + 1)},
        executed=set(range(1, max(step, completed) + 1)) | set(usages),
        errors={error_step} if error_step else set(),
        idle=False, execution_id=execution.id,
    )
    return state
