# Task Architecture Refactoring: Redis Sorted Set Queue & Asynchronous Task Reconciliation Tasks

**Status**: Approved
**Approved**: 2026-11-29 - user: "revise o plano e crie as tarefas com detalhes"

## Test Coverage Matrix

| Code Layer | Required Test Type | Minimum Coverage |
| --- | --- | --- |
| Task Queue Service (`torrent_stats/services/task_queue.py`) | unit | 90% |
| Task Reconciler Service (`torrent_stats/services/task_reconciler.py`) | unit, integration | 90% |
| Torrent Controller (`torrent_stats/controllers/torrents.py`) | unit, integration | 90% |
| FastAPI Lifespan & Main (`torrent_stats/interfaces/api/main.py`) | unit, integration | 90% |

## Gate Check Commands

| Type | Command |
| --- | --- |
| Quick | `poetry run pytest tests/test_task_queue.py tests/test_task_reconciler.py` |
| Full | `poetry run pytest` |
| Build | `poetry run ruff check torrent_stats/ tests/ && poetry run ruff format --check torrent_stats/ tests/ && poetry run mypy torrent_stats/ && poetry run pytest --cov-fail-under=90` |

## Execution Plan

### Phase 1: Redis Queue & Reconciliation Service
- **T1: Redis Task Queue Service (`TaskQueueService`)** (`torrent_stats/services/task_queue.py`, `tests/test_task_queue.py`)
  - Depends on: none
  - Tests: unit
  - Gate: Build
- **T2: Asynchronous Task Reconciler (`TaskReconcilerService`)** (`torrent_stats/services/task_reconciler.py`, `tests/test_task_reconciler.py`)
  - Depends on: T1
  - Tests: unit, integration
  - Gate: Build

### Phase 2: Decoupled Controller & API Lifespan Sub-Worker
- **T3: Decouple `TorrentController.get_torrent` to Read-Only with Queue Enqueue** (`torrent_stats/controllers/torrents.py`, `torrent_stats/interfaces/api/depends.py`, `tests/test_api_torrents.py`)
  - Depends on: T1, T2
  - Tests: unit, integration
  - Gate: Build
- **T4: Background Sub-Worker in FastAPI Lifespan Loop** (`torrent_stats/interfaces/api/main.py`, `tests/test_main.py`)
  - Depends on: T3
  - Tests: unit, integration
  - Gate: Build

**Build**: `poetry run ruff check torrent_stats/ tests/ && poetry run ruff format --check torrent_stats/ tests/ && poetry run mypy torrent_stats/ && poetry run pytest --cov-fail-under=90`

## Task Breakdown

### T1: Redis Task Queue Service (`TaskQueueService`)

- **Scope**: Implement `TaskQueueService` wrapping Redis client with `enqueue(info_hash: str) -> bool` using `ZADD` with `nx=True` and score `time.time()`, `dequeue() -> str | None` using `ZPOPMIN ... 1`, `size() -> int` (`ZCARD`), and `clear() -> int`.
- **Where**: `torrent_stats/services/task_queue.py`, `tests/test_task_queue.py`
**Tests**: unit
**Gate**: Build
- **Done when**:
  1. `enqueue(info_hash)` atomically adds member with `NX=True` (returns `True` on new, `False` on already present).
  2. `dequeue()` atomically pops the member with lowest score via `ZPOPMIN`, ensuring FIFO order and zero-race single delivery.
  3. Unit tests pass with >=90% coverage.
- **Commit**: `feat(queue): implement Redis Sorted Set TaskQueueService with atomic ZADD NX and ZPOPMIN`

### T2: Asynchronous Task Reconciler (`TaskReconcilerService`)

- **Scope**: Extract task creation logic from `TorrentController` into `TaskReconcilerService.reconcile(info_hash: str)`. Checks existing tasks in CouchDB and creates missing `scrape_torrent` or `scrape_stats` tasks asynchronously.
- **Where**: `torrent_stats/services/task_reconciler.py`, `tests/test_task_reconciler.py`
**Tests**: unit, integration
**Gate**: Build
- **Done when**:
  1. `reconcile(info_hash)` checks existing tasks in CouchDB and only creates missing `scrape_torrent` or `scrape_stats` tasks.
  2. Does not spawn duplicate tasks if an active or completed task already exists.
  3. Unit and integration tests pass with >=90% coverage.
- **Commit**: `feat(reconciler): implement TaskReconcilerService for asynchronous task evaluation`

### T3: Decouple `TorrentController.get_torrent` to Read-Only with Queue Enqueue

- **Scope**: Remove synchronous task creation from `TorrentController.get_torrent()`. Inject `TaskQueueService` to atomically enqueue `info_hash` on request, making `GET /torrents/{hash}` strictly read-only with zero CouchDB task write latency.
- **Where**: `torrent_stats/controllers/torrents.py`, `torrent_stats/interfaces/api/depends.py`, `tests/test_api_torrents.py`
**Tests**: unit, integration
**Gate**: Build
- **Done when**:
  1. `GET /torrents/{hash}` performs zero write operations to CouchDB for tasks.
  2. The requested `info_hash` is enqueued into the Redis Sorted Set task queue.
  3. Unit and integration tests pass with >=90% coverage.
- **Commit**: `refactor(controller): decouple task creation from GET /torrents to read-only with Redis queue enqueue`

### T4: Background Sub-Worker in FastAPI Lifespan Loop

- **Scope**: Integrate an asyncio background worker task into FastAPI's `lifespan` in `torrent_stats/interfaces/api/main.py`. The worker continuously dequeues `info_hash` from `TaskQueueService` and invokes `TaskReconcilerService.reconcile()`. Gracefully stops on app shutdown.
- **Where**: `torrent_stats/interfaces/api/main.py`, `tests/test_main.py`
**Tests**: unit, integration
**Gate**: Build
- **Done when**:
  1. FastAPI app starts the background task loop on startup and cancels/awaits it gracefully on shutdown.
  2. The background worker consumes enqueued hashes and reconciles tasks.
  3. All tests pass with >=90% coverage.
- **Commit**: `feat(api): start background task reconciliation sub-worker in FastAPI lifespan`

## Checks

**C1** - GET /torrents/{hash} does not write tasks to CouchDB and enqueues hash to Redis (S1.1)
Proof: `poetry run pytest tests/test_api_torrents.py -k test_get_torrent_read_only_enqueues_task --no-cov`
**C2** - TaskQueueService deduplicates concurrent enqueues using NX (S1.2)
Proof: `poetry run pytest tests/test_task_queue.py -k test_task_queue_dedup_nx --no-cov`
**C3** - TaskQueueService atomic FIFO dequeue pops each item exactly once (S1.3)
Proof: `poetry run pytest tests/test_task_queue.py -k test_task_queue_fifo_zpopmin --no-cov`
**C4** - Background sub-worker consumes queue and reconciles tasks in CouchDB (S1.4)
Proof: `poetry run pytest tests/test_task_reconciler.py -k test_reconcile_creates_missing_tasks --no-cov`
