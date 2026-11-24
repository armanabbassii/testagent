"""تستهای فشردهساز ایمنِ ورودیِ خیلی بزرگِ Step 1."""

import json
import re

import pytest

from src.agents.test_case_generator import task_condenser as tc
from src.task_sources.sources import SOURCE_ATTACHMENT, SOURCE_COMMENT


def _structured_task(lines: str) -> str:
    return (
        "# Task BIG: voucher report\n"
        "Source: jira PODIUM-1\n"
        "How to read this task: the Description is the original requirement.\n"
        "\n"
        "## Description (original requirement)\n"
        + lines
        + "\n## Comments (1, oldest first)\n\n"
        "### Comment 9 — tester, today\n\n"
        "The admin report must run in VDI.\n"
        "\n## Attachments (1 processed, 0 not processed)\n\n"
        "### Attachment: notes.md (text/markdown, 12 bytes)\n\n"
        "Use POST /admin/report for the report.\n"
    )


def _label(user_message: str) -> str:
    """Label from either the extraction prompt or the dedicated repair prompt."""
    match = re.search(r"^Part label: (.+)$", user_message, re.MULTILINE)
    if match:
        return match.group(1)
    match = re.search(r'"source":\s*"([^"]+)"', user_message)
    assert match, "no source label in prompt"
    return match.group(1)


def _condense_reply(user_message: str, max_fact_chars: int, marker: str) -> str:
    label = _label(user_message)
    if marker in user_message:
        fact = {"source": label, "kind": "environment", "text": marker}
    else:
        fact = {
            "source": label,
            "kind": "requirement",
            "text": "Keep the documented pagination behavior for this part.",
        }
    assert len(fact["text"]) <= max_fact_chars
    return json.dumps({"facts": [fact]})


class TestSmallInput:
    def test_small_task_is_returned_unchanged_without_llm_calls(self):
        def chat(*args, **kwargs):
            raise AssertionError("Small tasks must not call the condenser LLM.")

        result = tc.condense_task("  Add vouchers.  ", chat)
        assert result == tc.CondensedTask(
            text="Add vouchers.",
            original_chars=13,
            condensed=False,
            chunks=0,
            facts=0,
        )


class TestSplitting:
    def test_source_headings_and_chunk_limit(self):
        task = _structured_task("Requirement one.\n" + "Extra detail.\n" * 40)
        chunks = tc.split_task_chunks(task, chunk_chars=120)

        assert [chunk.label for chunk in chunks[:1]] == ["Description"]
        assert "Comment 9" in {chunk.label for chunk in chunks}
        assert "Attachment: notes.md" in {chunk.label for chunk in chunks}
        assert all(len(chunk.text) <= 120 for chunk in chunks)
        assert {chunk.source_type for chunk in chunks if chunk.label == "Comment 9"} == {
            SOURCE_COMMENT
        }
        assert {
            chunk.source_type for chunk in chunks if chunk.label == "Attachment: notes.md"
        } == {SOURCE_ATTACHMENT}
        assert all("How to read this task" not in chunk.text for chunk in chunks)

    def test_long_single_line_is_split_without_losing_characters(self):
        text = "A" * 250
        chunks = tc.split_task_chunks(text, chunk_chars=100)
        assert [len(chunk.text) for chunk in chunks] == [100, 100, 50]
        assert "".join(chunk.text for chunk in chunks) == text


class TestFactValidation:
    def test_valid_facts_are_normalized(self):
        raw = json.dumps(
            {
                "facts": [
                    {
                        "source": "Comment 9",
                        "kind": "requirement",
                        "text": "  Keep pagination.  ",
                    }
                ]
            }
        )
        facts = tc.validate_facts(
            raw,
            expected_source="Comment 9",
            chunk_number=1,
            max_facts=8,
            max_fact_chars=400,
        )
        assert facts == [tc.CondensedFact("Comment 9", "requirement", "Keep pagination.")]

    @pytest.mark.parametrize(
        ("payload", "message"),
        [
            ({"facts": {}}, "'facts' must be an array"),
            ({"facts": [], "extra": 1}, "expected only the key 'facts'"),
            (
                {"facts": [{"source": "Description", "kind": "api", "text": "x"}]},
                "source must be exactly",
            ),
            (
                {"facts": [{"source": "Task description", "kind": "guess", "text": "x"}]},
                "unknown kind",
            ),
            (
                {"facts": [{"source": "Task description", "kind": "api"}]},
                "expected exactly",
            ),
            (
                {"facts": [{"source": "Task description", "kind": "api", "text": "x", "extra": 1}]},
                "expected exactly",
            ),
        ],
    )
    def test_invalid_facts_are_rejected(self, payload, message):
        with pytest.raises(tc.TaskCondensationError, match=message):
            tc.validate_facts(
                json.dumps(payload),
                expected_source="Task description",
                chunk_number=2,
                max_facts=8,
                max_fact_chars=10,
            )

    def test_overlong_fact_is_compacted_deterministically(self):
        text = "Alpha sentence. Beta sentence is here. Gamma sentence ends here."
        facts = tc.validate_facts(
            json.dumps(
                {
                    "facts": [
                        {"source": "Description", "kind": "requirement", "text": text}
                    ]
                }
            ),
            expected_source="Description",
            chunk_number=1,
            max_facts=8,
            max_fact_chars=30,
        )
        assert all(len(fact.text) <= 30 for fact in facts)
        assert all(fact.source == "Description" and fact.kind == "requirement" for fact in facts)
        # No content is silently dropped: every word appears in some piece.
        rebuilt = " ".join(fact.text for fact in facts)
        for word in ["Alpha", "Beta", "Gamma"]:
            assert word in rebuilt

    def test_fact_overflow_is_not_truncated(self):
        payload = {
            "facts": [
                {"source": "Description", "kind": "requirement", "text": "x"}
                for _ in range(4)
            ]
        }
        with pytest.raises(tc.TaskCondensationError, match="Nothing was dropped"):
            tc.validate_facts(
                json.dumps(payload),
                expected_source="Description",
                chunk_number=1,
                max_facts=3,
                max_fact_chars=400,
            )

    def test_non_json_reply_is_rejected(self):
        with pytest.raises(tc.TaskCondensationError, match="invalid LLM JSON"):
            tc.validate_facts(
                "not json",
                expected_source="Description",
                chunk_number=1,
                max_facts=8,
                max_fact_chars=400,
            )


class TestCondensation:
    def test_170k_input_produces_a_compact_prompt_with_the_last_fact(self):
        marker = "The admin report must run in VDI."
        filler = "Implement pagination when listing vouchers in the admin panel.\n"
        task = _structured_task(filler * 3_000)
        assert len(task) > 170_000
        calls = []

        def chat(system_prompt, user_message, number, total):
            calls.append((number, total, system_prompt))
            max_chars = int(re.search(r"at most (\d+) characters", system_prompt).group(1))
            return _condense_reply(user_message, max_chars, marker)

        result = tc.condense_task(task, chat)

        assert result.condensed is True
        assert result.original_chars > 170_000
        assert result.chunks >= 9
        assert result.facts == result.chunks
        assert result.retried_chunks == 0
        assert len(result.text) <= tc.CONDENSED_TASK_CHAR_CAP
        assert len(calls) == result.chunks
        assert [number for number, _, _ in calls] == list(range(1, result.chunks + 1))
        assert {total for _, total, _ in calls} == {result.chunks}
        assert marker in result.text
        assert "## Environment evidence (verbatim from the original task)" in result.text
        assert "## Description" in result.text
        assert "## Comments" in result.text
        assert "## Attachments" in result.text
        # پرامپتِ نهایی نباید تکرارهای بیانتهای filler را ببیند.
        assert result.text.count("Implement pagination") <= result.chunks

    def test_373_character_fact_is_accepted_under_the_new_default_cap(self):
        filler = "Implement pagination when listing vouchers in the admin panel.\n"
        task = _structured_task(filler * 3_000)
        long_fact = ("Keep the documented pagination behavior for this part. " * 7).strip()
        assert 250 < len(long_fact) <= tc.CONDENSE_MAX_FACT_CHARS

        def chat(system_prompt, user_message, number, total):
            label = _label(user_message)
            text = long_fact if number == 8 else "Short fact."
            return json.dumps(
                {
                    "facts": [
                        {"source": label, "kind": "requirement", "text": text}
                    ]
                }
            )

        result = tc.condense_task(task, chat)

        assert result.retried_chunks == 0
        assert long_fact in result.text
        assert len(result.text) <= tc.CONDENSED_TASK_CHAR_CAP

    def test_invalid_chunk_json_stops_the_whole_condensation(self):
        task = _structured_task("Requirement.\n" * 4_000)

        with pytest.raises(tc.TaskCondensationError, match="invalid LLM JSON"):
            tc.condense_task(task, lambda *args: "not json")

    def test_empty_facts_are_not_used_as_an_empty_task(self):
        task = _structured_task("Requirement.\n" * 4_000)

        with pytest.raises(tc.TaskCondensationError, match="produced no facts"):
            tc.condense_task(task, lambda *args: json.dumps({"facts": []}))

    def test_render_over_cap_is_an_explicit_error(self):
        task = _structured_task("Requirement.\n" * 4_000)

        def chat(system_prompt, user_message, number, total):
            return _condense_reply(user_message, 400, "The report runs in VDI.")

        with pytest.raises(tc.TaskCondensationError, match="above the cap"):
            tc.condense_task(task, chat, cap=1_000)

    def test_truncated_condense_reply_is_retried_with_a_tighter_budget(self):
        from src.llm_client import FINISH_REASON_LENGTH, LLMResponse

        task = _structured_task("Requirement.\n" * 4_000)
        calls = []

        def chat(system_prompt, user_message, number, total):
            calls.append((system_prompt, user_message, number))
            if number == 1 and len(calls) == 1:
                return LLMResponse('{"facts": [', finish_reason=FINISH_REASON_LENGTH)
            label = _label(user_message)
            return json.dumps(
                {
                    "facts": [
                        {
                            "source": label,
                            "kind": "requirement",
                            "text": "Fact kept after a tighter second pass.",
                        }
                    ]
                }
            )

        result = tc.condense_task(task, chat)

        first_prompt, retry_prompt = calls[0][0], calls[1][0]
        first_facts = int(re.search(r"at most (\d+) facts", first_prompt).group(1))
        retry_facts = int(re.search(r"at most (\d+) facts", retry_prompt).group(1))
        first_chars = int(re.search(r"at most (\d+) characters", first_prompt).group(1))
        retry_chars = int(re.search(r"at most (\d+) characters", retry_prompt).group(1))
        assert retry_facts < first_facts
        assert retry_chars < first_chars
        assert "previous answer was truncated" in calls[1][1]
        assert [number for _, _, number in calls][:2] == [1, 1]
        assert len(calls) == result.chunks + 1
        assert result.retried_chunks == 1
        assert result.facts == result.chunks
        assert "Parts re-condensed after an invalid or truncated answer: 1" in result.text
        assert "needed a second pass" in result.text

    def test_overlong_fact_is_auto_compacted_without_llm_correction(self):
        # 795 chars was the real failure: the model could not shorten it and
        # the repair loop made it longer. Auto-compaction preserves content.
        task = _structured_task("Requirement.\n" * 4_000)
        calls = []
        long_fact = ("Keep the documented pagination behavior for this part. " * 20).strip()
        assert len(long_fact) > 600

        def chat(system_prompt, user_message, number, total):
            calls.append((system_prompt, user_message, number))
            label = _label(user_message)
            return json.dumps(
                {"facts": [{"source": label, "kind": "requirement", "text": long_fact}]}
            )

        result = tc.condense_task(task, chat, fact_chars=600)

        assert result.retried_chunks == 0
        assert len(calls) == result.chunks  # no correction LLM round-trip
        # Every rendered fact stays within the cap and content is preserved.
        for line in result.text.splitlines():
            if line.startswith("- ["):
                assert len(line) < 800  # bullet prefix + 600-char fact
        assert "documented pagination behavior" in result.text

    def test_default_fact_limit_accepts_the_observed_513_char_fact(self):
        # Real run: a 513-character fact was rejected by the old 400 limit and
        # the repair loop made it longer. The new default must accept it as-is.
        long_fact = ("The admin voucher endpoint keeps the original percentage. " * 9)[:513]
        assert len(long_fact) == 513
        assert 513 <= tc.CONDENSE_MAX_FACT_CHARS
        task = _structured_task("Requirement.\n" * 4_000)
        calls = []

        def chat(system_prompt, user_message, number, total):
            calls.append((system_prompt, user_message))
            label = _label(user_message)
            return json.dumps(
                {"facts": [{"source": label, "kind": "requirement", "text": long_fact}]}
            )

        result = tc.condense_task(task, chat)

        assert result.retried_chunks == 0
        assert len(calls) == result.chunks
        assert long_fact in result.text

    def test_compaction_may_exceed_max_facts_without_failing(self):
        # The model returned 2 facts (within budget), but each is overlong and
        # splits into several pieces. That is lossless, so it must be accepted.
        payload = {
            "facts": [
                {"source": "Description", "kind": "requirement", "text": "A " * 100},
                {"source": "Description", "kind": "constraint", "text": "B " * 100},
            ]
        }
        facts = tc.validate_facts(
            json.dumps(payload),
            expected_source="Description",
            chunk_number=1,
            max_facts=3,
            max_fact_chars=30,
        )
        assert len(facts) > 3  # more pieces than the raw fact limit
        assert all(len(fact.text) <= 30 for fact in facts)
        assert "".join(fact.text.replace(" ", "") for fact in facts) == "A" * 100 + "B" * 100

    def test_correction_may_not_silently_drop_a_fact(self):
        task = _structured_task("Requirement.\n" * 4_000)
        calls = []

        def chat(system_prompt, user_message, number, total):
            calls.append((system_prompt, user_message, number))
            label = _label(user_message)
            if len(calls) == 1:
                facts = [
                    {"source": label, "kind": "requirement", "text": "First rule."},
                    {"source": label, "kind": "constraint", "text": "Second rule."},
                ]
            else:
                # Correction must not silently drop one of the two facts.
                facts = [{"source": label, "kind": "requirement", "text": "First rule."}]
            return json.dumps({"facts": facts})

        # Force a validation error that is not length (unknown kind) by patching
        # the reply to use an invalid kind on the correction round-trip.
        bad_calls = []

        def chat_bad_kind(system_prompt, user_message, number, total):
            bad_calls.append(number)
            label = _label(user_message)
            if len(bad_calls) == 1:
                return json.dumps({"facts": [{"source": label, "kind": "bogus", "text": "x"}]})
            return json.dumps({"facts": [{"source": label, "kind": "requirement", "text": "x"}]})

        # A corrected answer that becomes valid is accepted; dropping facts is
        # only checked when the correction changed counts for an originally-valid
        # count. Ensure the original drop-guard still fires by simulating a
        # repair that returns fewer facts than a previously valid (counted) answer.
        calls2 = []

        def chat_drop(system_prompt, user_message, number, total):
            calls2.append(number)
            label = _label(user_message)
            if len(calls2) == 1:
                return json.dumps({"facts": [{"source": label, "kind": "bogus", "text": "A"}, {"source": label, "kind": "constraint", "text": "B"}]})
            return json.dumps({"facts": [{"source": label, "kind": "requirement", "text": "A"}]})

        with pytest.raises(
            tc.TaskCondensationError, match=r"corrected answer dropped facts \(2 -> 1\)"
        ):
            tc.condense_task(task, chat_drop, fact_chars=250)

    def test_twice_truncated_condense_reply_is_rejected(self):
        from src.llm_client import FINISH_REASON_LENGTH, LLMResponse

        task = _structured_task("Requirement.\n" * 4_000)
        raw = LLMResponse('{"facts": [', finish_reason=FINISH_REASON_LENGTH)
        calls = []

        def chat(*args):
            calls.append(args)
            return raw

        with pytest.raises(tc.TaskCondensationError, match="output limit even with"):
            tc.condense_task(task, chat)

        assert len(calls) == 2
        assert calls[0][0] != calls[1][0]


class TestEnvironmentEvidenceContext:
    """جملۀ محیطیِ بیsubject نباید بصورتِ task-wide طبقهبندی شود."""

    def _chunk(self, text: str) -> tc.TaskChunk:
        return tc.TaskChunk(label="Comment 9", source_type=SOURCE_COMMENT, text=text)

    def test_surrounding_sentences_are_kept_with_a_bare_environment_sentence(self):
        chunk = self._chunk(
            "The admin report endpoint returns voucher totals.\n"
            "It must run in VDI.\n"
            "Only admins may call it."
        )
        (evidence,), omitted = tc._environment_sentences([chunk], 4_000)

        assert omitted is False
        assert evidence.label == "Comment 9"
        assert evidence.sentence == "It must run in VDI."
        assert evidence.before == "The admin report endpoint returns voucher totals."
        assert evidence.after == "Only admins may call it."

    def test_render_marks_context_as_not_evidence(self):
        chunk = self._chunk(
            "The admin report endpoint returns voucher totals.\n"
            "It must run in VDI.\n"
            "Only admins may call it."
        )
        text, _ = tc.render_condensed_task([chunk], [[]], 200)

        assert "- [Comment 9; environment] It must run in VDI." in text
        assert (
            "Context before (do not quote): The admin report endpoint returns voucher totals."
            in text
        )
        assert "Context after (do not quote): Only admins may call it." in text
        assert "quote ONLY the sentence on the" in text
        assert "never copy them into" in text

    def test_tight_budget_keeps_every_sentence_and_drops_only_context(self):
        first = "The admin service must run in VDI."
        second = "The customer service uses the normal environment."
        chunk = self._chunk(
            f"{first}\nSome unrelated detail between them.\n{second}\nA trailing detail."
        )
        def cost(sentence: str) -> int:
            return len(sentence) + len("Comment 9") + 8

        # جای هر دو شاهد هست، ولی جای متنِ اطراف نه.
        cap = cost(first) + cost(second)

        found, omitted = tc._environment_sentences([chunk], cap)

        assert omitted is False
        assert [item.sentence for item in found] == [first, second]
        assert all(not item.before and not item.after for item in found)

    def test_too_small_cap_still_reports_an_omitted_sentence(self):
        chunk = self._chunk(
            "The admin service must run in VDI.\n"
            "The customer service uses the normal environment."
        )
        evidence, omitted = tc._environment_sentences([chunk], 1)
        assert evidence == []
        assert omitted is True
