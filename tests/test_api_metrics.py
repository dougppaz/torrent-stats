from __future__ import annotations

from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from torrent_stats.interfaces.api.main import app

client = TestClient(app)


@patch("torrent_stats.services.metrics.CouchDBClient")
def test_metrics_endpoint(mock_client_cls):
    mock_client = MagicMock()
    mock_client_cls.return_value = mock_client
    mock_db = MagicMock()
    mock_client.get_db.return_value = mock_db

    mock_db.__iter__.return_value = iter(["doc1", "doc2"])
    mock_db.get.side_effect = lambda doc_id: {
        "doc1": {"_id": "doc1", "info_hash": "abc123hash"},
        "doc2": {
            "_id": "doc2",
            "task_type": "scrape_torrent",
            "status": "pending",
        },
    }.get(doc_id)

    response = client.get("/metrics")
    assert response.status_code == 200
    text = response.text
    assert "torrents_total" in text
    assert "tasks_total" in text


@patch("torrent_stats.services.metrics.CouchDBClient")
def test_metrics_tasks_grouping(mock_client_cls):
    mock_client = MagicMock()
    mock_client_cls.return_value = mock_client
    mock_db = MagicMock()
    mock_client.get_db.return_value = mock_db

    mock_db.__iter__.return_value = iter(["doc1", "doc2"])
    mock_db.get.side_effect = lambda doc_id: {
        "doc1": {
            "_id": "doc1",
            "task_type": "scrape_torrent",
            "status": "pending",
        },
        "doc2": {
            "_id": "doc2",
            "task_type": "scrape_stats",
            "status": "completed",
        },
    }.get(doc_id)

    response = client.get("/metrics")
    assert response.status_code == 200
    text = response.text
    assert 'type="scrape_torrent"' in text
    assert 'status="pending"' in text
    assert 'type="scrape_stats"' in text
    assert 'status="completed"' in text


@patch("torrent_stats.services.metrics.CouchDBClient")
def test_metrics_torrents_total(mock_client_cls):
    mock_client = MagicMock()
    mock_client_cls.return_value = mock_client
    mock_db = MagicMock()
    mock_client.get_db.return_value = mock_db

    mock_db.__iter__.return_value = iter(["doc1", "doc2"])
    mock_db.get.side_effect = lambda doc_id: {
        "doc1": {"_id": "doc1", "info_hash": "abc123hash1"},
        "doc2": {"_id": "doc2", "info_hash": "abc123hash2"},
    }.get(doc_id)

    response = client.get("/metrics")
    assert response.status_code == 200
    text = response.text
    assert "torrents_total" in text
    assert "2.0" in text or "torrents_total 2" in text
