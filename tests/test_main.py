from __future__ import annotations

import asyncio
import logging
import time
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from torrent_stats.interfaces.api import main as main_module
from torrent_stats.interfaces.api.main import app, reconcile_loop

client = TestClient(app)


async def _wait_until(predicate, timeout: float = 2.0) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while not predicate():
        if loop.time() > deadline:
            raise AssertionError("condition not met before timeout")
        await asyncio.sleep(0.01)


def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.fixture
def lifespan_services(monkeypatch):
    queue = MagicMock()
    queue.dequeue.return_value = None
    reconciler = MagicMock()

    monkeypatch.setattr(main_module, "TaskQueueService", lambda: queue)
    monkeypatch.setattr(
        main_module, "TaskReconcilerService", lambda *args, **kwargs: reconciler
    )
    monkeypatch.setattr(main_module, "CouchDBClient", MagicMock())
    monkeypatch.setattr(main_module, "TaskRepository", MagicMock())
    monkeypatch.setattr(main_module, "TorrentMetadataRepository", MagicMock())
    monkeypatch.setattr(main_module, "TrackerStatsRepository", MagicMock())
    return queue, reconciler


def test_lifespan_starts_and_stops_background_worker(lifespan_services):
    queue, _ = lifespan_services

    with TestClient(app):
        deadline = time.time() + 5
        while queue.dequeue.call_count == 0 and time.time() < deadline:
            time.sleep(0.01)
        assert queue.dequeue.called

    assert app.state.task_worker.cancelled()


async def test_reconcile_loop_consumes_queue_in_order():
    queue = MagicMock()
    hashes = iter(["hash1", "hash2", "hash3"])
    queue.dequeue.side_effect = lambda: next(hashes, None)

    reconciled: list[str] = []
    reconciler = MagicMock()
    reconciler.reconcile.side_effect = reconciled.append

    worker = asyncio.create_task(reconcile_loop(queue, reconciler, poll_interval=0.01))
    await _wait_until(lambda: len(reconciled) == 3)
    worker.cancel()
    with pytest.raises(asyncio.CancelledError):
        await worker

    assert reconciled == ["hash1", "hash2", "hash3"]


async def test_reconcile_loop_backs_off_on_error(caplog):
    queue = MagicMock()
    attempts = {"count": 0}

    def dequeue():
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise RuntimeError("redis down")

    queue.dequeue.side_effect = dequeue
    reconciler = MagicMock()

    with caplog.at_level(logging.ERROR, logger="torrent_stats.api"):
        worker = asyncio.create_task(
            reconcile_loop(queue, reconciler, poll_interval=0.01, error_backoff=0.01)
        )
        await _wait_until(lambda: attempts["count"] >= 2)
        worker.cancel()
        with pytest.raises(asyncio.CancelledError):
            await worker

    assert "Error in task reconciliation background loop" in caplog.text
    reconciler.reconcile.assert_not_called()
