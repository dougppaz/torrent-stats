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
from torrent_stats.settings import app_settings, couchdb_settings

logger = logging.getLogger("torrent_stats.api")

QUEUE_POLL_INTERVAL_SECONDS = 1.0
QUEUE_ERROR_BACKOFF_SECONDS = 2.0

logging.basicConfig(
    level=getattr(logging, app_settings.log_level.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


async def reconcile_loop(
    task_queue: TaskQueueService,
    reconciler: TaskReconcilerService,
    poll_interval: float = QUEUE_POLL_INTERVAL_SECONDS,
    error_backoff: float = QUEUE_ERROR_BACKOFF_SECONDS,
) -> None:
    """Consume queued info hashes and reconcile their tasks until cancelled."""
    while True:
        try:
            info_hash = await asyncio.to_thread(task_queue.dequeue)
            if info_hash is None:
                await asyncio.sleep(poll_interval)
                continue
            await asyncio.to_thread(reconciler.reconcile, info_hash)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Error in task reconciliation background loop")
            await asyncio.sleep(error_backoff)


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


app = FastAPI(title=app_settings.app_name, version="1.4.0-rc7", lifespan=lifespan)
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
