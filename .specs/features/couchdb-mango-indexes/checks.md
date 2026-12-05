# CouchDB Mango indexes checks

Build: `poetry run ruff check torrent_stats/`; `poetry run ruff format --check torrent_stats/`; `poetry run mypy torrent_stats/`
Run db: `poetry run pytest tests/test_db_indexes.py -v --no-cov`
Live: `poetry run python scripts/check_indexes.py`
Plan: `.specs/features/couchdb-mango-indexes/plan.md`

6 checks in 1 slice · 1 one-way door · 0 open, of which 0 block

## Checks

### S1 - The three selector banks are index-backed

**C1** - `TrackerStatsRepository` instantiation ensures both index definitions: `by_info_hash` on `["info_hash"]` and `by_info_hash_and_tracker_url` on `["info_hash", "tracker_url"]` (AC 1 and the mid-build Landing row)
Proof: run db | tests/test_db_indexes.py::test_tracker_stats_repository_ensures_selected_indexes PASSED

**C2** - `TaskRepository` instantiation ensures `by_info_hash` on `["info_hash"]` (AC 2)
Proof: run db | tests/test_db_indexes.py::test_task_repository_ensures_selected_indexes PASSED

**C3** - `WorkerKeyRepository` instantiation ensures `by_key_hash` on `["key_hash"]` (AC 3)
Proof: run db | tests/test_db_indexes.py::test_worker_key_repository_ensures_selected_indexes PASSED

**C4** - When the database already lists the index under the expected ddoc with the requested fields, `ensure_json_index` does not POST or DELETE anything; when the definition differs (fields or ddoc), it deletes and recreates (AC 4)
Proof: run db | tests/test_db_indexes.py::test_ensure_json_index_skips_when_already_listed PASSED
Proof: run db | tests/test_db_indexes.py::test_ensure_json_index_recreates_when_definition_differs PASSED

**C5** - A failing `_index` listing or create does not break the call: `ensure_json_index` swallows and logs at debug (AC 5)
Proof: run db | tests/test_db_indexes.py::test_ensure_json_index_swallows_failure PASSED

**C6** - Against the live CouchDB, the three banks list exactly one index each with their fields, and probe `_find` on `info_hash`/`key_hash` answers with no warning field (AC 6)
Proof: `poetry run python scripts/check_indexes.py`

## Coverage

| Set (size) | Member -> proof | Unproven |
| --- | --- | --- |
| repos that ensure indexes (3) | `TrackerStatsRepository` C1 · `TaskRepository` C2 · `WorkerKeyRepository` C3 | - |
| index definitions ensured (4) | trackers `by_info_hash` C1 · trackers `by_info_hash_and_tracker_url` C1 · tasks `by_info_hash` C2 · worker keys `by_key_hash` C3 | - |
| idempotency, AC 4 (3 banks) | trackers C1 + C4 · tasks C2 + C4 · worker keys C3 + C4 | - |
| definition drift, C4 follow-up (2) | wrong fields -> delete + recreate C4 · same fields, other ddoc -> recreate C4 | - |
| live banks, AC 6 (4) | `torrent_trackers_stats/by_info_hash` C6 · `torrent_trackers_stats/by_info_hash_and_tracker_url` C6 · `torrent_stats_tasks/by_info_hash` C6 · `torrent_stats/by_key_hash` C6 | - |
| failure swallow, AC 5 (2 failure points) | `_index` listing C5 · index create POST C5 | - |

## Swept

- validation: n/a - ddoc/index names and fields are internal constants, not user input
- failure modes: C5 - ensure failures are swallowed and logged at debug, mirroring `ensure_view_exists`
- idempotency: C4 - an exact listing skips both the create POST and the delete; a mismatched definition is deleted and recreated once, then skips on every future init
- authorization: existing - `_index` writes use the same configured admin URL every other client write uses; no new route or caller
- concurrency: existing - CouchDB rejects or no-ops duplicate `_index` POSTs for an identical ddoc and name, so concurrent repository inits converge on one index
- data lifecycle: C4, C6 - index metadata persists in the database and is re-detected from the `_index` listing on every init, creating no churn
- dependency failure: C5
- state transitions: n/a - no state machine or document status is touched
- observability: existing - `ensure_json_index` logs at debug on swallow, mirroring `ensure_view_exists`

## Handoff

- **Settled mid-build:** none
- **Dispatched:** Verifier at `5d36cd7` (no screens sub-agent - no criterion cites a capture)
- **Boundary:** S1 closed - C1-C6 green at the ensure commit (unit) and the live run 2x green
- **Abandoned:** one mock-shape first tried for repo unit tests (bind the real `ensure_json_index` logic through a per-repo mocked db) - tests then proved wiring only at one layer each; split into repo wiring tests + client behavior tests
- **Committed alongside:** `.specs/features/torrent-tasks-endpoint/proofs.md` refresh at `e1cae1b` (stale artifact from the previous feature's final proof run) came inside the boundary commit; it touches no test
- **Walked:** n/a - no capture and no screen in this feature
