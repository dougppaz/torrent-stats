from __future__ import annotations

import logging
from datetime import UTC, datetime

from torrent_stats.db.models import TaskDocument
from torrent_stats.db.repository import (
    TaskRepository,
    TorrentMetadataRepository,
    TrackerStatsRepository,
)
from torrent_stats.settings import worker_settings

logger = logging.getLogger("torrent_stats.worker")


class TaskReconcilerService:
    def __init__(
        self,
        task_repository: TaskRepository,
        torrent_repository: TorrentMetadataRepository,
        tracker_stats_repository: TrackerStatsRepository,
    ) -> None:
        self.task_repo = task_repository
        self.torrent_repo = torrent_repository
        self.tracker_stats_repo = tracker_stats_repository

    def _is_expired(self, task: TaskDocument, now: datetime) -> bool:
        """A failed scrape_torrent task past its cooldown, or a claimed one past its lease."""
        if task.status == "failed":
            if task.last_attempt_at is None:
                return False
            return (now - task.last_attempt_at).total_seconds() >= (
                worker_settings.worker_scrape_torrent_failure_cooldown_seconds
            )
        if task.status == "claimed":
            if task.lease_expires_at is not None:
                return now >= task.lease_expires_at
            if task.claimed_at is not None:
                return (
                    now - task.claimed_at
                ).total_seconds() >= worker_settings.worker_task_lease_seconds
        return False

    def reconcile(self, info_hash: str) -> None:
        now = datetime.now(UTC)
        torrent = self.torrent_repo.find_by_info_hash(info_hash)
        if not torrent:
            return

        existing_tasks = self.task_repo.find_by_info_hash(info_hash)

        # 1. Reconcile scrape_torrent task
        scrape_torrent_tasks = [
            t for t in existing_tasks if t.task_type == "scrape_torrent"
        ]
        if not scrape_torrent_tasks:
            self.task_repo.save(
                TaskDocument(
                    info_hash=info_hash, task_type="scrape_torrent", status="pending"
                )
            )
        elif not any(t.status == "completed" for t in scrape_torrent_tasks):
            expired = [t for t in scrape_torrent_tasks if self._is_expired(t, now=now)]
            if expired:
                for task in expired:
                    self.task_repo.delete(task.id)
                self.task_repo.save(
                    TaskDocument(
                        info_hash=info_hash,
                        task_type="scrape_torrent",
                        status="pending",
                    )
                )

        # 2. Reconcile scrape_stats tasks for trackers
        tracker_docs = self.tracker_stats_repo.find_by_info_hash(info_hash)
        for tr_doc in tracker_docs:
            tr_url = tr_doc.tracker_url
            stat_tasks = [
                t
                for t in existing_tasks
                if t.task_type == "scrape_stats" and t.tracker_url == tr_url
            ]
            if not stat_tasks:
                self.task_repo.save(
                    TaskDocument(
                        info_hash=info_hash,
                        task_type="scrape_stats",
                        status="pending",
                        tracker_url=tr_url,
                    )
                )
            else:
                non_failed_stat = any(
                    t.status in ("pending", "claimed", "scraping", "completed")
                    for t in stat_tasks
                )
                if not non_failed_stat:
                    latest_stat_failed = max(stat_tasks, key=lambda x: x.created_at)
                    if (
                        latest_stat_failed.last_attempt_at
                        and (now - latest_stat_failed.last_attempt_at).total_seconds()
                        >= worker_settings.worker_scrape_stats_failure_cooldown_seconds
                    ):
                        latest_stat_failed.status = "pending"
                        latest_stat_failed.error_message = None
                        latest_stat_failed.updated_at = now
                        self.task_repo.save(latest_stat_failed)
