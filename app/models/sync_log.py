from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.job import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class SyncLog(Base):
    __tablename__ = "sync_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[str] = mapped_column(String(20), default="running", nullable=False)
    total_fetched: Mapped[int] = mapped_column(Integer, default=0)
    total_passed_filter: Mapped[int] = mapped_column(Integer, default=0)
    total_saved: Mapped[int] = mapped_column(Integer, default=0)
    total_duplicates: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    _provider_results: Mapped[str | None] = mapped_column(
        "provider_results", Text, nullable=True
    )

    @property
    def provider_results(self) -> list[dict] | None:
        if self._provider_results:
            return json.loads(self._provider_results)
        return None

    @provider_results.setter
    def provider_results(self, value: list[dict] | None) -> None:
        self._provider_results = json.dumps(value) if value is not None else None
