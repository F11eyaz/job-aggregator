from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.logging import get_logger
from app.models.job import Base as JobBase
from app.models.sync_log import SyncLog
from app.providers.base import BaseJobProvider
from app.providers.greenhouse import GreenhouseProvider
from app.providers.lever import LeverProvider
from app.services.deduplication import is_duplicate, mark_saved
from app.services.fetch_jobs import fetch_all_jobs
from app.services.filter_jobs import filter_and_score
from app.services.notion_writer import write_job_to_notion

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# DB engine & session factory (module-level, lazily initialised)
# ---------------------------------------------------------------------------

_engine = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine():
    global _engine
    if _engine is None:
        _engine = create_async_engine(settings.database_url, echo=False)
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            get_engine(), expire_on_commit=False, class_=AsyncSession
        )
    return _session_factory


async def init_db() -> None:
    """Create all tables if they don't exist yet."""
    from app.models.sync_log import SyncLog  # noqa: F401 – ensure model is registered

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(JobBase.metadata.create_all)
    logger.info("Database initialised.")


# ---------------------------------------------------------------------------
# Active providers factory
# ---------------------------------------------------------------------------

def build_providers() -> list[BaseJobProvider]:
    providers: list[BaseJobProvider] = []
    if settings.greenhouse_enabled:
        providers.append(GreenhouseProvider())
    if settings.lever_enabled:
        providers.append(LeverProvider())
    if not providers:
        logger.warning("sync: no providers are enabled!")
    return providers


# ---------------------------------------------------------------------------
# Main sync function
# ---------------------------------------------------------------------------

async def run_sync() -> SyncLog:
    """
    Full sync cycle:
    1. Create SyncLog with status="running"
    2. Fetch jobs from all enabled providers
    3. Rule-filter -> score -> dedup -> write to Notion
    4. Update SyncLog with final counts
    5. Return SyncLog
    """
    session_factory = get_session_factory()

    async with session_factory() as session:
        # 1. Create running SyncLog
        sync_log = SyncLog(
            started_at=datetime.now(timezone.utc),
            status="running",
        )
        session.add(sync_log)
        await session.commit()
        await session.refresh(sync_log)
        log_id = sync_log.id
        logger.info("Sync #%d started.", log_id)

    providers = build_providers()

    # 2. Fetch
    try:
        all_jobs, provider_stats = await fetch_all_jobs(providers)
    except Exception as exc:
        logger.error("Sync #%d: fetch_all_jobs failed: %s", log_id, exc)
        async with session_factory() as session:
            sync_log = await session.get(SyncLog, log_id)
            sync_log.status = "failed"
            sync_log.error_message = str(exc)
            sync_log.finished_at = datetime.now(timezone.utc)
            await session.commit()
        return sync_log

    total_fetched = sum(s["fetched"] for s in provider_stats.values())
    logger.info("Sync #%d: fetched %d job(s) in total.", log_id, total_fetched)

    # 3. Filter, score, dedup, write
    total_passed = 0
    total_saved = 0
    total_duplicates = 0

    provider_results = [
        {"provider": name, "fetched": stats["fetched"], "errors": stats["errors"]}
        for name, stats in provider_stats.items()
    ]

    async def _fail_sync(error: Exception) -> SyncLog:
        logger.error("Sync #%d failed: %s", log_id, error)
        async with session_factory() as s:
            sl = await s.get(SyncLog, log_id)
            sl.status = "failed"
            sl.error_message = str(error)
            sl.finished_at = datetime.now(timezone.utc)
            sl.total_fetched = total_fetched
            sl.total_passed_filter = total_passed
            sl.total_saved = total_saved
            sl.total_duplicates = total_duplicates
            sl.provider_results = provider_results
            await s.commit()
            await s.refresh(sl)
        return sl

    async with session_factory() as session:
        for job in all_jobs:
            # Rule-based filter + scoring
            try:
                filtered = filter_and_score(job)
            except Exception as exc:
                logger.warning("Sync #%d: filter error for '%s': %s", log_id, getattr(job, "title", "?"), exc)
                continue

            if filtered is None:
                continue
            total_passed += 1

            # Deduplication
            if await is_duplicate(session, filtered):
                total_duplicates += 1
                logger.debug("Sync #%d: duplicate skipped: '%s' at '%s'.", log_id, job.title, job.company)
                continue

            # Save to local DB (so preview works regardless of Notion outcome)
            await mark_saved(session, filtered)
            await session.flush()

            # Write to Notion — propagate error, do not swallow it
            try:
                await write_job_to_notion(filtered)
            except Exception as exc:
                await session.commit()  # persist local DB writes so far
                return await _fail_sync(exc)

            total_saved += 1
            logger.info(
                "Sync #%d: saved '%s' at '%s' (score=%d).",
                log_id, filtered.title, filtered.company, filtered.match_score,
            )

        await session.commit()

    # 4. Update SyncLog
    async with session_factory() as session:
        sync_log = await session.get(SyncLog, log_id)
        sync_log.finished_at = datetime.now(timezone.utc)
        sync_log.status = "success"
        sync_log.total_fetched = total_fetched
        sync_log.total_passed_filter = total_passed
        sync_log.total_saved = total_saved
        sync_log.total_duplicates = total_duplicates
        sync_log.provider_results = provider_results
        await session.commit()
        await session.refresh(sync_log)

    logger.info(
        "Sync #%d finished: fetched=%d, passed_filter=%d, saved=%d, duplicates=%d.",
        log_id,
        total_fetched,
        total_passed,
        total_saved,
        total_duplicates,
    )
    return sync_log


async def get_last_sync_log() -> SyncLog | None:
    """Return the most recent SyncLog entry."""
    session_factory = get_session_factory()
    async with session_factory() as session:
        result = await session.execute(
            select(SyncLog).order_by(SyncLog.id.desc()).limit(1)
        )
        return result.scalar_one_or_none()
