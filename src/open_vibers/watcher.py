from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from open_vibers.adapters.base import get_all_adapters, normalize_project_path
from open_vibers.config import AppConfig, get_config
from open_vibers.db import Database, get_db
from open_vibers.models import Tier

logger = logging.getLogger(__name__)


class SessionFileHandler(FileSystemEventHandler):
    def __init__(self, watcher: "SessionWatcher"):
        self.watcher = watcher

    def on_modified(self, event) -> None:
        if event.is_directory:
            return
        self.watcher.mark_activity(event.src_path)

    def on_created(self, event) -> None:
        if event.is_directory:
            return
        self.watcher.mark_activity(event.src_path)


class SessionWatcher:
    def __init__(self, db: Database | None = None, config: AppConfig | None = None):
        self.config = config or get_config()
        self.db = db or get_db(self.config)
        self._observer: Observer | None = None
        self._activity: dict[str, float] = {}
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._observer:
            return
        handler = SessionFileHandler(self)
        observer = Observer()
        for path_str in self.config.session_sources.values():
            path = Path(path_str)
            if path.exists():
                observer.schedule(handler, str(path), recursive=True)
        try:
            observer.start()
        except OSError as exc:
            logger.warning("Session watcher disabled: %s", exc)
            return
        self._observer = observer
        self._thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._thread.start()
        logger.info("Session watcher started")

    def stop(self) -> None:
        if self._observer:
            self._observer.stop()
            self._observer.join(timeout=5)
            self._observer = None

    def mark_activity(self, file_path: str) -> None:
        path = Path(file_path)
        project_path = self._resolve_project_for_file(path)
        if not project_path:
            return
        with self._lock:
            self._activity[normalize_project_path(project_path)] = time.time()

    def _poll_loop(self) -> None:
        while self._observer is not None:
            try:
                self._update_active_states()
            except Exception as exc:
                logger.exception("Watcher poll error: %s", exc)
            time.sleep(30)

    def _update_active_states(self) -> None:
        settings = self.db.get_settings()
        window = settings.active_window_minutes * 60
        now = time.time()
        white_projects = self.db.list_projects(tier=Tier.WHITE)
        with self._lock:
            activity_snapshot = dict(self._activity)

        for project in white_projects:
            norm = normalize_project_path(project.path)
            last_ts = activity_snapshot.get(norm, 0)
            is_active = (now - last_ts) <= window if last_ts else False
            if is_active:
                self.db.update_project(
                    project.id,
                    is_session_active=True,
                    last_active_at=datetime.now(timezone.utc),
                )
            else:
                self.db.update_project(project.id, is_session_active=False)

    def _resolve_project_for_file(self, path: Path) -> str | None:
        adapters = get_all_adapters(self.config.session_sources)
        path_str = str(path.resolve())
        for adapter in adapters:
            for project_path in self.db.list_white_project_paths():
                for session in adapter.list_sessions_for_project(project_path):
                    if not session.file_path:
                        continue
                    session_path = Path(session.file_path).resolve()
                    if path_str == str(session_path) or path_str.startswith(
                        str(session_path.parent)
                    ):
                        return project_path
        return self._guess_project_from_path(path)

    def _guess_project_from_path(self, path: Path) -> str | None:
        path_str = str(path)
        for project_path in self.db.list_white_project_paths():
            if normalize_project_path(project_path) in path_str:
                return project_path
        return None


_watcher: SessionWatcher | None = None


def get_watcher() -> SessionWatcher:
    global _watcher
    if _watcher is None:
        _watcher = SessionWatcher()
    return _watcher
