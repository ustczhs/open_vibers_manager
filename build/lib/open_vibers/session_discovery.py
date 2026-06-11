from __future__ import annotations

import json
import os
from pathlib import Path

from open_vibers.adapters.base import (
    cursor_dir_matches_project,
    decode_kiro_workspace_dir,
    normalize_project_path,
    paths_match,
)
from open_vibers.adapters.codex import CodexAdapter


def path_under_scan_roots(path: str, scan_roots: list[str]) -> bool:
    resolved = normalize_project_path(path)
    for root in scan_roots:
        base = normalize_project_path(root)
        if resolved == base or resolved.startswith(base + os.sep):
            return True
    return False


def has_git_repo(path: str) -> bool:
    return (Path(path) / ".git").is_dir()


def _resolve_cursor_workspace(
    cursor_dirname: str, scan_roots: list[str], max_depth: int
) -> str | None:
    for root in scan_roots:
        base = Path(os.path.expanduser(root)).resolve()
        if not base.is_dir():
            continue
        for dirpath, dirnames, _ in os.walk(base):
            current = Path(dirpath)
            try:
                depth = len(current.relative_to(base).parts)
            except ValueError:
                continue
            if cursor_dir_matches_project(cursor_dirname, str(current)):
                return normalize_project_path(str(current))
            if depth >= max_depth:
                dirnames.clear()
    return None


def _cursor_has_sessions(project_dir: Path) -> bool:
    transcripts = project_dir / "agent-transcripts"
    if not transcripts.is_dir():
        return False
    for session_dir in transcripts.iterdir():
        if not session_dir.is_dir() or session_dir.name == "subagents":
            continue
        if (session_dir / f"{session_dir.name}.jsonl").exists():
            return True
    return False


def discover_cursor_projects(
    cursor_root: str, scan_roots: list[str], max_depth: int = 4
) -> set[str]:
    found: set[str] = set()
    root = Path(os.path.expanduser(cursor_root))
    if not root.is_dir():
        return found
    for project_dir in root.iterdir():
        if not project_dir.is_dir() or not _cursor_has_sessions(project_dir):
            continue
        resolved = _resolve_cursor_workspace(project_dir.name, scan_roots, max_depth)
        if resolved and Path(resolved).is_dir() and path_under_scan_roots(resolved, scan_roots):
            found.add(resolved)
    return found


def discover_codex_projects(codex_root: str, scan_roots: list[str]) -> set[str]:
    found: set[str] = set()
    root = Path(os.path.expanduser(codex_root))
    if not root.is_dir():
        return found
    for path in root.rglob("rollout-*.jsonl"):
        meta = CodexAdapter._read_meta(path)
        if not meta:
            continue
        candidates = [meta.get("cwd"), *(meta.get("workspace_roots") or [])]
        for candidate in candidates:
            if not candidate:
                continue
            resolved = normalize_project_path(str(candidate))
            if not Path(resolved).is_dir():
                continue
            if path_under_scan_roots(resolved, scan_roots):
                found.add(resolved)
    return found


def discover_kiro_projects(kiro_root: str, scan_roots: list[str]) -> set[str]:
    found: set[str] = set()
    workspace_root = Path(os.path.expanduser(kiro_root)) / "workspace-sessions"
    if not workspace_root.is_dir():
        return found
    for ws_dir in workspace_root.iterdir():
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
            if not entry.get("sessionId"):
                continue
            ws_path = entry.get("workspaceDirectory") or decode_kiro_workspace_dir(
                ws_dir.name
            )
            if not ws_path:
                continue
            resolved = normalize_project_path(str(ws_path))
            if not Path(resolved).is_dir():
                continue
            if path_under_scan_roots(resolved, scan_roots):
                found.add(resolved)
    return found


def discover_opencode_projects(opencode_root: str, scan_roots: list[str]) -> set[str]:
    found: set[str] = set()
    session_root = Path(os.path.expanduser(opencode_root)) / "session"
    if not session_root.is_dir():
        return found
    for session_file in session_root.rglob("ses_*.json"):
        try:
            data = json.loads(session_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        directory = data.get("directory")
        if not directory:
            continue
        resolved = normalize_project_path(str(directory))
        if not Path(resolved).is_dir():
            continue
        if path_under_scan_roots(resolved, scan_roots):
            found.add(resolved)
    return found


def discover_session_projects(
    scan_roots: list[str],
    session_sources: dict[str, str],
    max_depth: int = 4,
) -> list[str]:
    if not scan_roots:
        return []
    found: set[str] = set()
    found |= discover_cursor_projects(
        session_sources.get("cursor", ""), scan_roots, max_depth
    )
    found |= discover_codex_projects(session_sources.get("codex", ""), scan_roots)
    found |= discover_kiro_projects(session_sources.get("kiro", ""), scan_roots)
    found |= discover_opencode_projects(
        session_sources.get("opencode", ""), scan_roots
    )
    return sorted(found)
