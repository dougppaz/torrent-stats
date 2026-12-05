# task-architecture-refactoring proofs

**HEAD**: `13c5383`
**Tree**: clean
**Shell**: /bin/sh
**Result**: 4 pass, 0 fail

| Check | Proof | Result |
| --- | --- | --- |
| C1 | `poetry run pytest tests/test_api_torrents.py -k test_get_torrent_read_only_enqueues_task --no-cov` | pass |
| C2 | `poetry run pytest tests/test_task_queue.py -k test_task_queue_dedup_nx --no-cov` | pass |
| C3 | `poetry run pytest tests/test_task_queue.py -k test_task_queue_fifo_zpopmin --no-cov` | pass |
| C4 | `poetry run pytest tests/test_task_reconciler.py -k test_reconcile_creates_missing_tasks --no-cov` | pass |
| Build | `poetry run ruff check torrent_stats/ tests/ && poetry run ruff format --check torrent_stats/ tests/ && poetry run mypy torrent_stats/ && poetry run pytest --cov-fail-under=90` | pass |

## Output

`poetry run pytest tests/test_api_torrents.py -k test_get_torrent_read_only_enqueues_task --no-cov` - exit 0

```
1 passed, 5 deselected, 1 warning in 0.03s
```

`poetry run pytest tests/test_task_queue.py -k test_task_queue_dedup_nx --no-cov` - exit 0

```
1 passed, 8 deselected in 0.01s
```

`poetry run pytest tests/test_task_queue.py -k test_task_queue_fifo_zpopmin --no-cov` - exit 0

```
1 passed, 8 deselected in 0.01s
```

`poetry run pytest tests/test_task_reconciler.py -k test_reconcile_creates_missing_tasks --no-cov` - exit 0

```
1 passed, 9 deselected in 0.01s
```

`poetry run ruff check torrent_stats/ tests/ && poetry run ruff format --check torrent_stats/ tests/ && poetry run mypy torrent_stats/ && poetry run pytest --cov-fail-under=90` - exit 0

```
All checks passed!
49 files already formatted
Success: no issues found in 34 source files
TOTAL                                                1289    112    91%
Required test coverage of 90% reached. Total coverage: 91.31%
81 passed, 2 warnings in 0.43s
```
