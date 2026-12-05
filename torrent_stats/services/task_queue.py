from __future__ import annotations

import logging
import time

import redis
from torrent_stats.settings import queue_settings

logger = logging.getLogger("torrent_stats.worker")

QUEUE_ZSET_KEY = queue_settings.queue_zset_key


class TaskQueueService:
    def __init__(self, redis_client: redis.Redis | None = None) -> None:
        self.redis_client = redis_client or redis.Redis.from_url(
            queue_settings.queue_redis_url, decode_responses=True
        )

    def enqueue(self, info_hash: str) -> bool:
        try:
            score = time.time()
            res = self.redis_client.zadd(
                queue_settings.queue_zset_key, {info_hash: score}, nx=True
            )
            return bool(res)
        except Exception:
            logger.warning(
                "Failed to enqueue info_hash %s to Redis task queue",
                info_hash,
                exc_info=True,
            )
            return False

    def dequeue(self) -> str | None:
        try:
            res = self.redis_client.zpopmin(queue_settings.queue_zset_key, count=1)
            if res and len(res) > 0:
                item = res[0]
                if isinstance(item, (tuple, list)):
                    return str(item[0])
        except Exception:
            logger.warning(
                "Failed to dequeue info_hash from Redis task queue",
                exc_info=True,
            )
        return None

    def size(self) -> int:
        try:
            return int(self.redis_client.zcard(queue_settings.queue_zset_key))
        except Exception:
            logger.warning("Failed to read Redis task queue size", exc_info=True)
            return 0

    def clear(self) -> int:
        try:
            return int(self.redis_client.delete(queue_settings.queue_zset_key))
        except Exception:
            logger.warning("Failed to clear Redis task queue", exc_info=True)
            return 0
