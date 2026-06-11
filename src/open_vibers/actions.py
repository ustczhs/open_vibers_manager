from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from open_vibers.config import AppConfig, get_config
from open_vibers.db import Database, get_db


def directory_picker_available() -> bool:
    if shutil.which("zenity") or shutil.which("kdialog"):
        return True
    try:
        import tkinter  # noqa: F401
        return True
    except ImportError:
        return False


def pick_directory(title: str = "选择扫描目录") -> tuple[bool, str | None]:
    """Open a native folder picker. Returns (selected, path). Cancelled -> (False, None)."""
    zenity = shutil.which("zenity")
    if zenity:
        try:
            result = subprocess.run(
                [zenity, "--file-selection", "--directory", "--title", title],
                capture_output=True,
                text=True,
                timeout=300,
                check=False,
            )
            if result.returncode == 0:
                path = result.stdout.strip()
                if path and os.path.isdir(path):
                    return True, str(Path(path).resolve())
            return False, None
        except (OSError, subprocess.TimeoutExpired):
            pass

    kdialog = shutil.which("kdialog")
    if kdialog:
        try:
            result = subprocess.run(
                [kdialog, "--getexistingdirectory", os.path.expanduser("~"), "--title", title],
                capture_output=True,
                text=True,
                timeout=300,
                check=False,
            )
            if result.returncode == 0:
                path = result.stdout.strip()
                if path and os.path.isdir(path):
                    return True, str(Path(path).resolve())
            return False, None
        except (OSError, subprocess.TimeoutExpired):
            pass

    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        path = filedialog.askdirectory(title=title, mustexist=True)
        root.destroy()
        if path and os.path.isdir(path):
            return True, str(Path(path).resolve())
    except Exception:
        pass

    return False, None


def open_directory(project_path: str) -> tuple[bool, str]:
    path = project_path
    if not os.path.isdir(path):
        return False, "Directory does not exist"
    opener = shutil.which("xdg-open")
    if not opener:
        return False, "xdg-open not found"
    try:
        subprocess.Popen([opener, path], start_new_session=True)
        return True, "Opened directory"
    except OSError as exc:
        return False, str(exc)


def open_terminal(project_path: str, db: Database | None = None) -> tuple[bool, str]:
    cfg = get_config()
    db = db or get_db(cfg)
    settings = db.get_settings()
    cmd_template = settings.terminal_command
    cmd = cmd_template.replace("{path}", project_path)
    parts = cmd.split()
    if not parts:
        return False, "Empty terminal command"
    try:
        subprocess.Popen(parts, start_new_session=True)
        return True, "Opened terminal"
    except OSError as exc:
        return False, str(exc)
