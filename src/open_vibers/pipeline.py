from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from open_vibers.adapters.base import get_all_adapters
from open_vibers.config import AppConfig, get_config
from open_vibers.db import Database, get_db
from open_vibers.git_service import collect_git_snapshot
from open_vibers.models import ProjectSummary, Tier
from open_vibers.summarizer.llm import LLMSummarizer, is_failure_progress_summary
from open_vibers.session_discovery import has_git_repo

logger = logging.getLogger(__name__)


def _apply_git_hints(summary: ProjectSummary | None, git) -> ProjectSummary | None:
    if not git or git.uncommitted_count <= 0:
        return summary
    if summary and summary.completed and git.needs_commit_reminder:
        summary.implemented_uncommitted = summary.completed[:3]
    if summary is None:
        return ProjectSummary(
            progress_summary=f"工作区有 {git.uncommitted_count} 个未提交改动，会话摘要待 LLM 生成。",
            sources=["git"],
            confidence=0.3,
        )
    return summary


def refresh_project(
    project_id: int,
    db: Database | None = None,
    config: AppConfig | None = None,
) -> dict[str, Any]:
    cfg = config or get_config()
    db = db or get_db(cfg)
    project = db.get_project(project_id)
    if not project:
        return {"ok": False, "error": "project not found"}

    result: dict[str, Any] = {
        "ok": True,
        "project_id": project_id,
        "sessions_found": 0,
        "new_messages": 0,
        "sources": [],
        "summary_updated": False,
        "llm_used": False,
        "llm_error": None,
    }

    adapters = get_all_adapters(cfg.session_sources)
    new_messages: list[dict] = []
    sources: list[str] = []
    native_recaps: list[str] = []
    latest_active: datetime | None = project.last_active_at

    for adapter in adapters:
        sessions = adapter.list_sessions_for_project(project.path)
        result["sessions_found"] += len(sessions)
        for session in sessions:
            offset = db.get_cursor(
                project.path, adapter.source.value, session.session_key
            )
            messages, new_offset = adapter.extract_messages(session, offset)
            recap = adapter.detect_native_recap(session)
            if recap:
                native_recaps.append(recap)
            if messages:
                sources.append(adapter.source.value)
                for msg in messages:
                    new_messages.append({"role": msg.role, "text": msg.text})
                result["new_messages"] += len(messages)
            if new_offset != offset:
                db.set_cursor(
                    project.path,
                    adapter.source.value,
                    session.session_key,
                    new_offset,
                )
            if session.updated_at:
                if latest_active is None or session.updated_at > latest_active:
                    latest_active = session.updated_at

    summarizer = LLMSummarizer(cfg, db)
    has_valid_progress = bool(
        project.summary
        and project.summary.progress_summary
        and not is_failure_progress_summary(project.summary.progress_summary)
    )
    missing_progress = not has_valid_progress
    if summarizer.is_configured() and missing_progress and not new_messages:
        for adapter in adapters:
            for session in adapter.list_sessions_for_project(project.path):
                messages, _ = adapter.extract_messages(session, "0")
                if not messages:
                    continue
                sources.append(adapter.source.value)
                for msg in messages:
                    new_messages.append({"role": msg.role, "text": msg.text})
                result["new_messages"] += len(messages)

    result["sources"] = list(dict.fromkeys(sources))

    summary = summarizer.summarize(
        project.path,
        new_messages,
        project.summary,
        native_recaps,
        result["sources"],
    )
    if summarizer.is_configured() and (new_messages or native_recaps):
        result["llm_used"] = True
    if summarizer.last_error:
        result["llm_error"] = summarizer.last_error

    git = collect_git_snapshot(
        project.path,
        last_active_at=latest_active,
        completed_items=summary.completed if summary else None,
    )

    summary = _apply_git_hints(summary, git)

    if summary:
        db.save_summary(project_id, summary)
        result["summary_updated"] = True

    if git:
        db.save_git_snapshot(project_id, git)

    db.update_project(
        project_id,
        last_active_at=latest_active,
        has_git=has_git_repo(project.path),
    )
    return result


def refresh_all(db: Database | None = None, config: AppConfig | None = None) -> dict[str, Any]:
    cfg = config or get_config()
    db = db or get_db(cfg)
    projects = db.list_projects(tier=Tier.WHITE)
    details: list[dict[str, Any]] = []
    for project in projects:
        try:
            details.append(refresh_project(project.id, db, cfg))
        except Exception as exc:
            logger.exception("Failed to refresh %s: %s", project.path, exc)
            details.append(
                {"ok": False, "project_id": project.id, "error": str(exc)}
            )
    return {
        "ok": True,
        "refreshed": len([d for d in details if d.get("ok")]),
        "details": details,
    }
