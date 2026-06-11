from __future__ import annotations

import os
from pathlib import Path

from open_vibers.config import AppConfig, get_config
from open_vibers.db import Database, get_db
from open_vibers.session_discovery import (
    discover_session_projects,
    has_git_repo,
)


def discover_git_repos(roots: list[str], max_depth: int = 4) -> list[Path]:
    found: list[Path] = []
    seen: set[Path] = set()
    for root in roots:
        base = Path(os.path.expanduser(root)).resolve()
        if not base.is_dir():
            continue
        for dirpath, dirnames, _ in os.walk(base):
            current = Path(dirpath)
            depth = len(current.relative_to(base).parts)
            if (current / ".git").is_dir():
                if current not in seen:
                    seen.add(current)
                    found.append(current)
                dirnames.clear()
                continue
            if depth >= max_depth:
                dirnames.clear()
    return sorted(found)


def discover_all_projects(
    roots: list[str],
    session_sources: dict[str, str],
    max_depth: int = 4,
) -> list[tuple[str, bool]]:
    """Return (path, has_git) from git scan and session scan merged."""
    paths: dict[str, bool] = {}
    for repo in discover_git_repos(roots, max_depth):
        resolved = str(repo.resolve())
        paths[resolved] = True
    for project_path in discover_session_projects(roots, session_sources, max_depth):
        if project_path not in paths:
            paths[project_path] = has_git_repo(project_path)
        elif not paths[project_path]:
            paths[project_path] = has_git_repo(project_path)
    return sorted(paths.items())


def scan_repositories(db: Database | None = None, config: AppConfig | None = None) -> int:
    cfg = config or get_config()
    db = db or get_db(cfg)
    settings = db.get_settings()
    roots = settings.scan_roots
    if not roots:
        return 0
    projects = discover_all_projects(roots, cfg.session_sources, settings.max_depth)
    count = 0
    for path, git in projects:
        db.upsert_project(path, has_git=git)
        count += 1
    return count
