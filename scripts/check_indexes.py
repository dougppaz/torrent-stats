"""Live check that CouchDB serves the repository selectors from Mango indexes.

Instantiates each repository against the configured CouchDB (which ensures its
indexes), then asserts the `_index` listing holds exactly one entry per index
and that probe `_find` requests answer without the missing-index warning.

Requires CouchDB reachable at `COUCHDB_URL` (e.g. the docker-compose service).
"""

from __future__ import annotations

import base64
import json
import sys
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from torrent_stats.db.client import CouchDBClient
from torrent_stats.db.repository import (
    TaskRepository,
    TrackerStatsRepository,
    WorkerKeyRepository,
)
from torrent_stats.settings import couchdb_settings

BANKS: list[tuple[str, str, str, type, dict[str, str]]] = [
    (
        "torrent_trackers_stats",
        "index_trackers",
        "by_info_hash",
        TrackerStatsRepository,
        {"info_hash": "probe-torrent-stats-live"},
    ),
    (
        "torrent_trackers_stats",
        "index_trackers",
        "by_info_hash_and_tracker_url",
        TrackerStatsRepository,
        {"info_hash": "probe-torrent-stats-live", "tracker_url": "udp://probe:1337"},
    ),
    (
        "torrent_stats_tasks",
        "index_tasks",
        "by_info_hash",
        TaskRepository,
        {"info_hash": "probe-torrent-stats-live"},
    ),
    (
        "torrent_stats",
        "index_worker_keys",
        "by_key_hash",
        WorkerKeyRepository,
        {"key_hash": "probe-torrent-stats-live"},
    ),
]


def main() -> int:
    parts = urlsplit(str(couchdb_settings.couchdb_url))
    auth = base64.b64encode(f"{parts.username}:{parts.password}".encode()).decode()

    for db_name, ddoc, name, repo_cls, selector in BANKS:
        repo_cls(client=CouchDBClient(db_name=db_name))

        client = CouchDBClient(db_name=db_name)
        entries = [
            entry
            for entry in list(client.get_db().index())
            if entry.get("name") == name
        ]
        matching = [
            entry for entry in entries if entry.get("ddoc") == f"_design/{ddoc}"
        ]
        if len(matching) != 1:
            print(
                f"FAIL {db_name}: expected exactly one index {ddoc}/{name}, "
                f"found {len(matching)}"
            )
            return 1

        find_url = f"{parts.scheme}://{parts.hostname}:{parts.port}/{db_name}/_find"
        request = Request(
            find_url,
            data=json.dumps({"selector": selector}).encode(),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Basic {auth}",
            },
        )
        with urlopen(request) as response:
            body = json.load(response)
        if "warning" in body:
            print(
                f"FAIL {db_name}: _find still runs without an index: "
                f"{body['warning']}"
            )
            return 1
        print(f"OK {db_name}: {ddoc}/{name} used by _find (no warning)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
