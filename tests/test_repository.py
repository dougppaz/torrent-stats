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
    row1.key = ["pending", "", "2026-01-01T00:00:00Z"]
    row1.doc = {"_id": "t1", "info_hash": "abc", "status": "pending"}
    row2 = MagicMock()
    row2.key = ["claimed", "2020-01-01T00:00:00Z", "2026-01-01T00:00:00Z"]
    row2.doc = {
        "_id": "t2",
        "info_hash": "def",
        "status": "claimed",
        "lease_expires_at": "2020-01-01T00:00:00Z",
    }

    mock_db.view.side_effect = [[row1], [row2], []]

    repo = TaskRepository(client=mock_client)
    tasks, cursors = repo.find_claimable(limit=200)
    assert len(tasks) == 2
    assert tasks[0].id == "t1"
    assert tasks[1].id == "t2"
    # a page shorter than the limit exhausts nothing, so no cursor survives
    assert cursors == {}
    for view_call in mock_db.view.call_args_list:
        assert view_call.kwargs["limit"] == 200
        assert view_call.kwargs["include_docs"] is True


def test_task_repository_find_claimable_returns_one_cursor_per_full_range():
    mock_client = MagicMock()
    mock_db = MagicMock()
    mock_client.get_db.return_value = mock_db

    def full_page(startkey, endkey=None):
        row = MagicMock()
        row.key = [startkey[0], startkey[1], "2026-01-01T00:00:00Z"]
        row.doc = {"_id": f"t-{startkey[0]}", "info_hash": "abc", "status": startkey[0]}
        return [row]

    mock_db.view.side_effect = lambda name, **kw: full_page(kw["startkey"])

    repo = TaskRepository(client=mock_client)
    tasks, cursors = repo.find_claimable(limit=1)

    assert [t.id for t in tasks] == ["t-pending", "t-claimed", "t-scraping"]
    assert cursors == {
        "pending": ["pending", "", "2026-01-01T00:00:00Z"],
        "claimed": ["claimed", "", "2026-01-01T00:00:00Z"],
        "scraping": ["scraping", "", "2026-01-01T00:00:00Z"],
    }


def test_task_repository_find_claimable_continues_after_the_cursors():
    mock_client = MagicMock()
    mock_db = MagicMock()
    mock_client.get_db.return_value = mock_db
    mock_db.view.return_value = []

    repo = TaskRepository(client=mock_client)
    cursors = {"claimed": ["claimed", "2020-01-01T00:00:00Z", "2026-01-01T00:00:00Z"]}
    tasks, next_cursors = repo.find_claimable(limit=10, cursors=cursors)

    assert tasks == []
    assert next_cursors == {}
    view_call = mock_db.view.call_args_list[0]
    assert view_call.kwargs["startkey"] == cursors["claimed"]
    assert view_call.kwargs["skip"] == 1
    # a continuing page touches only the ranges the cursor still names
    assert len(mock_db.view.call_args_list) == 1


def test_task_repository_find_claimable_without_limit_reads_whole_ranges():
    mock_client = MagicMock()
    mock_db = MagicMock()
    mock_client.get_db.return_value = mock_db
    mock_db.view.return_value = []

    repo = TaskRepository(client=mock_client)
    _, cursors = repo.find_claimable()

    assert cursors == {}
    for view_call in mock_db.view.call_args_list:
        assert "limit" not in view_call.kwargs


def test_task_repository_find_claimable_falls_back_to_whole_database():
    mock_client = MagicMock()
    mock_db = MagicMock()
    mock_client.get_db.return_value = mock_db
    mock_db.view.side_effect = Exception("view is gone")
    mock_db.__iter__.return_value = iter(["t1", "_design/tasks"])
    mock_db.get.return_value = {
        "_id": "t1",
        "info_hash": "abc",
        "status": "pending",
    }

    repo = TaskRepository(client=mock_client)
    tasks, cursors = repo.find_claimable(limit=200)

    assert [t.id for t in tasks] == ["t1"]
    assert cursors == {}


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

    claimable, _ = repo.find_claimable()

    # the completed row leaked into a claimable range must NOT be returned
    ids = [t.id for t in claimable]
    assert ids == ["t-1", "t-claimed"]
    assert "t-done" not in ids
    ranges = [c.kwargs["startkey"][0] for c in mock_db.view.call_args_list]
    assert ranges == ["pending", "claimed", "scraping"]
    assert "completed" not in ranges
    # every range is ordered by creation date, so its endkey closes on a sentinel
    assert mock_db.view.call_args_list[0].kwargs["endkey"] == ["pending", {}]
    # claimed/scraping ranges are bounded by a UTC cutoff parsed close to now
    endkey = mock_db.view.call_args_list[1].kwargs["endkey"][1]
    assert str(endkey).endswith("Z")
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


def test_task_repository_creates_claimable_age_view():
    mock_client = MagicMock()
    mock_db = MagicMock()
    mock_client.get_db.return_value = mock_db
    mock_db.get.return_value = None

    TaskRepository(client=mock_client)

    saved = mock_db.save.call_args.args[0]
    assert saved["_id"] == "_design/tasks"
    assert set(saved["views"]) == {"claimable_age", "metrics"}
    assert "doc.created_at" in saved["views"]["claimable_age"]["map"]


def test_task_repository_replaces_the_unbounded_claimable_view():
    mock_client = MagicMock()
    mock_db = MagicMock()
    mock_client.get_db.return_value = mock_db
    mock_db.get.return_value = {
        "_id": "_design/tasks",
        "views": {
            "claimable": {"map": "old"},
            "metrics": {"map": "m", "reduce": "_count"},
        },
    }

    TaskRepository(client=mock_client)

    saved = mock_db.save.call_args.args[0]
    assert "claimable" not in saved["views"]
    assert set(saved["views"]) == {"claimable_age", "metrics"}


def test_task_repository_keeps_view_document_when_already_current():
    mock_client = MagicMock()
    mock_db = MagicMock()
    mock_client.get_db.return_value = mock_db
    mock_db.get.return_value = {
        "_id": "_design/tasks",
        "views": {
            "claimable_age": {"map": "current"},
            "metrics": {"map": "m", "reduce": "_count"},
        },
    }

    TaskRepository(client=mock_client)

    mock_db.save.assert_not_called()
