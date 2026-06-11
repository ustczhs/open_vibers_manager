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
    assert snap.ahead_count == 0
    assert not snap.has_upstream


def test_collect_git_snapshot_detects_unpushed_commits(tmp_path):
    remote = tmp_path / "remote.git"
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "--bare", str(remote)], check=True, capture_output=True)
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    for key, val in [("user.email", "test@example.com"), ("user.name", "Test")]:
        subprocess.run(["git", "config", key, val], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "checkout", "-b", "main"], cwd=repo, check=True, capture_output=True)
    (repo / "README.md").write_text("hello")
    subprocess.run(["git", "add", "README.md"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "remote", "add", "origin", str(remote)],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "push", "-u", "origin", "main"],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    (repo / "feature.txt").write_text("new")
    subprocess.run(["git", "add", "feature.txt"], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "add feature"],
        cwd=repo,
        check=True,
        capture_output=True,
    )

    snap = collect_git_snapshot(str(repo))
    assert snap is not None
    assert snap.uncommitted_count == 0
    assert snap.has_upstream
    assert snap.ahead_count == 1
    assert snap.needs_push_reminder
