# cli-clear-uncompleted-tasks proofs

**HEAD**: e929711
**Tree**: clean
**Shell**: /bin/sh
**Result**: 6 pass, 0 fail

| Check | Proof | Result |
| --- | --- | --- |
| C1 | `run unit / test_cli_tasks_clear_not_completed_keeps_completed PASSED` | pass |
| C2 | `run unit / test_cli_tasks_clear PASSED` | pass |
| C3 | `run unit / test_cli_tasks_clear_not_completed_all_completed_keeps_all PASSED` | pass |
| Build | `poetry run ruff check torrent_stats/` | pass |
| Build | `poetry run ruff format --check torrent_stats/` | pass |
| Build | `poetry run mypy torrent_stats/` | pass |

## Output

`Run unit` - exit 0

```
tests/test_cli.py::test_cli_workers_list_empty PASSED                    [ 27%]
tests/test_cli.py::test_cli_workers_delete PASSED                        [ 36%]
tests/test_cli.py::test_cli_workers_delete_not_found PASSED              [ 45%]
tests/test_cli.py::test_cli_no_args PASSED                               [ 54%]
tests/test_cli.py::test_cli_tasks_clear PASSED                           [ 63%]
tests/test_cli.py::test_cli_tasks_clear_empty PASSED                     [ 72%]
tests/test_cli.py::test_cli_tasks_clear_with_log_level PASSED            [ 81%]
tests/test_cli.py::test_cli_tasks_clear_not_completed_keeps_completed PASSED [ 90%]
tests/test_cli.py::test_cli_tasks_clear_not_completed_all_completed_keeps_all PASSED [100%]

============================== 11 passed in 0.03s ==============================
/Users/douglas.paz/Library/Caches/pypoetry/virtualenvs/torrent-stats-4ItYZT-F-py3.15/lib/python3.15/site-packages/pytest_asyncio/plugin.py:306: PytestDeprecationWarning: The configuration option "asyncio_default_fixture_loop_scope" is unset.
The event loop scope for asynchronous fixtures will default to the fixture scope. Future versions of pytest-asyncio will default the loop scope for asynchronous fixtures to "function" scope. Set the default fixture loop scope explicitly in order to avoid unexpected behavior in the future. Valid fixture loop scopes are: "function", "class", "module", "package", "session". Set it to "fixture-scope" to keep the current behavior.

  warnings.warn(PytestDeprecationWarning(_DEFAULT_FIXTURE_LOOP_SCOPE_UNSET))
```
