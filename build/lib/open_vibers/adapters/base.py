from __future__ import annotations

import base64
import re
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path

from open_vibers.models import ChatMessage, SessionRef, SessionSource


def normalize_project_path(path: str) -> str:
    return str(Path(path).resolve())


def paths_match(a: str, b: str) -> bool:
    return normalize_project_path(a) == normalize_project_path(b)


def decode_kiro_workspace_dir(encoded: str) -> str | None:
    token = encoded.rstrip("_")
    padding = "=" * ((4 - len(token) % 4) % 4)
    try:
        raw = base64.urlsafe_b64decode(token + padding).decode("utf-8")
        return raw
    except (ValueError, UnicodeDecodeError):
        return None


def project_path_to_cursor_dir(path: str) -> str:
    """Cursor encodes workspace paths: '/' and '_' both become '-'."""
    p = normalize_project_path(path).lstrip("/")
    return p.replace("/", "-").replace("_", "-")


def cursor_dir_matches_project(dirname: str, project_path: str) -> bool:
    target = normalize_project_path(project_path)
    expected = project_path_to_cursor_dir(target)
    if dirname == expected:
        return True
    # Legacy encoding kept '/' -> '-' but preserved '_'
    legacy = target.lstrip("/").replace("/", "-")
    return dirname == legacy


def cursor_dir_to_path(dirname: str, known_paths: list[str] | None = None) -> str | None:
    if known_paths:
        for path in known_paths:
            if cursor_dir_matches_project(dirname, path):
                return normalize_project_path(path)
    if not dirname.startswith("home-"):
        return None
    return "/" + dirname.replace("-", "/")


def extract_user_query(text: str) -> str:
    match = re.search(r"<user_query>\s*(.*?)\s*</user_query>", text, re.DOTALL)
    if match:
        return match.group(1).strip()
    return text.strip()


class SessionAdapter(ABC):
    source: SessionSource

    @abstractmethod
    def list_sessions_for_project(self, project_path: str) -> list[SessionRef]:
        raise NotImplementedError

    @abstractmethod
    def extract_messages(
        self, session: SessionRef, since_offset: str
    ) -> tuple[list[ChatMessage], str]:
        raise NotImplementedError

    def detect_native_recap(self, session: SessionRef) -> str | None:
        return None

    def session_files_for_project(self, project_path: str) -> list[Path]:
        return [
            Path(s.file_path)
            for s in self.list_sessions_for_project(project_path)
            if s.file_path
        ]


def get_all_adapters(sources: dict[str, str]) -> list[SessionAdapter]:
    from open_vibers.adapters.codex import CodexAdapter
    from open_vibers.adapters.cursor import CursorAdapter
    from open_vibers.adapters.kiro import KiroAdapter
    from open_vibers.adapters.opencode import OpenCodeAdapter

    return [
        KiroAdapter(sources["kiro"]),
        CursorAdapter(sources["cursor"]),
        CodexAdapter(sources["codex"]),
        OpenCodeAdapter(sources["opencode"]),
    ]


def dt_from_timestamp(value: float | int | str | None) -> datetime | None:
    if value is None:
        return None
    try:
        if isinstance(value, str):
            if value.isdigit():
                ts = int(value)
                if ts > 1_000_000_000_000:
                    ts /= 1000
                return datetime.fromtimestamp(ts, tz=timezone.utc)
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        ts = float(value)
        if ts > 1_000_000_000_000:
            ts /= 1000
        return datetime.fromtimestamp(ts, tz=timezone.utc)
    except (ValueError, OSError, OverflowError):
        return None
