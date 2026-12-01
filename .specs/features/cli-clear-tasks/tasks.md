# CLI Task Queue Clearing Tasks

**Status**: Approved
**Approved**: 2026-11-29 - user: "vamos criar um comando no cli para limpar toda fila de tasks"

## Test Coverage Matrix

| Code Layer | Required Test Type | Minimum Coverage |
| --- | --- | --- |
| CLI Module (`torrent_stats/interfaces/cli.py`) | unit | 90% |

## Gate Check Commands

| Type | Command |
| --- | --- |
| Quick | `poetry run pytest tests/test_cli.py` |
| Full | `poetry run pytest` |
| Build | `poetry run ruff check torrent_stats/ tests/ && poetry run ruff format --check torrent_stats/ tests/ && poetry run mypy torrent_stats/ && poetry run pytest --cov-fail-under=90` |

## Execution Plan

### Phase 1: CLI Tasks Clear Command
- **T1: Implement `tasks clear` CLI Command & Tests** (`torrent_stats/interfaces/cli.py`, `tests/test_cli.py`)
  - Depends on: none
  - Tests: unit
  - Gate: Build

**Build**: `poetry run ruff check torrent_stats/ tests/ && poetry run ruff format --check torrent_stats/ tests/ && poetry run mypy torrent_stats/ && poetry run pytest --cov-fail-under=90`

## Task Breakdown

### T1: Implement `tasks clear` CLI Command & Tests

- **Scope**: Add `tasks` parser group with `clear` subcommand to `torrent_stats/interfaces/cli.py` targeting `couchdb_settings.couchdb_tasks_db_name`, and add unit tests in `tests/test_cli.py`.
- **Where**: `torrent_stats/interfaces/cli.py`, `tests/test_cli.py`
**Tests**: unit
**Gate**: Build
- **Done when**:
  1. `python -m torrent_stats tasks clear` connects to `torrent_stats_tasks` database, deletes all task documents, prints cleared count, and exits 0.
  2. Unit tests in `tests/test_cli.py` pass with >=90% coverage and all quality gates pass.
- **Commit**: `feat(cli): add tasks clear command to purge task queue`

## Checks

**C1** - tasks clear command successfully purges task documents (S1.1)
Proof: `poetry run pytest tests/test_cli.py -k test_cli_tasks_clear --no-cov`
**C2** - tasks clear command handles empty task queue correctly (S1.2)
Proof: `poetry run pytest tests/test_cli.py -k test_cli_tasks_clear_empty --no-cov`
