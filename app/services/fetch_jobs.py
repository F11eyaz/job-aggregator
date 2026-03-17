from __future__ import annotations

import asyncio

from app.core.logging import get_logger
from app.providers.base import BaseJobProvider
from app.schemas.job import RawJob

logger = get_logger(__name__)


async def fetch_all_jobs(
    providers: list[BaseJobProvider],
) -> tuple[list[RawJob], dict[str, dict]]:
    """
    Run all providers concurrently.

    Returns:
        all_jobs: combined list of RawJob from all providers
        provider_stats: {provider_name: {"fetched": int, "errors": int}}
    """
    logger.info("fetch_all_jobs: running %d provider(s).", len(providers))

    tasks = {p.name: p.fetch_jobs() for p in providers}

    results = await asyncio.gather(*tasks.values(), return_exceptions=True)

    all_jobs: list[RawJob] = []
    provider_stats: dict[str, dict] = {}

    for name, result in zip(tasks.keys(), results):
        if isinstance(result, Exception):
            logger.error("Provider '%s' raised an exception: %s", name, result)
            provider_stats[name] = {"fetched": 0, "errors": 1}
        else:
            logger.info("Provider '%s': fetched %d job(s).", name, len(result))
            provider_stats[name] = {"fetched": len(result), "errors": 0}
            all_jobs.extend(result)

    logger.info("fetch_all_jobs: total jobs across all providers: %d.", len(all_jobs))
    return all_jobs, provider_stats
