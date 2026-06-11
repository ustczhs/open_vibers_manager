from open_vibers.summarizer.code_changes import (
    build_code_change_hints,
    extract_changed_files,
    hints_to_fallback_implementation,
    summary_covers_hints,
)
from open_vibers.summarizer.llm import LLMSummarizer
from open_vibers.models import ProjectSummary


def test_extract_changed_files_from_tool_lines():
    messages = [
        {
            "role": "assistant",
            "text": "[Write] /home/zhs/proj/open-vibers.spec\n[StrReplace] scripts/build-linux.sh",
        }
    ]
    files = extract_changed_files(messages)
    assert "open-vibers.spec" in files[0] or files[0].endswith("open-vibers.spec")
    assert any("build-linux.sh" in f for f in files)


def test_build_code_change_hints_includes_git():
    hints = build_code_change_hints(
        [{"role": "assistant", "text": "[Write] src/foo.py"}],
        uncommitted_files=["open-vibers.spec", "scripts/build-linux.sh"],
    )
    assert any("foo.py" in h for h in hints)
    assert any("open-vibers.spec" in h for h in hints)


def test_hints_to_fallback_implementation():
    text = hints_to_fallback_implementation(
        ["代码变更: open-vibers.spec", "代码变更: build-linux.sh"]
    )
    assert "open-vibers.spec" in text
    assert "build-linux.sh" in text


def test_summary_covers_hints():
    assert summary_covers_hints(
        "实现 PyInstaller 打包与 open-vibers.spec 配置",
        ["代码变更: open-vibers.spec"],
    )
    assert not summary_covers_hints(
        "实现方案C合并压缩",
        ["代码变更: open-vibers.spec", "Git 未提交: scripts/build-linux.sh"],
    )


def test_apply_code_change_fallback():
    summary = ProjectSummary(in_progress=["进行中"])
    out = LLMSummarizer._apply_code_change_fallback(
        summary,
        ["代码变更: open-vibers.spec"],
    )
    assert out.completed
    assert "open-vibers.spec" in out.completed[0]
