from __future__ import annotations

from datetime import datetime
from unittest.mock import MagicMock, patch

from torrent_stats.services.hit_counter import HitCounterService


@patch("torrent_stats.services.hit_counter.redis.Redis")
def test_hit_counter_service_existing(mock_redis_cls):
    mock_redis = MagicMock()
    mock_pipe = MagicMock()
    mock_redis.pipeline.return_value = mock_pipe
    mock_redis.mget.return_value = ["3", "2", None, "1"]
    mock_redis.get.return_value = "2026-11-07T00:00:00+00:00"
    mock_redis_cls.from_url.return_value = mock_redis

    service = HitCounterService()
    total_hits, last_hit_at = service.record_hit("hash123", record_hit=True)

    assert total_hits == 6
    assert isinstance(last_hit_at, datetime)
    assert last_hit_at.isoformat() == "2026-11-07T00:00:00+00:00"
    mock_pipe.incr.assert_called_once()
    mock_pipe.set.assert_called_once()
    mock_pipe.execute.assert_called_once()


@patch("torrent_stats.services.hit_counter.redis.Redis")
def test_hit_counter_service_no_record_none_last_hit(mock_redis_cls):
    mock_redis = MagicMock()
    mock_redis.mget.return_value = ["1"]
    mock_redis.get.return_value = None
    mock_redis_cls.from_url.return_value = mock_redis

    service = HitCounterService()
    total_hits, last_hit_at = service.record_hit("hash_new", record_hit=False)

    assert total_hits == 1
    assert last_hit_at is None
    mock_redis.pipeline.assert_not_called()


@patch("torrent_stats.services.hit_counter.redis.Redis")
def test_get_hits_bulk_reads_every_candidate_in_one_round_trip(mock_redis_cls):
    mock_redis = MagicMock()
    # 12 buckets for the first hash, then 12 for the second one
    mock_redis.mget.return_value = ["1"] * 12 + ["2", None] + [None] * 10
    mock_redis_cls.from_url.return_value = mock_redis

    service = HitCounterService()
    totals = service.get_hits_bulk(["hash-a", "hash-b", "hash-a"])

    assert totals == {"hash-a": 12, "hash-b": 2}
    mock_redis.mget.assert_called_once()
    keys = mock_redis.mget.call_args.args[0]
    assert len(keys) == 24
    assert keys[0].startswith("torrent:hits:hash-a:")
    assert keys[12].startswith("torrent:hits:hash-b:")


@patch("torrent_stats.services.hit_counter.redis.Redis")
def test_get_hits_bulk_without_candidates_skips_redis(mock_redis_cls):
    mock_redis = MagicMock()
    mock_redis_cls.from_url.return_value = mock_redis

    service = HitCounterService()

    assert service.get_hits_bulk([]) == {}
    mock_redis.mget.assert_not_called()
