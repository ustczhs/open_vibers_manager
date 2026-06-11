from __future__ import annotations

import re

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_LATIN_WORD_RE = re.compile(r"[A-Za-z]+")


def is_predominantly_english(text: str) -> bool:
    """判断短语是否以英文为主（应改写为中文主体）。"""
    text = text.strip()
    if not text:
        return False

    cjk = len(_CJK_RE.findall(text))
    latin_words = _LATIN_WORD_RE.findall(text)
    latin_chars = sum(len(w) for w in latin_words)

    if cjk >= 2 and cjk * 2 >= latin_chars:
        return False
    if cjk >= 4:
        return False
    if latin_chars >= 8 and cjk == 0:
        return True
    if len(latin_words) >= 3 and cjk <= 1:
        return True
    return False


def items_need_localization(items: list[str]) -> bool:
    return any(is_predominantly_english(item) for item in items if item.strip())


LOCALIZE_SYSTEM_PROMPT = """你是技术摘要本地化助手。将英文为主的工程进展短语改写为中文摘要。

规则：
- 动作、状态、描述必须用中文
- 文件名、路径、类名、函数名、API、库名、配置项、命令、协议名等专有名词可保留英文
- 每条不超过 50 字，保持原意，不增删事实
- 只输出 JSON，不要 markdown 代码块

JSON schema:
{"items": ["中文短语1", "中文短语2"]}
"""


def build_localize_user_prompt(items: list[str]) -> str:
    parts = [
        "将以下短语逐条改写为中文主体（专有名词可保留英文）。"
        "输出 items 数组长度必须与输入相同，顺序一一对应。\n\n"
    ]
    for i, item in enumerate(items, 1):
        parts.append(f"{i}. {item}\n")
    parts.append("\n请输出 JSON。")
    return "".join(parts)
