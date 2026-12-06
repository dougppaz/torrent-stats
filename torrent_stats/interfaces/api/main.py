from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from prometheus_client import REGISTRY
from prometheus_fastapi_instrumentator import Instrumentator
from torrent_stats.db.client import CouchDBClient
from torrent_stats.db.repository import (
    TaskRepository,
    TorrentMetadataRepository,
    TrackerStatsRepository,
)
from torrent_stats.interfaces.api.routers.torrents import router as torrents_router
from torrent_stats.interfaces.api.routers.worker import router as worker_router
from torrent_stats.services.metrics import BusinessMetricsCollector
from torrent_stats.services.task_queue import TaskQueueService
from torrent_stats.services.task_reconciler import TaskReconcilerService
from torrent_stats.settings import app_settings, couchdb_settings, queue_settings

logger = logging.getLogger("torrent_stats.api")

QUEUE_POLL_INTERVAL_SECONDS = queue_settings.queue_poll_interval_seconds
QUEUE_ERROR_BACKOFF_SECONDS = queue_settings.queue_error_backoff_seconds

logging.basicConfig(
    level=getattr(logging, app_settings.log_level.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


async def reconcile_loop(
    task_queue: TaskQueueService,
    reconciler: TaskReconcilerService,
    poll_interval: float | None = None,
    error_backoff: float | None = None,
) -> None:
    """Consume queued info hashes and reconcile their tasks until cancelled."""
    actual_poll = (
        poll_interval
        if poll_interval is not None
        else queue_settings.queue_poll_interval_seconds
    )
    actual_backoff = (
        error_backoff
        if error_backoff is not None
        else queue_settings.queue_error_backoff_seconds
    )
    while True:
        try:
            info_hash = await asyncio.to_thread(task_queue.dequeue)
            if info_hash is None:
                await asyncio.sleep(actual_poll)
                continue
            await asyncio.to_thread(reconciler.reconcile, info_hash)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Error in task reconciliation background loop")
            await asyncio.sleep(actual_backoff)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    task_queue = TaskQueueService()
    db_client = CouchDBClient(db_name=couchdb_settings.couchdb_db_name)
    tasks_client = CouchDBClient(db_name=couchdb_settings.couchdb_tasks_db_name)
    trackers_client = CouchDBClient(db_name=couchdb_settings.couchdb_trackers_db_name)
    reconciler = TaskReconcilerService(
        TaskRepository(client=tasks_client),
        TorrentMetadataRepository(client=db_client),
        TrackerStatsRepository(client=trackers_client),
    )

    worker_task = asyncio.create_task(reconcile_loop(task_queue, reconciler))
    app.state.task_worker = worker_task
    try:
        yield
    finally:
        worker_task.cancel()
        with suppress(asyncio.CancelledError):
            await worker_task


app = FastAPI(title=app_settings.app_name, version="1.4.0-rc11", lifespan=lifespan)
Instrumentator().instrument(app).expose(app)

db_client = CouchDBClient()
try:
    REGISTRY.register(BusinessMetricsCollector())
except ValueError:
    pass

app.include_router(torrents_router)
app.include_router(worker_router)


@app.get("/health")
def health_check():
    return {"status": "ok"}
