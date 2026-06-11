from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter, HTTPException

from open_vibers.actions import (
    directory_picker_available,
    open_directory,
    open_terminal,
    pick_directory,
)
from open_vibers.db import get_db
from open_vibers.models import (
    LlmTestRequest,
    ProjectNoteUpdate,
    ProjectUpdate,
    ScanRootCreate,
    SettingsUpdate,
)
from open_vibers.pipeline import refresh_all, refresh_project
from open_vibers.scanner import scan_repositories
from open_vibers.summarizer.llm import LLMSummarizer, normalize_llm_base_url

router = APIRouter(prefix="/api")


@router.get("/projects")
def list_projects(tier: str | None = None):
    db = get_db()
    from open_vibers.models import Tier

    tier_enum = Tier(tier) if tier else None
    projects = db.list_projects(tier_enum)
    return [p.model_dump(mode="json") for p in projects]


@router.get("/projects/{project_id}")
def get_project(project_id: int):
    db = get_db()
    project = db.get_project(project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    return project.model_dump(mode="json")


@router.patch("/projects/{project_id}")
def update_project(project_id: int, body: ProjectUpdate):
    db = get_db()
    project = db.get_project(project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    db.update_project(
        project_id,
        tier=body.tier,
        lifecycle=body.lifecycle,
        needs_focus=body.needs_focus,
    )
    updated = db.get_project(project_id)
    return updated.model_dump(mode="json")


@router.put("/projects/{project_id}/note")
def update_project_note(project_id: int, body: ProjectNoteUpdate):
    db = get_db()
    if not db.get_project(project_id):
        raise HTTPException(404, "Project not found")
    note = db.save_project_note(project_id, body.content)
    return note.model_dump(mode="json")


@router.post("/projects/{project_id}/refresh")
def refresh_one(project_id: int):
    db = get_db()
    if not db.get_project(project_id):
        raise HTTPException(404, "Project not found")
    return refresh_project(project_id, db)


@router.post("/projects/{project_id}/open-dir")
def project_open_dir(project_id: int):
    db = get_db()
    project = db.get_project(project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    ok, msg = open_directory(project.path)
    if not ok:
        raise HTTPException(400, msg)
    return {"ok": True, "message": msg}


@router.post("/projects/{project_id}/open-terminal")
def project_open_terminal(project_id: int):
    db = get_db()
    project = db.get_project(project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    ok, msg = open_terminal(project.path, db)
    if not ok:
        raise HTTPException(400, msg)
    return {"ok": True, "message": msg}


@router.post("/scan")
def scan():
    count = scan_repositories()
    return {"ok": True, "discovered": count}


@router.post("/refresh")
def refresh():
    return refresh_all()


@router.get("/settings")
def get_settings():
    return get_db().get_settings().model_dump(mode="json")


@router.put("/settings")
def update_settings(body: SettingsUpdate):
    db = get_db()
    mapping = body.model_dump(exclude_unset=True)
    _normalize_llm_mapping(mapping, db.get_settings().llm_provider)
    for key, value in mapping.items():
        db.set_setting(key, value)
    return db.get_settings().model_dump(mode="json")


def _normalize_llm_mapping(mapping: dict, default_provider: str) -> None:
    if "llm_base_url" not in mapping or not mapping["llm_base_url"]:
        return
    provider = mapping.get("llm_provider") or default_provider
    if provider == "ollama":
        mapping["llm_base_url"] = mapping["llm_base_url"].strip().rstrip("/")
    else:
        mapping["llm_base_url"] = normalize_llm_base_url(mapping["llm_base_url"])


def _settings_for_llm_test(body: LlmTestRequest | None):
    db = get_db()
    saved = db.get_settings()
    if not body:
        return saved
    patch = body.model_dump(exclude_unset=True)
    merged = saved.model_copy(update=patch)
    if "llm_base_url" in patch and patch["llm_base_url"]:
        provider = patch.get("llm_provider") or merged.llm_provider
        if provider == "ollama":
            merged.llm_base_url = patch["llm_base_url"].strip().rstrip("/")
        else:
            merged.llm_base_url = normalize_llm_base_url(patch["llm_base_url"])
    return merged


@router.post("/settings/test-llm")
def test_llm(body: LlmTestRequest | None = None):
    settings = _settings_for_llm_test(body)
    return LLMSummarizer().test_connection(settings)


@router.get("/scan-roots")
def list_scan_roots():
    return {"roots": get_db().get_settings().scan_roots}


@router.post("/scan-roots/pick")
def pick_scan_root():
    if not directory_picker_available():
        raise HTTPException(
            503,
            "无法打开目录选择对话框：请安装 zenity（sudo apt install zenity）或手动输入路径",
        )
    ok, path = pick_directory()
    if not ok or not path:
        return {"ok": False, "cancelled": True}
    return {"ok": True, "path": path}


@router.post("/scan-roots")
def add_scan_root(body: ScanRootCreate):
    path = str(Path(os.path.expanduser(body.path)).resolve())
    if not Path(path).is_dir():
        raise HTTPException(400, "Path is not a directory")
    db = get_db()
    db.add_scan_root(path)
    return {"ok": True, "path": path}


@router.delete("/scan-roots")
def remove_scan_root(path: str):
    resolved = str(Path(os.path.expanduser(path)).resolve())
    get_db().remove_scan_root(resolved)
    return {"ok": True}
