"""Bounded plan generation for large condensed Step 1 tasks."""

import json
import re
from unittest.mock import patch

import pytest

import src.agents.test_case_generator.task_analysis as task_analysis
from src.llm_client import LLMResponse

from src.agents.test_case_generator.task_analysis import (
    PLAN_FACTS_PER_CHUNK,
    STAGED_MAX_OUTPUT_TOKENS,
    TaskAnalysisError,
    TaskAnalysisGenerator,
    merge_plans,
    validate_plan,
)

_PATCH = "src.agents.test_case_generator.task_analysis.LLMClient"


def _condensed_task(facts: int) -> str:
    bullets = "\n".join(
        f"- [Description; requirement] Requirement {i}: the service must handle "
        f"scenario {i} and return the documented response."
        for i in range(1, facts + 1)
    )
    return (
        "# Task (condensed for Step 1)\n\n"
        "The original task was too large for one Step 1 call.\n\n"
        "## Description\n\n" + bullets + "\n\n"
        "## Environment evidence (verbatim from the original task)\n\n"
        "- [Comment 3; environment] The report must run in VDI.\n\n"
        "## Condensation metadata\n\n"
        "- Original task characters: 132419\n"
        "- Source parts: 20\n"
        f"- Extracted facts: {facts}\n"
        "- Parts re-condensed after an invalid or truncated answer: 0\n"
    )


class TestSplitCondensedTaskForPlan:
    def test_a_non_condensed_task_is_untouched(self):
        assert task_analysis.split_condensed_task_for_plan("Add vouchers") == ["Add vouchers"]

    def test_a_small_condensed_task_is_untouched(self):
        task = _condensed_task(PLAN_FACTS_PER_CHUNK)
        assert task_analysis.split_condensed_task_for_plan(task) == [task]

    def test_large_task_is_split_with_environment_and_metadata_preserved(self):
        task = _condensed_task(PLAN_FACTS_PER_CHUNK * 3 + 2)
        parts = task_analysis.split_condensed_task_for_plan(task)

        assert len(parts) == 4
        assert [part.count("- [Description; requirement]") for part in parts] == [
            PLAN_FACTS_PER_CHUNK,
            PLAN_FACTS_PER_CHUNK,
            PLAN_FACTS_PER_CHUNK,
            2,
        ]
        for number, part in enumerate(parts, start=1):
            assert f"This is plan part {number} of 4" in part
            assert "- [Comment 3; environment] The report must run in VDI." in part
            assert "## Environment evidence (verbatim from the original task)" in part
            assert f"- Extracted facts: {part.count('- [Description; requirement]')}" in part

    def test_every_fact_appears_exactly_once(self):
        task = _condensed_task(40)
        parts = task_analysis.split_condensed_task_for_plan(task)
        seen = [
            line
            for part in parts
            for line in part.splitlines()
            if line.startswith("- [Description; requirement]")
        ]
        assert len(seen) == 40
        assert len(set(seen)) == 40


class TestMergePlans:
    def _plan(self, part: int, cases: int) -> dict:
        return {
            "task_summary": f"Part {part} summary",
            "identified_requirements": [f"Requirement {part}"],
            "clarifications": [f"Clarification {part}"],
            "requirements": [
                {"id": "R1", "text": f"Requirement {part}", "kind": "behavior"}
            ],
            "test_cases": [
                {
                    "id": f"TC-{index:03d}",
                    "title": f"Part {part} case {index}",
                    "type": "positive",
                    "priority": "high",
                    "related_service": {"method": "GET", "path": "/x"},
                    "auth_intent": "inherit",
                    "requirement_refs": ["R1"],
                    "checks": [
                        {"kind": "success", "description": "ok", "requirement_ref": "R1"}
                    ],
                }
                for index in range(1, cases + 1)
            ],
            "variables": [
                {
                    "name": f"v{part}",
                    "scope": "collection",
                    "source_test_case_id": "TC-001",
                    "response_path": "id",
                    "required": True,
                    "consumers": [
                        {
                            "test_case_id": f"TC-{cases:03d}",
                            "location": "path",
                            "parameter": "id",
                        }
                    ],
                    "instruction": "Save the id",
                }
            ],
            "dropped_test_cases": [
                {
                    "title": f"Dropped {part}",
                    "reason": "covered elsewhere",
                    "covered_by": ["TC-001"],
                    "requirement_refs": ["R1"],
                }
            ],
            "environment_decisions": [
                {"evidence": f"Evidence {part}", "environment": "vdi"}
            ],
        }

    def test_ids_and_all_references_are_remapped(self):
        plans = []
        for part in (1, 2):
            raw = self._plan(part, 2 if part == 1 else 3)
            plan = validate_plan(raw)
            plan["environment_decisions"] = raw["environment_decisions"]
            plans.append(plan)
        merged = merge_plans(plans)

        assert [case["id"] for case in merged["test_cases"]] == [
            "TC-001",
            "TC-002",
            "TC-003",
            "TC-004",
            "TC-005",
        ]
        assert [req["id"] for req in merged["requirements"]] == ["R1-P1", "R1-P2"]
        assert merged["test_cases"][0]["requirement_refs"] == ["R1-P1"]
        assert merged["test_cases"][-1]["requirement_refs"] == ["R1-P2"]
        assert merged["test_cases"][0]["checks"][0]["requirement_ref"] == "R1-P1"
        assert merged["variables"][0]["source_test_case_id"] == "TC-001"
        assert merged["variables"][0]["consumers"][0]["test_case_id"] == "TC-002"
        assert merged["variables"][1]["consumers"][0]["test_case_id"] == "TC-005"
        assert merged["dropped_test_cases"][0]["covered_by"] == ["TC-001"]
        assert merged["dropped_test_cases"][1]["covered_by"] == ["TC-003"]
        assert merged["dropped_test_cases"][0]["requirement_refs"] == ["R1-P1"]
        assert len(merged["environment_decisions"]) == 2
        assert merged["identified_requirements"] == ["Requirement 1", "Requirement 2"]
        assert merged["clarifications"] == ["Clarification 1", "Clarification 2"]
        assert "Part 1 summary Part 2 summary" == merged["task_summary"]

    def test_environment_decisions_are_deduplicated_and_case_ids_remapped(self):
        first = self._plan(1, 2)
        second = self._plan(2, 2)
        first["environment_decisions"] = [
            {
                "evidence": "The report must run in VDI.",
                "source_type": "comment",
                "source_reference": "Comment 3",
                "scope": "task",
                "environment": "vdi",
                "test_case_ids": ["TC-002"],
            },
            {
                "evidence": "Second part only.",
                "source_type": "comment",
                "source_reference": "Comment 4",
                "scope": "task",
                "environment": "vdi",
                "test_case_ids": ["TC-001"],
            },
        ]
        second["environment_decisions"] = [dict(first["environment_decisions"][0])]
        plans = [validate_plan(first), validate_plan(second)]
        plans[0]["environment_decisions"] = first["environment_decisions"]
        plans[1]["environment_decisions"] = second["environment_decisions"]

        merged = merge_plans(plans)

        assert len(merged["environment_decisions"]) == 2
        shared = merged["environment_decisions"][0]
        assert shared["test_case_ids"] == ["TC-002", "TC-004"]
        assert merged["environment_decisions"][1]["test_case_ids"] == ["TC-001"]

    def test_a_single_plan_is_returned_unchanged(self):
        plan = validate_plan(self._plan(1, 2))
        assert merge_plans([plan]) is plan


class TestChunkedGenerationEndToEnd:
    def test_a_large_condensed_task_uses_one_plan_call_per_part(self):
        calls: list[dict] = []
        facts = PLAN_FACTS_PER_CHUNK * 2 + 1

        def respond(**kwargs):
            calls.append(kwargs)
            system = kwargs["system_prompt"]
            if "TEST CASE DETAILS" in system:
                ids = re.findall(r'"id":\s*"(TC-[^"]+)"', kwargs["user_message"])
                return json.dumps(
                    {
                        "test_cases": [
                            {
                                "id": case_id,
                                "preconditions": [],
                                "steps": ["Do it"],
                                "expected_result": "Done",
                            }
                            for case_id in ids
                        ]
                    }
                )
            if kwargs["max_tokens"] == 8192:
                return json.dumps({"test_cases": []})  # Direct -> staged
            plan_part = system + kwargs["user_message"]
            index = 1 if "plan part 2 of 3" in plan_part else 2 if "plan part 3 of 3" in plan_part else 0
            return json.dumps(
                {
                    "task_summary": f"Part {index + 1} summary",
                    "identified_requirements": [f"Requirement {index + 1}"],
                    "clarifications": [],
                    "requirements": [
                        {"id": "R1", "text": f"Requirement {index + 1}", "kind": "behavior"}
                    ],
                    "test_cases": [
                        {
                            "id": "TC-001",
                            "title": f"Part {index + 1} case",
                            "type": "positive",
                            "priority": "high",
                            "related_service": {"method": "GET", "path": "/x"},
                            "auth_intent": "inherit",
                            "requirement_refs": ["R1"],
                        }
                    ],
                    "variables": [],
                    "environment_decisions": [],
                }
            )

        with patch(_PATCH) as mock_cls:
            mock_cls.return_value.chat.side_effect = respond
            result = TaskAnalysisGenerator().generate(_condensed_task(facts), "user-1")

        plan_calls = [
            call
            for call in calls
            if "TEST CASE PLAN" in call["system_prompt"]
        ]
        assert len(plan_calls) == 3
        assert all(call["max_tokens"] == STAGED_MAX_OUTPUT_TOKENS for call in plan_calls)
        assert len(result["test_cases"]) == 3
        assert [case["id"] for case in result["test_cases"]] == [
            "TC-001",
            "TC-002",
            "TC-003",
        ]
        assert [case["requirement_refs"] for case in result["test_cases"]] == [
            ["R1-P1"],
            ["R1-P2"],
            ["R1-P3"],
        ]

    def test_a_truncated_plan_part_fails_closed(self):
        def respond(**kwargs):
            if kwargs["max_tokens"] == 8192:
                return json.dumps({"test_cases": []})
            return LLMResponse("unfinished", finish_reason="length", max_tokens=16384)

        with patch(_PATCH) as mock_cls:
            mock_cls.return_value.chat.side_effect = respond
            with pytest.raises(TaskAnalysisError):
                TaskAnalysisGenerator().generate(
                    _condensed_task(PLAN_FACTS_PER_CHUNK * 2), "user-1"
                )

    def test_gateway_timeout_splits_plan_part_adaptively(self):
        calls: list[dict] = []
        facts = PLAN_FACTS_PER_CHUNK * 2  # 2 initial parts

        def respond(**kwargs):
            calls.append(kwargs)
            system = kwargs["system_prompt"]
            if "TEST CASE DETAILS" in system:
                ids = re.findall(r'"id":\s*"(TC-[^"]+)"', kwargs["user_message"])
                return json.dumps(
                    {
                        "test_cases": [
                            {
                                "id": case_id,
                                "preconditions": [],
                                "steps": ["Do it"],
                                "expected_result": "Done",
                            }
                            for case_id in ids
                        ]
                    }
                )
            if kwargs.get("max_tokens") == 8192 and "TEST CASE PLAN" not in system:
                return json.dumps({"test_cases": []})  # Direct -> staged

            user = kwargs["user_message"]
            fact_lines = [
                line for line in user.splitlines() if line.startswith("- [Description; requirement]")
            ]
            # Simulate a gateway timeout for a large initial part (8 facts), but allow smaller ones.
            if len(fact_lines) > 4:
                err = Exception("gateway timeout")
                err.status_code = 504
                raise err

            return json.dumps(
                {
                    "task_summary": "Chunked after timeout",
                    "identified_requirements": ["Requirement"],
                    "clarifications": [],
                    "requirements": [{"id": "R1", "text": "Requirement", "kind": "behavior"}],
                    "test_cases": [
                        {
                            "id": "TC-001",
                            "title": f"Case for {fact_lines[0][29:40]}",
                            "type": "positive",
                            "priority": "high",
                            "related_service": {"method": "GET", "path": "/x"},
                            "auth_intent": "inherit",
                            "requirement_refs": ["R1"],
                        }
                    ],
                    "variables": [],
                    "environment_decisions": [],
                }
            )

        with patch(_PATCH) as mock_cls:
            mock_cls.return_value.chat.side_effect = respond
            result = TaskAnalysisGenerator().generate(_condensed_task(facts), "user-1")

        plan_calls = [c for c in calls if "TEST CASE PLAN" in c["system_prompt"]]
        # Each timed-out part is attempted twice by _chat (original + 504 retry),
        # then adaptively split into 4-fact subparts that succeed.
        assert len(plan_calls) == 8
        successful = [
            c for c in plan_calls
            if sum(
                1
                for line in c["user_message"].splitlines()
                if line.startswith("- [Description; requirement]")
            )
            <= 4
        ]
        assert len(successful) == 4
        assert len(result["test_cases"]) == 4
        assert [c["id"] for c in result["test_cases"]] == ["TC-001", "TC-002", "TC-003", "TC-004"]

    def test_gateway_timeout_on_unsplittable_plan_part_fails(self):
        def respond(**kwargs):
            if kwargs["max_tokens"] == 8192 and "TEST CASE PLAN" not in kwargs["system_prompt"]:
                return json.dumps({"test_cases": []})
            err = Exception("gateway timeout")
            err.status_code = 504
            raise err

        with patch(_PATCH) as mock_cls:
            mock_cls.return_value.chat.side_effect = respond
            with pytest.raises(Exception, match="gateway timeout"):
                TaskAnalysisGenerator().generate(_condensed_task(1), "user-1")

    def test_gateway_timeout_on_single_part_task_splits_adaptively(self):
        calls: list[dict] = []

        def respond(**kwargs):
            calls.append(kwargs)
            system = kwargs["system_prompt"]
            if "TEST CASE DETAILS" in system:
                ids = re.findall(r'"id":\s*"(TC-[^"]+)"', kwargs["user_message"])
                return json.dumps(
                    {
                        "test_cases": [
                            {
                                "id": case_id,
                                "preconditions": [],
                                "steps": ["Do it"],
                                "expected_result": "Done",
                            }
                            for case_id in ids
                        ]
                    }
                )
            if kwargs.get("max_tokens") == 8192 and "TEST CASE PLAN" not in system:
                return json.dumps({"test_cases": []})

            fact_lines = [
                line
                for line in kwargs["user_message"].splitlines()
                if line.startswith("- [Description; requirement]")
            ]
            if len(fact_lines) > 4:
                err = Exception("gateway timeout")
                err.status_code = 504
                raise err
            return json.dumps(
                {
                    "task_summary": "Split single part",
                    "identified_requirements": ["R"],
                    "clarifications": [],
                    "requirements": [{"id": "R1", "text": "R", "kind": "behavior"}],
                    "test_cases": [
                        {
                            "id": "TC-001",
                            "title": "Case",
                            "type": "positive",
                            "priority": "high",
                            "related_service": {"method": "GET", "path": "/x"},
                            "auth_intent": "inherit",
                            "requirement_refs": ["R1"],
                        }
                    ],
                    "variables": [],
                    "environment_decisions": [],
                }
            )

        # 8 facts = 1 initial part at PLAN_FACTS_PER_CHUNK=8, but it will timeout and split to 4+4.
        with patch(_PATCH) as mock_cls:
            mock_cls.return_value.chat.side_effect = respond
            result = TaskAnalysisGenerator().generate(_condensed_task(PLAN_FACTS_PER_CHUNK), "user-1")

        plan_calls = [c for c in calls if "TEST CASE PLAN" in c["system_prompt"]]
        # 1 timed-out 8-fact attempt * 2 (_chat retry) + 2 successful 4-fact parts.
        assert len(plan_calls) == 4
        assert [c["id"] for c in result["test_cases"]] == ["TC-001", "TC-002"]
