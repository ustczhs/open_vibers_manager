from unittest.mock import MagicMock, patch

from open_vibers.models import Settings
from open_vibers.summarizer.llm import LLMSummarizer


def test_settings_ready_private_network_without_api_key():
    s = Settings(
        llm_provider="openai_compatible",
        llm_base_url="http://172.16.40.98:8091/v1",
        llm_model="qwen3.5-9b",
    )
    assert LLMSummarizer.settings_ready(s)


@patch("open_vibers.summarizer.llm.httpx.Client")
def test_test_connection_success(mock_client_cls):
    resp = MagicMock()
    resp.json.return_value = {
        "choices": [{"message": {"content": "pong"}}],
    }
    resp.raise_for_status = MagicMock()
    mock_client_cls.return_value.__enter__.return_value.post.return_value = resp

    s = Settings(
        llm_provider="openai_compatible",
        llm_base_url="http://172.16.40.98:8091/v1",
        llm_model="qwen3.5-9b",
        llm_api_key="not-needed",
    )
    result = LLMSummarizer(db=MagicMock()).test_connection(s)
    assert result["ok"] is True
    assert result["reply"] == "pong"
    assert result["url"] == "http://172.16.40.98:8091/v1/chat/completions"


def test_test_connection_missing_config():
    s = Settings(llm_base_url="", llm_model="")
    result = LLMSummarizer(db=MagicMock()).test_connection(s)
    assert result["ok"] is False
    assert "Base URL" in result["error"]
