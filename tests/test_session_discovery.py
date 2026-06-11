from pathlib import Path

from open_vibers.adapters.base import project_path_to_cursor_dir
from open_vibers.scanner import discover_all_projects
from open_vibers.session_discovery import (
    discover_cursor_projects,
    path_under_scan_roots,
)


def test_path_under_scan_roots():
    assert path_under_scan_roots(
        "/home/zhs/code2026/atools/open_vibers_manager",
        ["/home/zhs/code2026"],
    )
    assert path_under_scan_roots(
        "/home/zhs/code2026/atools/open_vibers_manager",
        ["/home/zhs/code2026/atools/open_vibers_manager"],
    )
    assert not path_under_scan_roots(
        "/home/zhs/other",
        ["/home/zhs/code2026"],
    )


def test_discover_cursor_projects(tmp_path):
    workspace = tmp_path / "workspace" / "my_project"
    workspace.mkdir(parents=True)
    scan_roots = [str(tmp_path / "workspace")]

    cursor_root = tmp_path / "cursor"
    encoded = project_path_to_cursor_dir(str(workspace.resolve()))
    project_dir = cursor_root / encoded / "agent-transcripts" / "sess-1"
    project_dir.mkdir(parents=True)
    (project_dir / "sess-1.jsonl").write_text('{"role":"user"}\n', encoding="utf-8")

    found = discover_cursor_projects(str(cursor_root), scan_roots, max_depth=4)
    assert str(workspace.resolve()) in found


def test_discover_all_projects_merges_git_and_session(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    no_git = workspace / "session_only"
    no_git.mkdir()
    with_git = workspace / "with_git"
    with_git.mkdir()
    (with_git / ".git").mkdir()

    cursor_root = tmp_path / "cursor"
    encoded = project_path_to_cursor_dir(str(no_git.resolve()))
    project_dir = cursor_root / encoded / "agent-transcripts" / "sess-1"
    project_dir.mkdir(parents=True)
    (project_dir / "sess-1.jsonl").write_text('{"role":"user"}\n', encoding="utf-8")

    sources = {
        "kiro": str(tmp_path / "empty-kiro"),
        "cursor": str(cursor_root),
        "codex": str(tmp_path / "empty-codex"),
        "opencode": str(tmp_path / "empty-opencode"),
    }
    projects = dict(
        discover_all_projects([str(workspace)], sources, max_depth=4)
    )
    assert projects[str(with_git.resolve())] is True
    assert projects[str(no_git.resolve())] is False
