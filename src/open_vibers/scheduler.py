from __future__ import annotations

import logging
import subprocess

from open_vibers.config import AppConfig, get_config
from open_vibers.db import Database, get_db
from open_vibers.pipeline import refresh_all

logger = logging.getLogger(__name__)


def start_scheduler(db: Database | None = None, config: AppConfig | None = None):
    from apscheduler.schedulers.background import BackgroundScheduler

    cfg = config or get_config()
    db = db or get_db(cfg)
    settings = db.get_settings()
    if not settings.scheduler_enabled:
        return None

    scheduler = BackgroundScheduler()

    def job() -> None:
        logger.info("Running scheduled refresh")
        try:
            refresh_all(db, cfg)
        except Exception as exc:
            logger.exception("Scheduled refresh failed: %s", exc)

    scheduler.add_job(
        job,
        trigger="cron",
        hour=settings.cron_hour,
        minute=settings.cron_minute,
        id="daily_refresh",
        replace_existing=True,
    )
    scheduler.start()
    logger.info(
        "Scheduler started at %02d:%02d", settings.cron_hour, settings.cron_minute
    )
    return scheduler
