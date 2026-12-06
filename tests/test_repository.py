from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

from torrent_stats.db.repository import (
    TaskRepository,
    TorrentMetadataRepository,
    TrackerStatsRepository,
    WorkerKeyRepository,
)

HASH_WITH_TASKS = "ffffffffffffffffffffffffffffffffffffffff"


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


def test_task_repository_find_by_info_hash_pages_every_row_beyond_25():
    mock_client = MagicMock()
    docs = [
        {
            "_id": f"task-{HASH_WITH_TASKS}-scrape_stats-{i:04d}-aaaabbbb",
            "info_hash": HASH_WITH_TASKS,
            "task_type": "scrape_stats",
            "status": "pending",
            "tracker_url": f"udp://tracker-{i}:80",
        }
        for i in range(30)
    ]
    docs += [
        {
            "_id": f"task-{HASH_WITH_TASKS}-scrape_torrent-{suffix}",
            "info_hash": HASH_WITH_TASKS,
            "task_type": "scrape_torrent",
            "status": status,
        }
        for suffix, status in (
            ("aabbccdd", "completed"),
            ("eeff0011", "claimed"),
            ("2233ed4f", "pending"),
        )
    ]
    mock_client.list_by_prefix.return_value = docs
    repo = TaskRepository(client=mock_client)

    tasks = repo.find_by_info_hash(HASH_WITH_TASKS)

    assert len(tasks) == 33
    assert [t.task_type for t in tasks].count("scrape_torrent") == 3
    mock_client.list_by_prefix.assert_called_once_with(f"task-{HASH_WITH_TASKS}-")
    mock_client.find_by_selector.assert_not_called()


def test_task_repository_find_by_info_hash_empty_without_full_scan():
    mock_client = MagicMock()
    mock_client.list_by_prefix.return_value = []
    repo = TaskRepository(client=mock_client)

    tasks = repo.find_by_info_hash(HASH_WITH_TASKS)

    assert tasks == []
    mock_client.list_by_prefix.assert_called_once_with(f"task-{HASH_WITH_TASKS}-")
    mock_client.find_by_selector.assert_not_called()


def test_find_claimable_ranges_exclude_completed_status():
    mock_client = MagicMock()
    mock_db = MagicMock()
    mock_client.get_db.return_value = mock_db

    claimed_leaked = {"_id": "t-claimed", "info_hash": "abc", "status": "claimed"}

    def fake_view(name, startkey=None, endkey=None, include_docs=True):
        row_ok = MagicMock()
        row_ok.doc = {"_id": "t-1", "info_hash": "abc", "status": "pending"}
        row_done = MagicMock()
        row_done.doc = {
            "_id": "t-done",
            "info_hash": "abc",
            "task_type": "scrape_torrent",
            "status": "completed",
        }
        row_claimed = MagicMock()
        row_claimed.doc = claimed_leaked
        if startkey[0] == "pending":
            return [row_ok, row_done]  # completed row leaked into the pending range
        if startkey[0] == "claimed":
            return [row_claimed]
        return []

    mock_db.view.side_effect = fake_view
    repo = TaskRepository(client=mock_client)

    claimable = repo.find_claimable()

    # the completed row leaked into a claimable range must NOT be returned
    ids = [t.id for t in claimable]
    assert ids == ["t-1", "t-claimed"]
    assert "t-done" not in ids
    ranges = [c.kwargs["startkey"][0] for c in mock_db.view.call_args_list]
    assert ranges == ["pending", "claimed", "scraping"]
    assert "completed" not in ranges
    # claimed/scraping ranges are bounded by an ISO cutoff parsed close to now
    endkey = mock_db.view.call_args_list[1].kwargs["endkey"][1]
    parsed = datetime.fromisoformat(str(endkey))
    assert (datetime.now(UTC) - parsed).total_seconds() < 1


def test_tracker_stats_repository():
    mock_client = MagicMock()
    repo = TrackerStatsRepository(client=mock_client)

    def doc(tracker_url: str = "udp://tracker.com", seeds: int | None = 10) -> dict:
        return {
            "_id": "tracker-hash1-123",
            "info_hash": "hash1",
            "tracker_url": tracker_url,
            "seeds": seeds,
            "peers": 5,
            "consecutive_failures": 0,
        }

    mock_client.list_by_prefix.return_value = [doc()]
    docs = repo.find_by_info_hash("hash1")
    assert len(docs) == 1
    assert docs[0].seeds == 10
    mock_client.list_by_prefix.assert_called_once_with("tracker-hash1-")
    mock_client.find_by_selector.assert_not_called()

    mock_client.save_doc.return_value = {"id": "tracker-hash1-123", "rev": "2-rev"}
    updated = repo.update_stats("hash1", "udp://tracker.com", 20, 10)
    assert updated.seeds == 20
    assert updated.consecutive_failures == 0

    failed = repo.increment_failure("hash1", "udp://tracker.com")
    assert failed.consecutive_failures == 1


def test_tracker_stats_repository_find_by_info_hash_returns_every_row():
    mock_client = MagicMock()
    docs = [
        {
            "_id": f"tracker-{HASH_WITH_TASKS}-{i}",
            "info_hash": HASH_WITH_TASKS,
            "tracker_url": f"udp://tracker-{i}:80",
            "seeds": i,
        }
        for i in range(30)
    ]
    mock_client.list_by_prefix.return_value = docs
    repo = TrackerStatsRepository(client=mock_client)

    found = repo.find_by_info_hash(HASH_WITH_TASKS)

    assert len(found) == 30
    assert {t.tracker_url for t in found} == {
        f"udp://tracker-{i}:80" for i in range(30)
    }
    mock_client.list_by_prefix.assert_called_once_with(f"tracker-{HASH_WITH_TASKS}-")


def test_tracker_stats_repository_get_or_create_and_failures():
    mock_client = MagicMock()
    repo = TrackerStatsRepository(client=mock_client)
    # Existing (matched by fields over the prefixed listing, AD-002)
    mock_client.list_by_prefix.side_effect = None
    existing = {
        "_id": "tracker-hash1-123",
        "info_hash": "hash1",
        "tracker_url": "udp://tracker.com",
        "consecutive_failures": 1,
    }
    mock_client.list_by_prefix.return_value = [existing]
    _doc, created = repo.get_or_create("hash1", "udp://tracker.com")
    assert not created

    # New
    mock_client.list_by_prefix.return_value = []
    mock_client.save_doc.return_value = {"id": "tracker-hash2-123", "rev": "1-rev"}
    _doc, created = repo.get_or_create("hash2", "udp://tracker.new")
    assert created

    # Increment failure new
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
