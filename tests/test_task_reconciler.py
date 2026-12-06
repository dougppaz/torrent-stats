from __future__ import annotations

import logging
import random
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest
from torrent_stats.db.models import TaskDocument, TorrentMetadata, TrackerStatDocument
from torrent_stats.services.task_reconciler import TaskReconcilerService
from torrent_stats.settings import task_settings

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
    assert torrent_task.id != ""
    task_repo.delete.assert_not_called()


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


def _deleted_ids(task_repo: MagicMock) -> list[str]:
    return [call.args[0] for call in task_repo.delete.call_args_list]


def test_reconcile_does_not_delete_when_task_is_missing():
    service, task_repo = _build_service()

    service.reconcile(HASH)

    saved = _saved_tasks(task_repo)
    assert len(saved) == 1
    assert saved[0].task_type == "scrape_torrent"
    assert saved[0].status == "pending"
    task_repo.delete.assert_not_called()


def test_reconcile_deletes_and_recreates_failed_scrape_torrent_after_cooldown():
    cooldown = task_settings.tasks_scrape_torrent_failure_cooldown_seconds
    failed = TaskDocument(
        _id="task-failed",
        info_hash=HASH,
        task_type="scrape_torrent",
        status="failed",
        error_message="boom",
        last_attempt_at=datetime.now(UTC) - timedelta(seconds=cooldown + 1),
    )
    service, task_repo = _build_service(tasks=[failed])

    service.reconcile(HASH)

    assert _deleted_ids(task_repo) == ["task-failed"]
    saved = _saved_tasks(task_repo)
    assert len(saved) == 1
    assert saved[0].id != "task-failed"
    assert saved[0].info_hash == HASH
    assert saved[0].task_type == "scrape_torrent"
    assert saved[0].status == "pending"
    assert saved[0].error_message is None


def test_reconcile_keeps_failed_scrape_torrent_within_cooldown():
    cooldown = task_settings.tasks_scrape_torrent_failure_cooldown_seconds
    failed = TaskDocument(
        info_hash=HASH,
        task_type="scrape_torrent",
        status="failed",
        last_attempt_at=datetime.now(UTC) - timedelta(seconds=cooldown - 1),
    )
    service, task_repo = _build_service(tasks=[failed])

    service.reconcile(HASH)

    task_repo.save.assert_not_called()
    task_repo.delete.assert_not_called()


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
    task_repo.delete.assert_not_called()


def test_reconcile_deletes_every_expired_failed_scrape_torrent():
    cooldown = task_settings.tasks_scrape_torrent_failure_cooldown_seconds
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

    assert sorted(_deleted_ids(task_repo)) == ["task-newer", "task-older"]
    saved = _saved_tasks(task_repo)
    assert len(saved) == 1
    assert saved[0].id not in ("task-newer", "task-older")
    assert saved[0].status == "pending"


def test_reconcile_deletes_and_recreates_claimed_scrape_torrent_after_lease_expiry():
    claimed = TaskDocument(
        _id="task-claimed",
        info_hash=HASH,
        task_type="scrape_torrent",
        status="claimed",
        claimed_at=datetime.now(UTC) - timedelta(seconds=310),
        lease_expires_at=datetime.now(UTC) - timedelta(seconds=10),
    )
    service, task_repo = _build_service(tasks=[claimed])

    service.reconcile(HASH)

    assert _deleted_ids(task_repo) == ["task-claimed"]
    saved = _saved_tasks(task_repo)
    assert len(saved) == 1
    assert saved[0].id != "task-claimed"
    assert saved[0].info_hash == HASH
    assert saved[0].task_type == "scrape_torrent"
    assert saved[0].status == "pending"


def test_reconcile_keeps_claimed_scrape_torrent_within_lease():
    claimed = TaskDocument(
        _id="task-claimed",
        info_hash=HASH,
        task_type="scrape_torrent",
        status="claimed",
        claimed_at=datetime.now(UTC) - timedelta(seconds=240),
        lease_expires_at=datetime.now(UTC) + timedelta(seconds=60),
    )
    service, task_repo = _build_service(tasks=[claimed])

    service.reconcile(HASH)

    task_repo.save.assert_not_called()
    task_repo.delete.assert_not_called()


def test_reconcile_deletes_claimed_scrape_torrent_past_claimed_at_lease():
    lease = task_settings.tasks_lease_seconds
    claimed = TaskDocument(
        _id="task-claimed",
        info_hash=HASH,
        task_type="scrape_torrent",
        status="claimed",
        claimed_at=datetime.now(UTC) - timedelta(seconds=lease + 1),
    )
    service, task_repo = _build_service(tasks=[claimed])

    service.reconcile(HASH)

    assert _deleted_ids(task_repo) == ["task-claimed"]
    saved = _saved_tasks(task_repo)
    assert len(saved) == 1
    assert saved[0].status == "pending"


def test_reconcile_keeps_claimed_scrape_torrent_without_lease_timestamps():
    claimed = TaskDocument(
        info_hash=HASH,
        task_type="scrape_torrent",
        status="claimed",
        claimed_at=None,
        lease_expires_at=None,
    )
    service, task_repo = _build_service(tasks=[claimed])

    service.reconcile(HASH)

    task_repo.save.assert_not_called()
    task_repo.delete.assert_not_called()


def test_reconcile_preserves_pending_and_scraping_scrape_torrent():
    """AD-005 r2: > 1 non-completed scrape_torrent tasks -> keep the newest."""
    pending = TaskDocument(
        _id="task-pending",
        info_hash=HASH,
        task_type="scrape_torrent",
        status="pending",
        created_at=datetime.now(UTC) - timedelta(seconds=60),
    )
    scraping = TaskDocument(
        _id="task-scraping",
        info_hash=HASH,
        task_type="scrape_torrent",
        status="scraping",
        lease_expires_at=datetime.now(UTC) + timedelta(seconds=60),
        created_at=datetime.now(UTC) - timedelta(seconds=30),
    )
    service, task_repo = _build_service(tasks=[pending, scraping])

    service.reconcile(HASH)

    # r2 keeps the newest (task-scraping, created_at -30s) and deletes the
    # older (task-pending, created_at -60s)
    task_repo.delete.assert_called_once_with("task-pending")
    task_repo.save.assert_not_called()


def test_reconcile_preserves_completed_scrape_torrent():
    completed_torrent = TaskDocument(
        _id="task-done",
        info_hash=HASH,
        task_type="scrape_torrent",
        status="completed",
        last_attempt_at=datetime.now(UTC) - timedelta(days=30),
    )
    service, task_repo = _build_service(tasks=[completed_torrent])

    service.reconcile(HASH)

    task_repo.save.assert_not_called()
    task_repo.delete.assert_not_called()


def test_reconcile_preserves_completed_scrape_torrent_beside_stats():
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
    task_repo.delete.assert_not_called()


def test_reconcile_deletes_and_recreates_failed_scrape_stats_after_cooldown():
    cooldown = task_settings.tasks_scrape_stats_failure_cooldown_seconds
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

    assert _deleted_ids(task_repo) == ["task-stats"]
    saved = _saved_tasks(task_repo)
    assert len(saved) == 1
    assert saved[0].id != "task-stats"
    assert saved[0].status == "pending"
    assert saved[0].task_type == "scrape_stats"
    assert saved[0].tracker_url == TRACKER


def test_reconcile_prunes_older_duplicate_scrape_stats_tasks():
    now = datetime.now(UTC)
    older = TaskDocument(
        _id="task-stats-old",
        info_hash=HASH,
        task_type="scrape_stats",
        status="pending",
        tracker_url=TRACKER,
        created_at=now - timedelta(hours=2),
    )
    newer = TaskDocument(
        _id="task-stats-new",
        info_hash=HASH,
        task_type="scrape_stats",
        status="pending",
        tracker_url=TRACKER,
        created_at=now - timedelta(hours=1),
    )
    completed_torrent = TaskDocument(
        info_hash=HASH, task_type="scrape_torrent", status="completed"
    )
    tracker = TrackerStatDocument(info_hash=HASH, tracker_url=TRACKER)
    service, task_repo = _build_service(
        tasks=[completed_torrent, older, newer], trackers=[tracker]
    )

    service.reconcile(HASH)

    assert _deleted_ids(task_repo) == ["task-stats-old"]
    task_repo.save.assert_not_called()


def test_reconcile_keeps_failed_scrape_stats_within_cooldown():
    cooldown = task_settings.tasks_scrape_stats_failure_cooldown_seconds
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


class _InMemoryTaskRepository:
    """Stateful stand-in so a second pass sees the tasks the first one created."""

    def __init__(self, tasks: list[TaskDocument] | None = None) -> None:
        self.tasks = list(tasks or [])

    def find_by_info_hash(self, info_hash: str) -> list[TaskDocument]:
        return list(self.tasks)

    def save(self, task: TaskDocument) -> TaskDocument:
        self.tasks.append(task)
        return task

    def delete(self, task_id: str) -> bool:
        self.tasks = [t for t in self.tasks if t.id != task_id]
        return True


def _log_messages(caplog, level: int) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == level]


def test_reconcile_logs_summary_info_with_counters(caplog):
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
    service, _ = _build_service(
        tasks=[completed_torrent, completed_stats], trackers=[tracker]
    )

    with caplog.at_level(logging.INFO, logger="torrent_stats.worker"):
        service.reconcile(HASH)

    info_messages = _log_messages(caplog, logging.INFO)
    assert len(info_messages) == 1
    summary = info_messages[0]
    assert f"info_hash={HASH}" in summary
    assert "created=0" in summary
    assert "deleted=0" in summary
    assert "kept=2" in summary


def test_reconcile_logs_created_count_for_fresh_hash_with_tracker(caplog):
    tracker = TrackerStatDocument(info_hash=HASH, tracker_url=TRACKER)
    service, _ = _build_service(trackers=[tracker])

    with caplog.at_level(logging.INFO, logger="torrent_stats.worker"):
        service.reconcile(HASH)

    summary = _log_messages(caplog, logging.INFO)[0]
    assert "created=2 deleted=0 kept=0" in summary


def test_reconcile_logs_created_count_without_trackers(caplog):
    service, _ = _build_service()

    with caplog.at_level(logging.INFO, logger="torrent_stats.worker"):
        service.reconcile(HASH)

    summary = _log_messages(caplog, logging.INFO)[0]
    assert "created=1 deleted=0 kept=0" in summary


def test_reconcile_logs_kept_count_for_completed_tasks(caplog):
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
    service, _ = _build_service(
        tasks=[completed_torrent, completed_stats], trackers=[tracker]
    )

    with caplog.at_level(logging.INFO, logger="torrent_stats.worker"):
        service.reconcile(HASH)

    summary = _log_messages(caplog, logging.INFO)[0]
    assert "created=0 deleted=0 kept=2" in summary


def test_reconcile_logs_skipped_outcome_when_torrent_missing(caplog):
    service, task_repo = _build_service(torrent_exists=False)

    with caplog.at_level(logging.INFO, logger="torrent_stats.worker"):
        service.reconcile(HASH)

    info_messages = _log_messages(caplog, logging.INFO)
    assert len(info_messages) == 1
    assert "outcome=skipped created=0 deleted=0 kept=0" in info_messages[0]
    task_repo.save.assert_not_called()


def test_reconcile_logs_one_info_record_per_call(caplog):
    task_repo = _InMemoryTaskRepository()
    torrent_repo = MagicMock()
    torrent_repo.find_by_info_hash.return_value = TorrentMetadata(info_hash=HASH)
    tracker_repo = MagicMock()
    tracker_repo.find_by_info_hash.return_value = [
        TrackerStatDocument(info_hash=HASH, tracker_url=TRACKER)
    ]
    service = TaskReconcilerService(task_repo, torrent_repo, tracker_repo)  # type: ignore[arg-type]

    with caplog.at_level(logging.INFO, logger="torrent_stats.worker"):
        service.reconcile(HASH)
        service.reconcile(HASH)

    info_messages = _log_messages(caplog, logging.INFO)
    assert len(info_messages) == 2
    assert "created=2 deleted=0 kept=0" in info_messages[0]
    assert "created=0 deleted=0 kept=2" in info_messages[1]


def test_reconcile_logs_missing_task_creation_at_debug(caplog):
    tracker = TrackerStatDocument(info_hash=HASH, tracker_url=TRACKER)
    service, _ = _build_service(trackers=[tracker])

    with caplog.at_level(logging.DEBUG, logger="torrent_stats.worker"):
        service.reconcile(HASH)

    created = [
        m for m in _log_messages(caplog, logging.DEBUG) if m.startswith("Created task")
    ]
    assert len(created) == 2
    torrent_task = next(m for m in created if "task_type=scrape_torrent" in m)
    stats_task = next(m for m in created if "task_type=scrape_stats" in m)
    assert f"info_hash={HASH}" in torrent_task
    assert "reason=missing" in torrent_task
    assert "tracker_url" not in torrent_task
    assert f"info_hash={HASH}" in stats_task
    assert f"tracker_url={TRACKER}" in stats_task
    assert "reason=missing" in stats_task


def test_reconcile_logs_expired_task_creation_at_debug(caplog):
    cooldown = task_settings.tasks_scrape_torrent_failure_cooldown_seconds
    failed = TaskDocument(
        _id="task-failed",
        info_hash=HASH,
        task_type="scrape_torrent",
        status="failed",
        last_attempt_at=datetime.now(UTC) - timedelta(seconds=cooldown + 1),
    )
    service, _ = _build_service(tasks=[failed])

    with caplog.at_level(logging.DEBUG, logger="torrent_stats.worker"):
        service.reconcile(HASH)

    created = [
        m for m in _log_messages(caplog, logging.DEBUG) if m.startswith("Created task")
    ]
    assert len(created) == 1
    assert "task_type=scrape_torrent" in created[0]
    assert f"info_hash={HASH}" in created[0]
    assert "reason=expired" in created[0]


def test_reconcile_logs_expired_stats_creation_at_debug(caplog):
    cooldown = task_settings.tasks_scrape_stats_failure_cooldown_seconds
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
    service, _ = _build_service(tasks=[completed_torrent, failed], trackers=[tracker])

    with caplog.at_level(logging.DEBUG, logger="torrent_stats.worker"):
        service.reconcile(HASH)

    created = [
        m for m in _log_messages(caplog, logging.DEBUG) if m.startswith("Created task")
    ]
    assert len(created) == 1
    assert "task_type=scrape_stats" in created[0]
    assert f"info_hash={HASH}" in created[0]
    assert f"tracker_url={TRACKER}" in created[0]
    assert "reason=expired" in created[0]


def test_reconcile_logs_expired_deletion_at_debug(caplog):
    cooldown = task_settings.tasks_scrape_stats_failure_cooldown_seconds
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
    service, _ = _build_service(tasks=[completed_torrent, failed], trackers=[tracker])

    with caplog.at_level(logging.DEBUG, logger="torrent_stats.worker"):
        service.reconcile(HASH)

    deleted = [
        m for m in _log_messages(caplog, logging.DEBUG) if m.startswith("Deleted task")
    ]
    assert len(deleted) == 1
    assert "id=task-stats" in deleted[0]
    assert "task_type=scrape_stats" in deleted[0]
    assert "reason=expired" in deleted[0]


def test_reconcile_logs_duplicate_deletion_at_debug(caplog):
    now = datetime.now(UTC)
    older = TaskDocument(
        _id="task-stats-old",
        info_hash=HASH,
        task_type="scrape_stats",
        status="pending",
        tracker_url=TRACKER,
        created_at=now - timedelta(hours=2),
    )
    newer = TaskDocument(
        _id="task-stats-new",
        info_hash=HASH,
        task_type="scrape_stats",
        status="pending",
        tracker_url=TRACKER,
        created_at=now - timedelta(hours=1),
    )
    completed_torrent = TaskDocument(
        info_hash=HASH, task_type="scrape_torrent", status="completed"
    )
    tracker = TrackerStatDocument(info_hash=HASH, tracker_url=TRACKER)
    service, _ = _build_service(
        tasks=[completed_torrent, older, newer], trackers=[tracker]
    )

    with caplog.at_level(logging.DEBUG, logger="torrent_stats.worker"):
        service.reconcile(HASH)

    deleted = [
        m for m in _log_messages(caplog, logging.DEBUG) if m.startswith("Deleted task")
    ]
    assert len(deleted) == 1
    assert "id=task-stats-old" in deleted[0]
    assert "task_type=scrape_stats" in deleted[0]
    assert "reason=duplicate" in deleted[0]


def test_reconcile_logs_nothing_but_start_and_summary_when_untouched(caplog):
    completed_torrent = TaskDocument(
        _id="task-done", info_hash=HASH, task_type="scrape_torrent", status="completed"
    )
    completed_stats = TaskDocument(
        _id="task-stats-done",
        info_hash=HASH,
        task_type="scrape_stats",
        status="completed",
        tracker_url=TRACKER,
    )
    tracker = TrackerStatDocument(info_hash=HASH, tracker_url=TRACKER)
    service, _ = _build_service(
        tasks=[completed_torrent, completed_stats], trackers=[tracker]
    )

    with caplog.at_level(logging.DEBUG, logger="torrent_stats.worker"):
        service.reconcile(HASH)

    debug_messages = _log_messages(caplog, logging.DEBUG)
    assert debug_messages == [f"Reconciling info_hash={HASH}"]
    assert len(_log_messages(caplog, logging.INFO)) == 1


def test_reconcile_emits_no_summary_when_repository_raises(caplog):
    torrent_repo = MagicMock()
    torrent_repo.find_by_info_hash.side_effect = RuntimeError("boom")
    service = TaskReconcilerService(MagicMock(), torrent_repo, MagicMock())

    with (
        caplog.at_level(logging.DEBUG, logger="torrent_stats.worker"),
        pytest.raises(RuntimeError, match="boom"),
    ):
        service.reconcile(HASH)

    assert _log_messages(caplog, logging.INFO) == []


def test_reconcile_emits_no_summary_when_save_raises_mid_pass(caplog):
    task_repo = MagicMock()
    task_repo.find_by_info_hash.return_value = []
    task_repo.save.side_effect = RuntimeError("boom")
    torrent_repo = MagicMock()
    torrent_repo.find_by_info_hash.return_value = TorrentMetadata(info_hash=HASH)
    service = TaskReconcilerService(task_repo, torrent_repo, MagicMock())

    with (
        caplog.at_level(logging.DEBUG, logger="torrent_stats.worker"),
        pytest.raises(RuntimeError, match="boom"),
    ):
        service.reconcile(HASH)

    assert _log_messages(caplog, logging.INFO) == []


def test_reconcile_keeps_completed_and_deletes_other_scrape_torrent_tasks():
    """AD-005 r1: > 1 scrape_torrent with a completed one -> keep completed."""
    completed = TaskDocument(
        _id="task-completed",
        info_hash=HASH,
        task_type="scrape_torrent",
        status="completed",
        created_at=datetime.now(UTC) - timedelta(seconds=300),
    )
    claimed_expired = TaskDocument(
        _id="task-claimed-expired",
        info_hash=HASH,
        task_type="scrape_torrent",
        status="claimed",
        claimed_at=datetime.now(UTC) - timedelta(seconds=900),
        lease_expires_at=datetime.now(UTC) - timedelta(seconds=600),
        created_at=datetime.now(UTC) - timedelta(seconds=200),
    )
    pending = TaskDocument(
        _id="task-pending-stray",
        info_hash=HASH,
        task_type="scrape_torrent",
        status="pending",
        created_at=datetime.now(UTC) - timedelta(seconds=100),
    )
    tracker = TrackerStatDocument(info_hash=HASH, tracker_url=TRACKER)
    service, task_repo = _build_service(
        tasks=[completed, claimed_expired, pending], trackers=[tracker]
    )

    service.reconcile(HASH)

    assert task_repo.delete.call_count == 2
    deleted_ids = [call.args[0] for call in task_repo.delete.call_args_list]
    assert sorted(deleted_ids) == ["task-claimed-expired", "task-pending-stray"]
    # the only save is the missing scrape_stats task for the tracker
    saved = [call.args[0] for call in task_repo.save.call_args_list]
    assert len(saved) == 1
    assert saved[0].task_type == "scrape_stats"
    assert saved[0].tracker_url == TRACKER


def test_reconcile_keeps_newest_scrape_torrent_and_deletes_older_ones():
    """AD-005 r2: > 1 non-completed scrape_torrent -> keep the newest only."""
    oldest = TaskDocument(
        _id="task-oldest",
        info_hash=HASH,
        task_type="scrape_torrent",
        status="claimed",
        claimed_at=datetime.now(UTC) - timedelta(seconds=900),
        lease_expires_at=datetime.now(UTC) - timedelta(seconds=600),
        created_at=datetime.now(UTC) - timedelta(seconds=800),
    )
    middle = TaskDocument(
        _id="task-middle",
        info_hash=HASH,
        task_type="scrape_torrent",
        status="pending",
        created_at=datetime.now(UTC) - timedelta(seconds=400),
    )
    newest = TaskDocument(
        _id="task-newest",
        info_hash=HASH,
        task_type="scrape_torrent",
        status="pending",
        created_at=datetime.now(UTC) - timedelta(seconds=10),
    )
    service, task_repo = _build_service(tasks=[oldest, middle, newest])

    service.reconcile(HASH)

    # Newest kept and not expired -> no recreate
    task_repo.save.assert_not_called()
    deleted_ids = [call.args[0] for call in task_repo.delete.call_args_list]
    assert sorted(deleted_ids) == ["task-middle", "task-oldest"]


def test_reconcile_prunes_duplicate_stats_tasks_with_unrelated_ids_by_tracker_url():
    """AD-003: matching stats tasks is by tracker_url field, never by ids."""
    url = "udp://dup.tracker:6969"
    stats_a = TaskDocument(
        _id="task-0000-scrape_stats-9999999999999999999-aaaa1111",
        info_hash=HASH,
        task_type="scrape_stats",
        status="pending",
        tracker_url=url,
        created_at=datetime.now(UTC) - timedelta(seconds=120),
    )
    stats_b = TaskDocument(
        _id="task-d6f3298634b0a2d7a7ab14a91f233c80cab619c6-scrape_stats-1111-bbbb2222",
        info_hash=HASH,
        task_type="scrape_stats",
        status="pending",
        tracker_url=url,
        created_at=datetime.now(UTC) - timedelta(seconds=60),
    )
    tracker = TrackerStatDocument(info_hash=HASH, tracker_url=url)
    service, task_repo = _build_service(tasks=[stats_a, stats_b], trackers=[tracker])

    service.reconcile(HASH)

    task_repo.delete.assert_called_once_with(
        "task-0000-scrape_stats-9999999999999999999-aaaa1111"
    )
    # the only save is the missing scrape_torrent pending task
    saved = [call.args[0] for call in task_repo.save.call_args_list]
    assert len(saved) == 1
    assert saved[0].task_type == "scrape_torrent"
    assert saved[0].status == "pending"


def test_reconcile_prunes_duplicate_stats_tasks_beyond_the_25_window():
    """Same bug family as the investigation: 30 stats tasks for 15 trackers,
    half of the duplicates beyond row 25 of any Mango window."""
    urls = [f"udp://dup-{i}:6969" for i in range(15)]
    tasks: list[TaskDocument] = []
    for idx, url in enumerate(urls):
        for gen, suffix in enumerate(("aaaa1111", "bbbb2222")):
            tasks.append(
                TaskDocument(
                    _id=f"task-{HASH}-scrape_stats-{543210000 + idx}-{gen}-{suffix}",
                    info_hash=HASH,
                    task_type="scrape_stats",
                    status="pending",
                    tracker_url=url,
                    created_at=datetime.now(UTC) - timedelta(seconds=120 - gen * 60),
                )
            )
    random.shuffle(tasks)
    trackers = [TrackerStatDocument(info_hash=HASH, tracker_url=u) for u in urls]
    service, task_repo = _build_service(tasks=tasks, trackers=trackers)

    service.reconcile(HASH)

    deleted_ids = [call.args[0] for call in task_repo.delete.call_args_list]
    assert len(deleted_ids) == 15
    # the only save is the missing scrape_torrent pending task
    saved = [call.args[0] for call in task_repo.save.call_args_list]
    assert len(saved) == 1
    assert saved[0].task_type == "scrape_torrent"
    # each remaining task is the newest of its tracker_url
    kept_ids = set({t.id for t in tasks}) - set(deleted_ids)
    assert len(kept_ids) == 15
    for url in urls:
        gens = [t for t in tasks if t.tracker_url == url]
        assert {t.id for t in gens} & kept_ids == {
            max(gens, key=lambda x: x.created_at).id
        }


def _stateful_reconcile_service(
    trackers: list[TrackerStatDocument],
) -> tuple[TaskReconcilerService, MagicMock, list[TaskDocument]]:
    """Reconciler over an evolving in-memory task store: `save` appends and
    `find_by_info_hash` reads the store, so consecutive reconciles see the
    documents the previous run persisted (like production)."""
    store: list[TaskDocument] = []
    task_repo = MagicMock()

    def fake_find(info_hash: str) -> list[TaskDocument]:
        return list(store)

    def fake_save(doc: TaskDocument) -> TaskDocument:
        store.append(doc)
        return doc

    task_repo.find_by_info_hash.side_effect = fake_find
    task_repo.save.side_effect = fake_save
    torrent_repo = MagicMock()
    torrent_repo.find_by_info_hash.return_value = TorrentMetadata(info_hash=HASH)
    tracker_repo = MagicMock()
    tracker_repo.find_by_info_hash.return_value = trackers
    service = TaskReconcilerService(task_repo, torrent_repo, tracker_repo)
    return service, task_repo, store


def test_reconcile_creates_stats_task_once_per_tracker_url():
    """AC S3.5: a tracker doc without a stats task gets exactly one pending
    task; a second reconcile under the same inputs creates nothing new."""
    tracker = TrackerStatDocument(info_hash=HASH, tracker_url=TRACKER)
    service, task_repo, store = _stateful_reconcile_service(trackers=[tracker])

    service.reconcile(HASH)

    first_stats_saves = [
        t for t in store if t.task_type == "scrape_stats" and t.tracker_url == TRACKER
    ]
    assert len(first_stats_saves) == 1
    assert first_stats_saves[0].status == "pending"

    service.reconcile(HASH)

    all_stats_saves = [
        t for t in store if t.task_type == "scrape_stats" and t.tracker_url == TRACKER
    ]
    assert len(all_stats_saves) == 1
    assert task_repo.delete.call_count == 0


def test_reconcile_second_pass_reports_created_zero_deleted_zero(caplog):
    """AC S3.6: the second run over a converged hash reports created=0
    deleted=0 in the `Reconciliation finished` log."""
    tracker = TrackerStatDocument(info_hash=HASH, tracker_url=TRACKER)
    service, _task_repo, store = _stateful_reconcile_service(trackers=[tracker])

    with caplog.at_level(logging.INFO, logger="torrent_stats.worker"):
        service.reconcile(HASH)
        first_log = caplog.records[-1].getMessage()
        assert "created=2" in first_log  # scrape_torrent + scrape_stats

        service.reconcile(HASH)
        second_log = caplog.records[-1].getMessage()
        assert "created=0" in second_log
        assert "deleted=0" in second_log
        assert "outcome=skipped" not in second_log
        assert len(store) == 2  # no task multiplied across runs
