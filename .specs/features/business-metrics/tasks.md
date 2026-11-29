# Business Metrics Tasks

**Status**: Approved
**Approved**: 2026-11-29 - user: "yes"

## Test Coverage Matrix

| Code Layer | Required Test Type | Minimum Coverage |
| --- | --- | --- |
| Metrics Service / Collector (`torrent_stats/services/metrics.py`) | unit, integration | 90% |

## Gate Check Commands

| Type | Command |
| --- | --- |
| Quick | `poetry run pytest tests/test_api_metrics.py` |
| Full | `poetry run pytest` |
| Build | `poetry run ruff check torrent_stats/ tests/ && poetry run ruff format --check torrent_stats/ tests/ && poetry run mypy torrent_stats/ && poetry run pytest --cov-fail-under=90` |

## Execution Plan

### Phase 1: Prometheus Business Metrics
- **T1: Business Metrics Collector & Prometheus Gauges** (`torrent_stats/services/metrics.py`, `tests/test_api_metrics.py`)
  - Depends on: none
  - Tests: unit, integration
  - Gate: Build

**Build**: `poetry run ruff check torrent_stats/ tests/ && poetry run ruff format --check torrent_stats/ tests/ && poetry run mypy torrent_stats/ && poetry run pytest --cov-fail-under=90`

## Task Breakdown

### T1: Business Metrics Collector & Prometheus Gauges

- **Scope**: Implement custom business metrics collection integrating with Prometheus client (`torrents_total` and `tasks_total{type="...",status="..."}`) and verify via `tests/test_api_metrics.py`.
- **Where**: `torrent_stats/services/metrics.py`, `tests/test_api_metrics.py`
**Tests**: unit, integration
**Gate**: Build
- **Done when**:
  1. `GET /metrics` returns Prometheus exposition format text including `torrents_total` and `tasks_total`.
  2. `tasks_total` correctly groups tasks by `type` (`scrape_torrent`, `scrape_stats`) and `status` (`pending`, `claimed`, `scraping`, `completed`, `failed`).
  3. `torrents_total` reflects total registered torrents.
  4. Unit and integration tests in `tests/test_api_metrics.py` pass with >=90% coverage and all quality gates pass.
- **Commit**: `feat(metrics): add prometheus business metrics for torrents and tasks`

## Checks

**C1** - GET /metrics includes torrents_total and tasks_total (S1.1)
Proof: `poetry run pytest tests/test_api_metrics.py -k test_metrics_endpoint --no-cov`
**C2** - tasks_total correctly groups by type and status (S1.2)
Proof: `poetry run pytest tests/test_api_metrics.py -k test_metrics_tasks_grouping --no-cov`
**C3** - torrents_total reports exact count (S1.3)
Proof: `poetry run pytest tests/test_api_metrics.py -k test_metrics_torrents_total --no-cov`
