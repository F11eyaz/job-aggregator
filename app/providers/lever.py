from __future__ import annotations

import asyncio
import re
from datetime import datetime, timezone

import httpx

from app.core.logging import get_logger
from app.providers.base import BaseJobProvider
from app.schemas.job import RawJob

logger = get_logger(__name__)

# Known companies that use Lever job postings
LEVER_COMPANIES = [
    "netflix",
    "uber",
    "lyft",
    "pinterest",
    "square",
    "palantir",
    "asana",
    "carta",
    "gusto",
    "lattice",
    "benchling",
    "airtable",
    "canva",
    "duolingo",
    "grammarly",
    "bolt",
    "flexport",
    "mongodb",
    "databricks",
    "cloudflare",
    "fastly",
    "segment",
    "twilio",
    "mixpanel",
    "amplitude",
    "brainly",
    "verkada",
    "figma",
    "notion",
    "linear",
]

BASE_URL = "https://api.lever.co/v0/postings/{company}?mode=json"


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


def _detect_remote_type(posting: dict) -> str:
    """Detect remote type from Lever posting data."""
    commitment = (posting.get("commitment") or "").lower()
    location = (posting.get("workplaceType") or "").lower()
    tags = [t.lower() for t in (posting.get("tags") or [])]
    text_blob = " ".join([commitment, location] + tags)

    if "remote" in text_blob:
        return "remote"
    if "hybrid" in text_blob:
        return "hybrid"
    # Check location field for remote hints
    location_name = (posting.get("categories") or {}).get("location", "") or ""
    if "remote" in location_name.lower():
        return "remote"
    if location_name:
        return "onsite"
    return "unknown"


def _build_description(posting: dict) -> str | None:
    """Combine Lever posting sections into a plain text description."""
    parts: list[str] = []
    description_raw = posting.get("descriptionPlain") or posting.get("description") or ""
    if description_raw:
        parts.append(_strip_html(description_raw))

    for section in posting.get("lists") or []:
        text = section.get("content") or ""
        if text:
            parts.append(_strip_html(text))

    for section in posting.get("additional") or []:
        if isinstance(section, str):
            parts.append(_strip_html(section))
        elif isinstance(section, dict):
            content = section.get("content") or section.get("text") or ""
            if content:
                parts.append(_strip_html(content))

    additional_plain = posting.get("additionalPlain") or ""
    if additional_plain and additional_plain not in parts:
        parts.append(_strip_html(additional_plain))

    return " ".join(parts).strip() or None


def _parse_posted_at(posting: dict) -> datetime | None:
    ts = posting.get("createdAt")
    if ts is None:
        return None
    try:
        # Lever timestamps are in milliseconds
        return datetime.fromtimestamp(int(ts) / 1000, tz=timezone.utc)
    except (ValueError, TypeError, OSError):
        return None


async def _fetch_company_jobs(
    client: httpx.AsyncClient, company: str
) -> list[RawJob]:
    url = BASE_URL.format(company=company)
    for attempt in range(1, 4):
        try:
            response = await client.get(url, timeout=30.0)
            if response.status_code == 404:
                logger.debug("Lever: company '%s' not found (404), skipping.", company)
                return []
            response.raise_for_status()
            postings = response.json()
            if not isinstance(postings, list):
                logger.warning("Lever: unexpected response format for '%s'.", company)
                return []

            jobs: list[RawJob] = []
            for item in postings:
                try:
                    job_id = item.get("id") or ""
                    title = (item.get("text") or "").strip()
                    if not job_id or not title:
                        continue

                    categories = item.get("categories") or {}
                    location = categories.get("location") or None
                    department = categories.get("department") or None
                    commitment = categories.get("commitment") or None
                    team = categories.get("team") or None

                    tags = list(item.get("tags") or [])

                    description = _build_description(item)
                    apply_url = item.get("applyUrl") or item.get("hostedUrl") or ""

                    jobs.append(
                        RawJob(
                            source="lever",
                            source_job_id=str(job_id),
                            title=title,
                            company=company,
                            job_url=apply_url,
                            location=location,
                            remote_type=_detect_remote_type(item),
                            employment_type=commitment,
                            seniority=None,
                            description=description,
                            tags=tags,
                            department=department or team,
                            salary=None,
                            posted_at=_parse_posted_at(item),
                        )
                    )
                except Exception as exc:
                    logger.warning(
                        "Lever: failed to parse posting from company '%s': %s", company, exc
                    )
            logger.debug("Lever: fetched %d jobs from '%s'.", len(jobs), company)
            return jobs
        except httpx.TimeoutException:
            logger.warning(
                "Lever: timeout for company '%s' (attempt %d/3).", company, attempt
            )
        except httpx.HTTPStatusError as exc:
            logger.warning(
                "Lever: HTTP %s for company '%s' (attempt %d/3).",
                exc.response.status_code,
                company,
                attempt,
            )
        except Exception as exc:
            logger.warning(
                "Lever: unexpected error for company '%s' (attempt %d/3): %s",
                company,
                attempt,
                exc,
            )
        if attempt < 3:
            await asyncio.sleep(2 ** attempt)
    return []


class LeverProvider(BaseJobProvider):
    name = "lever"

    async def fetch_jobs(self) -> list[RawJob]:
        logger.info("Lever: starting fetch for %d companies.", len(LEVER_COMPANIES))
        async with httpx.AsyncClient() as client:
            tasks = [_fetch_company_jobs(client, c) for c in LEVER_COMPANIES]
            results = await asyncio.gather(*tasks, return_exceptions=True)

        all_jobs: list[RawJob] = []
        for company, result in zip(LEVER_COMPANIES, results):
            if isinstance(result, Exception):
                logger.error("Lever: error for company '%s': %s", company, result)
            else:
                all_jobs.extend(result)

        logger.info("Lever: total jobs fetched: %d.", len(all_jobs))
        return all_jobs
