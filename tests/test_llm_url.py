from open_vibers.summarizer.llm import (
    merge_implementation_candidates,
    normalize_chat_completions_url,
    normalize_implementations,
    normalize_llm_base_url,
    is_failure_progress_summary,
    has_valid_progress,
)
from open_vibers.models import ProjectSummary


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


def test_normalize_implementations():
    items = normalize_implementations(
        ["实现了 A 功能", "完成了 B 模块的集成测试与文档", "x" * 60],
    )
    assert len(items) == 3
    assert len(items[2]) == 60
    assert normalize_implementations([], fallback_summary="旧版一段话摘要") == [
        "旧版一段话摘要"
    ]


def test_merge_implementation_candidates_order_newest_first():
    old = ProjectSummary(recent_implementations=["旧功能 A", "旧功能 B"])
    new = ProjectSummary(recent_implementations=["最新功能"], completed=["次新功能"])
    assert merge_implementation_candidates(old, new) == [
        "最新功能",
        "次新功能",
        "旧功能 A",
        "旧功能 B",
    ]


def test_merge_implementation_candidates():
    old = ProjectSummary(recent_implementations=["旧功能 A", "旧功能 B"])
    new = ProjectSummary(
        recent_implementations=["新功能 C"],
        completed=["新功能 D"],
    )
    merged = merge_implementation_candidates(old, new)
    assert merged == ["新功能 C", "新功能 D", "旧功能 A", "旧功能 B"]

    dup = ProjectSummary(
        recent_implementations=["相同项"],
        completed=["相同项", "另一项"],
    )
    assert merge_implementation_candidates(
        ProjectSummary(recent_implementations=["相同项"]),
        dup,
    ) == ["相同项", "另一项"]


def test_has_valid_progress():
    assert has_valid_progress(ProjectSummary(recent_implementations=["a"]))
    assert has_valid_progress(ProjectSummary(progress_summary="正常摘要"))
    assert not has_valid_progress(ProjectSummary(progress_summary="摘要生成失败"))
    assert not has_valid_progress(None)
