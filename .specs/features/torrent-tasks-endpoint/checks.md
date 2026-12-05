# Torrent Tasks Endpoint checks

Build: `poetry run ruff check torrent_stats/`; `poetry run ruff format --check torrent_stats/`; `poetry run mypy torrent_stats/`
Run api: `poetry run pytest tests/test_api_torrents.py -v --no-cov`
Plan: `.specs/features/torrent-tasks-endpoint/plan.md`

2 routes in 1 slice · 1 one-way door · 0 open, of which 0 block

## Checks

### S1 - Tasks leave `/torrents/{hash}` and gain their own debug route

**C1** - `GET /torrents/{hash}` answers 200 with a body that carries no `tasks` key (AC 1)
Proof: run api | tests/test_api_torrents.py::test_get_torrent_detail_has_no_tasks_field PASSED

**C2** - `GET /torrents/{hash}/tasks` answers 200 with one JSON array entry per task document of the info hash, each with `task_id`, `task_type`, `status`, `tracker_url`, `updated_at`, `created_at` and `error_message` (AC 2)
Proof: run api | tests/test_api_torrents.py::test_get_torrent_tasks_lists_all_tasks PASSED

**C3** - `GET /torrents/{hash}/tasks` answers 200 with `[]` when the info hash has no task documents (AC 3)
Proof: run api | tests/test_api_torrents.py::test_get_torrent_tasks_returns_empty_list_when_none PASSED

**C4** - `GET /torrents/{hash}/tasks` answers 422 for an info hash that is not valid (AC 4)
Proof: run api | tests/test_api_torrents.py::test_get_torrent_tasks_invalid_info_hash_returns_422 PASSED

**C5** - `GET /torrents/{hash}` answers 422 for an info hash that is not valid (AC 1, Surface status)
Proof: run api | tests/test_api_torrents.py::test_get_torrent_invalid_info_hash PASSED

**C6** - `GET /torrents/{hash}` does not touch the task repository at all - no read, no write, no delete (AC 1, Landing door)
Proof: run api | tests/test_api_torrents.py::test_get_torrent_detail_does_not_query_task_repository PASSED

**C7** - `GET /torrents/{hash}/tasks` reports `updated_at` as the document's `updated_at`, else its `tracker_updated_at`, else its `last_attempt_at`, else `null` (AC 2, Landed with the new response mapping)
Proof: run api | tests/test_api_torrents.py::test_get_torrent_tasks_updated_at_precedence PASSED

## Coverage

| Set (size) | Member -> proof | Unproven |
| --- | --- | --- |
| `GET /torrents/{hash}` statuses (2) | 200 C1 · 422 C5 | - |
| `GET /torrents/{hash}/tasks` statuses (2) | 200 C2, C3 · 422 C4 | - |
| Landing door - task listing lives outside the detail response (1) | C1, C6 | - |
| `updated_at` precedence for a task row (4) | all three timestamps C7 · `tracker_updated_at` only C7 · `last_attempt_at` only C7 · none C7 | - |

## Swept

- validation: C4, C5 - `ValidatedInfoHash` rejects a hash that is not 40-char hex or 32-char base32
- failure modes: n/a - both routes are read-only; there is no partial write to roll back
- idempotency: existing - repeated `GET` performs no write, and `task_queue_service.enqueue` already dedups via `ZADD NX`
- authorization: existing - both routes are public reads like every other route under `/torrents`, and `verify_worker_key` guards only `/worker/*`
- concurrency: n/a - the new route reads the task documents once and returns them in repository order; it takes no lock and writes nothing
- data lifecycle: n/a - no stored document, field or index changes
- dependency failure: existing - a CouchDB read failure surfaces as 500 on every repository-backed route today; this slice adds no new dependency and no new handler
- state transitions: n/a - the task status machine is untouched; the new route only reads whatever status a document holds
- observability: n/a - no logging or metric is required by these criteria

## Handoff

- **Settled mid-build:** none
- **Dispatched:** Verifier at `de1854e` (no screens sub-agent - no criterion cites a capture) - returned round 1 with 2 findings: F1 `updated_at` precedence unproven, F2 C6 claim broader than its assertion; Verifier round 2 at `a40d348`, narrowed to the appended C7 and the reworded C6 - returned PASS
- **Boundary:** S1 closed - C1-C7 green at the commit carrying `GET /torrents/{hash}/tasks`
- **Abandoned:** none
- **Walked:** n/a - no capture and no screen in this feature
