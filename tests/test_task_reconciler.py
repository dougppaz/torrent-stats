from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

from torrent_stats.db.models import TaskDocument, TorrentMetadata, TrackerStatDocument
from torrent_stats.services.task_reconciler import TaskReconcilerService
from torrent_stats.settings import worker_settings

HASH = "abcdef1234567890abcdef1234567890abcdef12"
TRACKER = "udp://tracker:1337"


def _build_service(
    tasks: list[TaskDocument] | None = None,
    trackers: list[TrackerStatDocument] | None = None,
    torrent_exists: bool = True,
) -> tuple[TaskReconcilerService, MagicMock]:
    task_repo = MagicMock()
    torrent_repo = MagicMock()
    tracker_repo = MagicMock()

    torrent_repo.find_by_info_hash.return_value = (
        TorrentMetadata(info_hash=HASH) if torrent_exists else None
    )
    task_repo.find_by_info_hash.return_value = tasks or []
    tracker_repo.find_by_info_hash.return_value = trackers or []

    return TaskReconcilerService(task_repo, torrent_repo, tracker_repo), task_repo


def _saved_tasks(task_repo: MagicMock) -> list[TaskDocument]:
    return [call.args[0] for call in task_repo.save.call_args_list]


def test_reconcile_creates_missing_tasks():
    tracker = TrackerStatDocument(info_hash=HASH, tracker_url=TRACKER)
    service, task_repo = _build_service(trackers=[tracker])

    service.reconcile(HASH)

    saved = _saved_tasks(task_repo)
    assert len(saved) == 2

    torrent_task = next(t for t in saved if t.task_type == "scrape_torrent")
    assert torrent_task.info_hash == HASH
    assert torrent_task.status == "pending"

    stats_task = next(t for t in saved if t.task_type == "scrape_stats")
    assert stats_task.info_hash == HASH
    assert stats_task.status == "pending"
    assert stats_task.tracker_url == TRACKER


def test_reconcile_torrent_not_found():
    service, task_repo = _build_service(torrent_exists=False)

    service.reconcile(HASH)

    task_repo.save.assert_not_called()


def test_reconcile_creates_only_missing_scrape_stats_task():
    existing_torrent_task = TaskDocument(
        info_hash=HASH, task_type="scrape_torrent", status="pending"
    )
    tracker = TrackerStatDocument(info_hash=HASH, tracker_url=TRACKER)
    service, task_repo = _build_service(
        tasks=[existing_torrent_task], trackers=[tracker]
    )

    service.reconcile(HASH)

    saved = _saved_tasks(task_repo)
    assert len(saved) == 1
    assert saved[0].task_type == "scrape_stats"
    assert saved[0].tracker_url == TRACKER


def test_reconcile_does_not_duplicate_active_or_completed_tasks():
    completed_torrent = TaskDocument(
        info_hash=HASH, task_type="scrape_torrent", status="completed"
    )
    completed_stats = TaskDocument(
        info_hash=HASH,
        task_type="scrape_stats",
        status="completed",
        tracker_url=TRACKER,
    )
    tracker = TrackerStatDocument(info_hash=HASH, tracker_url=TRACKER)
    service, task_repo = _build_service(
        tasks=[completed_torrent, completed_stats], trackers=[tracker]
    )

    service.reconcile(HASH)

    task_repo.save.assert_not_called()


def test_reconcile_resets_failed_scrape_torrent_after_cooldown():
    cooldown = worker_settings.worker_scrape_torrent_failure_cooldown_seconds
    failed = TaskDocument(
        _id="task-failed",
        info_hash=HASH,
        task_type="scrape_torrent",
        status="failed",
        error_message="boom",
        last_attempt_at=datetime.now(UTC) - timedelta(seconds=cooldown + 60),
    )
    service, task_repo = _build_service(tasks=[failed])

    service.reconcile(HASH)

    saved = _saved_tasks(task_repo)
    assert len(saved) == 1
    assert saved[0].id == "task-failed"
    assert saved[0].status == "pending"
    assert saved[0].error_message is None
    assert saved[0].updated_at is not None


def test_reconcile_keeps_failed_scrape_torrent_within_cooldown():
    cooldown = worker_settings.worker_scrape_torrent_failure_cooldown_seconds
    failed = TaskDocument(
        info_hash=HASH,
        task_type="scrape_torrent",
        status="failed",
        last_attempt_at=datetime.now(UTC) - timedelta(seconds=cooldown - 60),
    )
    service, task_repo = _build_service(tasks=[failed])

    service.reconcile(HASH)

    task_repo.save.assert_not_called()


def test_reconcile_keeps_failed_scrape_torrent_without_attempt_timestamp():
    failed = TaskDocument(
        info_hash=HASH,
        task_type="scrape_torrent",
        status="failed",
        last_attempt_at=None,
    )
    service, task_repo = _build_service(tasks=[failed])

    service.reconcile(HASH)

    task_repo.save.assert_not_called()


def test_reconcile_resets_latest_failed_scrape_torrent():
    cooldown = worker_settings.worker_scrape_torrent_failure_cooldown_seconds
    expired = datetime.now(UTC) - timedelta(seconds=cooldown + 60)
    older = TaskDocument(
        _id="task-older",
        info_hash=HASH,
        task_type="scrape_torrent",
        status="failed",
        created_at=expired - timedelta(days=1),
        last_attempt_at=expired,
    )
    newer = TaskDocument(
        _id="task-newer",
        info_hash=HASH,
        task_type="scrape_torrent",
        status="failed",
        created_at=datetime.now(UTC),
        last_attempt_at=expired,
    )
    service, task_repo = _build_service(tasks=[older, newer])

    service.reconcile(HASH)

    saved = _saved_tasks(task_repo)
    assert len(saved) == 1
    assert saved[0].id == "task-newer"


def test_reconcile_resets_failed_scrape_stats_after_cooldown():
    cooldown = worker_settings.worker_scrape_stats_failure_cooldown_seconds
    failed = TaskDocument(
        _id="task-stats",
        info_hash=HASH,
        task_type="scrape_stats",
        status="failed",
        tracker_url=TRACKER,
        last_attempt_at=datetime.now(UTC) - timedelta(seconds=cooldown + 60),
    )
    completed_torrent = TaskDocument(
        info_hash=HASH, task_type="scrape_torrent", status="completed"
    )
    tracker = TrackerStatDocument(info_hash=HASH, tracker_url=TRACKER)
    service, task_repo = _build_service(
        tasks=[completed_torrent, failed], trackers=[tracker]
    )

    service.reconcile(HASH)

    saved = _saved_tasks(task_repo)
    assert len(saved) == 1
    assert saved[0].id == "task-stats"
    assert saved[0].status == "pending"


def test_reconcile_keeps_failed_scrape_stats_within_cooldown():
    cooldown = worker_settings.worker_scrape_stats_failure_cooldown_seconds
    failed = TaskDocument(
        info_hash=HASH,
        task_type="scrape_stats",
        status="failed",
        tracker_url=TRACKER,
        last_attempt_at=datetime.now(UTC) - timedelta(seconds=cooldown - 60),
    )
    completed_torrent = TaskDocument(
        info_hash=HASH, task_type="scrape_torrent", status="completed"
    )
    tracker = TrackerStatDocument(info_hash=HASH, tracker_url=TRACKER)
    service, task_repo = _build_service(
        tasks=[completed_torrent, failed], trackers=[tracker]
    )

    service.reconcile(HASH)

    task_repo.save.assert_not_called()
