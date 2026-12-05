from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from torrent_stats.interfaces.api.main import app
from torrent_stats.services.metrics import BusinessMetricsCollector
from torrent_stats.services.task_queue import TaskQueueService

client = TestClient(app)


@pytest.fixture(autouse=True)
def _stub_queue_size():
    # No test in this module talks to a real Redis; a test that cares sets its own value.
    with patch("redis.Redis.zcard", return_value=0):
        yield


@patch("torrent_stats.services.metrics.TorrentMetadataRepository")
@patch("torrent_stats.services.metrics.TaskRepository")
def test_metrics_endpoint(mock_task_repo_cls, mock_torrent_repo_cls):
    mock_torrent_repo = MagicMock()
    mock_task_repo = MagicMock()
    mock_torrent_repo_cls.return_value = mock_torrent_repo
    mock_task_repo_cls.return_value = mock_task_repo

    mock_torrent_repo.count_torrents.return_value = 5
    mock_task_repo.count_by_type_and_status.return_value = {
        ("scrape_torrent", "pending"): 2,
    }

    response = client.get("/metrics")
    assert response.status_code == 200
    text = response.text
    assert "torrents_total" in text
    assert "tasks_total" in text


@patch("torrent_stats.services.metrics.TorrentMetadataRepository")
@patch("torrent_stats.services.metrics.TaskRepository")
def test_metrics_tasks_grouping(mock_task_repo_cls, mock_torrent_repo_cls):
    mock_torrent_repo = MagicMock()
    mock_task_repo = MagicMock()
    mock_torrent_repo_cls.return_value = mock_torrent_repo
    mock_task_repo_cls.return_value = mock_task_repo

    mock_torrent_repo.count_torrents.return_value = 1
    mock_task_repo.count_by_type_and_status.return_value = {
        ("scrape_torrent", "pending"): 2,
        ("scrape_stats", "completed"): 3,
    }

    response = client.get("/metrics")
    assert response.status_code == 200
    text = response.text
    assert 'type="scrape_torrent"' in text
    assert 'status="pending"' in text
    assert 'type="scrape_stats"' in text
    assert 'status="completed"' in text


@patch("torrent_stats.services.metrics.TorrentMetadataRepository")
@patch("torrent_stats.services.metrics.TaskRepository")
def test_metrics_torrents_total(mock_task_repo_cls, mock_torrent_repo_cls):
    mock_torrent_repo = MagicMock()
    mock_task_repo = MagicMock()
    mock_torrent_repo_cls.return_value = mock_torrent_repo
    mock_task_repo_cls.return_value = mock_task_repo

    mock_torrent_repo.count_torrents.return_value = 42
    mock_task_repo.count_by_type_and_status.return_value = {}

    response = client.get("/metrics")
    assert response.status_code == 200
    text = response.text
    assert "torrents_total" in text
    assert "42.0" in text or "torrents_total 42" in text


@patch("torrent_stats.services.metrics.CouchDBClient")
def test_metrics_collector_exception(mock_client_cls):
    mock_client_cls.side_effect = Exception("db error")
    collector = BusinessMetricsCollector()
    families = list(collector.collect())
    assert len(families) == 3


@patch("torrent_stats.services.metrics.TorrentMetadataRepository")
@patch("torrent_stats.services.metrics.TaskRepository")
def test_metrics_reconciliation_queue_size(mock_task_repo_cls, mock_torrent_repo_cls):
    mock_torrent_repo = MagicMock()
    mock_task_repo = MagicMock()
    mock_torrent_repo_cls.return_value = mock_torrent_repo
    mock_task_repo_cls.return_value = mock_task_repo
    mock_torrent_repo.count_torrents.return_value = 1
    mock_task_repo.count_by_type_and_status.return_value = {}

    with patch("redis.Redis.zcard", return_value=3):
        response = client.get("/metrics")

    assert response.status_code == 200
    text = response.text
    assert "reconciliation_queue_size 3.0" in text
    assert "# TYPE reconciliation_queue_size gauge" in text


@patch("torrent_stats.services.metrics.TorrentMetadataRepository")
@patch("torrent_stats.services.metrics.TaskRepository")
def test_metrics_reconciliation_queue_size_empty(
    mock_task_repo_cls, mock_torrent_repo_cls
):
    mock_torrent_repo = MagicMock()
    mock_task_repo = MagicMock()
    mock_torrent_repo_cls.return_value = mock_torrent_repo
    mock_task_repo_cls.return_value = mock_task_repo
    mock_torrent_repo.count_torrents.return_value = 0
    mock_task_repo.count_by_type_and_status.return_value = {}

    with patch("redis.Redis.zcard", return_value=0):
        response = client.get("/metrics")

    assert response.status_code == 200
    assert "reconciliation_queue_size 0.0" in response.text


@patch("torrent_stats.services.metrics.TorrentMetadataRepository")
@patch("torrent_stats.services.metrics.TaskRepository")
def test_metrics_queue_size_survives_zcard_failure(
    mock_task_repo_cls, mock_torrent_repo_cls
):
    mock_torrent_repo = MagicMock()
    mock_task_repo = MagicMock()
    mock_torrent_repo_cls.return_value = mock_torrent_repo
    mock_task_repo_cls.return_value = mock_task_repo
    mock_torrent_repo.count_torrents.return_value = 5
    mock_task_repo.count_by_type_and_status.return_value = {
        ("scrape_torrent", "pending"): 2,
    }

    with patch("redis.Redis.zcard", side_effect=RuntimeError("redis down")):
        response = client.get("/metrics")

    assert response.status_code == 200
    text = response.text
    assert "reconciliation_queue_size 0.0" in text
    assert "torrents_total 5.0" in text
    assert 'type="scrape_torrent"' in text


@patch("torrent_stats.services.metrics.CouchDBClient")
def test_metrics_queue_size_exposed_when_couchdb_fails(mock_client_cls):
    mock_client_cls.side_effect = Exception("db error")

    with patch("redis.Redis.zcard", return_value=7):
        response = client.get("/metrics")

    assert response.status_code == 200
    text = response.text
    assert "reconciliation_queue_size 7.0" in text
    assert "torrents_total 0.0" in text


@patch("torrent_stats.services.metrics.CouchDBClient")
@patch("torrent_stats.services.metrics.TaskQueueService")
def test_metrics_collector_reuses_queue_client(mock_queue_cls, mock_client_cls):
    mock_client_cls.side_effect = Exception("db error")
    collector = BusinessMetricsCollector()

    list(collector.collect())
    list(collector.collect())

    mock_queue_cls.assert_called_once()
    assert collector.task_queue is mock_queue_cls.return_value


def test_metrics_collector_accepts_injected_queue():
    queue = MagicMock(spec=TaskQueueService)
    queue.size.return_value = 4

    collector = BusinessMetricsCollector(task_queue=queue)

    families = {f.name: f for f in collector.collect()}
    assert families["reconciliation_queue_size"].samples[0].value == 4


@patch("torrent_stats.services.metrics.TorrentMetadataRepository")
@patch("torrent_stats.services.metrics.TaskRepository")
def test_metrics_queue_size_exposed_when_repository_raises(
    mock_task_repo_cls, mock_torrent_repo_cls
):
    mock_torrent_repo_cls.return_value.count_torrents.side_effect = Exception(
        "db error"
    )
    mock_task_repo_cls.return_value.count_by_type_and_status.return_value = {}

    with patch("redis.Redis.zcard", return_value=7):
        response = client.get("/metrics")

    assert response.status_code == 200
    text = response.text
    assert "reconciliation_queue_size 7.0" in text
    assert "torrents_total 0.0" in text


@patch("torrent_stats.services.metrics.TorrentMetadataRepository")
@patch("torrent_stats.services.metrics.TaskRepository")
def test_metrics_reconciliation_queue_size_help_text(
    mock_task_repo_cls, mock_torrent_repo_cls
):
    mock_torrent_repo_cls.return_value.count_torrents.return_value = 0
    mock_task_repo_cls.return_value.count_by_type_and_status.return_value = {}

    with patch("redis.Redis.zcard", return_value=2):
        response = client.get("/metrics")

    assert (
        "# HELP reconciliation_queue_size Info hashes waiting in the reconciliation queue"
        in response.text
    )
