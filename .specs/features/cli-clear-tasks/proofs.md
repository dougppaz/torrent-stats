# cli-clear-tasks proofs

**HEAD**: dde9ecd
**Tree**: clean
**Shell**: /bin/sh
**Result**: 3 pass, 0 fail

| Check | Proof | Result |
| --- | --- | --- |
| C1 | `poetry run pytest tests/test_cli.py -k test_cli_tasks_clear --no-cov` | pass |
| C2 | `poetry run pytest tests/test_cli.py -k test_cli_tasks_clear_empty --no-cov` | pass |
| Build | `poetry run ruff check torrent_stats/ tests/ && poetry run ruff format --check torrent_stats/ tests/ && poetry ` | pass |

## Output

`poetry run pytest tests/test_cli.py -k test_cli_tasks_clear --no-cov` - exit 0

```
============================= test session starts ==============================
platform darwin -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
rootdir: /Users/douglas.paz/dev/torrent-stats
configfile: pyproject.toml
plugins: cov-7.1.0, platformdirs-4.14.9, anyio-4.16.0, asyncio-1.5.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collected 8 items / 6 deselected / 2 selected

tests/test_cli.py ..                                                     [100%]

======================= 2 passed, 6 deselected in 0.01s ========================
/Users/douglas.paz/Library/Caches/pypoetry/virtualenvs/torrent-stats-4ItYZT-F-py3.15/lib/python3.15/site-packages/pytest_asyncio/plugin.py:306: PytestDeprecationWarning: The configuration option "asyncio_default_fixture_loop_scope" is unset.
The event loop scope for asynchronous fixtures will default to the fixture scope. Future versions of pytest-asyncio will default the loop scope for asynchronous fixtures to "function" scope. Set the default fixture loop scope explicitly in order to avoid unexpected behavior in the future. Valid fixture loop scopes are: "function", "class", "module", "package", "session". Set it to "fixture-scope" to keep the current behavior.

  warnings.warn(PytestDeprecationWarning(_DEFAULT_FIXTURE_LOOP_SCOPE_UNSET))
```

`poetry run pytest tests/test_cli.py -k test_cli_tasks_clear_empty --no-cov` - exit 0

```
============================= test session starts ==============================
platform darwin -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
rootdir: /Users/douglas.paz/dev/torrent-stats
configfile: pyproject.toml
plugins: cov-7.1.0, platformdirs-4.14.9, anyio-4.16.0, asyncio-1.5.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collected 8 items / 7 deselected / 1 selected

tests/test_cli.py .                                                      [100%]

======================= 1 passed, 7 deselected in 0.01s ========================
/Users/douglas.paz/Library/Caches/pypoetry/virtualenvs/torrent-stats-4ItYZT-F-py3.15/lib/python3.15/site-packages/pytest_asyncio/plugin.py:306: PytestDeprecationWarning: The configuration option "asyncio_default_fixture_loop_scope" is unset.
The event loop scope for asynchronous fixtures will default to the fixture scope. Future versions of pytest-asyncio will default the loop scope for asynchronous fixtures to "function" scope. Set the default fixture loop scope explicitly in order to avoid unexpected behavior in the future. Valid fixture loop scopes are: "function", "class", "module", "package", "session". Set it to "fixture-scope" to keep the current behavior.

  warnings.warn(PytestDeprecationWarning(_DEFAULT_FIXTURE_LOOP_SCOPE_UNSET))
```
