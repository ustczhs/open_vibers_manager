from pathlib import Path

from open_vibers.scanner import discover_git_repos


def test_discover_git_repos(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    repo_a = root / "project-a"
    repo_a.mkdir()
    (repo_a / ".git").mkdir()
    repo_b = root / "nested" / "project-b"
    repo_b.parent.mkdir(parents=True)
    repo_b.mkdir()
    (repo_b / ".git").mkdir()

    found = discover_git_repos([str(root)], max_depth=4)
    paths = {str(p) for p in found}
    assert str(repo_a.resolve()) in paths
    assert str(repo_b.resolve()) in paths
