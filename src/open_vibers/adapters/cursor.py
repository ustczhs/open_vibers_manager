from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from open_vibers.adapters.base import (
    SessionAdapter,
    cursor_dir_matches_project,
    extract_user_query,
    normalize_project_path,
)
from open_vibers.models import ChatMessage, SessionRef, SessionSource


class CursorAdapter(SessionAdapter):
    source = SessionSource.CURSOR

    def __init__(self, root: str):
        self.root = Path(root)

    def list_sessions_for_project(self, project_path: str) -> list[SessionRef]:
        if not self.root.is_dir():
            return []
        target = normalize_project_path(project_path)
        sessions: list[SessionRef] = []
        for project_dir in self.root.iterdir():
            if not project_dir.is_dir():
                continue
            if not cursor_dir_matches_project(project_dir.name, target):
                continue
            transcripts = project_dir / "agent-transcripts"
            if not transcripts.is_dir():
                continue
            for session_dir in transcripts.iterdir():
                if not session_dir.is_dir() or session_dir.name == "subagents":
                    continue
                jsonl = session_dir / f"{session_dir.name}.jsonl"
                if not jsonl.exists():
                    continue
                updated = datetime.fromtimestamp(
                    jsonl.stat().st_mtime, tz=timezone.utc
                )
                sessions.append(
                    SessionRef(
                        source=SessionSource.CURSOR,
                        session_key=session_dir.name,
                        project_path=target,
                        title=None,
                        file_path=str(jsonl),
                        updated_at=updated,
                    )
                )
        return sessions

    def extract_messages(
        self, session: SessionRef, since_offset: str
    ) -> tuple[list[ChatMessage], str]:
        if not session.file_path:
            return [], since_offset
        path = Path(session.file_path)
        if not path.exists():
            return [], since_offset
        start = int(since_offset or "0")
        messages: list[ChatMessage] = []
        line_no = 0
        with open(path, encoding="utf-8") as f:
            for line in f:
                line_no += 1
                if line_no <= start:
                    continue
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                role = row.get("role")
                if role not in ("user", "assistant"):
                    continue
                content = row.get("message", {}).get("content", [])
                text = _cursor_content_to_text(content)
                if not text:
                    continue
                if role == "user":
                    text = extract_user_query(text)
                messages.append(ChatMessage(role=role, text=text))
        return messages, str(line_no)


def _cursor_content_to_text(content) -> str:
    if isinstance(content, str):
        return content.strip()
    parts: list[str] = []
    for block in content or []:
        if not isinstance(block, dict):
            continue
        block_type = block.get("type")
        if block_type == "text":
            parts.append(str(block.get("text", "")))
        elif block_type == "tool_use":
            name = block.get("name", "tool")
            inp = block.get("input") or {}
            if name in ("Write", "StrReplace", "apply_patch"):
                path = inp.get("path") or inp.get("file_path") or ""
                parts.append(f"[{name}] {path}".strip())
            elif name == "Shell":
                cmd = inp.get("command", "")
                parts.append(f"[Shell] {cmd[:120]}")
            else:
                parts.append(f"[{name}]")
    return "\n".join(p for p in parts if p).strip()
