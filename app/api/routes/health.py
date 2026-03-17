from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter
from notion_client import AsyncClient
from notion_client.errors import APIResponseError

from app.core.config import settings

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check() -> dict:
    return {
        "status": "ok",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "service": "job-aggregator",
    }


@router.get("/health/notion")
async def notion_health_check() -> dict:
    """Validates NOTION_TOKEN and NOTION_PAGE_ID by making real API calls."""
    client = AsyncClient(auth=settings.notion_token)
    result: dict = {
        "token": {"status": "unknown"},
        "page": {"status": "unknown"},
    }

    try:
        await client.users.me()
        result["token"] = {"status": "ok"}
    except APIResponseError as exc:
        result["token"] = {"status": "error", "code": exc.code, "message": str(exc)}
        result["page"] = {"status": "skipped", "reason": "token invalid"}
        await client.aclose()
        return result
    except Exception as exc:
        result["token"] = {"status": "error", "message": str(exc)}
        result["page"] = {"status": "skipped", "reason": "token invalid"}
        await client.aclose()
        return result

    try:
        page = await client.pages.retrieve(page_id=settings.notion_page_id)
        result["page"] = {
            "status": "ok",
            "id": page.get("id"),
        }
    except APIResponseError as exc:
        result["page"] = {"status": "error", "code": exc.code, "message": str(exc)}
    except Exception as exc:
        result["page"] = {"status": "error", "message": str(exc)}
    finally:
        await client.aclose()

    overall = "ok" if all(v["status"] == "ok" for v in result.values()) else "error"
    return {"status": overall, **result}
