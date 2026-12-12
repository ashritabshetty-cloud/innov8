from __future__ import annotations

import asyncio
from typing import Optional

from app.core.config import get_settings
from app.core.logging import logger
from app.database.session import SessionLocal
from app.services.ingestion.data_ingestion import (
    ensure_data_sources_registered,
    run_ingestion_pipeline,
)


class IngestionScheduler:
    """Periodic asyncio background scheduler for real electricity data ingestion."""

    def __init__(self) -> None:
        self._task: Optional[asyncio.Task[None]] = None
        self._stop_event: Optional[asyncio.Event] = None

    async def _run_loop(self, interval_seconds: int) -> None:
        logger.info(
            "Starting periodic electricity data ingestion scheduler (interval=%ss).",
            interval_seconds,
        )
        while self._stop_event is not None and not self._stop_event.is_set():
            try:
                await asyncio.to_thread(self.run_once)
            except Exception as exc:
                logger.warning("Scheduled ingestion cycle failed: %s", exc)

            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=interval_seconds)
            except asyncio.TimeoutError:
                continue

    @staticmethod
    def run_once() -> None:
        with SessionLocal() as db:
            ensure_data_sources_registered(db)
            run_ingestion_pipeline(db)

    def start(self) -> None:
        settings = get_settings()
        if not settings.ENABLE_INGESTION_SCHEDULER:
            logger.info("Ingestion scheduler disabled via ENABLE_INGESTION_SCHEDULER=false.")
            return
        if self._task is not None and not self._task.done():
            return
        self._stop_event = asyncio.Event()
        interval_seconds = max(60, settings.INGESTION_INTERVAL_MINUTES * 60)
        self._task = asyncio.create_task(self._run_loop(interval_seconds))

    async def stop(self) -> None:
        if self._stop_event is not None:
            self._stop_event.set()
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=3.0)
            except asyncio.TimeoutError:
                self._task.cancel()
            self._task = None


ingestion_scheduler = IngestionScheduler()
