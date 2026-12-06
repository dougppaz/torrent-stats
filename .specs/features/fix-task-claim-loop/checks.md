# Fix task claim loop checks

Build: `poetry run ruff check torrent_stats/`; `poetry run ruff format --check torrent_stats/`; `poetry run mypy torrent_stats/`; `cd worker && go test ./...`
Run unit: `poetry run pytest tests -v`
Run go: `cd worker && go test ./... -v`
Plan: `.specs/features/fix-task-claim-loop/plan.md`

## Intent

Backend only (no captures/screens): Mango `_find` default limit of 25 hides `scrape_torrent`
tasks behind the first 25 `_id`s — worker rescrapes in an infinite loop, `/tasks` is blind, the
tasks database bloats. The plan (approved) fixes the listing (complete pagination, field
identity), makes the upload complete the claimed task by id plus every other `scrape_torrent`
task of the hash, and gives the reconciler consolidation rules so runs converge.

21 checks in 3 slices · 1 one-way door · 0 open, of which 0 block

## Checks

### S1 - Complete listing (P1)

**C1** - `GET /torrents/{hash}/tasks` returns all 33 tasks (30 stats + 3 torrent), including `scrape_torrent` (AC S1.1)
Proof: run unit | test_get_torrent_tasks_returns_every_task_including_scrape_torrent PASSED

**C2** - `TaskRepository.find_by_info_hash` returns exactly N rows for N > 25, paging via a `_all_docs` prefix scan (AC S1.2)
Proof: run unit | test_task_repository_find_by_info_hash_pages_every_row_beyond_25 PASSED
Proof: run unit | test_client_list_by_prefix_returns_every_row_under_prefix PASSED

**C3** - Empty match returns `[]` with no full-database scan fallback (AC S1.3)
Proof: run unit | test_task_repository_find_by_info_hash_empty_without_full_scan PASSED

**C4** - 30 tracker docs → `TrackerStatsRepository.find_by_info_hash` returns 30 and a claim response carries 30 tracker URLs (AC S1.4)
Proof: run unit | test_tracker_stats_repository_find_by_info_hash_returns_every_row PASSED
Proof: run unit | test_claim_response_contains_every_tracker_of_the_hash PASSED

**C5** - `GET /torrents/{hash}` `tracker_stats` lists every tracker of the hash (AC S1.5)
Proof: run unit | test_get_torrent_lists_every_tracker_stat PASSED

**C6** - Matching is by fields, never by `_id` parsing — two stats tasks with the same `tracker_url` and wildly different ids are deduped (AC S1.6, AD-003)
Proof: run unit | test_reconcile_prunes_duplicate_stats_tasks_with_unrelated_ids_by_tracker_url PASSED

### S2 - Upload completes by id and idempotently for the hash (P2)

**C7** - Upload with `task_id=T` marks T `completed` plus every other `scrape_torrent` of the hash — `pending`, `claimed` (active lease) and `failed` — with 201 (AC S2.1)
Proof: run unit | test_upload_with_task_id_completes_claimed_task_and_every_other_scrape_torrent PASSED

**C8** - Upload with a `task_id` that no longer exists still completes the hash tasks and returns 201, no 404 (AC S2.2)
Proof: run unit | test_upload_with_missing_task_id_still_completes_hash_tasks PASSED

**C9** - Upload without `task_id` (legacy worker) completes every `scrape_torrent` of the hash, 201 (AC S2.3)
Proof: run unit | test_upload_without_task_id_completes_every_scrape_torrent PASSED

**C10** - Upload for a hash with no registered `scrape_torrent` creates exactly one `completed` — a second upload does not duplicate it (AC S2.4)
Proof: run unit | test_upload_with_no_registered_task_creates_exactly_one_completed PASSED

**C11** - A completed task is never claimable again: `find_claimable` queries only pending/claimed/scraping ranges with lease bound (AC S2.5)
Proof: run unit | test_find_claimable_ranges_exclude_completed_status PASSED

**C12** - Fail path preserved: `POST /worker/tasks/{task_id}/fail` sets `failed` + `error_message` (AC S2.6; existing guard)
Proof: run unit | test_worker_task_fail_success PASSED

**C13** - Upload response shape unchanged: `201 ActionSuccessResponse(status="success", info_hash=...)`, no `task_id` → 401 without `X-Worker-Key`, invalid `info_hash` → 422 (AC S2.7; existing guard for 401)
Proof: run unit | test_worker_upload_torrent_full PASSED
Proof: run unit | test_worker_unauthorized PASSED
Proof: run unit | test_upload_with_invalid_info_hash_returns_422 PASSED

**C14** - Go worker sends the claim's `task_id` in the upload multipart form (Landing door; AC S2.7)
Proof: run go | PASS: TestUploadTorrentSendsTaskID

### S3 - Reconciler dedup beyond the window (P3)

**C15** - AD-005 r1: > 1 `scrape_torrent` with a completed one → keep the `completed`, delete the others (AC S3.1)
Proof: run unit | test_reconcile_keeps_completed_and_deletes_other_scrape_torrent_tasks PASSED

**C16** - AD-005 r2: > 1 `scrape_torrent`, none completed → keep the newest by `created_at`, delete the rest (AC S3.2)
Proof: run unit | test_reconcile_keeps_newest_scrape_torrent_and_deletes_older_ones PASSED

**C17** - Current expire→delete→recreate preserved for the single expired claimed/failed task (AC S3.3; existing guard + non-expired kept)
Proof: run unit | test_reconcile_deletes_and_recreates_claimed_scrape_torrent_after_lease_expiry PASSED
Proof: run unit | test_reconcile_keeps_claimed_scrape_torrent_within_lease PASSED

**C18** - > 1 `scrape_stats` per `tracker_url` in the complete listing → keep the newest, delete the others, beyond the 25-window (AC S3.4)
Proof: run unit | test_reconcile_prunes_duplicate_stats_tasks_beyond_the_25_window PASSED

**C19** - A tracker doc without a stats task → creates exactly 1 `pending`; a second reconcile creates nothing (AC S3.5)
Proof: run unit | test_reconcile_creates_stats_task_once_per_tracker_url PASSED

**C20** - Second reconcile on a converged hash logs `created=0` and `deleted=0` (AC S3.6)
Proof: run unit | test_reconcile_second_pass_reports_created_zero_deleted_zero PASSED

## Coverage

| Set (size) | Member -> proof | Unproven |
| --- | --- | --- |
| `POST /worker/torrents` statuses (3) | 201 C7/C9/C10/C13 · 422 C13 · 401 C13 | - |
| Landing door: upload `task_id` (2 forms) | present C7 · absent C9 | - |
| statuses completed by upload (3) | `pending` C7 · `claimed` in-lease C7 · `failed` C7 | - |
| reconciler scrape_torrent consolidation (3 cases) | >1 + completed C15 · >1 none completed C16 · single expired C17 | - |
| reconciler scrape_stats rules (3 cases) | duplicate prune C18 · create-missing-once C19 · converged second pass C20 | - |
| listing consumers (4) | tasks endpoint C1 · upload controller C7 · claim trackers C4 · torrents detail C5 | - |
| AD-003 field identity (3 examples) | dedup unrelated ids C6 · claim by tracker doc fields C4 · upload completes by `task_type` field C7 | - |
| Go worker upload contract (2) | sends `task_id` C14 · legacy absence tolerated C9 (API side) | - |

## Swept

- validation: C13 (invalid `info_hash` → 422 unchanged); `task_id` is optional free-form (no new validation — tolerated per C8)
- failure modes: C8 (id consolidated mid-scrape → idempotent 201)
- idempotency: C10 (upload twice → one doc), C19 (reconcile twice → one create), C20 (second pass `created=0 deleted=0`)
- authorization: existing - `verify_worker_key` guard on `POST /worker/torrents` (C13 proof)
- concurrency: existing - `CouchDBClient.save_doc` conflict retry (tests/test_client.py::test_save_doc_conflict_retry); consolidation deletes are reconciler-owned and tolerated by C8
- data lifecycle: C15-C18 (duplicates pruned by reconciliation; no TTL claimed)
- dependency failure: existing - scan errors propagate to handler as today (no new swallowing); Redis enqueue failure path unchanged (test_task_queue)
- state transitions: C11, C15, C16, C17
- observability: C20 (reconciler counter logs); upload logging unchanged

## Handoff

- **Settled mid-build:** none
- **Dispatched:** Verifier - self-verified (degraded: no sub-agent mechanism), HEAD 8c4e511, returned; screens sub-agent - n/a (no captures)
- **Boundary:** spec at `9007303` · S1 closed at `87a1557` · S2 closed at `c3e0ea7` · S3 closed at `a44c9d9` · verifier fix at `8c4e511`
- **Abandoned:** a test premise for the generic-prefix branch of `list_by_prefix` — a prefix ending in `-` keeps the dash-replacement semantics (endkey `prefix[:-1] + "."`); the generic-prefix test now uses a non-dash prefix (else branch)
- **Walked:** none - backend only, no captures/screens in this feature
