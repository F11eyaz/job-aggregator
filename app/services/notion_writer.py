from __future__ import annotations

from datetime import datetime, timezone

from notion_client import AsyncClient

from app.core.config import settings
from app.core.logging import get_logger
from app.schemas.job import FilteredJob

logger = get_logger(__name__)

_MAX_CELL = 2000

_HEADERS = [
    "Title", "Company", "Score", "Stack", "Location",
    "Remote", "Seniority", "URL", "Reason", "Fetched At",
]

# Cached table block ID so we only search the page once per process lifetime
_table_block_id: str | None = None


def _cell(value: str | None) -> list[dict]:
    return [{"type": "text", "text": {"content": str(value or "")[:_MAX_CELL]}}]


async def _get_or_create_table(client: AsyncClient) -> str:
    global _table_block_id
    if _table_block_id:
        return _table_block_id

    # Search existing children for a table block
    response = await client.blocks.children.list(block_id=settings.notion_page_id)
    for block in response.get("results", []):
        if block["type"] == "table":
            _table_block_id = block["id"]
            logger.info("Notion: found existing table block %s", _table_block_id)
            return _table_block_id

    # Create table with header row inside table object
    result = await client.blocks.children.append(
        block_id=settings.notion_page_id,
        children=[{
            "type": "table",
            "table": {
                "table_width": len(_HEADERS),
                "has_column_header": True,
                "has_row_header": False,
                "children": [{
                    "type": "table_row",
                    "table_row": {"cells": [_cell(h) for h in _HEADERS]},
                }],
            },
        }],
    )
    table_id = result["results"][0]["id"]

    _table_block_id = table_id
    logger.info("Notion: created new table block %s", _table_block_id)
    return _table_block_id


async def write_job_to_notion(job: FilteredJob) -> str:
    """Appends a row to the table in the configured Notion page. Returns the row block ID."""
    client = AsyncClient(auth=settings.notion_token)
    try:
        table_id = await _get_or_create_table(client)

        fetched_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        cells = [
            _cell(job.title),
            _cell(job.company),
            _cell(str(job.match_score)),
            _cell(", ".join(job.matched_stack or [])),
            _cell(job.location),
            _cell(job.remote_type),
            _cell(job.seniority),
            _cell(job.job_url),
            _cell((job.reason or "")[:500]),
            _cell(fetched_at),
        ]

        result = await client.blocks.children.append(
            block_id=table_id,
            children=[{
                "type": "table_row",
                "table_row": {"cells": cells},
            }],
        )
        row_id: str = result["results"][0]["id"]
        logger.info(
            "Notion: added row for '%s' at '%s' (score=%d).",
            job.title, job.company, job.match_score,
        )
        return row_id
    except Exception as exc:
        logger.error(
            "Notion: failed to add row for '%s' at '%s': %s",
            job.title, job.company, exc,
        )
        raise
    finally:
        await client.aclose()
