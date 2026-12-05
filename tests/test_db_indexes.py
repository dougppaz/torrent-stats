from __future__ import annotations

import logging
from unittest.mock import MagicMock, call

from torrent_stats.db.client import CouchDBClient
from torrent_stats.db.repository import (
    TaskRepository,
    TrackerStatsRepository,
    WorkerKeyRepository,
)


def test_tracker_stats_repository_ensures_selected_indexes():
    client = MagicMock()

    TrackerStatsRepository(client=client)

    assert client.ensure_json_index.call_args_list == [
        call("index_trackers", "by_info_hash", ["info_hash"]),
        call(
            "index_trackers",
            "by_info_hash_and_tracker_url",
            ["info_hash", "tracker_url"],
        ),
    ]


def test_task_repository_ensures_selected_indexes():
    client = MagicMock()

    TaskRepository(client=client)

    assert client.ensure_json_index.call_args_list == [
        call("index_tasks", "by_info_hash", ["info_hash"])
    ]


def test_worker_key_repository_ensures_selected_indexes():
    client = MagicMock()

    WorkerKeyRepository(client=client)

    assert client.ensure_json_index.call_args_list == [
        call("index_worker_keys", "by_key_hash", ["key_hash"])
    ]


def _client_with_mock_db():
    client = MagicMock()
    client.ensure_json_index = CouchDBClient.ensure_json_index.__get__(client)
    client.get_db = MagicMock()
    db = MagicMock()
    client.get_db.return_value = db
    return client, db, db.index.return_value


def test_ensure_json_index_creates_when_missing():
    client, _, idx = _client_with_mock_db()
    idx.__iter__.return_value = iter([])

    client.ensure_json_index("index_tasks", "by_info_hash", ["info_hash"])

    assert idx.__setitem__.call_args_list == [
        call(("index_tasks", "by_info_hash"), ["info_hash"])
    ]


def test_ensure_json_index_skips_when_already_listed():
    client, _, idx = _client_with_mock_db()
    idx.__iter__.return_value = iter(
        [
            {
                "name": "by_info_hash",
                "ddoc": "_design/index_tasks",
                "type": "json",
                "def": {"fields": [{"info_hash": "asc"}]},
            }
        ]
    )

    client.ensure_json_index("index_tasks", "by_info_hash", ["info_hash"])

    idx.__setitem__.assert_not_called()
    idx.__delitem__.assert_not_called()


def test_ensure_json_index_recreates_when_definition_differs():
    client, _, idx = _client_with_mock_db()
    idx.__iter__.return_value = iter(
        [
            {
                "name": "by_info_hash",
                "ddoc": "_design/index_tasks",
                "type": "json",
                "def": {"fields": [{"other": "asc"}]},
            }
        ]
    )

    client.ensure_json_index("index_tasks", "by_info_hash", ["info_hash"])

    assert idx.__delitem__.call_args_list == [call(("index_tasks", "by_info_hash"))]
    assert idx.__setitem__.call_args_list == [
        call(("index_tasks", "by_info_hash"), ["info_hash"])
    ]


def test_ensure_json_index_recreates_when_ddoc_differs():
    client, _, idx = _client_with_mock_db()
    idx.__iter__.return_value = iter(
        [{"name": "by_info_hash", "ddoc": "_design/other_ddoc"}]
    )

    client.ensure_json_index("index_tasks", "by_info_hash", ["info_hash"])

    assert idx.__setitem__.call_args_list == [
        call(("index_tasks", "by_info_hash"), ["info_hash"])
    ]


def test_ensure_json_index_swallows_failure(caplog):
    # Failure point 1: the _index listing itself fails
    client, _, _ = _client_with_mock_db()
    client.get_db.return_value.index.return_value.__iter__.side_effect = RuntimeError(
        "couchdb unreachable"
    )
    with caplog.at_level(logging.DEBUG):
        client.ensure_json_index("index_tasks", "by_info_hash", ["info_hash"])
    assert any(
        "Failed to ensure Mango index" in record.message
        and record.levelno == logging.DEBUG
        for record in caplog.records
    )

    # Failure point 2: the index create POST fails
    client, _, idx = _client_with_mock_db()
    idx.__setitem__.side_effect = RuntimeError("couchdb unreachable")
    caplog.clear()
    with caplog.at_level(logging.DEBUG):
        client.ensure_json_index("index_tasks", "by_info_hash", ["info_hash"])
    assert any(
        "Failed to ensure Mango index" in record.message
        and record.levelno == logging.DEBUG
        for record in caplog.records
    )
