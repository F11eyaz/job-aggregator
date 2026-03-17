from __future__ import annotations

import asyncio
import re
from datetime import datetime, timezone

import httpx

from app.core.logging import get_logger
from app.providers.base import BaseJobProvider
from app.schemas.job import RawJob

logger = get_logger(__name__)

# Known companies that use Greenhouse job boards
GREENHOUSE_COMPANIES = [
    "airbnb",
    "stripe",
    "notion",
    "figma",
    "discord",
    "shopify",
    "reddit",
    "robinhood",
    "doordash",
    "brex",
    "gitlab",
    "netlify",
    "vercel",
    "linear",
    "retool",
    "rippling",
    "plaid",
    "coinbase",
    "scale-ai",
    "squarespace",
    "intercom",
    "zendesk",
    "hubspot",
    "typeform",
    "loom",
    "pitch",
    "miro",
    "dbt-labs",
    "hashicorp",
    "asana",
]

BASE_URL = "https://boards-api.greenhouse.io/v1/boards/{company}/jobs?content=true"


def _strip_html(html: str) -> str:
    """Remove HTML tags and decode common entities."""
    text = re.sub(r"<[^>]+>", " ", html)
    text = text.replace("&amp;", "&")
    text = text.replace("&lt;", "<")
    text = text.replace("&gt;", ">")
    text = text.replace("&nbsp;", " ")
    text = text.replace("&quot;", '"')
    text = text.replace("&#39;", "'")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _detect_remote_type(job_data: dict) -> str:
    """Detect remote type from Greenhouse job data."""
    location_name = (job_data.get("location") or {}).get("name", "") or ""
    location_lower = location_name.lower()

    if "remote" in location_lower:
        return "remote"
    if "hybrid" in location_lower:
        return "hybrid"
    if location_name:
        return "onsite"
    return "unknown"


def _parse_posted_at(job_data: dict) -> datetime | None:
    raw = job_data.get("updated_at") or job_data.get("created_at")
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc)
    except (ValueError, AttributeError):
        return None


async def _fetch_company_jobs(
    client: httpx.AsyncClient, company: str
) -> list[RawJob]:
    url = BASE_URL.format(company=company)
    for attempt in range(1, 4):
        try:
            response = await client.get(url, timeout=30.0)
            if response.status_code == 404:
                logger.debug("Greenhouse: company '%s' not found (404), skipping.", company)
                return []
            response.raise_for_status()
            data = response.json()
            jobs_raw = data.get("jobs", [])
            jobs: list[RawJob] = []
            for item in jobs_raw:
                try:
                    job_id = str(item.get("id", ""))
                    title = item.get("title", "").strip()
                    if not job_id or not title:
                        continue

                    content_html = (item.get("content") or "").strip()
                    description = _strip_html(content_html) if content_html else None

                    location_obj = item.get("location") or {}
                    location = location_obj.get("name") or None

                    departments = item.get("departments") or []
                    department = departments[0].get("name") if departments else None

                    offices = item.get("offices") or []
                    office_names = [o.get("name", "") for o in offices if o.get("name")]

                    jobs.append(
                        RawJob(
                            source="greenhouse",
                            source_job_id=job_id,
                            title=title,
                            company=company,
                            job_url=item.get("absolute_url", ""),
                            location=location,
                            remote_type=_detect_remote_type(item),
                            employment_type=None,
                            seniority=None,
                            description=description,
                            tags=office_names,
                            department=department,
                            salary=None,
                            posted_at=_parse_posted_at(item),
                        )
                    )
                except Exception as exc:
                    logger.warning(
                        "Greenhouse: failed to parse job from company '%s': %s", company, exc
                    )
            logger.debug(
                "Greenhouse: fetched %d jobs from '%s'.", len(jobs), company
            )
            return jobs
        except httpx.TimeoutException:
            logger.warning(
                "Greenhouse: timeout for company '%s' (attempt %d/3).", company, attempt
            )
        except httpx.HTTPStatusError as exc:
            logger.warning(
                "Greenhouse: HTTP %s for company '%s' (attempt %d/3).",
                exc.response.status_code,
                company,
                attempt,
            )
        except Exception as exc:
            logger.warning(
                "Greenhouse: unexpected error for company '%s' (attempt %d/3): %s",
                company,
                attempt,
                exc,
            )
        if attempt < 3:
            await asyncio.sleep(2 ** attempt)
    return []


class GreenhouseProvider(BaseJobProvider):
    name = "greenhouse"

    async def fetch_jobs(self) -> list[RawJob]:
        logger.info("Greenhouse: starting fetch for %d companies.", len(GREENHOUSE_COMPANIES))
        async with httpx.AsyncClient() as client:
            tasks = [_fetch_company_jobs(client, c) for c in GREENHOUSE_COMPANIES]
            results = await asyncio.gather(*tasks, return_exceptions=True)

        all_jobs: list[RawJob] = []
        for company, result in zip(GREENHOUSE_COMPANIES, results):
            if isinstance(result, Exception):
                logger.error("Greenhouse: error for company '%s': %s", company, result)
            else:
                all_jobs.extend(result)

        logger.info("Greenhouse: total jobs fetched: %d.", len(all_jobs))
        return all_jobs
