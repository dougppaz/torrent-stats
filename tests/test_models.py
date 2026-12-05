from datetime import UTC, datetime, timedelta

from torrent_stats.db.models import (
    TaskDocument,
    TorrentFile,
    TorrentMetadata,
    TrackerStat,
    WorkerKey,
)
from torrent_stats.settings import task_settings


def test_torrent_metadata_model():
    file_item = TorrentFile(path="folder/file.txt", length=1024)
    meta = TorrentMetadata(
        info_hash="abcdef123456", name="Test Torrent", files=[file_item]
    )
    assert meta.info_hash == "abcdef123456"
    assert meta.name == "Test Torrent"
    assert meta.files is not None
    assert len(meta.files) == 1
    dump = meta.model_dump(by_alias=True)
    assert dump["_id"] == "abcdef123456"


def test_worker_key_model():
    wk = WorkerKey(key_hash="hash123", description="Test Worker")
    assert wk.key_hash == "hash123"
    assert wk.description == "Test Worker"


def test_tracker_stat_initial_nulls():
    stat = TrackerStat(tracker_url="udp://tracker.test:1337/announce")
    assert stat.updated_at is None
    assert stat.seeds is None
    assert stat.peers is None


def test_task_document_is_expired():
    now = datetime.now(UTC)
    cooldown = task_settings.tasks_scrape_torrent_failure_cooldown_seconds

    # scrape_torrent failed past cooldown
    t1 = TaskDocument(
        info_hash="hash1",
        task_type="scrape_torrent",
        status="failed",
        last_attempt_at=now - timedelta(seconds=cooldown + 10),
    )
    assert t1.is_expired is True

    # scrape_torrent failed within cooldown
    t2 = TaskDocument(
        info_hash="hash1",
        task_type="scrape_torrent",
        status="failed",
        last_attempt_at=now - timedelta(seconds=cooldown - 10),
    )
    assert t2.is_expired is False

    # scrape_torrent failed with no last_attempt_at
    t3 = TaskDocument(info_hash="hash1", task_type="scrape_torrent", status="failed")
    assert t3.is_expired is False

    # scrape_torrent claimed with expired lease_expires_at
    t4 = TaskDocument(
        info_hash="hash1",
        task_type="scrape_torrent",
        status="claimed",
        lease_expires_at=now - timedelta(seconds=1),
    )
    assert t4.is_expired is True

    # scrape_torrent claimed within lease_expires_at
    t5 = TaskDocument(
        info_hash="hash1",
        task_type="scrape_torrent",
        status="claimed",
        lease_expires_at=now + timedelta(seconds=60),
    )
    assert t5.is_expired is False

    # scrape_torrent claimed with expired claimed_at lease
    lease = task_settings.tasks_lease_seconds
    t6 = TaskDocument(
        info_hash="hash1",
        task_type="scrape_torrent",
        status="claimed",
        claimed_at=now - timedelta(seconds=lease + 1),
    )
    assert t6.is_expired is True

    # scrape_torrent claimed with no timestamps
    t7 = TaskDocument(info_hash="hash1", task_type="scrape_torrent", status="claimed")
    assert t7.is_expired is False

    # scrape_stats failed past cooldown
    stats_cooldown = task_settings.tasks_scrape_stats_failure_cooldown_seconds
    t8 = TaskDocument(
        info_hash="hash1",
        task_type="scrape_stats",
        status="failed",
        tracker_url="udp://tracker:1337",
        last_attempt_at=now - timedelta(seconds=stats_cooldown + 10),
    )
    assert t8.is_expired is True

    # scrape_stats failed within cooldown
    t9 = TaskDocument(
        info_hash="hash1",
        task_type="scrape_stats",
        status="failed",
        tracker_url="udp://tracker:1337",
        last_attempt_at=now - timedelta(seconds=stats_cooldown - 10),
    )
    assert t9.is_expired is False

    # pending or completed
    t10 = TaskDocument(info_hash="hash1", status="pending")
    assert t10.is_expired is False
    t11 = TaskDocument(info_hash="hash1", status="completed")
    assert t11.is_expired is False
