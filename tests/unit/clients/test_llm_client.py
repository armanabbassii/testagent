"""تست‌های LLMClient."""

import pytest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from src.llm_client import LLMClient
from openai.types.chat import ChatCompletion
from openai.types.chat.chat_completion import Choice
from openai.types.chat.chat_completion_message import ChatCompletionMessage
from openai.types.completion_usage import CompletionUsage
from src.debug import DebugConfig
from src.debug.levels import DebugLevel


@pytest.fixture
def llm_client():
    """LLMClient با mock کامل — patch در طول کل تست فعال است."""
    with patch("src.llm_client.OpenAI"), \
         patch("src.llm_client._make_http_client"):
        client = LLMClient(user_id="test-user", agent_name="test-llm-client")
        mock_inner = MagicMock()
        client._client = mock_inner
        yield client, mock_inner


class TestLLMClientInit:
    def test_creates_successfully(self, llm_client):
        client, _ = llm_client
        assert client is not None

    def test_model_attribute_is_string(self, llm_client):
        client, _ = llm_client
        assert isinstance(client.model, str)


class TestLLMClientTimeout:
    """فقط Step 1 به SDK ``timeout=None`` میدهد؛ بقیه قدمها پیشفرض SDK را دارند."""

    @staticmethod
    def _construct(**kwargs):
        with patch("src.llm_client.OpenAI") as openai_cls, patch(
            "src.llm_client._make_http_client"
        ):
            LLMClient(user_id="u", agent_name="any-agent", **kwargs)
        return openai_cls.call_args.kwargs

    def test_default_client_does_not_change_timeout(self):
        assert "timeout" not in self._construct()

    def test_disable_timeout_passes_none_to_openai(self):
        assert self._construct(disable_timeout=True)["timeout"] is None

    def test_disable_timeout_can_be_combined_with_max_retries(self):
        kwargs = self._construct(max_retries=0, disable_timeout=True)
        assert kwargs["max_retries"] == 0
        assert kwargs["timeout"] is None

    @pytest.mark.parametrize("value", [0, 1, "true", None])
    def test_disable_timeout_rejects_non_booleans(self, value):
        with pytest.raises(ValueError, match="disable_timeout"):
            self._construct(disable_timeout=value)


class TestLLMClientChat:
    def test_chat_returns_content(self, llm_client):
        client, mock_inner = llm_client
        mock_inner.chat.completions.create.return_value.choices[0].message.content = "response"
        assert client.chat("hello") == "response"

    def test_chat_none_content_returns_empty_string(self, llm_client):
        client, mock_inner = llm_client
        mock_inner.chat.completions.create.return_value.choices[0].message.content = None
        assert client.chat("hello") == ""

    def test_chat_calls_create(self, llm_client):
        client, mock_inner = llm_client
        mock_inner.chat.completions.create.return_value.choices[0].message.content = "ok"
        client.chat("question")
        assert mock_inner.chat.completions.create.called

    def test_chat_passes_temperature(self, llm_client):
        client, mock_inner = llm_client
        mock_inner.chat.completions.create.return_value.choices[0].message.content = "ok"
        client.chat("hello", temperature=0.1)
        assert mock_inner.chat.completions.create.call_args[1]["temperature"] == 0.1

    def test_chat_passes_max_tokens(self, llm_client):
        client, mock_inner = llm_client
        mock_inner.chat.completions.create.return_value.choices[0].message.content = "ok"
        client.chat("hello", max_tokens=512)
        assert mock_inner.chat.completions.create.call_args[1]["max_tokens"] == 512

    def test_default_chat_sends_no_reasoning_control(self, llm_client):
        client, mock_inner = llm_client
        mock_inner.chat.completions.create.return_value.choices[0].message.content = "ok"
        client.chat("hello")
        assert "extra_body" not in mock_inner.chat.completions.create.call_args.kwargs

    def test_enable_thinking_false_is_sent_as_a_top_level_body_key(self, llm_client):
        client, mock_inner = llm_client
        mock_inner.chat.completions.create.return_value.choices[0].message.content = "ok"
        client.chat("hello", enable_thinking=False)
        assert mock_inner.chat.completions.create.call_args.kwargs["extra_body"] == {
            "enable_thinking": False
        }

    def test_enable_thinking_true_is_also_forwarded(self, llm_client):
        client, mock_inner = llm_client
        mock_inner.chat.completions.create.return_value.choices[0].message.content = "ok"
        client.chat("hello", enable_thinking=True)
        assert mock_inner.chat.completions.create.call_args.kwargs["extra_body"] == {
            "enable_thinking": True
        }

    @pytest.mark.parametrize("value", [0, 1, "false", [], {}])
    def test_invalid_enable_thinking_is_rejected(self, llm_client, value):
        client, _ = llm_client
        with pytest.raises(ValueError, match="enable_thinking"):
            client.chat("hello", enable_thinking=value)


class TestLLMClientStreamChat:
    def _chunk(self, content):
        c = MagicMock()
        c.choices[0].delta.content = content
        return c

    # todo: fix test
    def test_stream_chat_yields_chunks(self, llm_client):
        client, mock_inner = llm_client
        mock_inner.chat.completions.create.return_value = [
            self._chunk("hello"),
            self._chunk(" world"),
            self._chunk(None),
        ]
        assert list(client.stream_chat("hi")) == ["hello", " world"]

    def test_stream_chat_skips_none_content(self, llm_client):
        client, mock_inner = llm_client
        mock_inner.chat.completions.create.return_value = [self._chunk(None)]
        assert list(client.stream_chat("hi")) == []

    def test_stream_chat_empty_response(self, llm_client):
        client, mock_inner = llm_client
        mock_inner.chat.completions.create.return_value = []
        assert list(client.stream_chat("hi")) == []

    def test_stream_chat_calls_with_stream_true(self, llm_client):
        client, mock_inner = llm_client
        mock_inner.chat.completions.create.return_value = []
        list(client.stream_chat("hi"))
        assert mock_inner.chat.completions.create.call_args[1].get("stream") is True

    # todo: fix test
    def test_stream_chat_single_chunk(self, llm_client):
        client, mock_inner = llm_client
        mock_inner.chat.completions.create.return_value = [self._chunk("only one")]
        assert list(client.stream_chat("hi")) == ["only one"]



class TestResponseLogging:
    """پاسخ دیگر چاپ نمی‌شود؛ فقط فراداده‌ی امن لاگ می‌شود."""

    @staticmethod
    def _completion() -> ChatCompletion:
        return ChatCompletion(
            id="chatcmpl-123",
            object="chat.completion",
            created=0,
            model="test-model",
            choices=[
                Choice(
                    index=0,
                    finish_reason="stop",
                    message=ChatCompletionMessage(
                        role="assistant",
                        content='{"answer": "VISIBLE-CONTENT-42"}',
                        reasoning="PRIVATE-REASONING-99",
                    ),
                )
            ],
            usage=CompletionUsage(prompt_tokens=11, completion_tokens=7, total_tokens=18),
        )

    def test_the_response_id_is_kept(self, llm_client):
        client, mock_inner = llm_client
        mock_inner.chat.completions.create.return_value = self._completion()

        assert client.chat("hi").response_id == "chatcmpl-123"

    def test_reasoning_tokens_are_captured_from_usage_details(self, llm_client):
        client, mock_inner = llm_client
        completion = self._completion()
        completion.usage.completion_tokens_details = SimpleNamespace(reasoning_tokens=4096)
        mock_inner.chat.completions.create.return_value = completion

        assert client.chat("hi").reasoning_tokens == 4096

    def test_a_missing_or_non_string_id_becomes_empty(self, llm_client):
        client, mock_inner = llm_client
        mock_inner.chat.completions.create.return_value.choices[0].message.content = "x"

        assert client.chat("hi").response_id == ""

    def test_nothing_is_printed(self, llm_client, capsys, memory_handler):
        client, mock_inner = llm_client
        mock_inner.chat.completions.create.return_value = self._completion()
        logger = DebugConfig(global_level=DebugLevel.TRACE, handlers=[memory_handler])
        with patch("src.llm_client._response_logger", return_value=logger.get_logger("llm_client")):
            client.chat("hi")

        captured = capsys.readouterr()
        assert captured.out == ""
        assert "PRIVATE-REASONING-99" not in captured.err

    def test_only_safe_metadata_is_logged(self, llm_client, memory_handler):
        client, mock_inner = llm_client
        mock_inner.chat.completions.create.return_value = self._completion()
        logger = DebugConfig(global_level=DebugLevel.TRACE, handlers=[memory_handler])
        with patch("src.llm_client._response_logger", return_value=logger.get_logger("llm_client")):
            client.chat("SECRET-PROMPT-7", system_prompt="SECRET-SYSTEM-8", max_tokens=64)

        (record,) = memory_handler.records
        assert record.extra == {
            "model": client.model,
            "agent": "test-llm-client",
            "response_id": "chatcmpl-123",
            "finish_reason": "stop",
            "prompt_tokens": 11,
            "completion_tokens": 7,
            "total_tokens": 18,
            "reasoning_tokens": None,
            "max_tokens": 64,
            "content_chars": len('{"answer": "VISIBLE-CONTENT-42"}'),
        }
        logged = f"{record.message} {record.extra}"
        for secret in ("PRIVATE-REASONING-99", "VISIBLE-CONTENT-42", "SECRET-PROMPT-7", "SECRET-SYSTEM-8"):
            assert secret not in logged
