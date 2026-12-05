# Task Architecture Refactoring: Redis Queue & Asynchronous Task Reconciliation

**Approved**: pending user review (discussing open questions)

## Problem

`GET /torrents/{infohash}` currently contains synchronous logic that evaluates and creates `scrape_torrent` and `scrape_stats` tasks directly in CouchDB. This coupling causes high read latency, CouchDB `ResourceConflict` (MVCC revision contention), and race conditions leading to duplicate task generation and infinite re-scraping loops.

When this ships, `GET /torrents/{infohash}` will be purely read-only (zero synchronous task writes), registering requested info hashes into a unique Redis FIFO queue. A background asyncio worker running within the API process will asynchronously consume from the Redis queue and reconcile tasks, eliminating request latency and task duplication.

## Shape

This builds upon Redis queues, FastAPI lifespan background tasks, and `TaskRepository` to decouple task creation from HTTP read requests.

1. **Read-Only Torrent Endpoint (`GET /torrents/{infohash}`)**:
   - `TorrentController.get_torrent()` fetches or creates `TorrentMetadata` (with zero CouchDB task writes) and pushes the `info_hash` to a Redis task reconciliation queue (ensuring uniqueness so an info hash is not enqueued multiple times while pending).
2. **Redis Unique FIFO Queue**:
   - Uses a Redis structure combining a Set for deduplication (`torrent:queue:pending_set`) and a List for FIFO ordering (`torrent:queue:pending_list`), or a Redis Sorted Set.
3. **Background API Sub-Worker**:
   - A FastAPI lifespan background asyncio task continuously polls the Redis FIFO queue, checks if tasks already exist in CouchDB, and creates necessary tasks (`scrape_torrent`, `scrape_stats`) asynchronously.

```mermaid
sequenceDiagram
    participant Client as API Client / GET /torrents/{hash}
    participant TC as TorrentController
    participant R as Redis (Queue & Dedup Set)
    participant Worker as API Background Sub-Worker
    participant TR as TaskRepository
    Client->>TC: GET /torrents/{hash}
    TC->>R: sadd("torrent:queue:pending_set", hash) & lpush("torrent:queue:pending_list", hash)
    TC-->>Client: 200 OK (Instant Response - Zero CouchDB Task Writes)
    Worker->>R: rpop("torrent:queue:pending_list") & srem(...)
    Worker->>TR: Check / Create Tasks Asynchronously
```

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | New `TaskQueueService` / Redis queue helpers, FastAPI lifespan background sub-worker, removed synchronous task creation from `TorrentController`. |
| stored data | None (Task documents created asynchronously by background worker). |
| readers | `GET /torrents/{infohash}` (now purely read-only). |

```mermaid
erDiagram
    RedisQueue ||--o{ TaskRepository : "reconciles tasks asynchronously"
```

New: Redis-backed FIFO queue service, API background worker loop. One-way constraints: none.

## Surface

| Route / Component | In | Out | Status | Who |
| --- | --- | --- | --- | --- |
| `GET /torrents/:hash` | `hash` (path), `trackers` (query optional) | `TorrentDetailResponse` schema (with zero task write latency) | `200 OK`, `422 Unprocessable Entity` | Anyone |

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| Asynchronous task reconciliation via Redis FIFO queue | Redis List + Set deduplication consumed by API lifespan background task | Synchronous task creation inside `GET /torrents/{hash}` (rejected: causes high latency, MVCC CouchDB conflicts, and task duplication). |

- Nothing else in this change is hard to reverse

## Criteria

### S1: Asynchronous Task Queue & Reconciliation (P1)

As a system operator, I want torrent task creation to be decoupled from read requests via a unique Redis FIFO queue processed by an asynchronous background worker.

**Acceptance Criteria**

1. WHEN `GET /torrents/{hash}` is called THEN the system SHALL return `200 OK` **without performing any synchronous task creation or write operations on CouchDB for tasks**, and enqueue the `info_hash` in Redis.
2. WHEN an `info_hash` is enqueued multiple times concurrently while pending THEN the Redis deduplication mechanism SHALL ensure it is enqueued exactly once in the FIFO queue.
3. WHEN the API background sub-worker runs THEN it SHALL consume `info_hash` entries from the Redis FIFO queue in order and reconcile/create missing task documents in CouchDB.

## Out of scope

| Excluded | Why |
| --- | --- |
| Changing worker task claiming protocol (`POST /worker/tasks/claim`) | Workers continue claiming tasks from CouchDB via existing endpoints. |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Redis queue data structure | Redis List (`LPUSH`/`RPOP`) + Set (`SADD`) for uniqueness | Standard, atomic, high-performance FIFO queue with O(1) deduplication | n (open question) |
| Background worker execution | FastAPI lifespan event loop (`asyncio.create_task`) | Runs natively inside the FastAPI process lifecycle without external daemon overhead | n (open question) |

**Open questions:**
1. Do you prefer combining a Redis List and Set for deduplication + FIFO, or a Redis Sorted Set (scored by timestamp)?
2. Should the background sub-worker run inside the FastAPI process lifespan, or as a separate script/worker process? (Recommendation: FastAPI process lifespan for simplicity, or separate script if multiple API replicas scale).

## Differences from the source

None - strictly implements asynchronous task queuing and reconciliation.

## Sources

- User prompt - binding - remove task creation from `GET /torrents/{hash}`, register infohash uniquely in Redis FIFO queue, and process via API sub-worker.
