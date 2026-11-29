# business-metrics proofs

**HEAD**: d899512
**Tree**: clean
**Shell**: /bin/sh
**Result**: 4 pass, 0 fail

| Check | Proof | Result |
| --- | --- | --- |
| C1 | `poetry run pytest tests/test_api_metrics.py -k test_metrics_endpoint --no-cov` | pass |
| C2 | `poetry run pytest tests/test_api_metrics.py -k test_metrics_tasks_grouping --no-cov` | pass |
| C3 | `poetry run pytest tests/test_api_metrics.py -k test_metrics_torrents_total --no-cov` | pass |
| Build | `poetry run ruff check torrent_stats/ tests/ && poetry run ruff format --check torrent_stats/ tests/ && poetry ` | pass |

## Output

`poetry run pytest tests/test_api_metrics.py -k test_metrics_endpoint --no-cov` - exit 0

```
collected 3 items / 2 deselected / 1 selected

tests/test_api_metrics.py .                                              [100%]

=============================== warnings summary ===============================
../../Library/Caches/pypoetry/virtualenvs/torrent-stats-4ItYZT-F-py3.15/lib/python3.15/site-packages/fastapi/testclient.py:1
  /Users/douglas.paz/Library/Caches/pypoetry/virtualenvs/torrent-stats-4ItYZT-F-py3.15/lib/python3.15/site-packages/fastapi/testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
================== 1 passed, 2 deselected, 1 warning in 0.04s ==================
/Users/douglas.paz/Library/Caches/pypoetry/virtualenvs/torrent-stats-4ItYZT-F-py3.15/lib/python3.15/site-packages/pytest_asyncio/plugin.py:306: PytestDeprecationWarning: The configuration option "asyncio_default_fixture_loop_scope" is unset.
The event loop scope for asynchronous fixtures will default to the fixture scope. Future versions of pytest-asyncio will default the loop scope for asynchronous fixtures to "function" scope. Set the default fixture loop scope explicitly in order to avoid unexpected behavior in the future. Valid fixture loop scopes are: "function", "class", "module", "package", "session". Set it to "fixture-scope" to keep the current behavior.

  warnings.warn(PytestDeprecationWarning(_DEFAULT_FIXTURE_LOOP_SCOPE_UNSET))
```

`poetry run pytest tests/test_api_metrics.py -k test_metrics_tasks_grouping --no-cov` - exit 0

```
collected 3 items / 2 deselected / 1 selected

tests/test_api_metrics.py .                                              [100%]

=============================== warnings summary ===============================
../../Library/Caches/pypoetry/virtualenvs/torrent-stats-4ItYZT-F-py3.15/lib/python3.15/site-packages/fastapi/testclient.py:1
  /Users/douglas.paz/Library/Caches/pypoetry/virtualenvs/torrent-stats-4ItYZT-F-py3.15/lib/python3.15/site-packages/fastapi/testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
================== 1 passed, 2 deselected, 1 warning in 0.04s ==================
/Users/douglas.paz/Library/Caches/pypoetry/virtualenvs/torrent-stats-4ItYZT-F-py3.15/lib/python3.15/site-packages/pytest_asyncio/plugin.py:306: PytestDeprecationWarning: The configuration option "asyncio_default_fixture_loop_scope" is unset.
The event loop scope for asynchronous fixtures will default to the fixture scope. Future versions of pytest-asyncio will default the loop scope for asynchronous fixtures to "function" scope. Set the default fixture loop scope explicitly in order to avoid unexpected behavior in the future. Valid fixture loop scopes are: "function", "class", "module", "package", "session". Set it to "fixture-scope" to keep the current behavior.

  warnings.warn(PytestDeprecationWarning(_DEFAULT_FIXTURE_LOOP_SCOPE_UNSET))
```

`poetry run pytest tests/test_api_metrics.py -k test_metrics_torrents_total --no-cov` - exit 0

```
collected 3 items / 2 deselected / 1 selected

tests/test_api_metrics.py .                                              [100%]

=============================== warnings summary ===============================
../../Library/Caches/pypoetry/virtualenvs/torrent-stats-4ItYZT-F-py3.15/lib/python3.15/site-packages/fastapi/testclient.py:1
  /Users/douglas.paz/Library/Caches/pypoetry/virtualenvs/torrent-stats-4ItYZT-F-py3.15/lib/python3.15/site-packages/fastapi/testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
================== 1 passed, 2 deselected, 1 warning in 0.03s ==================
/Users/douglas.paz/Library/Caches/pypoetry/virtualenvs/torrent-stats-4ItYZT-F-py3.15/lib/python3.15/site-packages/pytest_asyncio/plugin.py:306: PytestDeprecationWarning: The configuration option "asyncio_default_fixture_loop_scope" is unset.
The event loop scope for asynchronous fixtures will default to the fixture scope. Future versions of pytest-asyncio will default the loop scope for asynchronous fixtures to "function" scope. Set the default fixture loop scope explicitly in order to avoid unexpected behavior in the future. Valid fixture loop scopes are: "function", "class", "module", "package", "session". Set it to "fixture-scope" to keep the current behavior.

  warnings.warn(PytestDeprecationWarning(_DEFAULT_FIXTURE_LOOP_SCOPE_UNSET))
```
