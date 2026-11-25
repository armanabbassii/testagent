from __future__ import annotations

import json

from src.agents.test_case_generator.body_field_defaults import (
    BodyFieldDefaults,
    BodyFieldRule,
    apply_body_field_defaults,
    clear_body_field_defaults_cache,
    load_body_field_defaults,
)
from src.agents.test_case_generator.postman_generation import Step4PostmanGenerator


def _defaults_file(tmp_path, rules):
    path = tmp_path / "body_field_defaults.json"
    path.write_text(json.dumps({"version": 1, "rules": rules}, ensure_ascii=False), encoding="utf-8")
    return path


def test_load_body_field_defaults_reads_rules(tmp_path):
    clear_body_field_defaults_cache()
    path = _defaults_file(
        tmp_path,
        [
            {"field": "providerId", "value": 33136, "apply_to": ["positive"]},
            {"field": "webServices", "value": [{"id": 1, "version": 2}], "enabled": True},
        ],
    )
    defaults = load_body_field_defaults(path)
    assert len(defaults.rules) == 2
    assert defaults.rules[0].field == "providerId"
    assert defaults.rules[0].value == 33136
    assert defaults.rules[0].apply_to == frozenset({"positive"})


def test_load_missing_file_returns_empty(tmp_path):
    clear_body_field_defaults_cache()
    defaults = load_body_field_defaults(tmp_path / "missing.json")
    assert defaults.rules == ()


def test_apply_replaces_existing_fields_recursively():
    body = {
        "providerId": "{{existing_provider_id}}",
        "nested": {"providerId": "old", "keep": 1},
        "items": [{"webServices": "bad"}],
    }
    defaults = BodyFieldDefaults(
        rules=(
            BodyFieldRule(field="providerId", value=33136),
            BodyFieldRule(
                field="webServices",
                value=[{"id": 393453, "version": 2}, {"id": 391282, "version": 2}],
            ),
        )
    )
    replaced = apply_body_field_defaults(body, case_type="positive", defaults=defaults)
    assert replaced == 3
    assert body["providerId"] == 33136
    assert body["nested"] == {"providerId": 33136, "keep": 1}
    assert body["items"][0]["webServices"] == [
        {"id": 393453, "version": 2},
        {"id": 391282, "version": 2},
    ]


def test_apply_does_not_add_missing_field():
    body = {"name": "x"}
    defaults = BodyFieldDefaults(rules=(BodyFieldRule(field="providerId", value=33136),))
    replaced = apply_body_field_defaults(body, case_type="positive", defaults=defaults)
    assert replaced == 0
    assert body == {"name": "x"}


def test_apply_respects_case_type():
    body = {"providerId": "old"}
    defaults = BodyFieldDefaults(
        rules=(BodyFieldRule(field="providerId", value=33136, apply_to=frozenset({"positive"})),)
    )
    assert apply_body_field_defaults(body, case_type="negative", defaults=defaults) == 0
    assert body["providerId"] == "old"
    assert apply_body_field_defaults(body, case_type="positive", defaults=defaults) == 1
    assert body["providerId"] == 33136


def test_apply_skips_protected_dependency_path():
    body = {"providerId": "{{id}}", "webServices": "old"}
    defaults = BodyFieldDefaults(
        rules=(
            BodyFieldRule(field="providerId", value=33136),
            BodyFieldRule(field="webServices", value=[{"id": 1, "version": 2}]),
        )
    )
    replaced = apply_body_field_defaults(
        body,
        case_type="positive",
        protected_paths={"providerId"},
        defaults=defaults,
    )
    assert replaced == 1
    assert body["providerId"] == "{{id}}"
    assert body["webServices"] == [{"id": 1, "version": 2}]


def test_apply_ignores_non_dict_body():
    defaults = BodyFieldDefaults(rules=(BodyFieldRule(field="providerId", value=33136),))
    assert apply_body_field_defaults(None, case_type="positive", defaults=defaults) == 0


def _step1():
    return {
        "test_cases": [
            {
                "id": "TC-001",
                "title": "create service set",
                "type": "positive",
                "priority": "high",
                "preconditions": [],
                "steps": [],
                "expected_result": "created",
            },
            {
                "id": "TC-002",
                "title": "create service set invalid",
                "type": "negative",
                "priority": "medium",
                "preconditions": [],
                "steps": [],
                "expected_result": "rejected",
            },
        ]
    }


def _step2():
    return {
        "services": [
            {
                "name": "site",
                "base_url": "http://example.test",
                "apis": [
                    {
                        "method": "POST",
                        "path": "/serviceSet",
                        "operation_id": "createServiceSet",
                        "summary": "Create service set",
                        "parameters": [],
                        "request_body": {
                            "name": "x",
                            "providerId": 1,
                            "webServices": [],
                        },
                        "responses": {"200": {"fields": ["id"]}, "400": {"fields": []}},
                    }
                ],
                "unresolved": [],
            }
        ],
        "mappings": [
            {
                "test_case_id": "TC-001",
                "api": {"method": "POST", "path": "/serviceSet", "operation_id": "createServiceSet"},
                "confidence": "high",
                "reason": "create",
                "clarification": "",
            },
            {
                "test_case_id": "TC-002",
                "api": {"method": "POST", "path": "/serviceSet", "operation_id": "createServiceSet"},
                "confidence": "high",
                "reason": "create invalid",
                "clarification": "",
            },
        ],
    }


def _step3():
    return {
        "scenarios": [{"id": "SC-001", "title": "s", "test_case_ids": ["TC-001", "TC-002"]}],
        "execution_order": [
            {"test_case_id": "TC-001", "order": 1, "depends_on": []},
            {"test_case_id": "TC-002", "order": 2, "depends_on": []},
        ],
        "data_dependencies": [],
        "clarifications": [],
        "test_design": [],
    }


def test_postman_generation_applies_defaults_to_positive_only(tmp_path, monkeypatch):
    clear_body_field_defaults_cache()
    path = _defaults_file(
        tmp_path,
        [
            {"field": "providerId", "value": 33136, "apply_to": ["positive"]},
            {
                "field": "webServices",
                "value": [{"id": 393453, "version": 2}, {"id": 391282, "version": 2}],
                "apply_to": ["positive"],
            },
        ],
    )
    monkeypatch.setattr(
        "src.agents.test_case_generator.body_field_defaults.DEFAULT_BODY_FIELD_DEFAULTS_PATH",
        path,
    )
    clear_body_field_defaults_cache()

    result = Step4PostmanGenerator().generate(_step1(), _step2(), _step3())
    collection = result["collection"]
    cases = {}
    for folder in collection["item"]:
        for item in folder["item"]:
            case_id = item["name"].split(" — ", 1)[0]
            raw = item["request"].get("body", {}).get("raw", "{}")
            cases[case_id] = json.loads(raw)

    pos_body = cases["TC-001"]
    assert pos_body["providerId"] == 33136
    assert pos_body["webServices"] == [
        {"id": 393453, "version": 2},
        {"id": 391282, "version": 2},
    ]

    neg_body = cases["TC-002"]
    assert neg_body["providerId"] == 1
    assert neg_body["webServices"] == []
