# reconciliation-logging proofs

**HEAD**: 6de52af
**Tree**: clean
**Shell**: /bin/sh
**Result**: 17 pass, 0 fail

| Check | Proof | Result |
| --- | --- | --- |
| C1 | `run tests / tests/test_task_reconciler.py::test_reconcile_logs_summary_info_with_counters PASSED` | pass |
| C2 | `run tests / tests/test_task_reconciler.py::test_reconcile_logs_created_count_for_fresh_hash_with_tracker PASSE` | pass |
| C2 | `run tests / tests/test_task_reconciler.py::test_reconcile_logs_created_count_without_trackers PASSED` | pass |
| C2 | `run tests / tests/test_task_reconciler.py::test_reconcile_logs_kept_count_for_completed_tasks PASSED` | pass |
| C3 | `run tests / tests/test_task_reconciler.py::test_reconcile_logs_skipped_outcome_when_torrent_missing PASSED` | pass |
| C4 | `run tests / tests/test_task_reconciler.py::test_reconcile_logs_one_info_record_per_call PASSED` | pass |
| C5 | `run tests / tests/test_task_reconciler.py::test_reconcile_emits_no_summary_when_repository_raises PASSED` | pass |
| C5 | `run tests / tests/test_task_reconciler.py::test_reconcile_emits_no_summary_when_save_raises_mid_pass PASSED` | pass |
| C6 | `run tests / tests/test_task_reconciler.py::test_reconcile_logs_missing_task_creation_at_debug PASSED` | pass |
| C7 | `run tests / tests/test_task_reconciler.py::test_reconcile_logs_expired_task_creation_at_debug PASSED` | pass |
| C7 | `run tests / tests/test_task_reconciler.py::test_reconcile_logs_expired_stats_creation_at_debug PASSED` | pass |
| C7 | `run tests / tests/test_task_reconciler.py::test_reconcile_logs_expired_deletion_at_debug PASSED` | pass |
| C7 | `run tests / tests/test_task_reconciler.py::test_reconcile_logs_duplicate_deletion_at_debug PASSED` | pass |
| C8 | `run tests / tests/test_task_reconciler.py::test_reconcile_logs_nothing_but_start_and_summary_when_untouched PA` | pass |
| Build | `poetry run ruff check torrent_stats/` | pass |
| Build | `poetry run ruff format --check torrent_stats/` | pass |
| Build | `poetry run mypy torrent_stats/` | pass |

## Output

`Run tests` - exit 0

```
torrent_stats/services/storage/ftp.py                  24     15    38%   12-16, 19-25, 28-34
torrent_stats/services/storage/local.py                30      1    97%   39
torrent_stats/services/storage/manager.py              45      2    96%   26, 71
torrent_stats/services/storage/s3.py                   40      1    98%   24
torrent_stats/services/task_queue.py                   40      0   100%
torrent_stats/services/task_reconciler.py              61      0   100%
torrent_stats/settings.py                              90      5    94%   69, 74-75, 80-81
---------------------------------------------------------------------------------
TOTAL                                                1355    104    92%
Required test coverage of 90% reached. Total coverage: 92.32%
======================== 120 passed, 1 warning in 0.55s ========================
/Users/douglas.paz/Library/Caches/pypoetry/virtualenvs/torrent-stats-4ItYZT-F-py3.15/lib/python3.15/site-packages/pytest_asyncio/plugin.py:306: PytestDeprecationWarning: The configuration option "asyncio_default_fixture_loop_scope" is unset.
The event loop scope for asynchronous fixtures will default to the fixture scope. Future versions of pytest-asyncio will default the loop scope for asynchronous fixtures to "function" scope. Set the default fixture loop scope explicitly in order to avoid unexpected behavior in the future. Valid fixture loop scopes are: "function", "class", "module", "package", "session". Set it to "fixture-scope" to keep the current behavior.

  warnings.warn(PytestDeprecationWarning(_DEFAULT_FIXTURE_LOOP_SCOPE_UNSET))
```
