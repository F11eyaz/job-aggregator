from __future__ import annotations

from abc import ABC, abstractmethod

from app.schemas.job import RawJob


class BaseJobProvider(ABC):
    name: str

    @abstractmethod
    async def fetch_jobs(self) -> list[RawJob]:
        """Fetch jobs from the provider and return them as a list of RawJob."""
        ...
