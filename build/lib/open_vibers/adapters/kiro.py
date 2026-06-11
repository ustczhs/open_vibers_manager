from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from open_vibers.adapters.base import (
    SessionAdapter,
    decode_kiro_workspace_dir,
    dt_from_timestamp,
    normalize_project_path,
    paths_match,
)
from open_vibers.models import ChatMessage, SessionRef, SessionSource


class KiroAdapter(SessionAdapter):
    source = SessionSource.KIRO

    def __init__(self, root: str):
        self.root = Path(root)
        self.workspace_root = self.root / "workspace-sessions"

    def list_sessions_for_project(self, project_path: str) -> list[SessionRef]:
        if not self.workspace_root.is_dir():
            return []
        target = normalize_project_path(project_path)
        sessions: list[SessionRef] = []
        for ws_dir in self.workspace_root.iterdir():
            if not ws_dir.is_dir():
                continue
            index_file = ws_dir / "sessions.json"
            if not index_file.exists():
                continue
            try:
                entries = json.loads(index_file.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            if not isinstance(entries, list):
                continue
            for entry in entries:
                ws_path = entry.get("workspaceDirectory")
                if not ws_path:
                    ws_path = decode_kiro_workspace_dir(ws_dir.name)
                if not ws_path or not paths_match(ws_path, target):
                    continue
                session_id = entry.get("sessionId")
                if not session_id:
                    continue
                session_file = ws_dir / f"{session_id}.json"
                updated = None
                if session_file.exists():
                    updated = datetime.fromtimestamp(
                        session_file.stat().st_mtime, tz=timezone.utc
                    )
                sessions.append(
                    SessionRef(
                        source=SessionSource.KIRO,
                        session_key=session_id,
                        project_path=target,
                        title=entry.get("title"),
                        file_path=str(session_file) if session_file.exists() else None,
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
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return [], since_offset
        history = data.get("history", [])
        start = int(since_offset or "0")
        messages: list[ChatMessage] = []
        for idx, item in enumerate(history[start:], start=start):
            msg = item.get("message", {})
            role = msg.get("role")
            if role not in ("user", "assistant"):
                continue
            text = _content_to_text(msg.get("content"))
            if text:
                messages.append(ChatMessage(role=role, text=text))
        return messages, str(len(history))

    def detect_native_recap(self, session: SessionRef) -> str | None:
        if session.title:
            return session.title
        return None


def _content_to_text(content) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(str(block.get("text", "")))
        return "\n".join(p for p in parts if p).strip()
    return ""
