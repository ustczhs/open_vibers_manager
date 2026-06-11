from __future__ import annotations

import re
from pathlib import Path

_CODE_TOOL_RE = re.compile(
    r"\[(Write|StrReplace|apply_patch|EditNotebook)\]\s*([^\s\n\[]+)",
    re.IGNORECASE,
)


def extract_changed_files(messages: list[dict]) -> list[str]:
    """从会话消息中解析 Write/StrReplace 等工具触及的文件路径。"""
    seen: set[str] = set()
    out: list[str] = []
    for msg in messages:
        if msg.get("role") != "assistant":
            continue
        text = str(msg.get("text") or "")
        for match in _CODE_TOOL_RE.finditer(text):
            path = match.group(2).strip().strip("'\"")
            if not path or path in seen:
                continue
            seen.add(path)
            out.append(path)
    return out


def _skip_git_path(path: str) -> bool:
    lowered = path.lower()
    return (
        "__pycache__" in lowered
        or lowered.endswith(".pyc")
        or path.startswith("build/lib/")
    )


def git_files_to_hints(uncommitted_files: list[str] | None) -> list[str]:
    if not uncommitted_files:
        return []
    out: list[str] = []
    for f in uncommitted_files:
        if _skip_git_path(f):
            continue
        out.append(f"Git 未提交: {f}")
        if len(out) >= 10:
            break
    return out


def build_code_change_hints(
    messages: list[dict],
    *,
    uncommitted_files: list[str] | None = None,
) -> list[str]:
    hints: list[str] = []
    seen: set[str] = set()

    def add(item: str) -> None:
        text = item.strip()
        if text and text not in seen:
            seen.add(text)
            hints.append(text)

    for item in git_files_to_hints(uncommitted_files):
        add(item)

    for path in extract_changed_files(messages):
        name = Path(path).name
        add(f"代码变更: {name}")

    return hints[:16]


def hints_to_fallback_implementation(hints: list[str]) -> str:
    if not hints:
        return ""
    names: list[str] = []
    for hint in hints:
        if hint.startswith("代码变更:"):
            names.append(hint.split(":", 1)[1].strip())
        elif hint.startswith("Git 未提交:"):
            names.append(Path(hint.split(":", 1)[1].strip()).name)
    names = list(dict.fromkeys(names))
    if not names:
        return "完成代码改动"
    if len(names) == 1:
        return f"完成代码改动（{names[0]}）"
    if len(names) == 2:
        return f"完成代码改动（{names[0]}、{names[1]}）"
    return f"完成代码改动（{names[0]}、{names[1]} 等 {len(names)} 项）"


def summary_covers_hints(summary_text: str, hints: list[str]) -> bool:
    if not hints or not summary_text:
        return False
    lowered = summary_text.lower()
    hits = 0
    for hint in hints:
        token = hint.split(":", 1)[-1].strip().lower()
        base = Path(token).stem.lower()
        if base and (base in lowered or token in lowered):
            hits += 1
    return hits >= max(1, len(hints) // 3)
