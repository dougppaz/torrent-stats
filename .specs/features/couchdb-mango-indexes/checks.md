# CouchDB Mango indexes checks

Build: `poetry run ruff check torrent_stats/`; `poetry run ruff format --check torrent_stats/`; `poetry run mypy torrent_stats/`
Run db: `poetry run pytest tests/test_db_indexes.py -v --no-cov`
Live: `poetry run python scripts/check_indexes.py`
Plan: `.specs/features/couchdb-mango-indexes/plan.md`

6 checks in 1 slice · 1 one-way door · 0 open, of which 0 block

## Checks

### S1 - The three selector banks are index-backed

**C1** - Instantiating `TrackerStatsRepository` against a bank without a Mango index on `info_hash` creates the JSON index on fields `["info_hash", "tracker_url"]` (AC 1)
Proof: run db | tests/test_db_indexes.py::test_tracker_stats_repository_ensures_composite_index PASSED

**C2** - Instantiating `TaskRepository` against a bank without a Mango index on `info_hash` creates the JSON index on fields `["info_hash"]` (AC 2)
Proof: run db | tests/test_db_indexes.py::test_task_repository_ensures_info_hash_index PASSED

**C3** - Instantiating `WorkerKeyRepository` against a bank without a Mango index on `key_hash` creates the JSON index on fields `["key_hash"]` (AC 3)
Proof: run db | tests/test_db_indexes.py::test_worker_key_repository_ensures_key_hash_index PASSED

**C4** - When the bank already lists the index, instantiating any of the three repositories does not POST `_index` again (AC 4)
Proof: run db | tests/test_db_indexes.py::test_ensure_skips_create_when_index_already_exists PASSED

**C5** - A failing `_index` listing or create does not break repository instantiation (AC 5)
Proof: run db | tests/test_db_indexes.py::test_ensure_failure_does_not_break_repository_init PASSED

**C6** - Against the live CouchDB, the three banks list exactly one index each with their fields, and probe `_find` on `info_hash`/`key_hash` answers with no warning field (AC 6)
Proof: `poetry run python scripts/check_indexes.py`

## Coverage

| Set (size) | Member -> proof | Unproven |
| --- | --- | --- |
| repos that ensure indexes (3) | `TrackerStatsRepository` C1 · `TaskRepository` C2 · `WorkerKeyRepository` C3 | - |
| idempotency, AC 4 (3 banks) | trackers C4 · tasks C4 · worker keys C4 | - |
| live banks, AC 6 (3) | `torrent_trackers_stats` C6 · `torrent_stats_tasks` C6 · `torrent_stats` C6 | - |
| failure swallow, AC 5 (2 failure points) | `_index` listing C5 · index create POST C5 | - |

## Swept

- validation: n/a - ddoc/index names and fields are internal constants, not user input
- failure modes: C5 - ensure failures are swallowed and logged at debug, mirroring `ensure_view_exists`
- idempotency: C4 - an index already listed skips the create POST entirely
- authorization: existing - `_index` writes use the same configured admin URL every other client write uses; no new route or caller
- concurrency: existing - CouchDB rejects or no-ops duplicate `_index` POSTs for an identical ddoc and name, so concurrent repository inits converge on one index
- data lifecycle: C4, C6 - index metadata persists in the database and is re-detected from the `_index` listing on every init, creating no churn
- dependency failure: C5
- state transitions: n/a - no state machine or document status is touched
- observability: existing - `ensure_json_index` logs at debug on swallow, mirroring `ensure_view_exists`

## Handoff

- **Settled mid-build:** none
- **Dispatched:** none yet
- **Boundary:** none yet
- **Abandoned:** none
- **Walked:** n/a - no capture and no screen in this feature
