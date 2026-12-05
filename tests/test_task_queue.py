from __future__ import annotations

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
