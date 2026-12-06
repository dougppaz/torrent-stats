# Reconciliation Queue Size Metric verification

**Verdict**: PASS
**Proofs**: `proofs.md` at `4a58f96`
**Verifier**: self-verified (degraded - no sub-agent)

## Checks

| Check | Test | Holds |
| --- | --- | --- |
| C1 | `test_api_metrics.py::test_metrics_reconciliation_queue_size` | yes - `zcard` returns 3, exposition reads `reconciliation_queue_size 3.0` with `# TYPE ... gauge` |
| C2 | `test_api_metrics.py::test_metrics_reconciliation_queue_size_empty` | yes - `zcard` returns 0, exposition reads `reconciliation_queue_size 0.0` |
| C3 | `test_api_metrics.py::test_metrics_queue_size_survives_zcard_failure` | yes - `zcard` raises, gauge is `0.0`, `torrents_total 5.0` and the task type label stay |
| C4 | `test_api_metrics.py::test_metrics_queue_size_exposed_when_couchdb_fails` | yes - client construction raises, gauge is `7.0`, `torrents_total 0.0` |
| C4 | `test_api_metrics.py::test_metrics_queue_size_exposed_when_repository_raises` | yes - `count_torrents` raises after the clients exist, gauge is `7.0`, `torrents_total 0.0` |
| C5 | `test_api_metrics.py::test_metrics_collector_reuses_queue_client` | yes - two scrapes, `TaskQueueService` constructed once, the instance is reused |
| C6 | `test_api_metrics.py::test_metrics_reconciliation_queue_size_help_text` | yes - asserts the `Landing` help text verbatim |

## Findings

| Finding | Evidence | Fix | Closed |
| --- | --- | --- | --- |
| C4 proved CouchDB failure only at client construction, where the real failure lives at the repository call the collector makes | `test_metrics_queue_size_exposed_when_couchdb_fails` | `test_metrics_queue_size_exposed_when_repository_raises` raising from `count_torrents` | `4a58f96` |
| The `Landing` door fixes the help text and no check asserted it; a reworded help would have passed | `Landing` row, `metrics.py:50` | C6 plus `test_metrics_reconciliation_queue_size_help_text` | `4a58f96` |

Probes run outside the suite at `HEAD`: `zcard` returning 1234 renders `reconciliation_queue_size 1234.0` with help and type lines intact; the collector reaches the gauge through `TaskQueueService.size` exactly once per scrape (key pinned by `tests/test_task_queue.py::test_task_queue_size_and_clear`); a collector built with an injected queue still yields `torrents_total`, `tasks_total`, `reconciliation_queue_size` in that order.
