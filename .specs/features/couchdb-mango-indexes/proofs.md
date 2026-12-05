# couchdb-mango-indexes proofs

**HEAD**: 491446a
**Tree**: clean
**Shell**: /bin/sh
**Result**: 10 pass, 0 fail

| Check | Proof | Result |
| --- | --- | --- |
| C1 | `run db / tests/test_db_indexes.py::test_tracker_stats_repository_ensures_selected_indexes PASSED` | pass |
| C2 | `run db / tests/test_db_indexes.py::test_task_repository_ensures_selected_indexes PASSED` | pass |
| C3 | `run db / tests/test_db_indexes.py::test_worker_key_repository_ensures_selected_indexes PASSED` | pass |
| C4 | `run db / tests/test_db_indexes.py::test_ensure_json_index_skips_when_already_listed PASSED` | pass |
| C4 | `run db / tests/test_db_indexes.py::test_ensure_json_index_recreates_when_definition_differs PASSED` | pass |
| C5 | `run db / tests/test_db_indexes.py::test_ensure_json_index_swallows_failure PASSED` | pass |
| C6 | `poetry run python scripts/check_indexes.py` | pass |
| Build | `poetry run ruff check torrent_stats/` | pass |
| Build | `poetry run ruff format --check torrent_stats/` | pass |
| Build | `poetry run mypy torrent_stats/` | pass |

## Output

`Run db` - exit 0

```

tests/test_db_indexes.py::test_tracker_stats_repository_ensures_selected_indexes PASSED [ 12%]
tests/test_db_indexes.py::test_task_repository_ensures_selected_indexes PASSED [ 25%]
tests/test_db_indexes.py::test_worker_key_repository_ensures_selected_indexes PASSED [ 37%]
tests/test_db_indexes.py::test_ensure_json_index_creates_when_missing PASSED [ 50%]
tests/test_db_indexes.py::test_ensure_json_index_skips_when_already_listed PASSED [ 62%]
tests/test_db_indexes.py::test_ensure_json_index_recreates_when_definition_differs PASSED [ 75%]
tests/test_db_indexes.py::test_ensure_json_index_recreates_when_ddoc_differs PASSED [ 87%]
tests/test_db_indexes.py::test_ensure_json_index_swallows_failure PASSED [100%]

============================== 8 passed in 0.03s ===============================
/Users/douglas.paz/Library/Caches/pypoetry/virtualenvs/torrent-stats-4ItYZT-F-py3.15/lib/python3.15/site-packages/pytest_asyncio/plugin.py:306: PytestDeprecationWarning: The configuration option "asyncio_default_fixture_loop_scope" is unset.
The event loop scope for asynchronous fixtures will default to the fixture scope. Future versions of pytest-asyncio will default the loop scope for asynchronous fixtures to "function" scope. Set the default fixture loop scope explicitly in order to avoid unexpected behavior in the future. Valid fixture loop scopes are: "function", "class", "module", "package", "session". Set it to "fixture-scope" to keep the current behavior.

  warnings.warn(PytestDeprecationWarning(_DEFAULT_FIXTURE_LOOP_SCOPE_UNSET))
```

`poetry run python scripts/check_indexes.py` - exit 0

```
OK torrent_trackers_stats: index_trackers/by_info_hash used by _find (no warning)
OK torrent_trackers_stats: index_trackers/by_info_hash_and_tracker_url used by _find (no warning)
OK torrent_stats_tasks: index_tasks/by_info_hash used by _find (no warning)
OK torrent_stats: index_worker_keys/by_key_hash used by _find (no warning)
```
