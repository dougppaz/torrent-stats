# Business Metrics (`/metrics` Prometheus Integration)

## Problem

Operators and monitoring systems have no centralized visibility into core system activity, such as the total volume of registered torrents and the distribution of task execution states across different task types. While `/metrics` is already exposed by `prometheus-fastapi-instrumentator` for HTTP telemetry, it lacks application-level business metrics (`torrents_total` and `tasks_total{type="...",status="..."}`).

When this ships, operators can scrape `GET /metrics` to retrieve Prometheus-compatible business metrics (`torrents_total` and `tasks_total`).

## Shape

This builds upon `prometheus-fastapi-instrumentator` and existing CouchDB repositories (`TorrentMetadataRepository`, `TaskRepository`) to expose application-level Prometheus metrics at the existing `/metrics` endpoint.

1. A custom Prometheus Collector or metric updater queries `TorrentMetadataRepository` (existing) and `TaskRepository` (existing) on each Prometheus scrape.
2. Exposes Prometheus metrics:
   - `torrents_total`: Gauge representing total registered torrents.
   - `tasks_total{type="...", status="..."}`: Gauge representing total tasks grouped by task type (`scrape_torrent`, `scrape_stats`) and status (`pending`, `claimed`, `scraping`, `completed`, `failed`).

```mermaid
sequenceDiagram
    participant Prometheus as Prometheus Scraper
    participant API as GET /metrics (Instrumentator)
    participant Collector as BusinessMetricsCollector
    participant TOR as TorrentMetadataRepository
    participant TR as TaskRepository
    Prometheus->>API: GET /metrics
    API->>Collector: collect()
    Collector->>TOR: count/list torrents
    Collector->>TR: list tasks
    Collector-->>API: Prometheus metric families (torrents_total, tasks_total)
    API-->>Prometheus: 200 OK (text/plain OpenMetrics format)
```

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | New `BusinessMetricsCollector` or custom Prometheus metric gauges |
| stored data | None (read-only aggregation queries during metric scrape) |
| readers | Prometheus / monitoring clients scraping `/metrics` |

```mermaid
erDiagram
    Instrumentator ||--o{ BusinessMetricsCollector : "registers"
    BusinessMetricsCollector ||--o{ TaskRepository : "queries"
    BusinessMetricsCollector ||--o{ TorrentMetadataRepository : "queries"
```

New: `BusinessMetricsCollector`, Prometheus custom metrics (`torrents_total`, `tasks_total`). One-way constraints: none.

## Surface

| Route | In | Out | Status | Who |
| --- | --- | --- | --- | --- |
| `GET /metrics` | None (Prometheus scrape) | Prometheus OpenMetrics text exposition format (`torrents_total`, `tasks_total`) | `200 OK` | Anyone |

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| Prometheus custom collector for business metrics at `/metrics` | Custom `prometheus_client` collector querying repositories on scrape | Separate JSON `/metrics` endpoint (rejected in favor of extending the existing Prometheus `/metrics` endpoint with `tasks_total{type="xx", status="xx"}` and `torrents_total`). |

- Nothing else in this change is hard to reverse

## Criteria

### S1: Prometheus Business Metrics (`torrents_total` & `tasks_total`) (P1)

As an operator, I want Prometheus-compatible business metrics exposed at `/metrics` to monitor torrent volume and task queues by type and status.

**Acceptance Criteria**

1. WHEN `GET /metrics` is called THEN the system SHALL return `200 OK` with Prometheus exposition format text including `torrents_total` and `tasks_total{type="...",status="..."}`.
2. WHEN tasks exist in various statuses and types in the database THEN `tasks_total` SHALL report accurate counts for each combination of `type` and `status` (`pending`, `claimed`, `scraping`, `completed`, `failed`).
3. WHEN torrents exist in the database THEN `torrents_total` SHALL report the exact total count of registered torrents.

## Out of scope

| Excluded | Why |
| --- | --- |
| Separate JSON metrics endpoint (`/api/metrics`) | Prometheus format at `/metrics` fully satisfies operator monitoring requirements. |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Metric exposure format | Prometheus text exposition format at `/metrics` | Reuses existing `prometheus-fastapi-instrumentator` endpoint | y |
| Metric collection approach | Custom Prometheus Collector querying repositories on demand | Ensures real-time accuracy without stale cache or background worker sync complexity | y |

**Open questions:** none - all resolved or logged above.

## Differences from the source

None - matches requested Prometheus format (`torrents_total`, `tasks_total{type="xx", status="xx"}`) integrated into `/metrics`.

## Sources

- User prompt - binding - business metrics via existing `/metrics` endpoint using Prometheus format (`torrents_total`, `tasks_total{type="xx", status="xx"}`).
