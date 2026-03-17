from __future__ import annotations

from fastapi import APIRouter

from app.core.config import settings
from app.schemas.sync import FilterSettingsSchema, UpdateFilterSettingsSchema
from app.services.filter_jobs import (
    MY_STACK,
    NEGATIVE_DESCRIPTION_KEYWORDS,
    NEGATIVE_TITLE_KEYWORDS,
    POSITIVE_TITLE_KEYWORDS,
    get_score_threshold,
    set_score_threshold,
)

router = APIRouter(prefix="/config", tags=["config"])


@router.get("/filters", response_model=FilterSettingsSchema)
async def get_filters() -> FilterSettingsSchema:
    """Return current filter settings."""
    return FilterSettingsSchema(
        score_threshold=get_score_threshold(),
        stack=MY_STACK,
        positive_title_keywords=POSITIVE_TITLE_KEYWORDS,
        negative_title_keywords=NEGATIVE_TITLE_KEYWORDS,
        negative_description_keywords=NEGATIVE_DESCRIPTION_KEYWORDS,
    )


@router.post("/filters", response_model=FilterSettingsSchema)
async def update_filters(body: UpdateFilterSettingsSchema) -> FilterSettingsSchema:
    """Update filter settings (currently supports score_threshold)."""
    if body.score_threshold is not None:
        set_score_threshold(body.score_threshold)

    return FilterSettingsSchema(
        score_threshold=get_score_threshold(),
        stack=MY_STACK,
        positive_title_keywords=POSITIVE_TITLE_KEYWORDS,
        negative_title_keywords=NEGATIVE_TITLE_KEYWORDS,
        negative_description_keywords=NEGATIVE_DESCRIPTION_KEYWORDS,
    )
