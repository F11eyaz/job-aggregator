from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException
from sqlalchemy import select

from app.core.logging import get_logger
from app.models.job import SavedJob
from app.schemas.sync import SyncLogSchema
from app.services.sync import get_last_sync_log, get_session_factory, run_sync

logger = get_logger(__name__)

router = APIRouter(prefix="/jobs", tags=["jobs"])

# Tracks whether a sync is already running to prevent duplicate runs
_sync_running = False


async def _run_sync_task() -> None:
    global _sync_running
    _sync_running = True
    try:
        await run_sync()
    except Exception as exc:
        logger.error("Background sync task failed: %s", exc)
    finally:
        _sync_running = False


@router.post("/sync")
async def trigger_sync(background_tasks: BackgroundTasks) -> dict[str, str]:
    """Trigger a manual sync as a background task."""
    global _sync_running
    if _sync_running:
        return {"message": "sync already running"}
    background_tasks.add_task(_run_sync_task)
    logger.info("Manual sync triggered via API.")
    return {"message": "sync started"}


@router.get("/sync/status")
async def sync_status() -> Any:
    """Return the status of the last sync run."""
    sync_log = await get_last_sync_log()
    if sync_log is None:
        return {"message": "no sync has been run yet"}

    provider_results = sync_log.provider_results

    return {
        "id": sync_log.id,
        "started_at": sync_log.started_at.isoformat() if sync_log.started_at else None,
        "finished_at": sync_log.finished_at.isoformat() if sync_log.finished_at else None,
        "status": sync_log.status,
        "total_fetched": sync_log.total_fetched,
        "total_passed_filter": sync_log.total_passed_filter,
        "total_saved": sync_log.total_saved,
        "total_duplicates": sync_log.total_duplicates,
        "error_message": sync_log.error_message,
        "provider_results": provider_results,
    }


@router.get("/preview")
async def preview_jobs() -> list[dict]:
    """Return the last 20 filtered jobs stored in the local database."""
    session_factory = get_session_factory()
    async with session_factory() as session:
        result = await session.execute(
            select(SavedJob).order_by(SavedJob.created_at.desc()).limit(20)
        )
        jobs = result.scalars().all()

    output = []
    for job in jobs:
        output.append(
            {
                "id": job.id,
                "title": job.title,
                "company": job.company,
                "source": job.source,
                "source_job_id": job.source_job_id,
                "job_url": job.job_url,
                "location": job.location,
                "remote_type": job.remote_type,
                "employment_type": job.employment_type,
                "seniority": job.seniority,
                "is_internship": job.is_internship,
                "match_score": job.match_score,
                "matched_stack": job.matched_stack,
                "reason": job.reason,
                "status": job.status,
                "posted_at": job.posted_at.isoformat() if job.posted_at else None,
                "fetched_at": job.fetched_at.isoformat() if job.fetched_at else None,
                "created_at": job.created_at.isoformat() if job.created_at else None,
            }
        )
    return output
