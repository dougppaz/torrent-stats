# reconciliation-queue-metric proofs

**HEAD**: 23fcde6
**Tree**: clean
**Shell**: /bin/sh
**Result**: 10 pass, 0 fail

| Check | Proof | Result |
| --- | --- | --- |
| C1 | `run tests / tests/test_api_metrics.py::test_metrics_reconciliation_queue_size PASSED` | pass |
| C2 | `run tests / tests/test_api_metrics.py::test_metrics_reconciliation_queue_size_empty PASSED` | pass |
| C3 | `run tests / tests/test_api_metrics.py::test_metrics_queue_size_survives_zcard_failure PASSED` | pass |
| C4 | `run tests / tests/test_api_metrics.py::test_metrics_queue_size_exposed_when_couchdb_fails PASSED` | pass |
| C4 | `run tests / tests/test_api_metrics.py::test_metrics_queue_size_exposed_when_repository_raises PASSED` | pass |
| C5 | `run tests / tests/test_api_metrics.py::test_metrics_collector_reuses_queue_client PASSED` | pass |
| C6 | `run tests / tests/test_api_metrics.py::test_metrics_reconciliation_queue_size_help_text PASSED` | pass |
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
TOTAL                                                1361    104    92%
Required test coverage of 90% reached. Total coverage: 92.36%
======================== 128 passed, 1 warning in 0.56s ========================
/Users/douglas.paz/Library/Caches/pypoetry/virtualenvs/torrent-stats-4ItYZT-F-py3.15/lib/python3.15/site-packages/pytest_asyncio/plugin.py:306: PytestDeprecationWarning: The configuration option "asyncio_default_fixture_loop_scope" is unset.
The event loop scope for asynchronous fixtures will default to the fixture scope. Future versions of pytest-asyncio will default the loop scope for asynchronous fixtures to "function" scope. Set the default fixture loop scope explicitly in order to avoid unexpected behavior in the future. Valid fixture loop scopes are: "function", "class", "module", "package", "session". Set it to "fixture-scope" to keep the current behavior.

  warnings.warn(PytestDeprecationWarning(_DEFAULT_FIXTURE_LOOP_SCOPE_UNSET))
```
