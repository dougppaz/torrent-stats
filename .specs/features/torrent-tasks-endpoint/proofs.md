# torrent-tasks-endpoint proofs

**HEAD**: e1cae1b
**Tree**: clean
**Shell**: /bin/sh
**Result**: 10 pass, 0 fail

| Check | Proof | Result |
| --- | --- | --- |
| C1 | `run api / tests/test_api_torrents.py::test_get_torrent_detail_has_no_tasks_field PASSED` | pass |
| C2 | `run api / tests/test_api_torrents.py::test_get_torrent_tasks_lists_all_tasks PASSED` | pass |
| C3 | `run api / tests/test_api_torrents.py::test_get_torrent_tasks_returns_empty_list_when_none PASSED` | pass |
| C4 | `run api / tests/test_api_torrents.py::test_get_torrent_tasks_invalid_info_hash_returns_422 PASSED` | pass |
| C5 | `run api / tests/test_api_torrents.py::test_get_torrent_invalid_info_hash PASSED` | pass |
| C6 | `run api / tests/test_api_torrents.py::test_get_torrent_detail_does_not_query_task_repository PASSED` | pass |
| C7 | `run api / tests/test_api_torrents.py::test_get_torrent_tasks_updated_at_precedence PASSED` | pass |
| Build | `poetry run ruff check torrent_stats/` | pass |
| Build | `poetry run ruff format --check torrent_stats/` | pass |
| Build | `poetry run mypy torrent_stats/` | pass |

## Output

`Run api` - exit 0

```
tests/test_api_torrents.py::test_get_torrent_tasks_invalid_info_hash_returns_422 PASSED [ 81%]
tests/test_api_torrents.py::test_get_torrent_invalid_info_hash PASSED    [ 90%]
tests/test_api_torrents.py::test_get_torrent_read_only_enqueues_task PASSED [100%]

=============================== warnings summary ===============================
../../Library/Caches/pypoetry/virtualenvs/torrent-stats-4ItYZT-F-py3.15/lib/python3.15/site-packages/fastapi/testclient.py:1
  /Users/douglas.paz/Library/Caches/pypoetry/virtualenvs/torrent-stats-4ItYZT-F-py3.15/lib/python3.15/site-packages/fastapi/testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
======================== 11 passed, 1 warning in 0.41s =========================
/Users/douglas.paz/Library/Caches/pypoetry/virtualenvs/torrent-stats-4ItYZT-F-py3.15/lib/python3.15/site-packages/pytest_asyncio/plugin.py:306: PytestDeprecationWarning: The configuration option "asyncio_default_fixture_loop_scope" is unset.
The event loop scope for asynchronous fixtures will default to the fixture scope. Future versions of pytest-asyncio will default the loop scope for asynchronous fixtures to "function" scope. Set the default fixture loop scope explicitly in order to avoid unexpected behavior in the future. Valid fixture loop scopes are: "function", "class", "module", "package", "session". Set it to "fixture-scope" to keep the current behavior.

  warnings.warn(PytestDeprecationWarning(_DEFAULT_FIXTURE_LOOP_SCOPE_UNSET))
```
