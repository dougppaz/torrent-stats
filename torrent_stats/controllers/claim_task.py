from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from torrent_stats.db.models import TaskDocument
from torrent_stats.db.repository import (
    TaskRepository,
    TorrentMetadataRepository,
    TrackerStatsRepository,
)
from torrent_stats.schemas import TaskClaimResponse
from torrent_stats.services.hit_counter import HitCounterService
from torrent_stats.settings import task_settings

logger = logging.getLogger("torrent_stats.worker")


class TaskClaimController:
    def __init__(
        self,
        task_repository: TaskRepository,
        torrent_repository: TorrentMetadataRepository,
        tracker_stats_repository: TrackerStatsRepository,
        hit_counter: HitCounterService,
    ) -> None:
        self.task_repo = task_repository
        self.torrent_repo = torrent_repository
        self.tracker_stats_repo = tracker_stats_repository
        self.hit_counter = hit_counter

    def _is_eligible(self, task: TaskDocument, now: datetime) -> bool:
        # Check failure cooldown
        if task.last_attempt_at and task.status == "failed":
            cooldown_seconds = (
                task_settings.tasks_scrape_torrent_failure_cooldown_seconds
                if task.task_type == "scrape_torrent"
                else task_settings.tasks_scrape_stats_failure_cooldown_seconds
            )
            if (now - task.last_attempt_at).total_seconds() < cooldown_seconds:
                logger.debug(
                    "Task %s skipped: failure cooldown active (last attempt at %s).",
                    task.id,
                    task.last_attempt_at,
                )
                return False

        if (
            task.task_type == "scrape_stats"
            and task.tracker_url
            and task.tracker_updated_at is not None
            and (now - task.tracker_updated_at).total_seconds()
            < task_settings.tasks_scrape_stats_cooldown_seconds
        ):
            logger.debug(
                "Task %s skipped: stats update cooldown active for tracker %s.",
                task.id,
                task.tracker_url,
            )
            return False

        return True

    def _claim_candidates(self, now: datetime) -> list[TaskDocument]:
        """Read pages until one holds an eligible task, or the pages run out."""
        limit = task_settings.tasks_claim_window_size
        max_pages = task_settings.tasks_claim_max_pages
        cursors: dict[str, list[Any]] | None = None
        pages = 0
        while True:
            page, cursors = self.task_repo.find_claimable(limit=limit, cursors=cursors)
            pages += 1
            logger.debug(
                "Claim page %d read: %d task(s) (page limit: %s, cursors left: %s).",
                pages,
                len(page),
                limit,
                sorted(cursors),
            )
            candidates = [task for task in page if self._is_eligible(task, now)]
            if candidates or not cursors:
                return candidates
            if max_pages > 0 and pages >= max_pages:
                logger.info(
                    "Claim page budget exhausted after %d page(s); no claimable task.",
                    pages,
                )
                return candidates

    def claim_task(self) -> TaskClaimResponse | None:
        now = datetime.now(UTC)
        candidates = self._claim_candidates(now)

        if not candidates:
            logger.info("No claimable tasks available.")
            return None

        hits = self.hit_counter.get_hits_bulk([task.info_hash for task in candidates])

        # Task type does not affect priority: order by highest hit count first,
        # using the oldest task as tie-breaker.
        candidates.sort(
            key=lambda x: (
                -hits.get(x.info_hash, 0),
                x.created_at,
                x.id,
            )
        )

        task = candidates[0]
        logger.debug(
            "Selected top candidate task %s (type: %s) out of %d candidates.",
            task.id,
            task.task_type,
            len(candidates),
        )

        lease_expires = now.timestamp() + task_settings.tasks_lease_seconds
        lease_expires_at = datetime.fromtimestamp(lease_expires, UTC)
        updated = self.task_repo.update_task_status(
            task_id=task.id,
            status="claimed",
            lease_expires_at=lease_expires_at,
            claimed_at=now,
            last_attempt_at=now,
        )
        if updated:
            task = updated

        trackers: list[str] = []
        if task.task_type == "scrape_torrent":
            tracker_docs = self.tracker_stats_repo.find_by_info_hash(task.info_hash)
            if tracker_docs:
                trackers = [ts.tracker_url for ts in tracker_docs]
        elif task.task_type == "scrape_stats" and task.tracker_url:
            trackers = [task.tracker_url]

        logger.info(
            "Worker successfully claimed task %s for info_hash %s (type: %s, lease expires at %s, trackers: %d).",
            task.id,
            task.info_hash,
            task.task_type,
            task.lease_expires_at,
            len(trackers),
        )

        return TaskClaimResponse(
            task_id=task.id,
            info_hash=task.info_hash,
            task_type=task.task_type,
            tracker_url=task.tracker_url,
            updated_at=task.tracker_updated_at,
            lease_expires_at=task.lease_expires_at,
            trackers=trackers,
        )
