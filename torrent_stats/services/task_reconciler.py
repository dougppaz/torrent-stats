from __future__ import annotations

import logging

from torrent_stats.db.models import TaskDocument
from torrent_stats.db.repository import (
    TaskRepository,
    TorrentMetadataRepository,
    TrackerStatsRepository,
)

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

    def _save_task(self, task: TaskDocument, *, reason: str) -> None:
        self.task_repo.save(task)
        if task.tracker_url:
            logger.debug(
                "Created task task_type=%s info_hash=%s tracker_url=%s reason=%s",
                task.task_type,
                task.info_hash,
                task.tracker_url,
                reason,
            )
        else:
            logger.debug(
                "Created task task_type=%s info_hash=%s reason=%s",
                task.task_type,
                task.info_hash,
                reason,
            )

    def _delete_task(self, task: TaskDocument, *, reason: str) -> None:
        self.task_repo.delete(task.id)
        logger.debug(
            "Deleted task id=%s task_type=%s info_hash=%s reason=%s",
            task.id,
            task.task_type,
            task.info_hash,
            reason,
        )

    def reconcile(self, info_hash: str) -> None:
        logger.debug("Reconciling info_hash=%s", info_hash)
        torrent = self.torrent_repo.find_by_info_hash(info_hash)
        if not torrent:
            logger.info(
                "Reconciliation finished info_hash=%s outcome=skipped "
                "created=0 deleted=0 kept=0",
                info_hash,
            )
            return

        existing_tasks = self.task_repo.find_by_info_hash(info_hash)
        created = 0
        deleted = 0

        # 1. Reconcile scrape_torrent task: consolidate duplicates first
        # (AD-005), then apply the expire logic on the survivor.
        scrape_torrent_tasks = [
            t for t in existing_tasks if t.task_type == "scrape_torrent"
        ]
        if not scrape_torrent_tasks:
            self._save_task(
                TaskDocument(
                    info_hash=info_hash, task_type="scrape_torrent", status="pending"
                ),
                reason="missing",
            )
            created += 1
        elif any(t.status == "completed" for t in scrape_torrent_tasks):
            # AD-005 r1: keep the completed task(s), clear the others.
            for task in scrape_torrent_tasks:
                if task.status != "completed":
                    self._delete_task(task, reason="superseded")
                    deleted += 1
        else:
            if len(scrape_torrent_tasks) > 1:
                # AD-005 r2: none completed -> keep the newest, drop the rest.
                scrape_torrent_tasks.sort(
                    key=lambda x: (x.created_at, x.id), reverse=True
                )
                for old_task in scrape_torrent_tasks[1:]:
                    self._delete_task(old_task, reason="duplicate")
                    deleted += 1
                scrape_torrent_tasks = [scrape_torrent_tasks[0]]
            expired = [t for t in scrape_torrent_tasks if t.is_expired]
            if expired:
                for task in expired:
                    self._delete_task(task, reason="expired")
                    deleted += 1
                self._save_task(
                    TaskDocument(
                        info_hash=info_hash,
                        task_type="scrape_torrent",
                        status="pending",
                    ),
                    reason="expired",
                )
                created += 1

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
                self._save_task(
                    TaskDocument(
                        info_hash=info_hash,
                        task_type="scrape_stats",
                        status="pending",
                        tracker_url=tr_url,
                    ),
                    reason="missing",
                )
                created += 1
                continue

            # Ensure only one task exists per tracker, prune older ones
            if len(stat_tasks) > 1:
                stat_tasks.sort(key=lambda x: (x.created_at, x.id), reverse=True)
                for old_task in stat_tasks[1:]:
                    self._delete_task(old_task, reason="duplicate")
                    deleted += 1
                stat_tasks = [stat_tasks[0]]

            current_task = stat_tasks[0]
            if current_task.status != "completed" and current_task.is_expired:
                self._delete_task(current_task, reason="expired")
                self._save_task(
                    TaskDocument(
                        info_hash=info_hash,
                        task_type="scrape_stats",
                        status="pending",
                        tracker_url=tr_url,
                    ),
                    reason="expired",
                )
                deleted += 1
                created += 1

        kept = len(existing_tasks) - deleted
        logger.info(
            "Reconciliation finished info_hash=%s created=%d deleted=%d kept=%d",
            info_hash,
            created,
            deleted,
            kept,
        )
