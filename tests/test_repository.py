from __future__ import annotations

from unittest.mock import MagicMock, patch

from torrent_stats.db.repository import (
    TaskRepository,
    TorrentMetadataRepository,
    TrackerStatsRepository,
    WorkerKeyRepository,
)


def test_torrent_metadata_repository_count_torrents():
    mock_client = MagicMock()
    mock_db = MagicMock()
    mock_client.get_db.return_value = mock_db

    # Success view
    row = MagicMock()
    row.value = 5
    mock_db.view.return_value = [row]

    repo = TorrentMetadataRepository(client=mock_client)
    assert repo.count_torrents() == 5

    # Fallback exception
    mock_db.view.side_effect = Exception("error")
    mock_client.find_by_selector.return_value = [{"info_hash": "a"}]
    assert repo.count_torrents() == 1


def test_torrent_metadata_get_or_create():
    mock_client = MagicMock()
    repo = TorrentMetadataRepository(client=mock_client)
    # Case 1: exists
    mock_client.get_doc.return_value = {
        "_id": "abc123hash",
        "info_hash": "abc123hash",
        "name": "Existing",
    }
    torrent, created = repo.get_or_create("abc123hash")
    assert not created
    assert torrent.info_hash == "abc123hash"

    # Case 2: does not exist
    mock_client.get_doc.return_value = None
    mock_client.save_doc.return_value = {"id": "newhash", "rev": "1-rev"}
    torrent, created = repo.get_or_create("newhash")
    assert created
    assert torrent.info_hash == "newhash"


def test_worker_key_repository():
    mock_client = MagicMock()
    repo = WorkerKeyRepository(client=mock_client)
    mock_client.save_doc.return_value = {"id": "hash", "rev": "1-rev"}
    wk = repo.save_key("raw-key", "worker 1")
    assert wk.key_hash is not None

    mock_client.find_by_selector.return_value = [
        {"_id": "hash", "key_hash": wk.key_hash, "description": "worker 1"}
    ]
    found = repo.find_by_key_hash("raw-key")
    assert found is not None
    assert found.description == "worker 1"

    # Test find_by_key_hash returning None
    mock_client.find_by_selector.return_value = []
    assert repo.find_by_key_hash("unknown-key") is None


def test_worker_key_repository_empty_description():
    mock_client = MagicMock()
    repo = WorkerKeyRepository(client=mock_client)
    mock_client.save_doc.return_value = {"id": "hash", "rev": "1-rev"}

    wk = repo.save_key("raw-key", "")
    assert wk.description.startswith("Worker Key created at ")

    wk2 = repo.save_key("raw-key-2", "   ")
    assert wk2.description.startswith("Worker Key created at ")


def test_task_repository_find_claimable():
    mock_client = MagicMock()
    mock_db = MagicMock()
    mock_client.get_db.return_value = mock_db

    row1 = MagicMock()
    row1.doc = {"_id": "t1", "info_hash": "abc", "status": "pending"}
    row2 = MagicMock()
    row2.doc = {
        "_id": "t2",
        "info_hash": "def",
        "status": "claimed",
        "lease_expires_at": "2020-01-01T00:00:00Z",
    }

    mock_db.view.side_effect = [[row1], [row2], []]

    repo = TaskRepository(client=mock_client)
    tasks = repo.find_claimable()
    assert len(tasks) == 2
    assert tasks[0].id == "t1"
    assert tasks[1].id == "t2"


def test_task_repository_count_by_type_and_status():
    mock_client = MagicMock()
    mock_db = MagicMock()
    mock_client.get_db.return_value = mock_db

    # Success view
    row = MagicMock()
    row.key = ["scrape_torrent", "pending"]
    row.value = 3
    mock_db.view.return_value = [row]

    repo = TaskRepository(client=mock_client)
    counts = repo.count_by_type_and_status()
    assert counts == {("scrape_torrent", "pending"): 3}

    # Fallback exception
    mock_db.view.side_effect = Exception("error")
    mock_client.find_by_selector.return_value = [
        {"task_type": "scrape_stats", "status": "completed"}
    ]
    fallback_counts = repo.count_by_type_and_status()
    assert fallback_counts == {("scrape_stats", "completed"): 1}


def test_tracker_stats_repository():
    mock_client = MagicMock()
    repo = TrackerStatsRepository(client=mock_client)
    mock_client.find_by_selector.return_value = [
        {
            "_id": "tracker-hash1-123",
            "info_hash": "hash1",
            "tracker_url": "udp://tracker.com",
            "seeds": 10,
            "peers": 5,
            "consecutive_failures": 0,
        }
    ]
    docs = repo.find_by_info_hash("hash1")
    assert len(docs) == 1
    assert docs[0].seeds == 10

    mock_client.find_by_selector.return_value = []
    mock_client.save_doc.return_value = {"id": "tracker-hash1-123", "rev": "1-rev"}
    updated = repo.update_stats("hash1", "udp://tracker.com", 20, 10)
    assert updated.seeds == 20
    assert updated.consecutive_failures == 0

    failed = repo.increment_failure("hash1", "udp://tracker.com")
    assert failed.consecutive_failures == 1


def test_tracker_stats_repository_get_or_create_and_failures():
    mock_client = MagicMock()
    repo = TrackerStatsRepository(client=mock_client)
    # Existing
    mock_client.find_by_selector.return_value = [
        {
            "_id": "tracker-hash1-123",
            "info_hash": "hash1",
            "tracker_url": "udp://tracker.com",
            "consecutive_failures": 1,
        }
    ]
    _doc, created = repo.get_or_create("hash1", "udp://tracker.com")
    assert not created

    # New
    mock_client.find_by_selector.return_value = []
    mock_client.save_doc.return_value = {"id": "tracker-hash2-123", "rev": "1-rev"}
    _doc, created = repo.get_or_create("hash2", "udp://tracker.new")
    assert created

    # Increment failure new
    mock_client.find_by_selector.return_value = []
    mock_client.save_doc.return_value = {"id": "tracker-hash3-123", "rev": "1-rev"}
    failed_new = repo.increment_failure("hash3", "udp://tracker.fail")
    assert failed_new.consecutive_failures == 1


def test_couchdb_client_save_doc_retry():
    import couchdb
    from torrent_stats.db.client import CouchDBClient

    mock_server = MagicMock()
    mock_db = MagicMock()
    mock_server.__getitem__.return_value = mock_db
    with patch("couchdb.Server", return_value=mock_server):
        client = CouchDBClient(db_name="testdb")
        mock_db.get.return_value = {"_id": "doc1", "_rev": "1-rev"}
        mock_db.save.side_effect = [
            couchdb.http.ResourceConflict("conflict"),
            ("doc1", "2-rev"),
        ]
        res = client.save_doc({"_id": "doc1", "data": "test"})
        assert res["ok"] is True
        assert res["rev"] == "2-rev"


def test_base_repository_delete():
    from pydantic import BaseModel
    from torrent_stats.db.repository import BaseRepository

    mock_client = MagicMock()
    mock_db = MagicMock()
    mock_client.get_db.return_value = mock_db
    mock_db.get.return_value = {"_id": "doc1"}

    class DummyModel(BaseModel):
        id: str = "doc1"

    repo = BaseRepository(DummyModel, client=mock_client)
    assert repo.delete("doc1") is True
    mock_db.delete.assert_called_once()

    mock_db.get.return_value = None
    assert repo.delete("notfound") is False


def test_couchdb_client_create_db():
    import couchdb
    from torrent_stats.db.client import CouchDBClient

    mock_server = MagicMock()
    mock_server.__getitem__.side_effect = couchdb.ResourceNotFound
    mock_db = MagicMock()
    mock_server.create.return_value = mock_db
    with patch("couchdb.Server", return_value=mock_server):
        client = CouchDBClient(db_name="testdb")
        db = client.get_db()
        assert db == mock_db
        mock_server.create.assert_called_once_with("testdb")
