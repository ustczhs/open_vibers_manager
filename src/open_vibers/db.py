from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from open_vibers.config import AppConfig, get_config
from open_vibers.models import (
    GitSnapshot,
    Lifecycle,
    Project,
    ProjectNote,
    ProjectSummary,
    Settings,
    Tier,
    summary_from_dict,
)


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


class Database:
    def __init__(self, config: AppConfig | None = None):
        self.config = config or get_config()
        self.path = self.config.db_path
        self._init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    path TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL,
                    tier TEXT NOT NULL DEFAULT 'gray',
                    lifecycle TEXT NOT NULL DEFAULT 'active',
                    needs_focus INTEGER NOT NULL DEFAULT 0,
                    is_session_active INTEGER NOT NULL DEFAULT 0,
                    has_git INTEGER NOT NULL DEFAULT 1,
                    last_active_at TEXT,
                    updated_at TEXT
                );

                CREATE TABLE IF NOT EXISTS scan_roots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    path TEXT NOT NULL UNIQUE
                );

                CREATE TABLE IF NOT EXISTS session_cursors (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_path TEXT NOT NULL,
                    source TEXT NOT NULL,
                    session_key TEXT NOT NULL,
                    offset_value TEXT NOT NULL DEFAULT '0',
                    updated_at TEXT,
                    UNIQUE(project_path, source, session_key)
                );

                CREATE TABLE IF NOT EXISTS summaries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL UNIQUE,
                    content_json TEXT NOT NULL,
                    updated_at TEXT,
                    FOREIGN KEY(project_id) REFERENCES projects(id)
                );

                CREATE TABLE IF NOT EXISTS git_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL UNIQUE,
                    branch TEXT,
                    last_commit_at TEXT,
                    last_commit_msg TEXT,
                    uncommitted_count INTEGER NOT NULL DEFAULT 0,
                    uncommitted_files_json TEXT NOT NULL DEFAULT '[]',
                    diff_stat TEXT,
                    needs_commit_reminder INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT,
                    FOREIGN KEY(project_id) REFERENCES projects(id)
                );

                CREATE TABLE IF NOT EXISTS project_notes (
                    project_id INTEGER PRIMARY KEY,
                    content TEXT NOT NULL DEFAULT '',
                    updated_at TEXT,
                    FOREIGN KEY(project_id) REFERENCES projects(id)
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
            self._migrate_schema(conn)

    def _migrate_schema(self, conn: sqlite3.Connection) -> None:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(projects)")}
        if "has_git" not in cols:
            conn.execute(
                "ALTER TABLE projects ADD COLUMN has_git INTEGER NOT NULL DEFAULT 1"
            )
        git_cols = {row[1] for row in conn.execute("PRAGMA table_info(git_snapshots)")}
        for name, ddl in (
            ("upstream", "ALTER TABLE git_snapshots ADD COLUMN upstream TEXT"),
            ("ahead_count", "ALTER TABLE git_snapshots ADD COLUMN ahead_count INTEGER NOT NULL DEFAULT 0"),
            ("behind_count", "ALTER TABLE git_snapshots ADD COLUMN behind_count INTEGER NOT NULL DEFAULT 0"),
            ("has_upstream", "ALTER TABLE git_snapshots ADD COLUMN has_upstream INTEGER NOT NULL DEFAULT 0"),
            ("needs_push_reminder", "ALTER TABLE git_snapshots ADD COLUMN needs_push_reminder INTEGER NOT NULL DEFAULT 0"),
        ):
            if name not in git_cols:
                conn.execute(ddl)

    def get_settings(self) -> Settings:
        cfg = self.config
        with self.connect() as conn:
            roots = [
                row["path"]
                for row in conn.execute("SELECT path FROM scan_roots ORDER BY path")
            ]
        overrides: dict[str, Any] = {}
        with self.connect() as conn:
            for row in conn.execute("SELECT key, value FROM settings"):
                overrides[row["key"]] = json.loads(row["value"])

        from open_vibers.summarizer.llm import normalize_llm_base_url

        defaults = Settings()
        llm_provider = str(overrides.get("llm_provider", defaults.llm_provider))
        raw_llm_base_url = str(overrides.get("llm_base_url", defaults.llm_base_url))
        if llm_provider == "ollama":
            llm_base_url = raw_llm_base_url.strip().rstrip("/")
        elif raw_llm_base_url.strip():
            llm_base_url = normalize_llm_base_url(raw_llm_base_url)
        else:
            llm_base_url = ""

        return Settings(
            scan_roots=roots,
            max_depth=int(overrides.get("max_depth", cfg.max_depth)),
            active_window_minutes=int(
                overrides.get("active_window_minutes", cfg.active_window_minutes)
            ),
            scheduler_enabled=bool(
                overrides.get("scheduler_enabled", cfg.scheduler_enabled)
            ),
            cron_hour=int(overrides.get("cron_hour", cfg.cron_hour)),
            cron_minute=int(overrides.get("cron_minute", cfg.cron_minute)),
            terminal_command=str(
                overrides.get("terminal_command", cfg.terminal_command)
            ),
            llm_provider=llm_provider,
            llm_base_url=llm_base_url,
            llm_api_key=str(overrides.get("llm_api_key", defaults.llm_api_key)),
            llm_model=str(overrides.get("llm_model", defaults.llm_model)),
            session_sources=cfg.session_sources,
        )

    def set_setting(self, key: str, value: Any) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO settings(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, json.dumps(value)),
            )

    def add_scan_root(self, path: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO scan_roots(path) VALUES(?)",
                (path,),
            )

    def remove_scan_root(self, path: str) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM scan_roots WHERE path=?", (path,))

    def upsert_project(
        self,
        path: str,
        name: str | None = None,
        tier: Tier | None = None,
        has_git: bool | None = None,
    ) -> int:
        resolved = str(Path(path).resolve())
        display_name = name or Path(resolved).name
        now = _utcnow()
        if has_git is None:
            has_git = (Path(resolved) / ".git").is_dir()
        with self.connect() as conn:
            row = conn.execute(
                "SELECT id, tier FROM projects WHERE path=?", (resolved,)
            ).fetchone()
            if row:
                updates: list[str] = []
                values: list[Any] = []
                if tier is not None:
                    updates.append("tier=?")
                    values.append(tier.value)
                updates.append("has_git=?")
                values.append(1 if has_git else 0)
                updates.append("updated_at=?")
                values.append(now)
                values.append(row["id"])
                conn.execute(
                    f"UPDATE projects SET {', '.join(updates)} WHERE id=?",
                    values,
                )
                return int(row["id"])
            conn.execute(
                "INSERT INTO projects(path, name, tier, has_git, updated_at) "
                "VALUES(?, ?, ?, ?, ?)",
                (
                    resolved,
                    display_name,
                    (tier or Tier.GRAY).value,
                    1 if has_git else 0,
                    now,
                ),
            )
            return int(
                conn.execute(
                    "SELECT id FROM projects WHERE path=?", (resolved,)
                ).fetchone()["id"]
            )

    def update_project(
        self,
        project_id: int,
        *,
        tier: Tier | None = None,
        lifecycle: Lifecycle | None = None,
        needs_focus: bool | None = None,
        is_session_active: bool | None = None,
        last_active_at: datetime | None = None,
        has_git: bool | None = None,
    ) -> None:
        fields: list[str] = []
        values: list[Any] = []
        if tier is not None:
            fields.append("tier=?")
            values.append(tier.value)
        if lifecycle is not None:
            fields.append("lifecycle=?")
            values.append(lifecycle.value)
        if needs_focus is not None:
            fields.append("needs_focus=?")
            values.append(1 if needs_focus else 0)
        if is_session_active is not None:
            fields.append("is_session_active=?")
            values.append(1 if is_session_active else 0)
        if last_active_at is not None:
            fields.append("last_active_at=?")
            values.append(last_active_at.isoformat())
        if has_git is not None:
            fields.append("has_git=?")
            values.append(1 if has_git else 0)
        fields.append("updated_at=?")
        values.append(_utcnow())
        values.append(project_id)
        with self.connect() as conn:
            conn.execute(
                f"UPDATE projects SET {', '.join(fields)} WHERE id=?",
                values,
            )

    def list_projects(self, tier: Tier | None = None) -> list[Project]:
        query = "SELECT * FROM projects"
        params: tuple[Any, ...] = ()
        if tier is not None:
            query += " WHERE tier=?"
            params = (tier.value,)
        if tier == Tier.WHITE:
            query += (
                " ORDER BY needs_focus DESC,"
                " COALESCE(last_active_at, '') DESC, name ASC"
            )
        elif tier is None:
            query += (
                " ORDER BY tier ASC, needs_focus DESC,"
                " CASE WHEN tier = 'white' THEN COALESCE(last_active_at, '')"
                " ELSE COALESCE(updated_at, '') END DESC,"
                " name ASC"
            )
        else:
            query += " ORDER BY needs_focus DESC, updated_at DESC, name ASC"
        with self.connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [self._row_to_project(conn, row) for row in rows]

    def get_project(self, project_id: int) -> Project | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM projects WHERE id=?", (project_id,)
            ).fetchone()
            if not row:
                return None
            return self._row_to_project(conn, row)

    def get_project_by_path(self, path: str) -> Project | None:
        resolved = str(Path(path).resolve())
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM projects WHERE path=?", (resolved,)
            ).fetchone()
            if not row:
                return None
            return self._row_to_project(conn, row)

    def _row_to_project(self, conn: sqlite3.Connection, row: sqlite3.Row) -> Project:
        summary_row = conn.execute(
            "SELECT content_json FROM summaries WHERE project_id=?",
            (row["id"],),
        ).fetchone()
        git_row = conn.execute(
            "SELECT * FROM git_snapshots WHERE project_id=?",
            (row["id"],),
        ).fetchone()
        note_row = conn.execute(
            "SELECT content, updated_at FROM project_notes WHERE project_id=?",
            (row["id"],),
        ).fetchone()
        summary = None
        if summary_row:
            summary = summary_from_dict(json.loads(summary_row["content_json"]))
        git = None
        if git_row:
            git_keys = git_row.keys()
            git = GitSnapshot(
                branch=git_row["branch"],
                last_commit_at=_parse_dt(git_row["last_commit_at"]),
                last_commit_msg=git_row["last_commit_msg"],
                uncommitted_count=int(git_row["uncommitted_count"]),
                uncommitted_files=json.loads(git_row["uncommitted_files_json"]),
                diff_stat=git_row["diff_stat"],
                needs_commit_reminder=bool(git_row["needs_commit_reminder"]),
                upstream=git_row["upstream"] if "upstream" in git_keys else None,
                ahead_count=int(git_row["ahead_count"]) if "ahead_count" in git_keys else 0,
                behind_count=int(git_row["behind_count"]) if "behind_count" in git_keys else 0,
                has_upstream=bool(git_row["has_upstream"]) if "has_upstream" in git_keys else False,
                needs_push_reminder=bool(git_row["needs_push_reminder"])
                if "needs_push_reminder" in git_keys
                else False,
            )
        note = None
        if note_row:
            note = ProjectNote(
                content=note_row["content"] or "",
                updated_at=_parse_dt(note_row["updated_at"]),
            )
        keys = row.keys()
        has_git = bool(row["has_git"]) if "has_git" in keys else True
        return Project(
            id=int(row["id"]),
            path=row["path"],
            name=row["name"],
            tier=Tier(row["tier"]),
            lifecycle=Lifecycle(row["lifecycle"]),
            needs_focus=bool(row["needs_focus"]),
            is_session_active=bool(row["is_session_active"]),
            has_git=has_git,
            last_active_at=_parse_dt(row["last_active_at"]),
            updated_at=_parse_dt(row["updated_at"]),
            summary=summary,
            git=git,
            note=note,
        )

    def save_project_note(self, project_id: int, content: str) -> ProjectNote:
        now = _utcnow()
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO project_notes(project_id, content, updated_at) "
                "VALUES(?, ?, ?) ON CONFLICT(project_id) DO UPDATE SET "
                "content=excluded.content, updated_at=excluded.updated_at",
                (project_id, content, now),
            )
        return ProjectNote(content=content, updated_at=_parse_dt(now))

    def save_summary(self, project_id: int, summary: ProjectSummary) -> None:
        payload = summary.model_dump(mode="json")
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO summaries(project_id, content_json, updated_at) "
                "VALUES(?, ?, ?) ON CONFLICT(project_id) DO UPDATE SET "
                "content_json=excluded.content_json, updated_at=excluded.updated_at",
                (project_id, json.dumps(payload, ensure_ascii=False), _utcnow()),
            )

    def save_git_snapshot(self, project_id: int, git: GitSnapshot) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO git_snapshots("
                "project_id, branch, last_commit_at, last_commit_msg, "
                "uncommitted_count, uncommitted_files_json, diff_stat, "
                "needs_commit_reminder, upstream, ahead_count, behind_count, "
                "has_upstream, needs_push_reminder, updated_at"
                ") VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(project_id) DO UPDATE SET "
                "branch=excluded.branch, last_commit_at=excluded.last_commit_at, "
                "last_commit_msg=excluded.last_commit_msg, "
                "uncommitted_count=excluded.uncommitted_count, "
                "uncommitted_files_json=excluded.uncommitted_files_json, "
                "diff_stat=excluded.diff_stat, "
                "needs_commit_reminder=excluded.needs_commit_reminder, "
                "upstream=excluded.upstream, ahead_count=excluded.ahead_count, "
                "behind_count=excluded.behind_count, "
                "has_upstream=excluded.has_upstream, "
                "needs_push_reminder=excluded.needs_push_reminder, "
                "updated_at=excluded.updated_at",
                (
                    project_id,
                    git.branch,
                    git.last_commit_at.isoformat() if git.last_commit_at else None,
                    git.last_commit_msg,
                    git.uncommitted_count,
                    json.dumps(git.uncommitted_files, ensure_ascii=False),
                    git.diff_stat,
                    1 if git.needs_commit_reminder else 0,
                    git.upstream,
                    git.ahead_count,
                    git.behind_count,
                    1 if git.has_upstream else 0,
                    1 if git.needs_push_reminder else 0,
                    _utcnow(),
                ),
            )

    def get_cursor(self, project_path: str, source: str, session_key: str) -> str:
        resolved = str(Path(project_path).resolve())
        with self.connect() as conn:
            row = conn.execute(
                "SELECT offset_value FROM session_cursors "
                "WHERE project_path=? AND source=? AND session_key=?",
                (resolved, source, session_key),
            ).fetchone()
            return row["offset_value"] if row else "0"

    def set_cursor(
        self, project_path: str, source: str, session_key: str, offset: str
    ) -> None:
        resolved = str(Path(project_path).resolve())
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO session_cursors("
                "project_path, source, session_key, offset_value, updated_at"
                ") VALUES(?, ?, ?, ?, ?) "
                "ON CONFLICT(project_path, source, session_key) DO UPDATE SET "
                "offset_value=excluded.offset_value, updated_at=excluded.updated_at",
                (resolved, source, session_key, offset, _utcnow()),
            )

    def list_white_project_paths(self) -> list[str]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT path FROM projects WHERE tier='white' ORDER BY path"
            ).fetchall()
            return [row["path"] for row in rows]


_db: Database | None = None


def get_db(config: AppConfig | None = None) -> Database:
    global _db
    if config is not None or _db is None:
        _db = Database(config)
    return _db
