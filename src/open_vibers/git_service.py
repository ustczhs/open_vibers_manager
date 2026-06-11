from __future__ import annotations

import subprocess
from datetime import datetime, timezone
from pathlib import Path

from open_vibers.models import GitSnapshot


def collect_git_snapshot(
    repo_path: str,
    *,
    last_active_at: datetime | None = None,
    completed_items: list[str] | None = None,
) -> GitSnapshot | None:
    path = Path(repo_path)
    if not (path / ".git").is_dir():
        return None

    def run(args: list[str]) -> str | None:
        try:
            result = subprocess.run(
                ["git", "-C", str(path), *args],
                capture_output=True,
                text=True,
                check=False,
                timeout=30,
            )
            if result.returncode != 0:
                return None
            return result.stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            return None

    branch = run(["rev-parse", "--abbrev-ref", "HEAD"])
    log_line = run(["log", "-1", "--format=%cI|%s"])
    last_commit_at = None
    last_commit_msg = None
    if log_line and "|" in log_line:
        ts, msg = log_line.split("|", 1)
        try:
            last_commit_at = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except ValueError:
            last_commit_at = None
        last_commit_msg = msg

    status = run(["status", "--porcelain"]) or ""
    uncommitted_files = [
        line[3:].strip()
        for line in status.splitlines()
        if line.strip()
    ]
    diff_stat = run(["diff", "--stat"]) or ""

    needs_commit_reminder = False
    if uncommitted_files:
        if last_active_at:
            now = datetime.now(timezone.utc)
            active = last_active_at
            if active.tzinfo is None:
                active = active.replace(tzinfo=timezone.utc)
            if (now - active).total_seconds() <= 24 * 3600:
                needs_commit_reminder = True
        else:
            needs_commit_reminder = True

    if completed_items and uncommitted_files and last_commit_at:
        now = datetime.now(timezone.utc)
        commit_time = last_commit_at
        if commit_time.tzinfo is None:
            commit_time = commit_time.replace(tzinfo=timezone.utc)
        if (now - commit_time).total_seconds() > 24 * 3600:
            needs_commit_reminder = True

    return GitSnapshot(
        branch=branch,
        last_commit_at=last_commit_at,
        last_commit_msg=last_commit_msg,
        uncommitted_count=len(uncommitted_files),
        uncommitted_files=uncommitted_files[:20],
        diff_stat=diff_stat[:500] if diff_stat else None,
        needs_commit_reminder=needs_commit_reminder,
    )
