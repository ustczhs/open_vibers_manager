# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Open Vibers Manager (Linux)."""

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH)
SRC = ROOT / "src"
WEB = SRC / "open_vibers" / "web"

block_cipher = None

hiddenimports = []
hiddenimports += collect_submodules("uvicorn")
hiddenimports += collect_submodules("fastapi")
hiddenimports += collect_submodules("starlette")
hiddenimports += collect_submodules("pydantic")
hiddenimports += [
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
    "uvicorn.lifespan.off",
    "apscheduler.schedulers.background",
    "apscheduler.triggers.cron",
    "watchdog.observers.inotify",
    "watchdog.observers.polling",
    "anyio._backends._asyncio",
    "httptools.parser.parser",
    "uvloop",
    "h11",
    "httpcore",
    "sniffio",
]

datas = [
    (str(WEB / "index.html"), "open_vibers/web"),
    (str(WEB / "app.js"), "open_vibers/web"),
    (str(WEB / "style.css"), "open_vibers/web"),
]
datas += collect_data_files("certifi", include_py_files=False)

a = Analysis(
    [str(ROOT / "scripts" / "open_vibers_launcher.py")],
    pathex=[str(SRC)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "pytest",
        "test",
        "IPython",
        "jupyter",
        "jupyter_client",
        "notebook",
        "nbformat",
        "matplotlib",
        "PyQt5",
        "PySide2",
        "scipy",
        "pandas",
        "torch",
        "tensorflow",
        "sklearn",
        "cv2",
        "rclpy",
        "rcl_interfaces",
        "sensor_msgs",
        "geometry_msgs",
        "sqlalchemy",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="open-vibers",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="open-vibers",
)
