from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from torrent_stats.db.models import (
    TaskDocument,
    TorrentMetadata,
    TrackerStatDocument,
)
from torrent_stats.interfaces.api.depends import (
    get_hit_counter_service,
    get_storage_manager,
    get_task_queue_service,
    get_task_repository,
    get_torrent_repository,
    get_tracker_stats_repository,
)
from torrent_stats.interfaces.api.main import app

client = TestClient(app)

VALID_HASH = "abcdef1234567890abcdef1234567890abcdef12"


@pytest.fixture(autouse=True)
def mock_task_queue():
    queue = MagicMock()
    queue.enqueue.return_value = True
    app.dependency_overrides[get_task_queue_service] = lambda: queue
    yield queue
    app.dependency_overrides.pop(get_task_queue_service, None)


def test_get_torrent_endpoint_missing():
    mock_repo = MagicMock = __import__("unittest.mock").mock.MagicMock()
    mock_task_repo = MagicMock()
    mock_hit_counter = MagicMock()
    mock_storage = MagicMock()

    mock_hit_counter.record_hit.return_value = (
        10,
        datetime(2026, 11, 7, 0, 0, 0, tzinfo=UTC),
    )
    meta = TorrentMetadata(info_hash=VALID_HASH)
    mock_repo.get_or_create.return_value = (meta, True)
    mock_task_repo.find_by_info_hash.return_value = [
        TaskDocument(info_hash=VALID_HASH, task_type="scrape_torrent", status="pending")
    ]

    app.dependency_overrides[get_torrent_repository] = lambda: mock_repo
    app.dependency_overrides[get_task_repository] = lambda: mock_task_repo
    app.dependency_overrides[get_hit_counter_service] = lambda: mock_hit_counter
    app.dependency_overrides[get_storage_manager] = lambda: mock_storage

    try:
        response = client.get(
            f"/torrents/{VALID_HASH}?trackers=udp://tracker.opentrackr.org:1337"
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()
    assert data["info_hash"] == VALID_HASH
    assert data["total_hits"] == 10
    assert data["download_url"] is None
    assert "tasks" not in data


def test_get_torrent_detail_does_not_query_task_repository():
    mock_repo = __import__("unittest.mock").mock.MagicMock()
    mock_task_repo = __import__("unittest.mock").mock.MagicMock()
    mock_hit_counter = __import__("unittest.mock").mock.MagicMock()
    mock_storage = __import__("unittest.mock").mock.MagicMock()

    mock_hit_counter.record_hit.return_value = (1, None)
    mock_repo.get_or_create.return_value = (TorrentMetadata(info_hash=VALID_HASH), True)

    app.dependency_overrides[get_torrent_repository] = lambda: mock_repo
    app.dependency_overrides[get_task_repository] = lambda: mock_task_repo
    app.dependency_overrides[get_hit_counter_service] = lambda: mock_hit_counter
    app.dependency_overrides[get_storage_manager] = lambda: mock_storage

    try:
        response = client.get(f"/torrents/{VALID_HASH}?trackers=udp://tracker:1337")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    # The task repository is never touched: no read, no write, no delete
    assert mock_task_repo.mock_calls == []


def test_get_torrent_endpoint_existing():
    mock_repo = __import__("unittest.mock").mock.MagicMock()
    mock_task_repo = __import__("unittest.mock").mock.MagicMock()
    mock_hit_counter = __import__("unittest.mock").mock.MagicMock()
    mock_storage = __import__("unittest.mock").mock.MagicMock()

    mock_hit_counter.record_hit.return_value = (
        5,
        datetime(2026, 11, 7, 0, 0, 0, tzinfo=UTC),
    )
    meta = TorrentMetadata(
        info_hash=VALID_HASH,
        name="Existing Torrent",
        total_size=1024,
        storage_profile_key="ftp",
        storage_params={"file_path": "torrents/abc.torrent"},
    )
    mock_repo.get_or_create.return_value = (meta, False)
    mock_storage.get_download_url.return_value = (
        "https://download.asdf.com/torrents/abc.torrent"
    )
    mock_task_repo.find_by_info_hash.return_value = [
        TaskDocument(
            info_hash=VALID_HASH, task_type="scrape_torrent", status="completed"
        )
    ]

    app.dependency_overrides[get_torrent_repository] = lambda: mock_repo
    app.dependency_overrides[get_task_repository] = lambda: mock_task_repo
    app.dependency_overrides[get_hit_counter_service] = lambda: mock_hit_counter
    app.dependency_overrides[get_storage_manager] = lambda: mock_storage

    try:
        response = client.get(f"/torrents/{VALID_HASH}")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Existing Torrent"
    assert data["download_url"] == "https://download.asdf.com/torrents/abc.torrent"
    assert "tasks" not in data


def test_get_torrent_detail_has_no_tasks_field():
    mock_repo = __import__("unittest.mock").mock.MagicMock()
    mock_task_repo = __import__("unittest.mock").mock.MagicMock()
    mock_hit_counter = __import__("unittest.mock").mock.MagicMock()
    mock_storage = __import__("unittest.mock").mock.MagicMock()

    mock_hit_counter.record_hit.return_value = (
        7,
        datetime(2026, 11, 7, 0, 0, 0, tzinfo=UTC),
    )
    mock_repo.get_or_create.return_value = (
        TorrentMetadata(info_hash=VALID_HASH, name="No Tasks Torrent"),
        True,
    )
    mock_task_repo.find_by_info_hash.return_value = [
        TaskDocument(info_hash=VALID_HASH, task_type="scrape_torrent", status="pending")
    ]

    app.dependency_overrides[get_torrent_repository] = lambda: mock_repo
    app.dependency_overrides[get_task_repository] = lambda: mock_task_repo
    app.dependency_overrides[get_hit_counter_service] = lambda: mock_hit_counter
    app.dependency_overrides[get_storage_manager] = lambda: mock_storage

    try:
        response = client.get(f"/torrents/{VALID_HASH}")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()
    assert "tasks" not in data
    assert data["info_hash"] == VALID_HASH
    assert data["name"] == "No Tasks Torrent"
    assert data["total_hits"] == 7


@patch("torrent_stats.controllers.torrents.trackers_settings")
def test_get_torrent_with_default_trackers(mock_trackers_settings):
    mock_trackers_settings.default_trackers = ["udp://default.tracker:1337"]
    mock_repo = __import__("unittest.mock").mock.MagicMock()
    mock_task_repo = __import__("unittest.mock").mock.MagicMock()
    mock_hit_counter = __import__("unittest.mock").mock.MagicMock()
    mock_storage = __import__("unittest.mock").mock.MagicMock()

    mock_hit_counter.record_hit.return_value = (
        1,
        datetime(2026, 11, 7, 0, 0, 0, tzinfo=UTC),
    )
    meta = TorrentMetadata(info_hash=VALID_HASH)
    mock_repo.get_or_create.return_value = (meta, True)
    mock_task_repo.find_by_info_hash.return_value = [
        TaskDocument(info_hash=VALID_HASH, task_type="scrape_torrent", status="pending")
    ]

    app.dependency_overrides[get_torrent_repository] = lambda: mock_repo
    app.dependency_overrides[get_task_repository] = lambda: mock_task_repo
    app.dependency_overrides[get_hit_counter_service] = lambda: mock_hit_counter
    app.dependency_overrides[get_storage_manager] = lambda: mock_storage
    mock_tracker_stats_repo = __import__("unittest.mock").mock.MagicMock()
    mock_tracker_stats_repo.find_by_info_hash.return_value = [
        TrackerStatDocument(
            info_hash=VALID_HASH, tracker_url="udp://default.tracker:1337"
        )
    ]
    app.dependency_overrides[get_tracker_stats_repository] = lambda: (
        mock_tracker_stats_repo
    )

    try:
        response = client.get(f"/torrents/{VALID_HASH}")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()
    assert len(data["tracker_stats"]) == 1
    assert data["tracker_stats"][0]["tracker_url"] == "udp://default.tracker:1337"


def test_get_torrent_tasks_lists_all_tasks():
    mock_task_repo = __import__("unittest.mock").mock.MagicMock()
    mock_task_repo.find_by_info_hash.return_value = [
        TaskDocument(
            _id="task-torrent-1",
            info_hash=VALID_HASH,
            task_type="scrape_torrent",
            status="completed",
            created_at=datetime(2026, 11, 7, 0, 0, 0, tzinfo=UTC),
        ),
        TaskDocument(
            _id="task-stats-1",
            info_hash=VALID_HASH,
            task_type="scrape_stats",
            status="failed",
            tracker_url="udp://tracker:1337",
            error_message="scrape_torrent task execution not yet implemented",
            last_attempt_at=datetime(2026, 11, 7, 1, 0, 0, tzinfo=UTC),
            created_at=datetime(2026, 11, 7, 0, 30, 0, tzinfo=UTC),
        ),
    ]

    app.dependency_overrides[get_task_repository] = lambda: mock_task_repo

    try:
        response = client.get(f"/torrents/{VALID_HASH}/tasks")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    mock_task_repo.find_by_info_hash.assert_called_once_with(VALID_HASH)

    assert data[0]["task_id"] == "task-torrent-1"
    assert data[0]["task_type"] == "scrape_torrent"
    assert data[0]["status"] == "completed"
    assert data[0]["tracker_url"] is None
    assert data[0]["created_at"] == "2026-11-07T00:00:00Z"

    assert data[1]["task_id"] == "task-stats-1"
    assert data[1]["task_type"] == "scrape_stats"
    assert data[1]["status"] == "failed"
    assert data[1]["tracker_url"] == "udp://tracker:1337"
    assert data[1]["updated_at"] == "2026-11-07T01:00:00Z"
    assert (
        data[1]["error_message"] == "scrape_torrent task execution not yet implemented"
    )


def test_get_torrent_tasks_returns_every_task_including_scrape_torrent():
    stats_docs = [
        TaskDocument(
            _id=f"task-{VALID_HASH}-scrape_stats-{i:04d}-aaaabbbb",
            info_hash=VALID_HASH,
            task_type="scrape_stats",
            status="pending",
            tracker_url=f"udp://tracker-{i}:80",
        )
        for i in range(30)
    ]
    torrent_docs = [
        TaskDocument(
            _id=f"task-{VALID_HASH}-scrape_torrent-{suffix}",
            info_hash=VALID_HASH,
            task_type="scrape_torrent",
            status=status,
        )
        for suffix, status in (
            ("aabbccdd", "completed"),
            ("eeff0011", "claimed"),
            ("2233ed4f", "pending"),
        )
    ]
    mock_task_repo = MagicMock()
    mock_task_repo.find_by_info_hash.return_value = stats_docs + torrent_docs

    app.dependency_overrides[get_task_repository] = lambda: mock_task_repo

    try:
        response = client.get(f"/torrents/{VALID_HASH}/tasks")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 33
    torrent_tasks = [t for t in data if t["task_type"] == "scrape_torrent"]
    stats_tasks = [t for t in data if t["task_type"] == "scrape_stats"]
    assert len(torrent_tasks) == 3
    assert len(stats_tasks) == 30
    assert {t["status"] for t in torrent_tasks} == {"completed", "claimed", "pending"}


def test_get_torrent_lists_every_tracker_stat():
    mock_repo = MagicMock()
    mock_task_repo = MagicMock()
    mock_hit_counter = MagicMock()
    mock_storage = MagicMock()
    mock_tracker_repo = MagicMock()

    mock_hit_counter.record_hit.return_value = (7, datetime(2026, 12, 6, tzinfo=UTC))
    mock_repo.get_or_create.return_value = (TorrentMetadata(info_hash=VALID_HASH), True)
    mock_tracker_repo.find_by_info_hash.return_value = [
        TrackerStatDocument(
            info_hash=VALID_HASH,
            tracker_url=f"udp://tracker-{i}:80",
            seeds=i,
            peers=i * 2,
        )
        for i in range(30)
    ]

    app.dependency_overrides[get_torrent_repository] = lambda: mock_repo
    app.dependency_overrides[get_task_repository] = lambda: mock_task_repo
    app.dependency_overrides[get_hit_counter_service] = lambda: mock_hit_counter
    app.dependency_overrides[get_storage_manager] = lambda: mock_storage
    app.dependency_overrides[get_tracker_stats_repository] = lambda: mock_tracker_repo

    try:
        response = client.get(f"/torrents/{VALID_HASH}", params={"record_hit": False})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    tracker_stats = response.json()["tracker_stats"]
    assert len(tracker_stats) == 30
    assert {t["tracker_url"] for t in tracker_stats} == {
        f"udp://tracker-{i}:80" for i in range(30)
    }


def test_get_torrent_tasks_updated_at_precedence():
    mock_task_repo = __import__("unittest.mock").mock.MagicMock()
    mock_task_repo.find_by_info_hash.return_value = [
        TaskDocument(
            _id="task-all-three",
            info_hash=VALID_HASH,
            task_type="scrape_stats",
            status="completed",
            tracker_url="udp://tracker:1337",
            updated_at=datetime(2026, 11, 7, 3, 0, 0, tzinfo=UTC),
            tracker_updated_at=datetime(2026, 11, 7, 2, 0, 0, tzinfo=UTC),
            last_attempt_at=datetime(2026, 11, 7, 1, 0, 0, tzinfo=UTC),
        ),
        TaskDocument(
            _id="task-tracker-only",
            info_hash=VALID_HASH,
            task_type="scrape_stats",
            status="failed",
            tracker_url="udp://tracker:1337",
            tracker_updated_at=datetime(2026, 11, 7, 2, 0, 0, tzinfo=UTC),
            last_attempt_at=datetime(2026, 11, 7, 1, 0, 0, tzinfo=UTC),
        ),
        TaskDocument(
            _id="task-attempt-only",
            info_hash=VALID_HASH,
            task_type="scrape_torrent",
            status="failed",
            last_attempt_at=datetime(2026, 11, 7, 1, 0, 0, tzinfo=UTC),
        ),
        TaskDocument(
            _id="task-no-timestamps",
            info_hash=VALID_HASH,
            task_type="scrape_torrent",
            status="pending",
        ),
    ]

    app.dependency_overrides[get_task_repository] = lambda: mock_task_repo

    try:
        response = client.get(f"/torrents/{VALID_HASH}/tasks")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()
    # updated_at wins over tracker_updated_at, which wins over last_attempt_at
    assert data[0]["updated_at"] == "2026-11-07T03:00:00Z"
    assert data[1]["updated_at"] == "2026-11-07T02:00:00Z"
    assert data[2]["updated_at"] == "2026-11-07T01:00:00Z"
    assert data[3]["updated_at"] is None


def test_get_torrent_tasks_returns_empty_list_when_none():
    mock_task_repo = __import__("unittest.mock").mock.MagicMock()
    mock_task_repo.find_by_info_hash.return_value = []

    app.dependency_overrides[get_task_repository] = lambda: mock_task_repo

    try:
        response = client.get(f"/torrents/{VALID_HASH}/tasks")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == []


def test_get_torrent_tasks_invalid_info_hash_returns_422():
    response = client.get("/torrents/short/tasks")
    assert response.status_code == 422


def test_get_torrent_invalid_info_hash():
    response = client.get("/torrents/short")
    assert response.status_code == 422


def test_get_torrent_read_only_enqueues_task(mock_task_queue):
    mock_repo = __import__("unittest.mock").mock.MagicMock()
    mock_task_repo = __import__("unittest.mock").mock.MagicMock()
    mock_hit_counter = __import__("unittest.mock").mock.MagicMock()
    mock_storage = __import__("unittest.mock").mock.MagicMock()

    mock_hit_counter.record_hit.return_value = (
        1,
        datetime(2026, 11, 7, 0, 0, 0, tzinfo=UTC),
    )
    meta = TorrentMetadata(info_hash=VALID_HASH)
    mock_repo.get_or_create.return_value = (meta, False)
    mock_task_repo.find_by_info_hash.return_value = [
        TaskDocument(
            info_hash=VALID_HASH, task_type="scrape_torrent", status="completed"
        ),
        TaskDocument(
            info_hash=VALID_HASH,
            task_type="scrape_stats",
            status="failed",
            tracker_url="udp://tracker:1337",
            last_attempt_at=datetime.now(UTC),
        ),
    ]

    mock_tracker_repo = __import__("unittest.mock").mock.MagicMock()
    mock_tracker_repo.find_by_info_hash.return_value = []

    app.dependency_overrides[get_torrent_repository] = lambda: mock_repo
    app.dependency_overrides[get_task_repository] = lambda: mock_task_repo
    app.dependency_overrides[get_hit_counter_service] = lambda: mock_hit_counter
    app.dependency_overrides[get_storage_manager] = lambda: mock_storage
    app.dependency_overrides[get_tracker_stats_repository] = lambda: mock_tracker_repo

    call_order = __import__("unittest.mock").mock.MagicMock()
    call_order.attach_mock(mock_task_queue.enqueue, "enqueue")
    call_order.attach_mock(mock_tracker_repo.get_or_create, "get_or_create")

    try:
        response = client.get(f"/torrents/{VALID_HASH}?trackers=udp://tracker:1337")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    # Read-only: no synchronous task writes or deletes regardless of task state
    mock_task_repo.save.assert_not_called()
    mock_task_repo.delete.assert_not_called()
    # The requested info_hash is queued for asynchronous reconciliation
    mock_task_queue.enqueue.assert_called_once_with(VALID_HASH)
    # Tracker documents are created before the hash is queued, so the reconciler sees them
    call_names = [call[0] for call in call_order.mock_calls]
    assert "get_or_create" in call_names
    assert call_names.index("enqueue") > call_names.index("get_or_create")
    # The detail response carries no task documents; they live on /torrents/{hash}/tasks
    data = response.json()
    assert "tasks" not in data
