from __future__ import annotations

from prometheus_client.core import GaugeMetricFamily
from torrent_stats.db.client import CouchDBClient
from torrent_stats.db.repository import TaskRepository, TorrentMetadataRepository
from torrent_stats.services.task_queue import TaskQueueService
from torrent_stats.settings import couchdb_settings


class BusinessMetricsCollector:
    def __init__(self, task_queue: TaskQueueService | None = None) -> None:
        self.task_queue = task_queue or TaskQueueService()

    def collect(self):
        try:
            torrent_client = CouchDBClient(db_name=couchdb_settings.couchdb_db_name)
            tasks_client = CouchDBClient(db_name=couchdb_settings.couchdb_tasks_db_name)

            torrent_repo = TorrentMetadataRepository(torrent_client)
            task_repo = TaskRepository(tasks_client)

            torrents_count = torrent_repo.count_torrents()
            task_counts = task_repo.count_by_type_and_status()
        except Exception:  # noqa: BLE001
            torrents_count = 0
            task_counts = {}

        queue_size = self.task_queue.size()

        g_torrents = GaugeMetricFamily(
            "torrents_total", "Total registered torrents", value=torrents_count
        )
        yield g_torrents

        g_tasks = GaugeMetricFamily(
            "tasks_total",
            "Total tasks by type and status",
            labels=["type", "status"],
        )
        for (t_type, t_status), count in task_counts.items():
            g_tasks.add_metric([t_type, t_status], count)
        yield g_tasks

        g_queue = GaugeMetricFamily(
            "reconciliation_queue_size",
            "Info hashes waiting in the reconciliation queue",
            value=queue_size,
        )
        yield g_queue
