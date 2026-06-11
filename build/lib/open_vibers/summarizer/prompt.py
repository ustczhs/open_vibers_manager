SUMMARY_SYSTEM_PROMPT = """你是个人多工程开发助手，负责根据 AI 编程会话记录，用中文写出简洁的项目状态摘要。

要求：
- 不要复述对话原文，不要引用「用户说/助手说」
- recent_implementations：本次新会话中「确实已实现/完成」的事项，短语列表（系统会与历史合并压缩，此处侧重本次新完成）
  - 每条不超过 50 字；无新完成则不写；不要写讨论中但未落地的事项
- in_progress：当前进行中的事项，简短短语，每条不超过 40 字，最多 3 条
- completed：本次新完成、可写入 recent_implementations 的短语备份，最多 3 条
- blockers：阻塞项，每条不超过 40 字
- suggested_lifecycle: active | paused | done | abandoned | null
- confidence: 0.0-1.0
- 只输出 JSON，不要 markdown 代码块

JSON schema:
{
  "recent_implementations": ["最近实现", "上次实现", "上上次实现"],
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
        impl = previous_summary.get("recent_implementations") or []
        if impl:
            for i, item in enumerate(impl[:3], 1):
                parts.append(f"  {i}. {item}\n")
        elif previous_summary.get("progress_summary"):
            parts.append(previous_summary["progress_summary"] + "\n")
        if previous_summary.get("in_progress"):
            parts.append("进行中: " + "；".join(previous_summary["in_progress"][:3]) + "\n")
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


COMPRESS_IMPLEMENTATIONS_SYSTEM_PROMPT = """你是工程进展压缩助手。将多条「已实现」记录合并为最多 3 条中文短语，覆盖更长时间范围。

要求：
- 第 1 条 = 最近一次实现（可将同批小改动合并）
- 第 2 条 = 稍早一批实现
- 第 3 条 = 更早一批实现
- 每条不超过 50 字；无对应时段则不写该条
- 按时间从新到旧排列，删除重复，不要写进行中或计划
- 只输出 JSON，不要 markdown 代码块

JSON schema:
{"recent_implementations": ["最近", "上次", "上上次"]}
"""


def build_compress_user_prompt(candidates: list[str]) -> str:
    parts = ["以下为实现记录（从新到旧），请压缩合并为最多 3 条：\n"]
    for i, item in enumerate(candidates, 1):
        parts.append(f"{i}. {item}\n")
    parts.append("\n请输出 JSON。")
    return "".join(parts)


def json_dumps(data: dict) -> str:
    import json

    return json.dumps(data, ensure_ascii=False, indent=2)
