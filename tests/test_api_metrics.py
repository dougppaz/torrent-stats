from __future__ import annotations

from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from torrent_stats.interfaces.api.main import app
from torrent_stats.services.metrics import BusinessMetricsCollector

client = TestClient(app)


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
    assert len(families) == 2
