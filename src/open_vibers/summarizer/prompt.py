SUMMARY_SYSTEM_PROMPT = """你是个人多工程开发助手，负责根据 AI 编程会话记录，用中文写出简洁的项目状态摘要。

要求：
- 不要复述对话原文，不要引用「用户说/助手说」
- **语言**：recent_implementations、in_progress、completed、blockers 的主体叙述必须用中文；文件名、类名、API、命令、配置项等专有名词可保留英文；禁止整条纯英文或英文为主、中文仅点缀
- recent_implementations：本次会话中已落地的代码相关工作，短语列表（系统会与历史合并压缩）
  - **只要涉及代码改动就必须写入**（含功能、修复、重构、打包发布、脚本、配置、测试、文档注释等）
  - 每条不超过 50 字；纯问答、无代码落地则不写；不要写讨论中但未落地的事项
  - 示例：「更新 README 安装说明」「修复 pipeline 刷新游标逻辑」；反例：「Update README」「Fix refresh cursor bug」
- 若提供了「本次检测到的代码变更」列表且非空，必须据此写出至少 1 条 recent_implementations 或 completed
- in_progress：当前进行中的事项，简短短语，每条不超过 40 字，最多 3 条；同样以中文为主体
- completed：本次新完成、可写入 recent_implementations 的短语备份，最多 3 条
- blockers：阻塞项，每条不超过 40 字
- suggested_lifecycle: active | paused | done | abandoned | null
- confidence: 0.0-1.0
- 只输出 JSON，不要 markdown 代码块

- recent_implementations 数组必须严格按时间从新到旧：index 0 = 最近一次，index 1 = 更早，index 2 = 最久远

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
    code_change_hints: list[str] | None = None,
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
    if code_change_hints:
        parts.append("本次检测到的代码变更（必须纳入 recent_implementations 或 completed）:\n")
        for hint in code_change_hints[:16]:
            parts.append(f"- {hint}\n")
        parts.append("\n")
    if new_messages:
        parts.append("以下为新采集的会话内容（供你归纳，不要在输出中照搬原文）:\n")
        for msg in new_messages[-50:]:
            parts.append(f"[{msg['role']}] {msg['text'][:1500]}\n")
    parts.append("\n请输出 JSON。recent_implementations 与 in_progress 必须用中文主体撰写，仅专有名词可用英文。\n")
    return "".join(parts)


COMPRESS_IMPLEMENTATIONS_SYSTEM_PROMPT = """你是工程进展压缩助手。将多条「已实现」记录合并为最多 3 条中文短语，覆盖更长时间范围。

要求：
- 第 1 条 = 最近一次实现（可将同批小改动合并）
- 第 2 条 = 稍早一批实现
- 第 3 条 = 更早一批实现
- 每条不超过 50 字；无对应时段则不写该条
- 按时间从新到旧排列，删除重复，不要写进行中或计划
- 主体用中文叙述，专有名词可保留英文；禁止整条纯英文
- 打包、发布、脚本、配置等代码改动与功能开发同等对待，应体现在摘要中
- 只输出 JSON，不要 markdown 代码块

JSON schema:
{"recent_implementations": ["最近", "上次", "上上次"]}
"""


def build_compress_user_prompt(candidates: list[str]) -> str:
    parts = [
        "以下为实现记录，已按时间从新到旧排列（序号 1 最近，序号越大越久远）。\n"
        "请压缩合并为最多 3 条，输出数组必须保持相同时间顺序：第 1 条最近，第 2 条较早，第 3 条最久远。\n\n"
    ]
    for i, item in enumerate(candidates, 1):
        parts.append(f"{i}. {item}\n")
    parts.append("\n请输出 JSON。每条必须用中文主体撰写，仅专有名词可用英文。\n")
    return "".join(parts)


def json_dumps(data: dict) -> str:
    import json

    return json.dumps(data, ensure_ascii=False, indent=2)
