# Reconciliation Queue Size Metric checks

Build: `poetry run ruff check torrent_stats/`; `poetry run ruff format --check torrent_stats/`; `poetry run mypy torrent_stats/`
Run tests: `poetry run pytest -v`
Plan: `.specs/features/reconciliation-queue-metric/plan.md`

## Checks

6 checks in 1 slice · 1 one-way door · 0 open

### S1 - `/metrics` exposes the reconciliation queue size

**C1** - A scrape with 3 hashes queued contains `reconciliation_queue_size 3.0` and declares the family as type `gauge` (AC 1)
Proof: run tests | tests/test_api_metrics.py::test_metrics_reconciliation_queue_size PASSED

**C2** - An empty queue exposes `reconciliation_queue_size 0.0` (AC 2)
Proof: run tests | tests/test_api_metrics.py::test_metrics_reconciliation_queue_size_empty PASSED

**C3** - `ZCARD` raising exposes `reconciliation_queue_size 0.0` and keeps `torrents_total` and `tasks_total` at their real values (AC 3)
Proof: run tests | tests/test_api_metrics.py::test_metrics_queue_size_survives_zcard_failure PASSED

**C4** - CouchDB failing still exposes the queue size read from Redis and sets `torrents_total` to `0.0` (AC 4)
Proof: run tests | tests/test_api_metrics.py::test_metrics_queue_size_exposed_when_couchdb_fails PASSED
Proof: run tests | tests/test_api_metrics.py::test_metrics_queue_size_exposed_when_repository_raises PASSED

**C5** - One `BusinessMetricsCollector` builds one `TaskQueueService` and reuses it across scrapes (AC 5)
Proof: run tests | tests/test_api_metrics.py::test_metrics_collector_reuses_queue_client PASSED

**C6** - The exposition carries the `Landing` contract verbatim: help text `Info hashes waiting in the reconciliation queue` on `reconciliation_queue_size` (`Landing`)
Proof: run tests | tests/test_api_metrics.py::test_metrics_reconciliation_queue_size_help_text PASSED

## Coverage

| Set (size) | Member -> proof | Unproven |
| --- | --- | --- |
| gauge value (3) | 3 queued C1 · 0 queued C2 · `ZCARD` raises C3 | - |
| failure isolation (3) | Redis down C3 · CouchDB client down C4 · repository call raises C4 | - |
| family kept beside the gauge (2) | `torrents_total` C3 · `tasks_total` C3 | - |
| plan Surface routes (1) | `GET /metrics` C1-C4 | - |

## Swept

- validation: n/a - the endpoint accepts no input
- failure modes: C3, C4
- idempotency: n/a - a scrape only reads, nothing stored changes
- authorization: existing - `GET /metrics` is unauthenticated today and stays so
- concurrency: n/a - the gauge comes from a single `ZCARD`, no shared mutation
- data lifecycle: n/a - no stored data is written or read beyond counters
- dependency failure: C3, C4
- state transitions: n/a - no entity moves through states
- observability: C1, C2, C3

## Handoff

- **Settled mid-build:** none
- **Dispatched:** Verifier self-verified (degraded - no sub-agent) at `4a58f96`, returned with 2 findings
- **Boundary:** C1-C5 closed at `854a4fe`; C6 and the findings closed at `4a58f96`
- **Abandoned:** none
- **Walked:** n/a - no screen
