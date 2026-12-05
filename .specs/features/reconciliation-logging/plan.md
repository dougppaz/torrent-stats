# Reconciliation Logging

> Build this with **tlc-implement**. Every criterion becomes a check with a proof; nothing under
> the open questions is settled while building.

## Problem

The background reconciler repairs scrape tasks for a queued `info_hash` - it creates missing
`scrape_torrent` / `scrape_stats` tasks, deletes expired or duplicate ones - and emits no log line
while doing any of it. `torrent_stats/services/task_reconciler.py` declares
`logger = logging.getLogger("torrent_stats.worker")` and never calls it; the only record of a pass
is the loop's `logger.exception` in `torrent_stats/interfaces/api/main.py` when it breaks.

An operator debugging "this torrent never gets scraped" cannot tell from the API log whether the
hash was dequeued, whether its torrent document was missing (`reconcile` returns silently), how
many tasks were repaired, or whether the pass did nothing at all. Reproducing the answer means
hand-querying CouchDB for the hash's tasks and tracker documents.

When this ships, every reconciled `info_hash` closes with one `INFO` line carrying the pass
counters, and each create/delete decision is visible at `DEBUG`.

## Shape

This reuses the existing module-level `logger` in `TaskReconcilerService` and counts the decisions
the service already takes - no new module, no new dependency. The counters that decide what a line
says run inside `TaskReconcilerService.reconcile` (`torrent_stats/services/task_reconciler.py`), a
layer `tests/test_task_reconciler.py` already exercises, so the log contract is testable there.

1. `reconcile_loop` (exists) dequeues an `info_hash` from the Redis sorted set and calls
   `reconciler.reconcile(info_hash)`
2. `TaskReconcilerService.reconcile` (exists) reads `TorrentMetadata`, the hash's `TaskDocument`s
   and its `TrackerStatDocument`s, then decides which tasks to create or delete
3. `TaskReconcilerService.reconcile` (exists) counts each decision (`created`, `deleted`, `kept`)
   and returns the torrent-missing case with its counters at zero
4. out: one `INFO` record on logger `torrent_stats.worker` per call, plus one `DEBUG` record per
   created/deleted task - nothing is persisted and no caller consumes the counters

```mermaid
sequenceDiagram
    participant Q as reconcile_loop (exists)
    participant R as TaskReconcilerService (exists)
    participant T as TaskRepository / TorrentMetadataRepository / TrackerStatsRepository (exists)
    participant L as logger "torrent_stats.worker"
    Q->>R: 1. reconcile(info_hash)
    R->>L: 2. DEBUG "Reconciling info_hash=..."
    R->>T: 2. find torrent, tasks, tracker docs
    T-->>R: 2. documents
    R->>R: 3. decide create / delete / keep, count each
    R->>L: 3. DEBUG per created/deleted task
    R-->>Q: 4. return
    R->>L: 4. INFO "Reconciliation finished info_hash=... created=N deleted=N kept=N"
```

**Data**

```mermaid
erDiagram
    TorrentMetadata ||--o{ TaskDocument : "reconciled into"
    TorrentMetadata ||--o{ TrackerStatDocument : "trackers reconciled"
```

New: nothing - read only, the counters live in a local variable for the duration of one call. One-way
constraints: none.

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | none - `reconcile` keeps its signature and its create/delete decisions; log calls are added around them |
| stored data | nothing to migrate - no document, field or index changes |
| readers | the API stdout log (`docker compose logs api`) gains one `INFO` line per reconciled hash and `DEBUG` lines per decision; no code parses them |

Data: none - reconciliation writes tasks exactly as today, the change only emits log records.

## Surface

None - `TaskReconcilerService.reconcile` is consumed in-process by `reconcile_loop`; no route,
payload or status code changes.

## Landing

None - log statements and local counters inside one module; nothing persisted, no contract a
consumer binds to, no dependency, no backfill.

- Nothing else in this change is hard to reverse

## Criteria

### S1: One INFO line closes every reconciled info hash (P1)

A pass that reaches the end of `reconcile` always reports its outcome at `INFO`.

**Acceptance Criteria**

1. WHEN `TaskReconcilerService.reconcile(info_hash)` finishes for a hash whose `TorrentMetadata` exists THEN the system SHALL emit exactly one record at level `INFO` on logger `torrent_stats.worker` whose message contains `info_hash=<the hash>`, `created=<n>`, `deleted=<n>` and `kept=<n>`.
2. WHEN the torrent exists with no tasks and one tracker document THEN that `INFO` record SHALL
   read `created=2 deleted=0 kept=0`.
   - torrent with no tasks and no trackers → `created=1 deleted=0`; completed `scrape_torrent` plus
     completed `scrape_stats` for every tracker → `created=0 deleted=0 kept=2`
3. WHEN the torrent document for the hash is absent THEN the system SHALL emit the `INFO` record
   with `created=0 deleted=0 kept=0` and `outcome=skipped`, and SHALL NOT write any task.
4. WHEN `reconcile` is called twice for the same hash THEN the system SHALL emit one `INFO` record per call, and the second record SHALL read `created=0 deleted=0`.

### S2: Every create and delete decision is visible at DEBUG (P2)

What the counters count is also printed as it happens, so a pass can be reconstructed line by line.

**Acceptance Criteria**

5. WHEN `reconcile` creates a task THEN the system SHALL emit one `DEBUG` record on logger
   `torrent_stats.worker` naming `task_type` (`scrape_torrent` or `scrape_stats`), `info_hash`,
   `tracker_url` when the task has one, and `reason` (`missing` or `expired`).
6. WHEN `reconcile` deletes a task THEN the system SHALL emit one `DEBUG` record naming the deleted
   task `id`, its `task_type` and `reason` (`expired` or `duplicate`).
7. WHEN `reconcile` leaves the existing tasks untouched THEN the system SHALL emit no `DEBUG`
   record for a created or deleted task, only the start record and the closing `INFO` record.

## Out of scope

| Excluded | Why |
| --- | --- |
| Logging in `reconcile_loop` around `dequeue` / dispatch | the loop already logs its failures; the requirement is the pass inside `reconcile` |
| Changing `reconcile`'s exception behaviour or adding a failure summary line | the loop's `logger.exception` already reports a broken pass; this is question Q5 below |
| Metrics or tracing for reconciliation counters | the repo already exposes Prometheus business metrics; this feature is log lines only |
| Renaming the `torrent_stats.worker` logger used by `task_queue.py` and the worker routers | out of scope of `reconcile`; captured as question Q4 below |
| README / architecture doc updates | no setting, route or stored shape changes |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Message format | prose plus `key=value` pairs, arguments passed through `%s` / `%d` placeholders | matches existing calls such as `logger.info("Task %s failed: %s", ...)` and stays greppable by `info_hash=` | n |
| Start record | one `DEBUG` `Reconciling info_hash=<hash>` at entry | pairs with the closing `INFO` so a pass that hangs is visible | n |
| `kept` counting | one per existing task that survives the pass, duplicates pruned before counting | makes `created + kept` comparable to the task count after the pass | n |
| Duplicate pruning | counted once in `deleted`, `reason=duplicate` | a pruned duplicate is a deletion like any other | n |
| Duration field | none | `INFO` lines stay stable for the tests; the loop's timestamps already date the pass | n |

**Open questions (block the build):**

- **Q1 - `blocks`**: which fields the closing `INFO` carries. Recommendation: `info_hash`,
  `created`, `deleted`, `kept`, and `outcome=skipped` only for the missing-torrent case. The
  alternative is adding `duration_ms` and `trackers=<n>`.
- **Q2 - `blocks`**: whether the missing-torrent case logs at all. Recommendation: yes, one `INFO`
  with `outcome=skipped`, so every dequeued hash closes with a line. Alternative: `DEBUG` only, or
  nothing (today's silence).
- **Q3 - `blocks`**: per-decision level. Recommendation: `DEBUG` for each created/deleted task and
  one `INFO` for the summary. Alternative: `INFO` for deletions too (destructive action, louder).
- **Q4 - `blocks`**: logger name. Recommendation: keep `torrent_stats.worker`, already declared in
  the module, so log filters and existing `caplog` assertions stay valid. Alternative: introduce
  `torrent_stats.reconciler`.
- **Q5 - `blocks`**: the failure path. Recommendation: leave it to `reconcile_loop`'s
  `logger.exception`, so no `INFO` closes a pass that raised. Alternative: emit
  `level=ERROR outcome=failed` from `reconcile` before re-raising.

## Differences from the source

None - the product matches the source; the request is a log line, with no capture to depart from.

## Sources

- Request in conversation (2026-12-05) - binding - "vamos adicionar logs na reconciliação. pelo
  menos um log deve ser emitido como info ao finalizar a reconciliação de um info hash."
- `torrent_stats/services/task_reconciler.py` (exists) - binding for the decisions being logged
- `tests/test_task_reconciler.py` (exists) - binding for the layer the log contract is proven in
