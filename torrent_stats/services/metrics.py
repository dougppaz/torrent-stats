from __future__ import annotations

from prometheus_client.core import GaugeMetricFamily
from torrent_stats.db.client import CouchDBClient
from torrent_stats.db.repository import TaskRepository, TorrentMetadataRepository


class BusinessMetricsCollector:
    def collect(self):
        try:
            db_client = CouchDBClient()
            torrent_repo = TorrentMetadataRepository(db_client)
            task_repo = TaskRepository(db_client)
            torrents_count = torrent_repo.count_torrents()
            task_counts = task_repo.count_by_type_and_status()
        except Exception:  # noqa: BLE001
            torrents_count = 0
            task_counts = {}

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
