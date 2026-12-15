from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from torrent_stats.controllers.claim_task import TaskClaimController
from torrent_stats.db.models import (
    TaskDocument,
    TorrentMetadata,
    TrackerStatDocument,
    WorkerKey,
)
from torrent_stats.interfaces.api.depends import (
    get_hit_counter_service,
    get_storage_manager,
    get_task_repository,
    get_torrent_repository,
    get_tracker_stats_repository,
    get_worker_key_repository,
)
from torrent_stats.interfaces.api.main import app
from torrent_stats.settings import task_settings

client = TestClient(app)

VALID_HASH = "abcdef1234567890abcdef1234567890abcdef12"


def test_worker_unauthorized():
    mock_worker_key_repo = MagicMock()
    mock_worker_key_repo.find_by_key_hash.return_value = None
    app.dependency_overrides[get_worker_key_repository] = lambda: mock_worker_key_repo

    try:
        response = client.post(
            "/worker/tasks/claim", headers={"X-Worker-Key": "invalid-key"}
        )
        assert response.status_code == 401

        response2 = client.post("/worker/tasks/claim")
        assert response2.status_code == 401
    finally:
        app.dependency_overrides.clear()


@patch("torrent_stats.interfaces.api.routers.worker.worker_settings")
def test_worker_allow_any_key(mock_worker_settings):
    mock_task_repo = MagicMock()
    mock_worker_settings.worker_allow_any_key = True
    mock_task_repo.find_claimable.return_value = ([], {})

    app.dependency_overrides[get_task_repository] = lambda: mock_task_repo

    try:
        response = client.post(
            "/worker/tasks/claim", headers={"X-Worker-Key": "any-random-key"}
        )
        assert response.status_code == 204
    finally:
        app.dependency_overrides.clear()


def test_worker_claim_task_no_content():
    mock_worker_key_repo = MagicMock()
    mock_task_repo = MagicMock()
    mock_worker_key_repo.find_by_key_hash.return_value = WorkerKey(
        _id="hash1", key_hash="hash1"
    )
    mock_task_repo.find_claimable.return_value = ([], {})

    app.dependency_overrides[get_worker_key_repository] = lambda: mock_worker_key_repo
    app.dependency_overrides[get_task_repository] = lambda: mock_task_repo

    try:
        response = client.post(
            "/worker/tasks/claim", headers={"X-Worker-Key": "valid-key"}
        )
        assert response.status_code == 204
    finally:
        app.dependency_overrides.clear()


def test_worker_claim_task_success():
    mock_worker_key_repo = MagicMock()
    mock_task_repo = MagicMock()
    mock_torrent_repo = MagicMock()
    mock_worker_key_repo.find_by_key_hash.return_value = WorkerKey(
        _id="hash1", key_hash="hash1"
    )
    task = TaskDocument(
        _id="task-1",
        info_hash="abc123456",
        task_type="scrape_torrent",
        status="pending",
    )
    mock_task_repo.find_claimable.return_value = ([task], {})
    mock_torrent_repo.find_by_info_hash.return_value = TorrentMetadata(
        info_hash="abc123456",
    )

    def update_mock_task(
        task_id: str,
        status: str,
        lease_expires_at: datetime | None = None,
        claimed_at: datetime | None = None,
        last_attempt_at: datetime | None = None,
        error_message: str | None = None,
    ) -> TaskDocument:
        task.status = status
        if lease_expires_at:
            task.lease_expires_at = lease_expires_at
        if claimed_at:
            task.claimed_at = claimed_at
        if last_attempt_at:
            task.last_attempt_at = last_attempt_at
        if error_message:
            task.error_message = error_message
        return task

    mock_task_repo.update_task_status.side_effect = update_mock_task

    app.dependency_overrides[get_worker_key_repository] = lambda: mock_worker_key_repo
    app.dependency_overrides[get_task_repository] = lambda: mock_task_repo
    app.dependency_overrides[get_torrent_repository] = lambda: mock_torrent_repo
    mock_tracker_stats_repo = MagicMock()
    mock_tracker_stats_repo.find_by_info_hash.return_value = [
        TrackerStatDocument(
            info_hash="abc123456", tracker_url="udp://tracker.test:1337"
        )
    ]
    app.dependency_overrides[get_tracker_stats_repository] = lambda: (
        mock_tracker_stats_repo
    )
    app.dependency_overrides[get_hit_counter_service] = lambda: MagicMock(
        get_hits_bulk=lambda hs: {h: 0 for h in hs}
    )

    try:
        response = client.post(
            "/worker/tasks/claim", headers={"X-Worker-Key": "valid-key"}
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()
    assert data["task_id"] == "task-1"
    assert data["info_hash"] == "abc123456"
    assert data["task_type"] == "scrape_torrent"
    assert "lease_expires_at" in data
    assert data["trackers"] == ["udp://tracker.test:1337"]


def test_claim_response_contains_every_tracker_of_the_hash():
    mock_worker_key_repo = MagicMock()
    mock_task_repo = MagicMock()
    mock_torrent_repo = MagicMock()
    mock_tracker_stats_repo = MagicMock()
    mock_worker_key_repo.find_by_key_hash.return_value = WorkerKey(
        _id="hash1", key_hash="hash1"
    )
    task = TaskDocument(
        _id="task-1",
        info_hash=VALID_HASH,
        task_type="scrape_torrent",
        status="pending",
    )
    mock_task_repo.find_claimable.return_value = ([task], {})
    mock_task_repo.update_task_status.side_effect = lambda *args, **kwargs: task
    mock_torrent_repo.find_by_info_hash.return_value = TorrentMetadata(
        info_hash=VALID_HASH
    )
    trackers = [
        TrackerStatDocument(info_hash=VALID_HASH, tracker_url=f"udp://tracker-{i}:80")
        for i in range(30)
    ]
    mock_tracker_stats_repo.find_by_info_hash.return_value = trackers

    app.dependency_overrides[get_worker_key_repository] = lambda: mock_worker_key_repo
    app.dependency_overrides[get_task_repository] = lambda: mock_task_repo
    app.dependency_overrides[get_torrent_repository] = lambda: mock_torrent_repo
    app.dependency_overrides[get_tracker_stats_repository] = lambda: (
        mock_tracker_stats_repo
    )
    app.dependency_overrides[get_hit_counter_service] = lambda: MagicMock(
        get_hits_bulk=lambda hs: {h: 0 for h in hs}
    )

    try:
        response = client.post(
            "/worker/tasks/claim", headers={"X-Worker-Key": "valid-key"}
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()
    assert len(data["trackers"]) == 30
    assert set(data["trackers"]) == {f"udp://tracker-{i}:80" for i in range(30)}


def test_worker_claim_task_expired_lease_and_cooldowns():
    mock_worker_key_repo = MagicMock()
    mock_task_repo = MagicMock()
    mock_torrent_repo = MagicMock()

    mock_worker_key_repo.find_by_key_hash.return_value = WorkerKey(
        _id="hash1", key_hash="hash1"
    )
    past = datetime.now(UTC) - timedelta(hours=2)
    recent = datetime.now(UTC)

    torrent = TorrentMetadata(
        info_hash="abc999",
    )
    mock_torrent_repo.find_by_info_hash.return_value = torrent
    mock_tracker_stats_repo = MagicMock()
    mock_tracker_stats_repo.find_by_info_hash.return_value = [
        TrackerStatDocument(
            info_hash="abc999", tracker_url="udp://tracker:1337", updated_at=recent
        )
    ]
    app.dependency_overrides[get_tracker_stats_repository] = lambda: (
        mock_tracker_stats_repo
    )

    task_expired = TaskDocument(
        _id="task-expired",
        info_hash="abc999",
        task_type="scrape_torrent",
        status="claimed",
        lease_expires_at=past,
    )
    task_fresh_stats = TaskDocument(
        _id="task-fresh-stats",
        info_hash="abc999",
        task_type="scrape_stats",
        status="pending",
        tracker_url="udp://tracker:1337",
    )
    mock_task_repo.find_claimable.return_value = ([task_expired, task_fresh_stats], {})

    def update_mock_expired(
        task_id: str,
        status: str,
        lease_expires_at: datetime | None = None,
        claimed_at: datetime | None = None,
        last_attempt_at: datetime | None = None,
        error_message: str | None = None,
    ) -> TaskDocument:
        task_expired.status = status
        if lease_expires_at:
            task_expired.lease_expires_at = lease_expires_at
        if claimed_at:
            task_expired.claimed_at = claimed_at
        if last_attempt_at:
            task_expired.last_attempt_at = last_attempt_at
        if error_message:
            task_expired.error_message = error_message
        return task_expired

    mock_task_repo.update_task_status.side_effect = update_mock_expired

    app.dependency_overrides[get_worker_key_repository] = lambda: mock_worker_key_repo
    app.dependency_overrides[get_task_repository] = lambda: mock_task_repo
    app.dependency_overrides[get_torrent_repository] = lambda: mock_torrent_repo
    app.dependency_overrides[get_hit_counter_service] = lambda: MagicMock(
        get_hits_bulk=lambda hs: {h: 0 for h in hs}
    )

    try:
        response = client.post(
            "/worker/tasks/claim", headers={"X-Worker-Key": "valid-key"}
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()
    assert data["task_id"] == "task-expired"


def test_worker_claim_task_does_not_delete_duplicates():
    mock_worker_key_repo = MagicMock()
    mock_task_repo = MagicMock()
    mock_torrent_repo = MagicMock()
    mock_tracker_stats_repo = MagicMock()

    mock_worker_key_repo.find_by_key_hash.return_value = WorkerKey(
        _id="hash1", key_hash="hash1"
    )
    pending = TaskDocument(
        _id="task-pending",
        info_hash=VALID_HASH,
        task_type="scrape_torrent",
        status="pending",
    )
    completed = TaskDocument(
        _id="task-completed",
        info_hash=VALID_HASH,
        task_type="scrape_torrent",
        status="completed",
        created_at=datetime.now(UTC) - timedelta(days=1),
    )
    duplicate_stats = TaskDocument(
        _id="task-stats-pending",
        info_hash=VALID_HASH,
        task_type="scrape_stats",
        tracker_url="udp://tracker.test:1337",
        status="pending",
    )
    mock_task_repo.find_claimable.return_value = ([pending, duplicate_stats], {})
    mock_task_repo.find_by_info_hash.return_value = [
        pending,
        completed,
        duplicate_stats,
    ]
    mock_torrent_repo.find_by_info_hash.return_value = TorrentMetadata(
        info_hash=VALID_HASH
    )
    mock_tracker_stats_repo.find_by_info_hash.return_value = [
        TrackerStatDocument(info_hash=VALID_HASH, tracker_url="udp://tracker.test:1337")
    ]

    claimable = {t.id: t for t in (pending, duplicate_stats)}

    def update_mock_task(
        task_id: str,
        status: str,
        lease_expires_at: datetime | None = None,
        claimed_at: datetime | None = None,
        last_attempt_at: datetime | None = None,
        error_message: str | None = None,
    ) -> TaskDocument:
        task = claimable[task_id]
        task.status = status
        task.lease_expires_at = lease_expires_at
        return task

    mock_task_repo.update_task_status.side_effect = update_mock_task

    app.dependency_overrides[get_worker_key_repository] = lambda: mock_worker_key_repo
    app.dependency_overrides[get_task_repository] = lambda: mock_task_repo
    app.dependency_overrides[get_torrent_repository] = lambda: mock_torrent_repo
    app.dependency_overrides[get_tracker_stats_repository] = lambda: (
        mock_tracker_stats_repo
    )
    app.dependency_overrides[get_hit_counter_service] = lambda: MagicMock(
        get_hits_bulk=lambda hs: {h: 0 for h in hs}
    )

    try:
        response = client.post(
            "/worker/tasks/claim", headers={"X-Worker-Key": "valid-key"}
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["task_id"] == "task-pending"
    assert mock_task_repo.update_task_status.call_count == 1
    mock_task_repo.delete.assert_not_called()
    assert pending.status == "claimed"


def test_worker_upload_torrent_full():
    mock_worker_key_repo = MagicMock()
    mock_task_repo = MagicMock()
    mock_torrent_repo = MagicMock()
    mock_storage_manager = MagicMock()

    mock_worker_key_repo.find_by_key_hash.return_value = WorkerKey(
        _id="hash1", key_hash="hash1"
    )
    mock_storage_manager.upload_torrent.return_value = (
        "ftp",
        {"file_path": f"{VALID_HASH}.torrent"},
        f"ftp://server/{VALID_HASH}.torrent",
    )
    mock_torrent_repo.find_by_info_hash.return_value = None
    mock_task_repo.find_by_info_hash.return_value = [
        TaskDocument(
            _id="task-abc",
            info_hash=VALID_HASH,
            task_type="scrape_torrent",
            status="pending",
        )
    ]

    app.dependency_overrides[get_worker_key_repository] = lambda: mock_worker_key_repo
    app.dependency_overrides[get_task_repository] = lambda: mock_task_repo
    app.dependency_overrides[get_torrent_repository] = lambda: mock_torrent_repo
    app.dependency_overrides[get_storage_manager] = lambda: mock_storage_manager

    try:
        response = client.post(
            "/worker/torrents",
            headers={"X-Worker-Key": "valid-key"},
            data={
                "info_hash": VALID_HASH,
                "name": "Test Torrent",
                "total_size": 2048,
                "storage_profile_key": "ftp",
                "storage_params": '{"custom": "val"}',
                "files": '[{"path": "file.txt", "length": 2048}]',
            },
            files={"torrent_file": ("test.torrent", b"d8:announce...")},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 201
    data = response.json()
    assert data["status"] == "success"
    assert data["info_hash"] == VALID_HASH


def test_upload_with_invalid_info_hash_returns_422():
    mock_worker_key_repo = MagicMock()
    mock_worker_key_repo.find_by_key_hash.return_value = WorkerKey(
        _id="hash1", key_hash="hash1"
    )
    app.dependency_overrides[get_worker_key_repository] = lambda: mock_worker_key_repo

    try:
        response = client.post(
            "/worker/torrents",
            headers={"X-Worker-Key": "valid-key"},
            data={
                "info_hash": "not-a-valid-info-hash",
                "name": "Broken",
                "total_size": 1,
            },
            files={"torrent_file": ("t.torrent", b"d8:announce...")},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422


def _upload_task_repo(tasks_store: list[TaskDocument]) -> MagicMock:
    mock_repo = MagicMock()

    def fake_find(info_hash: str) -> list[TaskDocument]:
        return list(tasks_store)

    def fake_save(doc: TaskDocument) -> TaskDocument:
        tasks_store.append(doc)
        return doc

    mock_repo.find_by_info_hash.side_effect = fake_find
    mock_repo.save.side_effect = fake_save
    return mock_repo


def _upload_overrides(mock_worker_key_repo: MagicMock, mock_task_repo: MagicMock):
    mock_storage = MagicMock()
    mock_storage.upload_torrent.return_value = (
        "ftp",
        {"file_path": f"{VALID_HASH}.torrent"},
        f"ftp://server/{VALID_HASH}.torrent",
    )
    mock_torrent_repo = MagicMock()
    mock_torrent_repo.find_by_info_hash.return_value = None
    app.dependency_overrides[get_worker_key_repository] = lambda: mock_worker_key_repo
    app.dependency_overrides[get_task_repository] = lambda: mock_task_repo
    app.dependency_overrides[get_torrent_repository] = lambda: mock_torrent_repo
    app.dependency_overrides[get_storage_manager] = lambda: mock_storage


def _post_upload(task_id: str | None = None):
    payload = {"info_hash": VALID_HASH, "name": "Test Torrent", "total_size": 2048}
    if task_id is not None and task_id != "":
        payload["task_id"] = task_id
    return client.post(
        "/worker/torrents",
        headers={"X-Worker-Key": "valid-key"},
        data=payload,
        files={"torrent_file": ("test.torrent", b"d8:announce...")},
    )


def test_upload_with_task_id_completes_claimed_task_and_every_other_scrape_torrent():
    in_flight = TaskDocument(
        _id="task-inflight",
        info_hash=VALID_HASH,
        task_type="scrape_torrent",
        status="claimed",
        claimed_at=datetime(2026, 12, 6, 12, 0, 0, tzinfo=UTC),
        lease_expires_at=datetime(2026, 12, 6, 12, 5, 0, tzinfo=UTC),
    )
    pending = TaskDocument(
        _id="task-pending",
        info_hash=VALID_HASH,
        task_type="scrape_torrent",
        status="pending",
    )
    failed = TaskDocument(
        _id="task-failed",
        info_hash=VALID_HASH,
        task_type="scrape_torrent",
        status="failed",
        error_message="boom",
    )
    tasks_store = [in_flight, pending, failed]
    mock_task_repo = _upload_task_repo(tasks_store)
    mock_worker_key_repo = MagicMock()
    mock_worker_key_repo.find_by_key_hash.return_value = WorkerKey(
        _id="hash1", key_hash="hash1"
    )
    _upload_overrides(mock_worker_key_repo, mock_task_repo)

    try:
        response = _post_upload(task_id="task-inflight")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 201
    assert response.json() == {
        "status": "success",
        "info_hash": VALID_HASH,
    }
    mock_task_repo.update_task_status.assert_not_called()
    assert tasks_store[0].status == "completed"
    assert tasks_store[1].status == "completed"
    assert tasks_store[2].status == "completed"


def test_upload_with_missing_task_id_still_completes_hash_tasks():
    pending = TaskDocument(
        _id="task-pending-2",
        info_hash=VALID_HASH,
        task_type="scrape_torrent",
        status="pending",
    )
    tasks_store = [pending]
    mock_task_repo = _upload_task_repo(tasks_store)
    mock_worker_key_repo = MagicMock()
    mock_worker_key_repo.find_by_key_hash.return_value = WorkerKey(
        _id="hash1", key_hash="hash1"
    )
    _upload_overrides(mock_worker_key_repo, mock_task_repo)

    try:
        response = _post_upload(task_id="task-consolidated-away")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 201
    mock_task_repo.update_task_status.assert_called_once_with(
        "task-consolidated-away", "completed"
    )
    assert tasks_store[0].status == "completed"


def test_upload_without_task_id_completes_every_scrape_torrent():
    claimed = TaskDocument(
        _id="task-a",
        info_hash=VALID_HASH,
        task_type="scrape_torrent",
        status="claimed",
    )
    failed = TaskDocument(
        _id="task-b",
        info_hash=VALID_HASH,
        task_type="scrape_torrent",
        status="failed",
    )
    tasks_store = [claimed, failed]
    mock_task_repo = _upload_task_repo(tasks_store)
    mock_worker_key_repo = MagicMock()
    mock_worker_key_repo.find_by_key_hash.return_value = WorkerKey(
        _id="hash1", key_hash="hash1"
    )
    _upload_overrides(mock_worker_key_repo, mock_task_repo)

    try:
        response = _post_upload()
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 201
    mock_task_repo.update_task_status.assert_not_called()
    assert tasks_store[0].status == "completed"
    assert tasks_store[1].status == "completed"


def test_upload_with_no_registered_task_creates_exactly_one_completed():
    tasks_store: list[TaskDocument] = []
    mock_task_repo = _upload_task_repo(tasks_store)
    mock_worker_key_repo = MagicMock()
    mock_worker_key_repo.find_by_key_hash.return_value = WorkerKey(
        _id="hash1", key_hash="hash1"
    )
    _upload_overrides(mock_worker_key_repo, mock_task_repo)

    try:
        first = _post_upload()
        second = _post_upload()
    finally:
        app.dependency_overrides.clear()

    assert first.status_code == 201
    assert second.status_code == 201
    created = [t for t in tasks_store if t.status == "completed"]
    assert len({t.id for t in created}) == 1


def test_worker_submit_tracker_stats_and_prune():
    mock_worker_key_repo = MagicMock()
    mock_task_repo = MagicMock()
    mock_torrent_repo = MagicMock()

    mock_worker_key_repo.find_by_key_hash.return_value = WorkerKey(
        _id="hash1", key_hash="hash1"
    )
    mock_task_repo.find_by_info_hash.return_value = [
        TaskDocument(
            _id="task-stats",
            info_hash=VALID_HASH,
            task_type="scrape_stats",
            tracker_url="udp://tracker.test:1337",
            status="claimed",
        )
    ]

    app.dependency_overrides[get_worker_key_repository] = lambda: mock_worker_key_repo
    app.dependency_overrides[get_task_repository] = lambda: mock_task_repo
    app.dependency_overrides[get_torrent_repository] = lambda: mock_torrent_repo
    mock_tracker_stats_repo = MagicMock()
    mock_tracker_stats_repo.increment_failure.return_value = TrackerStatDocument(
        _id="tr-1",
        info_hash=VALID_HASH,
        tracker_url="udp://tracker.test:1337",
        consecutive_failures=3,
    )
    app.dependency_overrides[get_tracker_stats_repository] = lambda: (
        mock_tracker_stats_repo
    )

    try:
        # Submit failure (3rd consecutive failure -> should prune)
        response = client.post(
            f"/worker/torrents/{VALID_HASH}/stats",
            headers={"X-Worker-Key": "valid-key"},
            json={"tracker_url": "udp://tracker.test:1337", "success": False},
        )
        assert response.status_code == 200
        mock_tracker_stats_repo.delete.assert_called_once()

        # Submit success for new tracker
        response2 = client.post(
            f"/worker/torrents/{VALID_HASH}/stats",
            headers={"X-Worker-Key": "valid-key"},
            json={
                "tracker_url": "udp://tracker.new:1337",
                "success": True,
                "seeds": 10,
                "peers": 5,
            },
        )
        assert response2.status_code == 200

        # Submit success for existing tracker
        response3 = client.post(
            f"/worker/torrents/{VALID_HASH}/stats",
            headers={"X-Worker-Key": "valid-key"},
            json={
                "tracker_url": "udp://tracker.new:1337",
                "success": True,
                "seeds": 15,
                "peers": 8,
            },
        )
        assert response3.status_code == 200

        # Submit failure for new tracker
        response4 = client.post(
            f"/worker/torrents/{VALID_HASH}/stats",
            headers={"X-Worker-Key": "valid-key"},
            json={"tracker_url": "udp://tracker.fail:1337", "success": False},
        )
        assert response4.status_code == 200
    finally:
        app.dependency_overrides.clear()


def test_worker_task_fail_success():
    mock_worker_key_repo = MagicMock()
    mock_task_repo = MagicMock()
    mock_worker_key_repo.find_by_key_hash.return_value = WorkerKey(
        _id="hash1", key_hash="hash1"
    )
    task = TaskDocument(
        _id="task-fail-1",
        info_hash=VALID_HASH,
        task_type="scrape_torrent",
        status="claimed",
    )
    mock_task_repo.get.return_value = task

    def update_mock_fail(
        task_id: str,
        status: str,
        lease_expires_at: datetime | None = None,
        claimed_at: datetime | None = None,
        last_attempt_at: datetime | None = None,
        error_message: str | None = None,
    ) -> TaskDocument:
        task.status = status
        if lease_expires_at:
            task.lease_expires_at = lease_expires_at
        if claimed_at:
            task.claimed_at = claimed_at
        if last_attempt_at:
            task.last_attempt_at = last_attempt_at
        if error_message:
            task.error_message = error_message
        return task

    mock_task_repo.update_task_status.side_effect = update_mock_fail

    app.dependency_overrides[get_worker_key_repository] = lambda: mock_worker_key_repo
    app.dependency_overrides[get_task_repository] = lambda: mock_task_repo

    try:
        response = client.post(
            "/worker/tasks/task-fail-1/fail",
            headers={"X-Worker-Key": "valid-key"},
            json={"error_message": "not implemented"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["info_hash"] == VALID_HASH
    assert task.status == "failed"
    assert task.error_message == "not implemented"


def test_worker_task_fail_not_found():
    mock_worker_key_repo = MagicMock()
    mock_task_repo = MagicMock()
    mock_worker_key_repo.find_by_key_hash.return_value = WorkerKey(
        _id="hash1", key_hash="hash1"
    )
    mock_task_repo.get.return_value = None

    app.dependency_overrides[get_worker_key_repository] = lambda: mock_worker_key_repo
    app.dependency_overrides[get_task_repository] = lambda: mock_task_repo

    try:
        response = client.post(
            "/worker/tasks/nonexistent/fail",
            headers={"X-Worker-Key": "valid-key"},
            json={"error_message": "not implemented"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404


def test_upload_torrent_marks_scrape_task_completed():
    mock_worker_key_repo = MagicMock()
    mock_task_repo = MagicMock()
    mock_torrent_repo = MagicMock()
    mock_storage_manager = MagicMock()

    mock_worker_key_repo.find_by_key_hash.return_value = WorkerKey(
        _id="hash1", key_hash="hash1"
    )
    task1 = TaskDocument(
        _id="task-1",
        info_hash=VALID_HASH,
        task_type="scrape_torrent",
        status="claimed",
    )
    task2 = TaskDocument(
        _id="task-2",
        info_hash=VALID_HASH,
        task_type="scrape_torrent",
        status="pending",
    )
    mock_task_repo.find_by_info_hash.return_value = [task1, task2]
    mock_torrent_repo.find_by_info_hash.return_value = TorrentMetadata(
        info_hash=VALID_HASH
    )
    mock_storage_manager.upload_torrent.return_value = (
        "default",
        {"target_path": "foo"},
        "url",
    )

    app.dependency_overrides[get_worker_key_repository] = lambda: mock_worker_key_repo
    app.dependency_overrides[get_task_repository] = lambda: mock_task_repo
    app.dependency_overrides[get_torrent_repository] = lambda: mock_torrent_repo
    app.dependency_overrides[get_storage_manager] = lambda: mock_storage_manager

    try:
        response = client.post(
            "/worker/torrents",
            headers={"X-Worker-Key": "valid-key"},
            data={
                "info_hash": VALID_HASH,
                "name": "Test Torrent",
                "total_size": 2048,
            },
            files={"torrent_file": ("test.torrent", b"d8:announce...")},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 201
    assert task1.status == "completed"
    assert task2.status == "completed"
    assert task1.updated_at is not None
    assert task2.updated_at is not None
    mock_task_repo.delete.assert_not_called()


def _claim_with_candidates(candidates: list[TaskDocument], hits: dict[str, int]) -> str:
    mock_worker_key_repo = MagicMock()
    mock_task_repo = MagicMock()
    mock_tracker_stats_repo = MagicMock()

    mock_worker_key_repo.find_by_key_hash.return_value = WorkerKey(
        _id="hash1", key_hash="hash1"
    )
    by_id = {candidate.id: candidate for candidate in candidates}
    mock_task_repo.find_claimable.return_value = (candidates, {})
    mock_task_repo.update_task_status.side_effect = lambda **kwargs: by_id[
        kwargs["task_id"]
    ]
    mock_tracker_stats_repo.find_by_info_hash.return_value = []

    app.dependency_overrides[get_worker_key_repository] = lambda: mock_worker_key_repo
    app.dependency_overrides[get_task_repository] = lambda: mock_task_repo
    app.dependency_overrides[get_tracker_stats_repository] = lambda: (
        mock_tracker_stats_repo
    )
    app.dependency_overrides[get_hit_counter_service] = lambda: MagicMock(
        get_hits_bulk=lambda hs: {h: hits.get(h, 0) for h in hs}
    )

    try:
        response = client.post(
            "/worker/tasks/claim", headers={"X-Worker-Key": "valid-key"}
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    task_id: str = response.json()["task_id"]
    return task_id


def test_claim_prioritizes_highest_hits_over_task_type():
    older = datetime.now(UTC) - timedelta(days=2)
    newest = datetime.now(UTC)
    stats_high_hits = TaskDocument(
        _id="task-stats",
        info_hash="hash-high",
        task_type="scrape_stats",
        status="pending",
        tracker_url="udp://tracker.test:1337",
        created_at=newest,
    )
    torrent_no_hits = TaskDocument(
        _id="task-torrent",
        info_hash="hash-low",
        task_type="scrape_torrent",
        status="pending",
        created_at=older,
    )

    claimed = _claim_with_candidates(
        [torrent_no_hits, stats_high_hits],
        hits={"hash-high": 10, "hash-low": 0},
    )

    assert claimed == "task-stats"


def test_claim_uses_oldest_task_as_tie_breaker_with_equal_hits():
    old_stats = TaskDocument(
        _id="task-old-stats",
        info_hash="hash-equal",
        task_type="scrape_stats",
        status="pending",
        tracker_url="udp://tracker.test:1337",
        created_at=datetime.now(UTC) - timedelta(days=3),
    )
    new_torrent = TaskDocument(
        _id="task-new-torrent",
        info_hash="hash-equal",
        task_type="scrape_torrent",
        status="pending",
        created_at=datetime.now(UTC),
    )

    claimed = _claim_with_candidates(
        [new_torrent, old_stats],
        hits={"hash-equal": 5},
    )

    assert claimed == "task-old-stats"


def _claim_controller(task_repo, hits=None):
    hit_counter = MagicMock()
    hit_counter.get_hits_bulk.side_effect = lambda hashes: {
        info_hash: (hits or {}).get(info_hash, 0) for info_hash in hashes
    }
    return TaskClaimController(
        task_repository=task_repo,
        torrent_repository=MagicMock(),
        tracker_stats_repository=MagicMock(find_by_info_hash=lambda _: []),
        hit_counter=hit_counter,
    )


def _cooled_stats_task(task_id="task-cooled"):
    return TaskDocument(
        _id=task_id,
        info_hash="hash-cooled",
        task_type="scrape_stats",
        status="pending",
        tracker_url="udp://tracker.test:1337",
        tracker_updated_at=datetime.now(UTC),
    )


def test_claim_reads_the_next_page_when_the_page_holds_no_eligible_task():
    eligible = TaskDocument(
        _id="task-eligible",
        info_hash="hash-eligible",
        status="pending",
        created_at=datetime.now(UTC) - timedelta(days=1),
    )
    cursor = {"pending": ["pending", "", "2026-01-01T00:00:00Z"]}
    task_repo = MagicMock()
    task_repo.find_claimable.side_effect = [
        ([_cooled_stats_task()], cursor),
        ([eligible], {}),
    ]
    task_repo.update_task_status.side_effect = lambda **kwargs: eligible

    response = _claim_controller(task_repo).claim_task()

    assert response is not None
    assert response.task_id == "task-eligible"
    assert task_repo.find_claimable.call_count == 2
    assert task_repo.find_claimable.call_args_list[0].kwargs["cursors"] is None
    assert task_repo.find_claimable.call_args_list[1].kwargs["cursors"] == cursor


def test_claim_stops_paging_at_the_first_page_holding_an_eligible_task():
    eligible = TaskDocument(_id="task-eligible", info_hash="hash", status="pending")
    task_repo = MagicMock()
    task_repo.find_claimable.return_value = (
        [eligible],
        {"pending": ["pending", "", "k"]},
    )
    task_repo.update_task_status.side_effect = lambda **kwargs: eligible

    response = _claim_controller(task_repo).claim_task()

    assert response is not None
    assert response.task_id == "task-eligible"
    assert task_repo.find_claimable.call_count == 1


def test_claim_pages_without_budget_until_the_ranges_end():
    task_repo = MagicMock()
    cooled = _cooled_stats_task()
    task_repo.find_claimable.side_effect = [
        ([cooled], {"pending": ["pending", "", "a"]}),
        ([cooled], {"pending": ["pending", "", "b"]}),
        ([cooled], {}),
    ]

    assert _claim_controller(task_repo).claim_task() is None
    assert task_repo.find_claimable.call_count == 3
    task_repo.update_task_status.assert_not_called()


def test_claim_answers_204_when_the_page_budget_is_reached():
    task_repo = MagicMock()
    cooled = _cooled_stats_task()
    task_repo.find_claimable.return_value = (
        [cooled],
        {"pending": ["pending", "", "a"]},
    )

    with patch.object(task_settings, "tasks_claim_max_pages", 2):
        assert _claim_controller(task_repo).claim_task() is None

    assert task_repo.find_claimable.call_count == 2


def test_claim_orders_the_page_by_hits_with_a_single_bulk_lookup():
    no_hits = TaskDocument(
        _id="task-old",
        info_hash="hash-cold",
        status="pending",
        created_at=datetime.now(UTC) - timedelta(days=2),
    )
    hot = TaskDocument(_id="task-hot", info_hash="hash-hot", status="pending")
    task_repo = MagicMock()
    task_repo.find_claimable.return_value = ([no_hits, hot], {})
    task_repo.update_task_status.side_effect = lambda **kwargs: hot

    controller = _claim_controller(task_repo, hits={"hash-hot": 10})
    response = controller.claim_task()

    assert response is not None
    assert response.task_id == "task-hot"
    controller.hit_counter.get_hits_bulk.assert_called_once_with(
        ["hash-cold", "hash-hot"]
    )


def test_claim_breaks_a_hit_tie_by_created_at_then_id():
    same_instant = datetime.now(UTC)
    first = TaskDocument(
        _id="task-b", info_hash="hash", status="pending", created_at=same_instant
    )
    second = TaskDocument(
        _id="task-a", info_hash="hash", status="pending", created_at=same_instant
    )
    task_repo = MagicMock()
    task_repo.find_claimable.return_value = ([first, second], {})
    task_repo.update_task_status.side_effect = lambda **kwargs: second

    response = _claim_controller(task_repo).claim_task()

    assert response is not None
    assert task_repo.update_task_status.call_args.kwargs["task_id"] == "task-a"


def test_eligibility_gate_keeps_the_failure_and_stats_cooldowns():
    controller = _claim_controller(MagicMock())
    now = datetime.now(UTC)

    failed_recent = TaskDocument(
        _id="task-failed-recent",
        info_hash="hash",
        status="failed",
        last_attempt_at=now - timedelta(minutes=1),
    )
    failed_expired = TaskDocument(
        _id="task-failed-expired",
        info_hash="hash",
        status="failed",
        last_attempt_at=now - timedelta(hours=2),
    )
    cooled_stats = _cooled_stats_task()
    stale_stats = cooled_stats.model_copy(
        update={"tracker_updated_at": now - timedelta(hours=2)}
    )

    assert controller._is_eligible(failed_recent, now) is False
    assert controller._is_eligible(failed_expired, now) is True
    assert controller._is_eligible(cooled_stats, now) is False
    assert controller._is_eligible(stale_stats, now) is True
