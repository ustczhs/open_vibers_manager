from open_vibers.summarizer.llm import normalize_chat_completions_url, normalize_llm_base_url, is_failure_progress_summary


def test_normalize_llm_base_url():
    assert normalize_llm_base_url("") == ""
    assert normalize_llm_base_url("http://host:8091/v1") == "http://host:8091/v1"
    assert normalize_llm_base_url("http://host:8091/v1/") == "http://host:8091/v1"
    assert (
        normalize_llm_base_url("http://host:8091/v1/chat/completions")
        == "http://host:8091/v1"
    )
    assert (
        normalize_llm_base_url("http://host:8091/v1/v1/chat/completions")
        == "http://host:8091/v1"
    )
    assert normalize_llm_base_url("http://host:8091") == "http://host:8091/v1"


def test_normalize_chat_completions_url():
    assert normalize_chat_completions_url("http://host/v1") == "http://host/v1/chat/completions"
    assert normalize_chat_completions_url("http://host/v1/") == "http://host/v1/chat/completions"
    assert (
        normalize_chat_completions_url("http://host/v1/chat/completions")
        == "http://host/v1/chat/completions"
    )
    assert (
        normalize_chat_completions_url("http://172.16.40.98:8091/v1/chat/completions")
        == "http://172.16.40.98:8091/v1/chat/completions"
    )


def test_is_failure_progress_summary():
    assert is_failure_progress_summary("摘要生成失败（404）")
    assert not is_failure_progress_summary("最近完成了文档更新。")
