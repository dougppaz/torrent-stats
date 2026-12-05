# Task Architecture Refactoring: Redis Sorted Set Queue & Asynchronous Task Reconciliation

**Approved**: 2026-11-29 - user: "revise o plano e crie as tarefas com detalhes"

## Problem

`GET /torrents/{infohash}` currently contains synchronous logic that evaluates and creates `scrape_torrent` and `scrape_stats` tasks directly in CouchDB. This coupling causes high read latency, CouchDB `ResourceConflict` (MVCC revision contention), and race conditions leading to duplicate task generation and infinite re-scraping loops.

When this ships, `GET /torrents/{hash}` will be purely read-only (zero synchronous task writes), registering requested info hashes into a unique Redis Sorted Set queue. An asynchronous background sub-worker running within the FastAPI API lifespan process will consume from the queue in FIFO order and reconcile tasks, eliminating request latency and task duplication.

## Shape

This builds upon Redis Sorted Sets (`ZADD` with `NX`, `ZPOPMIN`), FastAPI lifespan background tasks, and `TaskRepository` to decouple task creation from HTTP read requests.

1. **Read-Only Torrent Endpoint (`GET /torrents/{infohash}` exists)**:
   - `TorrentController.get_torrent()` fetches or creates `TorrentMetadata` (with zero CouchDB task writes) and atomically adds the `info_hash` to the Redis Sorted Set task queue using `ZADD` with the `NX` option (ensuring uniqueness and setting score to current timestamp).
2. **Redis Atomic Sorted Set Queue**:
   - Uses a single Redis Sorted Set (`torrent:queue:zset`).
   - **Enqueue (Write)**: `ZADD torrent:queue:zset NX <timestamp> <info_hash>` (Atomic O(log N) uniqueness check + insertion in one command).
   - **Dequeue (Read/Pop)**: `ZPOPMIN torrent:queue:zset 1` (Atomic O(log N) FIFO pop across competing API worker instances, guaranteeing that a popped item is claimed and executed by exactly one worker with zero race conditions).
3. **Background API Sub-Worker**:
   - A FastAPI lifespan background asyncio task continuously polls the Redis Sorted Set queue using `ZPOPMIN`, checks if tasks already exist in CouchDB, and creates necessary tasks (`scrape_torrent`, `scrape_stats`) asynchronously.

```mermaid
sequenceDiagram
    participant Client as API Client / GET /torrents/{hash}
    participant TC as TorrentController (exists)
    participant R as Redis (Sorted Set ZSET)
    participant Worker as API Background Sub-Worker
    participant TR as TaskRepository (exists)
    Client->>TC: GET /torrents/{hash}
    TC->>R: ZADD torrent:queue:zset NX <timestamp> <info_hash>
    TC-->>Client: 200 OK (Instant Response - Zero CouchDB Task Writes)
    Worker->>R: ZPOPMIN torrent:queue:zset 1 (Atomic FIFO Pop)
    Worker->>TR: Check / Create Tasks Asynchronously
```

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | New `TaskQueueService` / Redis Sorted Set helpers, FastAPI lifespan background sub-worker, removed synchronous task creation from `TorrentController`. |
| stored data | None (Task documents created asynchronously by background worker). |
| readers | `GET /torrents/{infohash}` (now purely read-only). |

```mermaid
erDiagram
    RedisSortedSet ||--o{ TaskRepository : "reconciles tasks asynchronously"
```

New: Redis Sorted Set queue service (`ZADD NX`, `ZPOPMIN`), API background worker loop. One-way constraints: none.

## Surface

| Route / Component | In | Out | Status | Who |
| --- | --- | --- | --- | --- |
| `GET /torrents/:hash` | `hash` (path), `trackers` (query optional) | `TorrentDetailResponse` schema (with zero task write latency) | `200 OK`, `422 Unprocessable Entity` | Anyone |

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| Asynchronous task reconciliation via Redis Sorted Set (`ZADD NX`, `ZPOPMIN`) | Redis Sorted Set queue consumed by API lifespan background task | Synchronous task creation inside `GET /torrents/{hash}` (rejected: causes high latency, MVCC CouchDB conflicts, and task duplication). |

- Nothing else in this change is hard to reverse

## Criteria

### S1: Asynchronous Sorted Set Task Queue & Reconciliation (P1)

As a system operator, I want torrent task creation to be decoupled from read requests via an atomic Redis Sorted Set queue processed by an asynchronous background worker.

**Acceptance Criteria**

1. WHEN `GET /torrents/{hash}` is called THEN the system SHALL return `200 OK` **without performing any synchronous task creation or write operations on CouchDB for tasks**, and atomically enqueue the `info_hash` in the Redis Sorted Set using `ZADD` with `NX`.
2. WHEN an `info_hash` is enqueued multiple times concurrently while pending THEN the Redis Sorted Set deduplication (`NX`) SHALL ensure it is enqueued exactly once with its initial timestamp.
3. WHEN multiple API instances run background sub-workers THEN `ZPOPMIN` SHALL guarantee that each enqueued `info_hash` is popped and processed by **exactly one** worker instance with zero race conditions or duplicate executions.
4. WHEN the API background sub-worker runs THEN it SHALL consume `info_hash` entries from the Redis Sorted Set FIFO queue in order and reconcile/create missing task documents in CouchDB.

## Out of scope

| Excluded | Why |
| --- | --- |
| Changing worker task claiming protocol (`POST /worker/tasks/claim`) | Workers continue claiming tasks from CouchDB via existing endpoints. |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Redis queue data structure | Redis Sorted Set (`ZADD NX` + `ZPOPMIN`) | Atomic single-command uniqueness + FIFO ordering with zero race conditions across distributed workers | y |
| Background worker execution | FastAPI lifespan event loop (`asyncio.create_task`) | Runs natively inside the FastAPI process lifecycle without external daemon overhead | y |

**Open questions:** none - all questions resolved (Sorted Set chosen, FastAPI lifespan confirmed).

## Differences from the source

None - strictly implements asynchronous task queuing via Redis Sorted Set and reconciliation.

## Sources

- User prompt & discussion - binding - remove task creation from `GET /torrents/{hash}`, use Redis Sorted Set for atomic uniqueness + FIFO (`ZADD NX` and `ZPOPMIN`), and process via FastAPI lifespan background sub-worker.
