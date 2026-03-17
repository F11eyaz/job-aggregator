from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class ProviderResult(BaseModel):
    provider: str
    fetched: int
    errors: int


class SyncLogSchema(BaseModel):
    id: int
    started_at: datetime
    finished_at: datetime | None = None
    status: str  # "running" | "success" | "failed"
    total_fetched: int = 0
    total_passed_filter: int = 0
    total_saved: int = 0
    total_duplicates: int = 0
    error_message: str | None = None
    provider_results: list[ProviderResult] | None = None

    model_config = {"from_attributes": True}


class FilterSettingsSchema(BaseModel):
    score_threshold: int
    stack: list[str]
    positive_title_keywords: list[str]
    negative_title_keywords: list[str]
    negative_description_keywords: list[str]


class UpdateFilterSettingsSchema(BaseModel):
    score_threshold: int | None = None
