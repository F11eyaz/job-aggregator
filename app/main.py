from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from fastapi import FastAPI

from app.api.routes.config import router as config_router
from app.api.routes.health import router as health_router
from app.api.routes.jobs import router as jobs_router
from app.core.config import settings
from app.core.logging import get_logger, setup_logging
from app.services.sync import init_db, run_sync

setup_logging()
logger = get_logger(__name__)

scheduler = AsyncIOScheduler()


async def _scheduled_sync() -> None:
    """Wrapper for the APScheduler job so exceptions are caught cleanly."""
    logger.info("Scheduled sync triggered by APScheduler.")
    try:
        await run_sync()
    except Exception as exc:
        logger.error("Scheduled sync failed: %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    # Startup
    logger.info("Starting Job Aggregator Service...")
    await init_db()

    scheduler.add_job(
        _scheduled_sync,
        trigger=IntervalTrigger(minutes=settings.sync_interval),
        id="scheduled_sync",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.start()
    logger.info(
        "Scheduler started. Sync will run every %d minute(s).", settings.sync_interval
    )

    yield

    # Shutdown
    logger.info("Shutting down scheduler...")
    scheduler.shutdown(wait=False)
    logger.info("Job Aggregator Service stopped.")


app = FastAPI(
    title="Job Aggregator Service",
    description=(
        "Fetches jobs from Greenhouse and Lever, filters by developer profile, "
        "and saves matches to Notion."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(health_router)
app.include_router(jobs_router)
app.include_router(config_router)
