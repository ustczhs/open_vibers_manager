from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class Tier(str, Enum):
    WHITE = "white"
    GRAY = "gray"
    BLACK = "black"


class Lifecycle(str, Enum):
    ACTIVE = "active"
    PAUSED = "paused"
    DONE = "done"
    ABANDONED = "abandoned"


class SessionSource(str, Enum):
    KIRO = "kiro"
    CURSOR = "cursor"
    CODEX = "codex"
    OPENCODE = "opencode"


class ChatMessage(BaseModel):
    role: str
    text: str
    timestamp: datetime | None = None


class SessionRef(BaseModel):
    source: SessionSource
    session_key: str
    project_path: str
    title: str | None = None
    file_path: str | None = None
    updated_at: datetime | None = None


class ProjectSummary(BaseModel):
    progress_summary: str | None = None
    recent_implementations: list[str] = Field(default_factory=list)
    recent_features: list[str] = Field(default_factory=list)
    in_progress: list[str] = Field(default_factory=list)
    completed: list[str] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    suggested_lifecycle: Lifecycle | None = None
    confidence: float = 0.0
    sources: list[str] = Field(default_factory=list)
    implemented_uncommitted: list[str] = Field(default_factory=list)


class GitSnapshot(BaseModel):
    branch: str | None = None
    last_commit_at: datetime | None = None
    last_commit_msg: str | None = None
    uncommitted_count: int = 0
    uncommitted_files: list[str] = Field(default_factory=list)
    diff_stat: str | None = None
    needs_commit_reminder: bool = False
    upstream: str | None = None
    ahead_count: int = 0
    behind_count: int = 0
    has_upstream: bool = False
    needs_push_reminder: bool = False


class ProjectNote(BaseModel):
    content: str = ""
    updated_at: datetime | None = None


class Project(BaseModel):
    id: int
    path: str
    name: str
    tier: Tier
    lifecycle: Lifecycle
    needs_focus: bool
    is_session_active: bool
    has_git: bool = True
    last_active_at: datetime | None = None
    updated_at: datetime | None = None
    summary: ProjectSummary | None = None
    git: GitSnapshot | None = None
    note: ProjectNote | None = None


class ProjectNoteUpdate(BaseModel):
    content: str


class ProjectUpdate(BaseModel):
    tier: Tier | None = None
    lifecycle: Lifecycle | None = None
    needs_focus: bool | None = None


class Settings(BaseModel):
    scan_roots: list[str] = Field(default_factory=list)
    max_depth: int = 4
    active_window_minutes: int = 15
    scheduler_enabled: bool = True
    cron_hour: int = 20
    cron_minute: int = 0
    terminal_command: str = "gnome-terminal --working-directory={path}"
    llm_provider: str = "openai_compatible"
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    session_sources: dict[str, str] = Field(default_factory=dict)


class SettingsUpdate(BaseModel):
    scan_roots: list[str] | None = None
    max_depth: int | None = None
    active_window_minutes: int | None = None
    scheduler_enabled: bool | None = None
    cron_hour: int | None = None
    cron_minute: int | None = None
    terminal_command: str | None = None
    llm_provider: str | None = None
    llm_base_url: str | None = None
    llm_api_key: str | None = None
    llm_model: str | None = None


class LlmTestRequest(BaseModel):
    llm_provider: str | None = None
    llm_base_url: str | None = None
    llm_api_key: str | None = None
    llm_model: str | None = None


class ScanRootCreate(BaseModel):
    path: str


def summary_from_dict(data: dict[str, Any] | None) -> ProjectSummary | None:
    if not data:
        return None
    lifecycle = data.get("suggested_lifecycle")
    if lifecycle and isinstance(lifecycle, str):
        try:
            data = {**data, "suggested_lifecycle": Lifecycle(lifecycle)}
        except ValueError:
            data = {**data, "suggested_lifecycle": None}
    return ProjectSummary.model_validate(data)
