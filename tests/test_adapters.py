from open_vibers.adapters.base import (
    cursor_dir_matches_project,
    cursor_dir_to_path,
    decode_kiro_workspace_dir,
    extract_user_query,
    normalize_project_path,
    project_path_to_cursor_dir,
)
from open_vibers.adapters.cursor import CursorAdapter
from pathlib import Path


def test_cursor_dir_mapping_underscore_to_hyphen():
    path = "/home/zhs/code2026/x5_vision"
    encoded = project_path_to_cursor_dir(path)
    assert encoded == "home-zhs-code2026-x5-vision"
    assert cursor_dir_matches_project("home-zhs-code2026-x5-vision", path)


def test_cursor_dir_matches_open_vibers():
    path = "/home/zhs/code2026/atools/open_vibers_manager"
    assert cursor_dir_matches_project(
        "home-zhs-code2026-atools-open-vibers-manager", path
    )


def test_cursor_adapter_finds_sessions():
    root = Path.home() / ".cursor/projects"
    if not root.is_dir():
        return
    adapter = CursorAdapter(str(root))
    sessions = adapter.list_sessions_for_project("/home/zhs/code2026/x5_vision")
    assert len(sessions) >= 1


def test_decode_kiro_workspace_dir():
    encoded = "L2hvbWUvemhzL2ZpbGVzL2luc2lnaHRzL2h1bWFub2lkX3JvYm90cw__"
    path = decode_kiro_workspace_dir(encoded)
    assert path == "/home/zhs/files/insights/humanoid_robots"


def test_extract_user_query():
    text = "<user_query>hello world</user_query>"
    assert extract_user_query(text) == "hello world"


def test_normalize_project_path(tmp_path):
    p = tmp_path / "repo"
    p.mkdir()
    assert normalize_project_path(str(p)) == str(p.resolve())
