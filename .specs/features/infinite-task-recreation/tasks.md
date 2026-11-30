# Fix Infinite Task Re-Creation & Task Duplication Tasks

**Status**: Approved
**Approved**: 2026-11-29 - user: "sim, vamos implementar"

## Test Coverage Matrix

| Code Layer | Required Test Type | Minimum Coverage |
| --- | --- | --- |
| Models (`torrent_stats/db/models.py`) | unit | 90% |
| Controllers (`torrent_stats/controllers/torrents.py`, `upload_torrent.py`) | unit, integration | 90% |

## Gate Check Commands

| Type | Command |
| --- | --- |
| Quick | `poetry run pytest tests/test_api_torrents.py` |
| Full | `poetry run pytest` |
| Build | `poetry run ruff check torrent_stats/ tests/ && poetry run ruff format --check torrent_stats/ tests/ && poetry run mypy torrent_stats/ && poetry run pytest --cov-fail-under=90` |

## Execution Plan

### Phase 1: Task Existence Guards & Reset
- **T1: Strict Task Existence Guard in `TorrentController`** (`torrent_stats/controllers/torrents.py`, `tests/test_api_torrents.py`)
  - Depends on: none
  - Tests: unit, integration
  - Gate: Build
- **T2: Complete All Duplicate Tasks in `TorrentUploadController`** (`torrent_stats/controllers/upload_torrent.py`, `tests/test_api_worker.py`)
  - Depends on: T1
  - Tests: unit, integration
  - Gate: Build

**Build**: `poetry run ruff check torrent_stats/ tests/ && poetry run ruff format --check torrent_stats/ tests/ && poetry run mypy torrent_stats/ && poetry run pytest --cov-fail-under=90`

## Task Breakdown

### T1: Strict Task Existence Guard in `TorrentController`

- **Scope**: Update `TorrentController.get_torrent()` to check task existence across all statuses and reset failed tasks in place after cooldown.
- **Where**: `torrent_stats/controllers/torrents.py`, `tests/test_api_torrents.py`
**Tests**: unit, integration
**Gate**: Build
- **Done when**:
  1. `GET /torrents/{hash}` does not create a new `scrape_torrent` task if any task exists across statuses.
  2. Failed tasks with expired cooldown are reset in place to `pending`.
  3. Unit tests pass with >=90% coverage.
- **Commit**: `fix(controller): guard task re-creation using strict task existence and in-place reset`

### T2: Complete All Duplicate Tasks in `TorrentUploadController`

- **Scope**: Update `TorrentUploadController.upload_torrent()` to mark all matching `scrape_torrent` tasks as `completed`.
- **Where**: `torrent_stats/controllers/upload_torrent.py`, `tests/test_api_worker.py`
**Tests**: unit, integration
**Gate**: Build
- **Done when**:
  1. `POST /worker/torrents` marks all duplicate `scrape_torrent` tasks as `completed`.
  2. Unit and integration tests pass with >=90% coverage and all quality gates pass.
- **Commit**: `fix(controller): complete all duplicate scrape tasks on torrent upload`

## Checks

**C1** - TorrentMetadata model validates correctly (S1.1)
Proof: `poetry run pytest tests/test_models.py -k test_torrent_metadata_model --no-cov`
**C2** - TorrentController does not recreate task when task exists (S1.2)
Proof: `poetry run pytest tests/test_api_torrents.py -k test_torrent_controller_scrape_completed_guard --no-cov`
**C3** - TorrentUploadController completes all duplicate tasks (S1.1)
Proof: `poetry run pytest tests/test_api_worker.py -k test_torrent_upload_completes_all_duplicate_tasks --no-cov`
