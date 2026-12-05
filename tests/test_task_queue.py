from __future__ import annotations

from typing import cast
from unittest.mock import MagicMock, patch

import redis
from torrent_stats.services.task_queue import QUEUE_ZSET_KEY, TaskQueueService
from torrent_stats.settings import redis_settings


def test_task_queue_dedup_nx():
    mock_redis = MagicMock()
    mock_redis.zadd.side_effect = [1, 0]

    service = TaskQueueService(redis_client=mock_redis)
    assert service.enqueue("hash1") is True
    assert service.enqueue("hash1") is False


def test_task_queue_enqueue_sets_timestamp_score_with_nx():
    mock_redis = MagicMock()
    mock_redis.zadd.return_value = 1

    service = TaskQueueService(redis_client=mock_redis)
    with patch("torrent_stats.services.task_queue.time.time", return_value=123.45):
        assert service.enqueue("hash1") is True

    args, kwargs = mock_redis.zadd.call_args
    assert args[0] == QUEUE_ZSET_KEY
    assert args[1] == {"hash1": 123.45}
    assert kwargs == {"nx": True}


def test_task_queue_enqueue_failure_returns_false():
    mock_redis = MagicMock()
    mock_redis.zadd.side_effect = redis.RedisError("connection refused")

    service = TaskQueueService(redis_client=mock_redis)
    assert service.enqueue("hash1") is False


def test_task_queue_fifo_zpopmin():
    mock_redis = MagicMock()
    mock_redis.zpopmin.return_value = [("hash1", 123.45)]

    service = TaskQueueService(redis_client=mock_redis)
    assert service.dequeue() == "hash1"
    mock_redis.zpopmin.assert_called_once_with(QUEUE_ZSET_KEY, count=1)

    mock_redis.zpopmin.return_value = []
    assert service.dequeue() is None


def test_task_queue_dequeue_tolerates_unexpected_payload():
    mock_redis = MagicMock()
    mock_redis.zpopmin.return_value = ["not-a-tuple"]

    service = TaskQueueService(redis_client=mock_redis)
    assert service.dequeue() is None


def test_task_queue_dequeue_failure_returns_none():
    mock_redis = MagicMock()
    mock_redis.zpopmin.side_effect = redis.RedisError("connection refused")

    service = TaskQueueService(redis_client=mock_redis)
    assert service.dequeue() is None


def test_task_queue_size_and_clear():
    mock_redis = MagicMock()
    mock_redis.zcard.return_value = 5
    mock_redis.delete.return_value = 1

    service = TaskQueueService(redis_client=mock_redis)
    assert service.size() == 5
    assert service.clear() == 1
    mock_redis.zcard.assert_called_once_with(QUEUE_ZSET_KEY)
    mock_redis.delete.assert_called_once_with(QUEUE_ZSET_KEY)


def test_task_queue_size_and_clear_on_connection_error():
    mock_redis = MagicMock()
    mock_redis.zcard.side_effect = redis.ConnectionError("down")
    mock_redis.delete.side_effect = redis.ConnectionError("down")

    service = TaskQueueService(redis_client=mock_redis)
    assert service.size() == 0
    assert service.clear() == 0


def test_task_queue_default_client_uses_redis_url():
    with patch("torrent_stats.services.task_queue.redis.Redis.from_url") as from_url:
        mock_client = MagicMock()
        from_url.return_value = mock_client

        service = TaskQueueService()

    from_url.assert_called_once_with(redis_settings.redis_url, decode_responses=True)
    assert service.redis_client is mock_client


class FakeRedisSortedSet:
    """Minimal in-memory model of the Redis Sorted Set commands the queue uses."""

    def __init__(self) -> None:
        self.items: dict[str, float] = {}

    def zadd(self, key: str, mapping: dict[str, float], nx: bool = False) -> int:
        assert key == QUEUE_ZSET_KEY
        added = 0
        for member, score in mapping.items():
            if nx and member in self.items:
                continue
            if member not in self.items:
                added += 1
            self.items[member] = score
        return added

    def zpopmin(self, key: str, count: int = 1) -> list[tuple[str, float]]:
        assert key == QUEUE_ZSET_KEY
        ordered = sorted(self.items.items(), key=lambda item: (item[1], item[0]))
        popped = ordered[:count]
        for member, _ in popped:
            del self.items[member]
        return popped

    def zcard(self, key: str) -> int:
        return len(self.items)

    def delete(self, key: str) -> int:
        had_items = bool(self.items)
        self.items.clear()
        return int(had_items)


def test_task_queue_nx_keeps_first_timestamp_and_fifo_order():
    fake = FakeRedisSortedSet()
    service = TaskQueueService(redis_client=cast(redis.Redis, fake))

    with patch("torrent_stats.services.task_queue.time.time", return_value=10.0):
        assert service.enqueue("hash-a") is True
    with patch("torrent_stats.services.task_queue.time.time", return_value=20.0):
        assert service.enqueue("hash-b") is True
        assert service.enqueue("hash-a") is False

    assert fake.items == {"hash-a": 10.0, "hash-b": 20.0}
    assert service.size() == 2
    assert service.dequeue() == "hash-a"
    assert service.dequeue() == "hash-b"
    assert service.dequeue() is None
    assert service.size() == 0
    assert service.clear() == 0
