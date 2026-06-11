import subprocess
from pathlib import Path

from open_vibers.git_service import collect_git_snapshot


def test_collect_git_snapshot(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test"],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    (repo / "README.md").write_text("hello")
    subprocess.run(["git", "add", "README.md"], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "init"],
        cwd=repo,
        check=True,
        capture_output=True,
    )

    snap = collect_git_snapshot(str(repo))
    assert snap is not None
    assert snap.branch == "master" or snap.branch == "main"
    assert snap.last_commit_msg == "init"
    assert snap.uncommitted_count == 0
