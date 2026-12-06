# Fix task claim loop verification

**Verdict**: PASS
**Proofs**: `proofs.md` at 8c4e511 (29 pass, 0 fail; Build line green: ruff, ruff-format, mypy, go test)
**Verifier**: self-verified (degraded - no sub-agent mechanism in this environment)

## Checks

| Check | Test | Holds |
| --- | --- | --- |
| C1 | `tests/test_api_torrents.py` `test_get_torrent_tasks_returns_every_task_including_scrape_torrent` | yes - asserts 33 items, 3 `scrape_torrent` across statuses |
| C2 | `tests/test_repository.py` `test_task_repository_find_by_info_hash_pages_every_row_beyond_25` + `tests/test_client.py` `test_client_list_by_prefix_returns_every_row_under_prefix` | yes - first proves the repo returns all rows the listing yields (any slice added would fail), second pins the client call to `_all_docs` with exact startkey/endkey kwargs (a server-default-limit regression on Mango would fail this exact-kwargs assertion) |
| C3 | `tests/test_repository.py` `test_task_repository_find_by_info_hash_empty_without_full_scan` | yes - returns `[]` and asserts the old mango/full-scan paths are not called |
| C4 | `tests/test_repository.py` `test_tracker_stats_repository_find_by_info_hash_returns_every_row` + `tests/test_api_worker.py` `test_claim_response_contains_every_tracker_of_the_hash` | yes - 30 rows in, 30 URLs out on the claim response |
| C5 | `tests/test_api_torrents.py` `test_get_torrent_lists_every_tracker_stat` | yes - response `tracker_stats` carries all 30 tracker docs |
| C6 | `tests/test_task_reconciler.py` `test_reconcile_prunes_duplicate_stats_tasks_with_unrelated_ids_by_tracker_url` | yes - two stats tasks with unrelated id shapes share `tracker_url`; only the older (field-matched) is deleted; id-based matching would leave both or delete the wrong one |
| C7 | `tests/test_api_worker.py` `test_upload_with_task_id_completes_claimed_task_and_every_other_scrape_torrent` | yes - in-flight `claimed` task with active lease, `pending` and `failed` all asserted `completed`; `update_task_status` not called when the id is inside the listing |
| C8 | `tests/test_api_worker.py` `test_upload_with_missing_task_id_still_completes_hash_tasks` | yes - consolidated-away id routed to `update_task_status` exactly once, hash tasks completed, 201 |
| C9 | `tests/test_api_worker.py` `test_upload_without_task_id_completes_every_scrape_torrent` | yes - legacy shape completes all, no direct update |
| C10 | `tests/test_api_worker.py` `test_upload_with_no_registered_task_creates_exactly_one_completed` | yes - two consecutive uploads leave exactly one distinct completed doc |
| C11 | `tests/test_repository.py` `test_find_claimable_ranges_exclude_completed_status` | yes (after finding F1) - a completed row leaked into a pending range is rejected by the status guard; ranges still pending/claimed/scraping with ISO lease cutoff |
| C12 | `tests/test_api_worker.py` `test_worker_task_fail_success` | yes - unchanged fail path (pre-existing guard) |
| C13 | `tests/test_api_worker.py` `test_worker_upload_torrent_full` + `test_worker_unauthorized` + `test_upload_with_invalid_info_hash_returns_422` | yes - 201 shape unchanged; 401 without key; 422 invalid hash |
| C14 | `worker/client_test.go` `TestUploadTorrentSendsTaskID` + `TestUploadTorrentWithoutTaskIDDoesNotSendField` | yes - multipart carries `task_id` from the claim; absence tolerated |
| C15 | `tests/test_task_reconciler.py` `test_reconcile_keeps_completed_and_deletes_other_scrape_torrent_tasks` | yes - completed kept, both non-completed deleted (production 4+1 case shape), stats creation still happens |
| C16 | `tests/test_task_reconciler.py` `test_reconcile_keeps_newest_scrape_torrent_and_deletes_older_ones` | yes - newest kept (created_at), middle+oldest deleted, no recreation while newest valid |
| C17 | `tests/test_task_reconciler.py` `test_reconcile_deletes_and_recreates_claimed_scrape_torrent_after_lease_expiry` + `test_reconcile_keeps_claimed_scrape_torrent_within_lease` | yes - expire→delete→recreate preserved; in-lease task untouched |
| C18 | `tests/test_task_reconciler.py` `test_reconcile_prunes_duplicate_stats_tasks_beyond_the_25_window` | yes - shuffled 30 tasks / 15 trackers, exactly 15 deletions, survivors are the newest per `tracker_url` |
| C19 | `tests/test_task_reconciler.py` `test_reconcile_creates_stats_task_once_per_tracker_url` | yes - evolving store: first run creates 1, second run creates nothing |
| C20 | `tests/test_task_reconciler.py` `test_reconcile_second_pass_reports_created_zero_deleted_zero` | yes - first pass logs `created=2`, second `created=0 deleted=0`, store size unchanged |
| C21 | (row merged into C13) `test_upload_with_invalid_info_hash_returns_422` | yes |

## Findings

| Finding | Evidence | Fix | Closed |
| --- | --- | --- | --- |
| F1 - C11's proof was structural only (three view ranges asserted), so a completed task leaked back through a range would still be claimable | verifier lens over `tests/test_repository.py::test_find_claimable_ranges_exclude_completed_status` - the criterion "a completed task is never claimable again" needs a mechanism, per the plan's guarantee rule | harden `TaskRepository.find_claimable` with a per-range status guard (`row.doc.get("status") == status`), applied to the view path and the full-scan fallback; test now feeds a leaked `completed` row and asserts it is rejected | 8c4e511 - the strengthened `test_find_claimable_ranges_exclude_completed_status` |
| F2 - `list_by_prefix` first test premise was wrong (a `-`-terminated prefix keeps dash-replacement semantics) | builder handoff note; generic-prefix branch needs a non-dash prefix | corrected the test to use a non-dash prefix so the `prefix + "\uffff"` branch is the one exercised | 87a1557 - `test_client_list_by_prefix_generic_prefix_uses_high_endkey` |

## Own examples (verifier, throwaway - not committed)

- **Upload for a hash whose listing holds ONLY stats tasks** → exactly one `completed` `scrape_torrent` created; the stats task untouched (C10 generalized). PASSED.
- **AD-005 r2 with the NEWEST task expired** (claimed lease elapsed) → both older and newest deleted, one fresh `pending` created (A2 order: consolidate, then expiry on survivor). PASSED.
- **Hash prefix collision** (`hash A` = strict prefix of `hash B`) → `_all_docs` range `task-<A>-` … `task-<A>.` excludes every `task-<B>-…` document (hex digits sort above `'.'`), no cross-hash leakage. PASSED.

## Notes

- One throwaway harness failure (Python 3.15 removed `asyncio.coroutine`) was the verifier's test scaffolding, not product code; product behaviour passed on all three examples.
- The `Reconciliation finished … created/deleted/kept` counters required by AC S3.6 exist in production (rc9, feature `reconciliation-logging`) but not on `main`; they were implemented here so the criterion is provable on this branch. Kept identical to the rc9 shape to avoid conflicts when branches converge.
- Departures from the binding source are those recorded in the plan's `## Differences from the source` (AD-003/AD-004/AD-005) - approved, no new departures found.
