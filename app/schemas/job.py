from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class RawJob(BaseModel):
    source: str
    source_job_id: str
    title: str
    company: str
    job_url: str
    location: str | None = None
    remote_type: str | None = None  # "remote", "hybrid", "onsite", "unknown"
    employment_type: str | None = None
    seniority: str | None = None
    description: str | None = None
    tags: list[str] = Field(default_factory=list)
    department: str | None = None
    salary: str | None = None
    posted_at: datetime | None = None


class FilteredJob(RawJob):
    match_score: int
    matched_stack: list[str] = Field(default_factory=list)
    reason: str
    is_internship: bool
