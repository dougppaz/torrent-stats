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

### Phase 1: Persistent Completion State & Task Guards
- **T1: Add `scrape_completed_at` to `TorrentMetadata`** (`torrent_stats/db/models.py`, `tests/test_models.py`)
  - Depends on: none
  - Tests: unit
  - Gate: Build
- **T2: Guard Task Re-Creation in `TorrentController`** (`torrent_stats/controllers/torrents.py`, `tests/test_api_torrents.py`)
  - Depends on: T1
  - Tests: unit, integration
  - Gate: Build
- **T3: Complete All Duplicate Tasks & Set Completion Timestamp in `TorrentUploadController`** (`torrent_stats/controllers/upload_torrent.py`, `tests/test_api_torrents.py`)
  - Depends on: T2
  - Tests: unit, integration
  - Gate: Build

**Build**: `poetry run ruff check torrent_stats/ tests/ && poetry run ruff format --check torrent_stats/ tests/ && poetry run mypy torrent_stats/ && poetry run pytest --cov-fail-under=90`

## Task Breakdown

### T1: Add `scrape_completed_at` to `TorrentMetadata`

- **Scope**: Add `scrape_completed_at: datetime | None = None` to `TorrentMetadata` model.
- **Where**: `torrent_stats/db/models.py`, `tests/test_models.py`
**Tests**: unit
**Gate**: Build
- **Done when**:
  1. `TorrentMetadata` model includes optional `scrape_completed_at` field.
  2. Unit tests pass with >=90% coverage.
- **Commit**: `feat(models): add scrape_completed_at to TorrentMetadata`

### T2: Guard Task Re-Creation in `TorrentController`

- **Scope**: Update `TorrentController.get_torrent()` to check `torrent.scrape_completed_at` before deciding whether to re-create a `scrape_torrent` task.
- **Where**: `torrent_stats/controllers/torrents.py`, `tests/test_api_torrents.py`
**Tests**: unit, integration
**Gate**: Build
- **Done when**:
  1. `GET /torrents/{hash}` does not create a `scrape_torrent` task when `torrent.scrape_completed_at` is set, even if task documents are missing.
  2. Unit tests pass with >=90% coverage.
- **Commit**: `fix(controller): guard scrape_torrent task re-creation using scrape_completed_at`

### T3: Complete All Duplicate Tasks & Set Completion Timestamp in `TorrentUploadController`

- **Scope**: Update `TorrentUploadController.upload_torrent()` to set `torrent.scrape_completed_at = now` and mark all matching `scrape_torrent` tasks as `completed`.
- **Where**: `torrent_stats/controllers/upload_torrent.py`, `tests/test_api_torrents.py`
**Tests**: unit, integration
**Gate**: Build
- **Done when**:
  1. `POST /worker/torrents` sets `scrape_completed_at` on torrent metadata and marks all duplicate `scrape_torrent` tasks as `completed`.
  2. Unit and integration tests pass with >=90% coverage and all quality gates pass.
- **Commit**: `fix(controller): mark all duplicate scrape tasks completed and record scrape_completed_at`

## Checks

**C1** - TorrentMetadata model has scrape_completed_at (S1.1)
Proof: `poetry run pytest tests/test_models.py -k test_torrent_metadata_scrape_completed_at --no-cov`
**C2** - TorrentController does not recreate task when scrape_completed_at is set (S1.2)
Proof: `poetry run pytest tests/test_api_torrents.py -k test_torrent_controller_scrape_completed_guard --no-cov`
**C3** - TorrentUploadController completes all duplicate tasks and sets scrape_completed_at (S1.1)
Proof: `poetry run pytest tests/test_api_worker.py -k test_torrent_upload_completes_all_duplicate_tasks --no-cov`
