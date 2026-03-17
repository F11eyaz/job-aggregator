from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.models.job import SavedJob
from app.schemas.job import FilteredJob, RawJob

logger = get_logger(__name__)


async def is_duplicate(session: AsyncSession, job: RawJob) -> bool:
    """
    Check if the job has already been saved.

    Primary key: source + source_job_id
    Fallback:    company + title + job_url
    """
    # Primary check: source + source_job_id
    if job.source_job_id:
        stmt = select(SavedJob).where(
            SavedJob.source == job.source,
            SavedJob.source_job_id == job.source_job_id,
        )
        result = await session.execute(stmt)
        existing = result.scalar_one_or_none()
        if existing is not None:
            return True

    # Fallback check: company + title + job_url
    stmt = select(SavedJob).where(
        SavedJob.company == job.company,
        SavedJob.title == job.title,
        SavedJob.job_url == job.job_url,
    )
    result = await session.execute(stmt)
    existing = result.scalar_one_or_none()
    return existing is not None


async def mark_saved(session: AsyncSession, job: FilteredJob) -> None:
    """Insert a FilteredJob into the saved_jobs table."""
    saved = SavedJob(
        source=job.source,
        source_job_id=job.source_job_id,
        title=job.title,
        company=job.company,
        job_url=job.job_url,
        location=job.location,
        remote_type=job.remote_type,
        employment_type=job.employment_type,
        seniority=job.seniority,
        is_internship=job.is_internship,
        match_score=job.match_score,
        reason=job.reason,
        status="new",
        posted_at=job.posted_at,
        fetched_at=datetime.now(timezone.utc),
        created_at=datetime.now(timezone.utc),
    )
    saved.matched_stack = job.matched_stack
    session.add(saved)
    await session.flush()
    logger.debug(
        "Dedup: marked job '%s' at '%s' as saved (id=%s).",
        job.title,
        job.company,
        saved.id,
    )
