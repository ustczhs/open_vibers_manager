from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from open_vibers.api.routes import router
from open_vibers.config import get_config
from open_vibers.scheduler import start_scheduler
from open_vibers.watcher import get_watcher


def create_app() -> FastAPI:
    app = FastAPI(title="Open Vibers Manager", version="0.1.0")
    app.include_router(router)

    cfg = get_config()
    web_dir = cfg.web_dir
    if web_dir.is_dir():
        app.mount("/static", StaticFiles(directory=str(web_dir)), name="static")

        @app.get("/")
        def index():
            return FileResponse(web_dir / "index.html")

    @app.on_event("startup")
    def on_startup():
        get_watcher().start()
        start_scheduler()

    @app.on_event("shutdown")
    def on_shutdown():
        get_watcher().stop()

    return app
