from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from open_vibers.adapters.base import (
    SessionAdapter,
    dt_from_timestamp,
    normalize_project_path,
    paths_match,
)
from open_vibers.models import ChatMessage, SessionRef, SessionSource


class OpenCodeAdapter(SessionAdapter):
    source = SessionSource.OPENCODE

    def __init__(self, root: str):
        self.root = Path(root)
        self.session_root = self.root / "session"
        self.message_root = self.root / "message"
        self.part_root = self.root / "part"

    def list_sessions_for_project(self, project_path: str) -> list[SessionRef]:
        if not self.session_root.is_dir():
            return []
        target = normalize_project_path(project_path)
        sessions: list[SessionRef] = []
        for session_file in self.session_root.rglob("ses_*.json"):
            try:
                data = json.loads(session_file.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            directory = data.get("directory")
            if not directory or not paths_match(directory, target):
                continue
            session_id = data.get("id") or session_file.stem
            updated = dt_from_timestamp((data.get("time") or {}).get("updated"))
            if updated is None and session_file.exists():
                updated = datetime.fromtimestamp(
                    session_file.stat().st_mtime, tz=timezone.utc
                )
            sessions.append(
                SessionRef(
                    source=SessionSource.OPENCODE,
                    session_key=session_id,
                    project_path=target,
                    title=data.get("title"),
                    file_path=str(session_file),
                    updated_at=updated,
                )
            )
        return sessions

    def extract_messages(
        self, session: SessionRef, since_offset: str
    ) -> tuple[list[ChatMessage], str]:
        session_id = session.session_key
        msg_dir = self.message_root / session_id
        if not msg_dir.is_dir():
            return [], since_offset
        start = int(since_offset or "0")
        msg_files = sorted(msg_dir.glob("msg_*.json"), key=lambda p: p.name)
        messages: list[ChatMessage] = []
        for idx, msg_file in enumerate(msg_files):
            if idx < start:
                continue
            try:
                data = json.loads(msg_file.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            role = data.get("role")
            if role not in ("user", "assistant"):
                continue
            text = _read_message_text(self.part_root, msg_file.stem, data)
            if text:
                messages.append(ChatMessage(role=role, text=text))
        return messages, str(len(msg_files))

    def detect_native_recap(self, session: SessionRef) -> str | None:
        if session.title:
            return session.title
        return None


def _read_message_text(part_root: Path, msg_id: str, data: dict) -> str:
    summary = data.get("summary") or {}
    if isinstance(summary, dict) and summary.get("title"):
        return str(summary["title"]).strip()
    part_dir = part_root / msg_id
    if not part_dir.is_dir():
        return ""
    parts: list[str] = []
    for part_file in sorted(part_dir.glob("prt_*.json")):
        try:
            part = json.loads(part_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if part.get("type") == "text":
            text = part.get("text", "")
            if text:
                parts.append(str(text))
    return "\n".join(parts).strip()
