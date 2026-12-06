# fix-task-claim-loop proofs

**HEAD**: 8c4e511
**Tree**: clean
**Shell**: /bin/sh
**Result**: 29 pass, 0 fail

| Check | Proof | Result |
| --- | --- | --- |
| C1 | `run unit / test_get_torrent_tasks_returns_every_task_including_scrape_torrent PASSED` | pass |
| C2 | `run unit / test_task_repository_find_by_info_hash_pages_every_row_beyond_25 PASSED` | pass |
| C2 | `run unit / test_client_list_by_prefix_returns_every_row_under_prefix PASSED` | pass |
| C3 | `run unit / test_task_repository_find_by_info_hash_empty_without_full_scan PASSED` | pass |
| C4 | `run unit / test_tracker_stats_repository_find_by_info_hash_returns_every_row PASSED` | pass |
| C4 | `run unit / test_claim_response_contains_every_tracker_of_the_hash PASSED` | pass |
| C5 | `run unit / test_get_torrent_lists_every_tracker_stat PASSED` | pass |
| C6 | `run unit / test_reconcile_prunes_duplicate_stats_tasks_with_unrelated_ids_by_tracker_url PASSED` | pass |
| C7 | `run unit / test_upload_with_task_id_completes_claimed_task_and_every_other_scrape_torrent PASSED` | pass |
| C8 | `run unit / test_upload_with_missing_task_id_still_completes_hash_tasks PASSED` | pass |
| C9 | `run unit / test_upload_without_task_id_completes_every_scrape_torrent PASSED` | pass |
| C10 | `run unit / test_upload_with_no_registered_task_creates_exactly_one_completed PASSED` | pass |
| C11 | `run unit / test_find_claimable_ranges_exclude_completed_status PASSED` | pass |
| C12 | `run unit / test_worker_task_fail_success PASSED` | pass |
| C13 | `run unit / test_worker_upload_torrent_full PASSED` | pass |
| C13 | `run unit / test_worker_unauthorized PASSED` | pass |
| C13 | `run unit / test_upload_with_invalid_info_hash_returns_422 PASSED` | pass |
| C14 | `run go / PASS: TestUploadTorrentSendsTaskID` | pass |
| C15 | `run unit / test_reconcile_keeps_completed_and_deletes_other_scrape_torrent_tasks PASSED` | pass |
| C16 | `run unit / test_reconcile_keeps_newest_scrape_torrent_and_deletes_older_ones PASSED` | pass |
| C17 | `run unit / test_reconcile_deletes_and_recreates_claimed_scrape_torrent_after_lease_expiry PASSED` | pass |
| C17 | `run unit / test_reconcile_keeps_claimed_scrape_torrent_within_lease PASSED` | pass |
| C18 | `run unit / test_reconcile_prunes_duplicate_stats_tasks_beyond_the_25_window PASSED` | pass |
| C19 | `run unit / test_reconcile_creates_stats_task_once_per_tracker_url PASSED` | pass |
| C20 | `run unit / test_reconcile_second_pass_reports_created_zero_deleted_zero PASSED` | pass |
| Build | `poetry run ruff check torrent_stats/` | pass |
| Build | `poetry run ruff format --check torrent_stats/` | pass |
| Build | `poetry run mypy torrent_stats/` | pass |
| Build | `cd worker && go test ./...` | pass |

## Output

`Run unit` - exit 0

```
torrent_stats/services/storage/ftp.py                  24     15    38%   12-16, 19-25, 28-34
torrent_stats/services/storage/local.py                30      1    97%   39
torrent_stats/services/storage/manager.py              45      2    96%   26, 71
torrent_stats/services/storage/s3.py                   40      1    98%   24
torrent_stats/services/task_queue.py                   40      0   100%
torrent_stats/services/task_reconciler.py              71      0   100%
torrent_stats/settings.py                              90      5    94%   69, 74-75, 80-81
---------------------------------------------------------------------------------
TOTAL                                                1364     92    93%
Required test coverage of 90% reached. Total coverage: 93.26%
======================== 126 passed, 1 warning in 1.52s ========================
/Users/douglas.paz/Library/Caches/pypoetry/virtualenvs/torrent-stats-4ItYZT-F-py3.15/lib/python3.15/site-packages/pytest_asyncio/plugin.py:306: PytestDeprecationWarning: The configuration option "asyncio_default_fixture_loop_scope" is unset.
The event loop scope for asynchronous fixtures will default to the fixture scope. Future versions of pytest-asyncio will default the loop scope for asynchronous fixtures to "function" scope. Set the default fixture loop scope explicitly in order to avoid unexpected behavior in the future. Valid fixture loop scopes are: "function", "class", "module", "package", "session". Set it to "fixture-scope" to keep the current behavior.

  warnings.warn(PytestDeprecationWarning(_DEFAULT_FIXTURE_LOOP_SCOPE_UNSET))
```

`Run go` - exit 0

```
=== RUN   TestParseConfig_InvalidScrapeTimeout
--- PASS: TestParseConfig_InvalidScrapeTimeout (0.00s)
=== RUN   TestParseConfig_FlagPrecedenceOverEnv
--- PASS: TestParseConfig_FlagPrecedenceOverEnv (0.00s)
=== RUN   TestParseConfig_MissingMandatory
--- PASS: TestParseConfig_MissingMandatory (0.00s)
=== RUN   TestParseConfig_DefaultHTTPTimeout
--- PASS: TestParseConfig_DefaultHTTPTimeout (0.00s)
=== RUN   TestParseConfig_HTTPTimeoutWithFlag
--- PASS: TestParseConfig_HTTPTimeoutWithFlag (0.00s)
=== RUN   TestParseConfig_HTTPTimeoutWithEnv
--- PASS: TestParseConfig_HTTPTimeoutWithEnv (0.00s)
PASS
ok  	github.com/betorbr/torrent-stats-worker	(cached)
?   	github.com/betorbr/torrent-stats-worker/tasks	[no test files]
```
