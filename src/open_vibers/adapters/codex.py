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


class CodexAdapter(SessionAdapter):
    source = SessionSource.CODEX

    def __init__(self, root: str):
        self.root = Path(root)
        self._index: dict[str, Path] = {}
        self._meta: dict[str, dict] = {}
        self._build_index()

    def _build_index(self) -> None:
        if not self.root.is_dir():
            return
        for path in self.root.rglob("rollout-*.jsonl"):
            meta = self._read_meta(path)
            if not meta:
                continue
            session_id = meta.get("id") or path.stem
            self._index[session_id] = path
            self._meta[session_id] = meta

    @staticmethod
    def _read_meta(path: Path) -> dict | None:
        try:
            with open(path, encoding="utf-8") as f:
                first = f.readline().strip()
            if not first:
                return None
            row = json.loads(first)
            if row.get("type") != "session_meta":
                return None
            payload = row.get("payload", {})
            payload["_file"] = str(path)
            return payload
        except (json.JSONDecodeError, OSError):
            return None

    def list_sessions_for_project(self, project_path: str) -> list[SessionRef]:
        target = normalize_project_path(project_path)
        sessions: list[SessionRef] = []
        for session_id, meta in self._meta.items():
            cwd = meta.get("cwd")
            roots = meta.get("workspace_roots") or []
            candidates = [cwd, *roots]
            if not any(p and paths_match(p, target) for p in candidates):
                continue
            file_path = self._index.get(session_id)
            updated = None
            if file_path and file_path.exists():
                updated = datetime.fromtimestamp(
                    file_path.stat().st_mtime, tz=timezone.utc
                )
            sessions.append(
                SessionRef(
                    source=SessionSource.CODEX,
                    session_key=session_id,
                    project_path=target,
                    title=meta.get("thread_name"),
                    file_path=str(file_path) if file_path else None,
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
                for msg in _extract_codex_messages(row):
                    messages.append(msg)
        return messages, str(line_no)


def _extract_codex_messages(row: dict) -> list[ChatMessage]:
    row_type = row.get("type")
    if row_type == "event_msg":
        payload = row.get("payload", {})
        event_type = payload.get("type")
        if event_type == "user_message":
            text = payload.get("message", "")
            if text and "<environment_context>" not in text:
                return [ChatMessage(role="user", text=text.strip())]
        if event_type == "agent_message":
            text = payload.get("message", "")
            if text:
                return [ChatMessage(role="assistant", text=text.strip())]
    if row_type == "response_item":
        payload = row.get("payload", {})
        if payload.get("type") != "message":
            return []
        role = payload.get("role")
        if role not in ("user", "assistant"):
            return []
        parts = []
        for block in payload.get("content", []):
            if not isinstance(block, dict):
                continue
            if block.get("type") in ("input_text", "output_text", "text"):
                text = block.get("text", "")
                if text and "<environment_context>" not in text:
                    parts.append(text)
        text = "\n".join(parts).strip()
        if text:
            return [ChatMessage(role=role, text=text)]
    return []
