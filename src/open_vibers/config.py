from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import yaml

DEFAULT_CONFIG_PATHS = [
    Path("config.yaml"),
    Path.home() / ".config" / "open-vibers-manager" / "config.yaml",
]


def expand_path(value: str | Path) -> Path:
    return Path(os.path.expanduser(str(value))).resolve()


class AppConfig:
    def __init__(self, config_path: Path | None = None):
        self.config_path = config_path or self._find_config_path()
        self._raw: dict[str, Any] = {}
        if self.config_path and self.config_path.exists():
            with open(self.config_path, encoding="utf-8") as f:
                self._raw = yaml.safe_load(f) or {}

        data_dir = expand_path(
            self._raw.get("data_dir", "~/.local/share/open-vibers-manager")
        )
        self.data_dir = data_dir
        self.db_path = data_dir / "open_vibers.db"

        server = self._raw.get("server", {})
        self.host = server.get("host", "127.0.0.1")
        self.port = int(server.get("port", 8765))

        scan = self._raw.get("scan", {})
        self.max_depth = int(scan.get("max_depth", 4))

        watcher = self._raw.get("watcher", {})
        self.active_window_minutes = int(watcher.get("active_window_minutes", 15))

        scheduler = self._raw.get("scheduler", {})
        self.scheduler_enabled = bool(scheduler.get("enabled", True))
        self.cron_hour = int(scheduler.get("cron_hour", 20))
        self.cron_minute = int(scheduler.get("cron_minute", 0))

        actions = self._raw.get("actions", {})
        self.terminal_command = actions.get(
            "terminal_command", "gnome-terminal --working-directory={path}"
        )

        sources = self._raw.get("session_sources", {})
        self.session_sources = {
            "kiro": str(
                expand_path(
                    sources.get(
                        "kiro",
                        "~/.config/Kiro/User/globalStorage/kiro.kiroagent",
                    )
                )
            ),
            "cursor": str(expand_path(sources.get("cursor", "~/.cursor/projects"))),
            "codex": str(expand_path(sources.get("codex", "~/.codex/sessions"))),
            "opencode": str(
                expand_path(
                    sources.get("opencode", "~/.local/share/opencode/storage")
                )
            ),
        }

        self.data_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _find_config_path() -> Path | None:
        for path in DEFAULT_CONFIG_PATHS:
            if path.exists():
                return path.resolve()
        return DEFAULT_CONFIG_PATHS[0]

    @property
    def web_dir(self) -> Path:
        candidates: list[Path] = []
        if getattr(sys, "frozen", False):
            meipass = getattr(sys, "_MEIPASS", None)
            if meipass:
                candidates.append(Path(meipass) / "open_vibers" / "web")
        candidates.append(Path(__file__).resolve().parent / "web")
        candidates.append(Path(__file__).resolve().parent.parent.parent / "web")
        for path in candidates:
            if path.is_dir():
                return path
        return candidates[0]


_config: AppConfig | None = None


def get_config(config_path: Path | None = None) -> AppConfig:
    global _config
    if config_path is not None or _config is None:
        _config = AppConfig(config_path)
    return _config


def reset_config() -> None:
    global _config
    _config = None
