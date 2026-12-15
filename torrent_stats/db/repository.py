from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any, Generic, TypeVar

from pydantic import BaseModel
from torrent_stats.db.client import CouchDBClient
from torrent_stats.db.crypto import hash_worker_key
from torrent_stats.db.models import (
    TaskDocument,
    TorrentMetadata,
    TrackerStatDocument,
    WorkerKey,
)

T = TypeVar("T", bound=BaseModel)
logger = logging.getLogger(__name__)

CLAIMABLE_STATUSES = ("pending", "claimed", "scraping")


def _claim_key(moment: datetime) -> str:
    """Serialize a datetime exactly as the stored task documents do (UTC, ``Z``)."""
    return moment.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _claimable_ranges(now: datetime) -> dict[str, tuple[list[Any], list[Any]]]:
    """Map each claimable status to the key range of its page in ``claimable_age``."""
    now_key = _claim_key(now)
    return {
        "pending": (["pending", ""], ["pending", {}]),
        "claimed": (["claimed", ""], ["claimed", now_key, {}]),
        "scraping": (["scraping", ""], ["scraping", now_key, {}]),
    }


class BaseRepository(Generic[T]):
    def __init__(self, model_class: type[T], client: CouchDBClient) -> None:
        self.client = client
        self.model_class = model_class

    def get(self, doc_id: str) -> T | None:
        raw = self.client.get_doc(doc_id)
        if not raw:
            return None
        res: T = self.model_class.model_validate(raw)
        return res

    def save(self, instance: T) -> T:
        data = instance.model_dump(mode="json", by_alias=True)
        if (
            not data.get("_id")
            and hasattr(instance, "info_hash")
            and instance.info_hash
        ):
            data["_id"] = instance.info_hash
        elif not data.get("_id") and hasattr(instance, "id") and instance.id:
            data["_id"] = instance.id

        result = self.client.save_doc(data)
        data["_id"] = result.get("id", data.get("_id"))
        data["_rev"] = result.get("rev")
        res: T = self.model_class.model_validate(data)
        return res

    def delete(self, doc_id: str) -> bool:
        db = self.client.get_db()
        doc = db.get(doc_id)
        if doc:
            db.delete(doc)
            return True
        return False


class TorrentMetadataRepository(BaseRepository[TorrentMetadata]):
    def __init__(self, client: CouchDBClient) -> None:
        super().__init__(TorrentMetadata, client=client)
        self.ensure_view_exists()

    def ensure_view_exists(self) -> None:
        try:
            db = self.client.get_db()
            design_id = "_design/torrents"
            doc = db.get(design_id)
            view_map = """
            function(doc) {
                if (doc.info_hash) {
                    emit(null, 1);
                }
            }
            """
            if not doc:
                db.save(
                    {
                        "_id": design_id,
                        "views": {"count": {"map": view_map, "reduce": "_count"}},
                    }
                )
            elif "views" not in doc or "count" not in doc["views"]:
                doc["views"] = {"count": {"map": view_map, "reduce": "_count"}}
                db.save(doc)
        except Exception:
            logger.debug("Failed to ensure torrents view exists", exc_info=True)

    def find_by_info_hash(self, info_hash: str) -> TorrentMetadata | None:
        return self.get(info_hash)

    def get_or_create(self, info_hash: str) -> tuple[TorrentMetadata, bool]:
        torrent = self.find_by_info_hash(info_hash)
        if torrent:
            return torrent, False
        else:
            torrent = TorrentMetadata(info_hash=info_hash)
            saved = self.save(torrent)
            return saved, True

    def count_torrents(self) -> int:
        try:
            db = self.client.get_db()
            res = db.view("torrents/count", group=False)
            for row in res:
                return int(row.value)
            return 0
        except Exception:  # noqa: BLE001
            docs = self.client.find_by_selector({"info_hash": {"$exists": True}})
            return len(docs)


class WorkerKeyRepository(BaseRepository[WorkerKey]):
    def __init__(self, client: CouchDBClient) -> None:
        super().__init__(WorkerKey, client=client)
        self.ensure_indexes()

    def ensure_indexes(self) -> None:
        self.client.ensure_json_index("index_worker_keys", "by_key_hash", ["key_hash"])

    def save_key(self, raw_key: str, description: str = "") -> WorkerKey:
        if not description or not description.strip():
            now_str = datetime.now(UTC).isoformat()
            description = f"Worker Key created at {now_str}"
        hashed = hash_worker_key(raw_key)
        worker_key = WorkerKey(_id=hashed, key_hash=hashed, description=description)
        return self.save(worker_key)

    def find_by_key_hash(self, raw_key: str) -> WorkerKey | None:
        hashed = hash_worker_key(raw_key)
        docs = self.client.find_by_selector({"key_hash": hashed})
        if docs:
            res: WorkerKey = self.model_class.model_validate(docs[0])
            return res
        return None


class TaskRepository(BaseRepository[TaskDocument]):
    def __init__(self, client: CouchDBClient) -> None:
        super().__init__(TaskDocument, client=client)
        self.ensure_view_exists()
        self.ensure_indexes()

    def ensure_indexes(self) -> None:
        self.client.ensure_json_index("index_tasks", "by_info_hash", ["info_hash"])

    def ensure_view_exists(self) -> None:
        try:
            db = self.client.get_db()
            design_id = "_design/tasks"
            doc = db.get(design_id)
            claimable_map = """
            function(doc) {
                if (doc.status !== "pending" && doc.status !== "claimed"
                        && doc.status !== "scraping") {
                    return;
                }
                emit([doc.status, doc.lease_expires_at || "", doc.created_at || ""], null);
            }
            """
            metrics_map = """
            function(doc) {
                if (doc.task_type && doc.status) {
                    emit([doc.task_type, doc.status], 1);
                }
            }
            """
            if not doc:
                db.save(
                    {
                        "_id": design_id,
                        "views": {
                            "claimable_age": {"map": claimable_map},
                            "metrics": {"map": metrics_map, "reduce": "_count"},
                        },
                    }
                )
            else:
                updated = False
                if "views" not in doc:
                    doc["views"] = {}
                if "claimable_age" not in doc["views"]:
                    doc["views"]["claimable_age"] = {"map": claimable_map}
                    updated = True
                if "claimable" in doc["views"]:
                    # The bounded, age-ordered view replaces the unbounded one.
                    del doc["views"]["claimable"]
                    updated = True
                if "metrics" not in doc["views"]:
                    doc["views"]["metrics"] = {"map": metrics_map, "reduce": "_count"}
                    updated = True
                if updated:
                    db.save(doc)
        except Exception:
            logger.debug("Failed to ensure tasks view exists", exc_info=True)

    def count_by_type_and_status(self) -> dict[tuple[str, str], int]:
        try:
            db = self.client.get_db()
            res = db.view("tasks/metrics", group=True)
            counts: dict[tuple[str, str], int] = {}
            for row in res:
                if row.key and len(row.key) == 2:
                    t_type, t_status = str(row.key[0]), str(row.key[1])
                    counts[(t_type, t_status)] = int(row.value)
            return counts
        except Exception:  # noqa: BLE001
            docs = self.client.find_by_selector({"task_type": {"$exists": True}})
            fallback_counts: dict[tuple[str, str], int] = {}
            for d in docs:
                if d and "task_type" in d and "status" in d:
                    t_type = str(d["task_type"])
                    t_status = str(d["status"])
                    key = (t_type, t_status)
                    fallback_counts[key] = fallback_counts.get(key, 0) + 1
            return fallback_counts

    def find_by_info_hash(self, info_hash: str) -> list[TaskDocument]:
        docs = self.client.list_by_prefix(f"task-{info_hash}-")
        return [TaskDocument.model_validate(d) for d in docs]

    def find_claimable(
        self,
        limit: int | None = None,
        cursors: dict[str, list[Any]] | None = None,
    ) -> tuple[list[TaskDocument], dict[str, list[Any]]]:
        """Return one page of claimable tasks and the cursors of the next page.

        Each claimable status is read through its own range of ``tasks/claimable_age``,
        bounded by ``limit`` rows, so the cost of a claim no longer follows the size of
        the queue. ``cursors`` continues a previous page: it maps a status to the last
        view key already read, and the next page starts right after it.
        """
        now = datetime.now(UTC)
        ranges = _claimable_ranges(now)
        buckets = list(cursors) if cursors else list(ranges)
        try:
            db = self.client.get_db()
            docs: list[TaskDocument] = []
            next_cursors: dict[str, list[Any]] = {}
            for bucket in buckets:
                startkey, endkey = ranges[bucket]
                options: dict[str, Any] = {
                    "startkey": startkey,
                    "endkey": endkey,
                    "include_docs": True,
                }
                if cursors and bucket in cursors:
                    options["startkey"] = cursors[bucket]
                    options["skip"] = 1
                if limit is not None and limit > 0:
                    options["limit"] = limit
                rows_read = 0
                last_key: list[Any] | None = None
                for row in db.view("tasks/claimable_age", **options):
                    rows_read += 1
                    last_key = list(row.key) if row.key is not None else None
                    # Defensive guard: a completed/failed task must never be
                    # claimable even if the view index leaks it into a range.
                    if row.doc and row.doc.get("status") == bucket:
                        docs.append(TaskDocument.model_validate(dict(row.doc)))
                if (
                    limit is not None
                    and limit > 0
                    and rows_read == limit
                    and last_key is not None
                ):
                    next_cursors[bucket] = last_key
            return docs, next_cursors
        except Exception:
            logger.debug(
                "Failed to query tasks/claimable_age view, falling back",
                exc_info=True,
            )
            db = self.client.get_db()
            all_docs = [db.get(doc_id) for doc_id in db if not doc_id.startswith("_")]
            fallback = [
                d
                for d in all_docs
                if d is not None and d.get("status") in CLAIMABLE_STATUSES
            ]
            return [TaskDocument.model_validate(d) for d in fallback], {}

    def update_task_status(
        self,
        task_id: str,
        status: str,
        lease_expires_at: datetime | None = None,
        claimed_at: datetime | None = None,
        last_attempt_at: datetime | None = None,
        error_message: str | None = None,
    ) -> TaskDocument | None:
        task = self.get(task_id)
        if not task:
            return None
        task.status = status
        now = datetime.now(UTC)
        task.updated_at = now
        if lease_expires_at is not None:
            task.lease_expires_at = lease_expires_at
        if claimed_at is not None:
            task.claimed_at = claimed_at
        if last_attempt_at is not None:
            task.last_attempt_at = last_attempt_at
        if error_message is not None:
            task.error_message = error_message
        return self.save(task)


class TrackerStatsRepository(BaseRepository[TrackerStatDocument]):
    def __init__(self, client: CouchDBClient) -> None:
        super().__init__(TrackerStatDocument, client=client)
        self.ensure_indexes()

    def ensure_indexes(self) -> None:
        self.client.ensure_json_index("index_trackers", "by_info_hash", ["info_hash"])
        self.client.ensure_json_index(
            "index_trackers",
            "by_info_hash_and_tracker_url",
            ["info_hash", "tracker_url"],
        )

    def find_by_info_hash(self, info_hash: str) -> list[TrackerStatDocument]:
        docs = self.client.list_by_prefix(f"tracker-{info_hash}-")
        return [TrackerStatDocument.model_validate(doc) for doc in docs]

    def find_by_info_hash_and_tracker(
        self, info_hash: str, tracker_url: str
    ) -> TrackerStatDocument | None:
        for doc in self.find_by_info_hash(info_hash):
            if doc.tracker_url == tracker_url:
                return doc
        return None

    def get_or_create(
        self, info_hash: str, tracker_url: str
    ) -> tuple[TrackerStatDocument, bool]:
        existing = self.find_by_info_hash_and_tracker(info_hash, tracker_url)
        if existing:
            return existing, False
        doc = TrackerStatDocument(info_hash=info_hash, tracker_url=tracker_url)
        saved = self.save(doc)
        return saved, True

    def update_stats(
        self, info_hash: str, tracker_url: str, seeds: int, peers: int
    ) -> TrackerStatDocument:
        doc = self.find_by_info_hash_and_tracker(info_hash, tracker_url)
        now = datetime.now(UTC)
        if doc:
            doc.seeds = seeds
            doc.peers = peers
            doc.updated_at = now
            doc.consecutive_failures = 0
            return self.save(doc)
        else:
            doc = TrackerStatDocument(
                info_hash=info_hash,
                tracker_url=tracker_url,
                seeds=seeds,
                peers=peers,
                updated_at=now,
                consecutive_failures=0,
            )
            return self.save(doc)

    def increment_failure(
        self, info_hash: str, tracker_url: str
    ) -> TrackerStatDocument:
        doc = self.find_by_info_hash_and_tracker(info_hash, tracker_url)
        now = datetime.now(UTC)
        if doc:
            doc.consecutive_failures += 1
            doc.updated_at = now
            return self.save(doc)
        else:
            doc = TrackerStatDocument(
                info_hash=info_hash,
                tracker_url=tracker_url,
                seeds=0,
                peers=0,
                updated_at=now,
                consecutive_failures=1,
            )
            return self.save(doc)
