from __future__ import annotations

from prometheus_client.core import GaugeMetricFamily
from torrent_stats.db.client import CouchDBClient
from torrent_stats.db.repository import TorrentMetadataRepository


class BusinessMetricsCollector:
    def collect(self):
        try:
            db_client = CouchDBClient()
            torrent_repo = TorrentMetadataRepository(db_client)
            db = torrent_repo.client.get_db()
            all_docs = [db.get(doc_id) for doc_id in db if not doc_id.startswith("_")]
        except Exception:  # noqa: BLE001
            all_docs = []

        # Count torrents (documents with info_hash and no task_type)
        torrents_count = sum(
            1 for d in all_docs if d and "info_hash" in d and "task_type" not in d
        )

        g_torrents = GaugeMetricFamily(
            "torrents_total", "Total registered torrents", value=torrents_count
        )
        yield g_torrents

        # Count tasks by type and status
        task_counts: dict[tuple[str, str], int] = {}
        for d in all_docs:
            if d and "task_type" in d and "status" in d:
                t_type = str(d.get("task_type"))
                t_status = str(d.get("status"))
                key = (t_type, t_status)
                task_counts[key] = task_counts.get(key, 0) + 1

        g_tasks = GaugeMetricFamily(
            "tasks_total",
            "Total tasks by type and status",
            labels=["type", "status"],
        )
        for (t_type, t_status), count in task_counts.items():
            g_tasks.add_metric([t_type, t_status], count)
        yield g_tasks
