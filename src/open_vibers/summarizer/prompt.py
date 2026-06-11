SUMMARY_SYSTEM_PROMPT = """你是个人多工程开发助手，负责根据 AI 编程会话记录，用中文写出简洁的项目状态摘要。

要求：
- 不要复述对话原文，不要引用「用户说/助手说」
- progress_summary 必须是一段话（1-3 句，80-200 字），说明最近在做什么、做到哪、有无阻塞
- 区分「讨论过」与「已实现」；completed 仅列确实完成的事项
- in_progress / blockers 用简短短语，每条不超过 40 字
- suggested_lifecycle: active | paused | done | abandoned | null
- confidence: 0.0-1.0
- 只输出 JSON，不要 markdown 代码块

JSON schema:
{
  "progress_summary": "一段话概述最近进展",
  "in_progress": ["短语"],
  "completed": ["短语"],
  "blockers": ["短语"],
  "suggested_lifecycle": "active|paused|done|abandoned|null",
  "confidence": 0.0
}
"""


def build_user_prompt(
    project_path: str,
    new_messages: list[dict],
    previous_summary: dict | None,
    native_recaps: list[str],
) -> str:
    parts = [f"工程路径: {project_path}\n"]
    if previous_summary:
        parts.append("已有摘要（可在此基础上更新，勿重复废话）:\n")
        if previous_summary.get("progress_summary"):
            parts.append(previous_summary["progress_summary"] + "\n")
        parts.append("\n")
    if native_recaps:
        parts.append("工具自带标题/摘要:\n")
        for recap in native_recaps:
            parts.append(f"- {recap}\n")
    if new_messages:
        parts.append("以下为新采集的会话内容（供你归纳，不要在输出中照搬原文）:\n")
        for msg in new_messages[-50:]:
            parts.append(f"[{msg['role']}] {msg['text'][:1500]}\n")
    parts.append("\n请输出 JSON。")
    return "".join(parts)


def json_dumps(data: dict) -> str:
    import json

    return json.dumps(data, ensure_ascii=False, indent=2)
