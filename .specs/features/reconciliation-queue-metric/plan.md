# Reconciliation Queue Size Metric

> Build this with **tlc-implement**. Every criterion becomes a check with a proof; nothing under
> the open questions is settled while building.

## Problem

The API consumes a Redis sorted set of `info_hash` values to reconcile their scrape tasks, and
`/metrics` exposes only `torrents_total` and `tasks_total` from CouchDB. The queue itself is
invisible: when the background reconciler falls behind, pending hashes pile up in
`torrent:queue:zset` and the only visible symptom is scrapes that start late. `GET /health` returns
`{"status": "ok"}` regardless of the backlog, and `TaskQueueService.size()` - a working `ZCARD`
read with a failure fallback - has no caller in production code.

An operator cannot alert on a growing backlog or tell whether the consumer keeps up, because no
exposed series reflects the queue. When this ships, `/metrics` carries
`reconciliation_queue_size`, read from Redis at scrape time.

## Shape

This reuses `BusinessMetricsCollector`, already registered on the Prometheus registry by
`Instrumentator`, and `TaskQueueService.size()`, which already reads the sorted set and falls back
to `0` on a Redis error - no new module, no new dependency. The two rules that change what an
operator sees (which Redis key is read, and what is exposed when Redis or CouchDB fails) run in
`torrent_stats/services/metrics.py`, a layer `tests/test_api_metrics.py` reaches through
`GET /metrics`.

1. `GET /metrics` -> `Instrumentator` (exists) - serves the registry, which
   calls every registered collector
2. `BusinessMetricsCollector.collect` (exists) - now also asks the queue for its size and yields a
   gauge family beside `torrents_total` and `tasks_total`
3. `TaskQueueService.size` (exists) - reads `ZCARD torrent:queue:zset` and returns `0` when Redis
   raises
4. out: exposition text `reconciliation_queue_size <n>` on `GET /metrics`

```mermaid
sequenceDiagram
    participant O as Operator / scraper
    participant I as Instrumentator (exists)
    participant C as BusinessMetricsCollector (exists)
    participant Q as TaskQueueService (exists)
    participant R as Redis zset torrent:queue:zset
    participant D as CouchDB
    O->>I: 1. GET /metrics
    I->>C: 1. collect()
    C->>D: 2. count_torrents(), count_by_type_and_status()
    C->>Q: 2. size()
    Q->>R: 3. ZCARD torrent:queue:zset
    R-->>Q: 3. N
    Q-->>C: 3. N (0 when Redis raises)
    C-->>I: 2. gauge families
    I-->>O: 4. reconciliation_queue_size N
```

**Data**

Data: none - the collector reads a Redis counter and CouchDB aggregates, persists nothing and
creates no document.

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | none - `TaskQueueService.size()` already means "hashes waiting in the reconciliation queue"; it gains its first reader in production code |
| stored data | nothing to migrate - no document, field or index changes |
| readers | `GET /metrics` gains one gauge family; existing `torrents_total` and `tasks_total` keep their names and labels |
| failure isolation | the collector's single `try` becomes one `try` per source, so a Redis failure no longer zeroes `torrents_total` / `tasks_total` and a CouchDB failure no longer hides the queue size |

## Surface

| Route | In | Out | Status | Who |
| --- | --- | --- | --- | --- |
| `GET /metrics` | none | exposition text with `torrents_total`, `tasks_total`, `reconciliation_queue_size` | `200` | anyone - unchanged from today |

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| The metric name is a contract dashboards and alerts bind to | `reconciliation_queue_size`, gauge, no labels, help text `Info hashes waiting in the reconciliation queue` | `reconciliation_queue_length` (rejected: `_size` matches `TaskQueueService.size()` and the queue's own vocabulary), and a `queue=` label (rejected: one queue exists, a label would force every alert to carry it) |

- Nothing else in this change is hard to reverse

## Criteria

### S1: `/metrics` exposes the reconciliation queue size (P1)

The number of `info_hash` values waiting in `torrent:queue:zset` is observable from `/metrics`, and
a failure of one source does not erase the other.

**Acceptance Criteria**

1. WHEN `GET /metrics` is scraped and the queue holds 3 hashes THEN the response SHALL contain the line `reconciliation_queue_size 3.0` and declare `reconciliation_queue_size` as type `gauge`.
2. WHEN the queue is empty THEN the response SHALL contain `reconciliation_queue_size 0.0`.
3. WHEN `ZCARD` raises THEN the response SHALL still carry `reconciliation_queue_size 0.0` and SHALL still carry the CouchDB families with their real values.
4. WHEN the CouchDB repositories raise THEN the response SHALL still carry the queue size read from Redis, and `torrents_total` SHALL be `0.0`.
5. WHEN the collector is built THEN it SHALL hold one `TaskQueueService` for its lifetime, not create a new Redis client per scrape.

## Out of scope

| Excluded | Why |
| --- | --- |
| Enqueue/dequeue counters, queue age, per-hash latency | this request is the queue size; further series are a separate feature |
| A README section for `/metrics` | no existing section documents the endpoint, and no setting changes |
| Alerting rules or dashboards | the repository ships none today |
| Changing `TaskQueueService.size()` itself | it already returns `ZCARD` and `0` on error |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Metric name | `reconciliation_queue_size` | matches `TaskQueueService.size()` and the repo's "reconciliation queue" vocabulary | n |
| Labels | none | one queue exists; a label would force every query to carry it | n |
| Queue source | `TaskQueueService.size()` over `queue_settings.queue_zset_key` | the same key the consumer pops from, already failure-tolerant | n |
| Redis failure | expose `0.0` and keep the CouchDB families | a scrape must not fail because Redis is down; `0` reads as "no backlog" | n |
| CouchDB failure | expose the queue size and `torrents_total 0.0` | today both families default to zero together; splitting them keeps each source honest | n |
| Client lifetime | one `TaskQueueService` built in `BusinessMetricsCollector.__init__` | one client per process instead of one per scrape | n |
| Test seam | patch `torrent_stats.services.metrics.TaskQueueService` | matches how `tests/test_api_metrics.py` already patches the repositories | n |

**Open questions (block the build):**

- **Q1 - `blocks`**: metric name. Recommendation `reconciliation_queue_size`; alternatives
  `reconciliation_queue_length`, `task_queue_size`.
- **Q2 - `blocks`**: labels. Recommendation none; alternative `queue="reconciliation"`.
- **Q3 - `blocks`**: Redis failure. Recommendation `0.0` exposed, keeping CouchDB families intact;
  alternative: omit the family when Redis fails.
- **Q4 - `blocks`**: CouchDB failure. Recommendation split the `try` per source so each family
  survives the other's failure; alternative: keep one `try` and zero everything.
- **Q5 - `blocks`**: Redis client lifetime. Recommendation one `TaskQueueService` in the collector's
  `__init__`; alternative: build it inside `collect()` per scrape.

## Differences from the source

None - the product matches the source; this request carries no capture.

## Sources

- Request in conversation (2026-12-05) - binding - "vamos aproveitar a mesma branch para adicionar a
  metrica de tamanho da fila de reconciliacao."
- `torrent_stats/services/metrics.py` (exists) - binding for where the gauge is yielded
- `torrent_stats/services/task_queue.py` (exists) - binding for the queue size source
- `tests/test_api_metrics.py` (exists) - binding for the layer the exposition is proven in
