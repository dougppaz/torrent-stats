# CouchDB Mango indexes

**Approved**: 2026-12-05 - user: "opcao 1, faca o plano baseado no que discutimos e implemente em seguida."

> Build this with **tlc-implement**. Every criterion becomes a check with a proof; nothing under
> the open questions is settled while building.

## Problem

Every query this API issues through `CouchDBClient.find_by_selector` runs as a CouchDB `_find` with no Mango index behind it. Verified on the live instance (couchdb 3.5, `curl .../_index` for each of `torrent_stats`, `torrent_stats_tasks`, `torrent_trackers_stats`): the only index present is the special `_all_docs`, and a probe `_find` on `{"info_hash": "..."}` answers with `"No matching index found, create an index to optimize query time."` That makes every `find_by_info_hash`, `find_by_info_hash_and_tracker` and `find_by_key_hash` a full scan that grows linearly with the databases, and the cost lands on the read path the API exercises on every torrent request (`TorrentController.get_torrent` reads tracker stats and the reconciler reads tasks per queued hash).

When this ships, the three selector queries are served by b-tree indexes CouchDB maintains automatically, and `_find` answers without the missing-index warning.

## Shape

This reuses `CouchDBClient` (one new ensure method) and the existing per-repository `ensure_*` pattern (`TorrentMetadataRepository.ensure_view_exists`, `TaskRepository.ensure_view_exists`) instead of introducing deployment scripts or a migration tool. The index-creation rules run in `torrent_stats/db`, a layer the pytest suite reaches with the repo's own mocks. `TorrentMetadataRepository.find_by_info_hash` is already index-backed: it reads by `_id = info_hash` on the primary b-tree, so it takes no Mango index (see Out of scope).

1. repository `__init__` -> `ensure_indexes()` (exists, pattern) - computes the index list this repository needs
2. `ensure_indexes` -> `CouchDBClient.ensure_json_index` (door 1) - lists the bank's `_index`, creates each missing Mango index via POST `_index`, skips existing ones
3. out: `_index` metadata documents persisted in each CouchDB database (door 1)

```mermaid
sequenceDiagram
    participant Repo as Repository.__init__
    participant C as CouchDBClient
    participant DB as CouchDB _index

    Repo->>C: 1. ensure_json_index(ddoc, name, fields)
    C->>DB: 2. GET _index
    DB-->>C: index list
    alt 3. index missing
        C->>DB: 3. POST _index (fields, ddoc, name)
        DB-->>C: created
    end
```

**Changes underneath**

```mermaid
erDiagram
    TaskDocument ||--o{ TRACKER_DOC : none
```

Data: none - only CouchDB index metadata documents are written, one per Mango index; no domain entity, attribute or document shape changes.

New: nothing - index metadata only, created by CouchDB itself (`_design/<ddoc>` documents).

| Front | What changes |
| --- | --- |
| domain | nothing - no term changes meaning |
| stored data | nothing to migrate - index metadata documents are additive, created by CouchDB itself under `_design/<ddoc>` |
| readers | `find_by_selector` callers (`TaskRepository.find_by_info_hash`, `TrackerStatsRepository.find_by_info_hash`, `find_by_info_hash_and_tracker`, `WorkerKeyRepository.find_by_key_hash`) are served by indexes; no call site changes |

## Surface

None - nothing consumed outside: no route, schema, CLI or worker contract changes.

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| Mango index definitions per database | `torrent_trackers_stats`: ddoc `index_trackers`, name `by_info_hash_and_tracker_url`, fields `["info_hash", "tracker_url"]`; `torrent_stats_tasks`: ddoc `index_tasks`, name `by_info_hash`, fields `["info_hash"]`; `torrent_stats`: ddoc `index_worker_keys`, name `by_key_hash`, fields `["key_hash"]` | Plain views (map/reduce design docs) for these selectors; rejected because the code path is `_find`/selector and Mango indexes are picked by the planner without touching a call site |
| Mango index for prefix selectors (found mid-build) | `torrent_trackers_stats`: ddoc `index_trackers`, name `by_info_hash`, fields `["info_hash"]` | Relying on the composite `["info_hash", "tracker_url"]` for prefix-only selectors; rejected because the couchdb 3.5 planner does not serve a single-field selector from a compound index (live `_find` kept answering the missing-index warning until a single-field index existed) |

- Nothing else in this change is hard to reverse: each index is one metadata document and one `DELETE /<db>/_index/<ddoc>/json/<name>` removes it.

## Criteria

### S1: The three selector banks are index-backed (P1)

Repositories ensure their Mango indexes idempotently, and CouchDB serves the selectors from them.

**Acceptance Criteria**

1. WHEN `TrackerStatsRepository` is instantiated against a database that lacks a Mango index on `info_hash` THEN the client SHALL create a JSON index with fields `["info_hash", "tracker_url"]`.
2. WHEN `TaskRepository` is instantiated against a database that lacks a Mango index on `info_hash` THEN the client SHALL create a JSON index with fields `["info_hash"]`.
3. WHEN `WorkerKeyRepository` is instantiated against a database that lacks a Mango index on `key_hash` THEN the client SHALL create a JSON index with fields `["key_hash"]`.
4. WHEN a repository is instantiated and the bank already lists its index THEN the client SHALL not POST `_index` again (exactly one index with that ddoc and name).
5. WHEN a repository is instantiated against a database whose `_index` answer fails THEN the repository SHALL not break instantiation (the ensure step swallows its own failure, mirroring `ensure_view_exists`).
6. WHILE CouchDB runs at the configured URL, WHEN the three repositories are instantiated against the live banks THEN each bank's `_index` listing SHALL contain its index, and probe `_find` requests on `{"info_hash": ...}` (`torrent_trackers_stats`, `torrent_stats_tasks`) and `{"key_hash": ...}` (`torrent_stats`) SHALL return a response with no warning field.

## Out of scope

| Excluded | Why |
| --- | --- |
| Stabilizing `TrackerStatDocument` `_id` (currently `abs(hash(tracker_url))`, salted per Python process) | A one-way door with an existing-data backfill; deferred so this change stays additive |
| Prefix scans on `_all_docs` instead of Mango indexes | Only viable once the `_id` is stable; same dependency as the row above |
| Indexes for views (`tasks/claimable`, `tasks/metrics`, `torrents/count`) | Views already have their own b-trees |
| A Mango index on the torrents bank (`torrent_stats`) | `TorrentMetadataRepository.find_by_info_hash` never reaches `_find`: it looks up the document by `_id = info_hash` through `CouchDBClient.get_doc`, a primary b-tree scan that is already the fastest possible lookup. The bank's only selector is the rare `count_torrents` fallback (`{"info_hash": {"$exists": True}}`) and the live `_explain` picked `by_info_hash` when a probe index existed — equal full-range scan to `_all_docs`, with extra write cost per saved torrent. Adding it would be a redundant index with no read gain |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Index names and ddocs | `index_trackers/by_info_hash_and_tracker_url`, `index_tasks/by_info_hash`, `index_worker_keys/by_key_hash` | The couchdb 3.5 planner does not serve a prefix selector from a composite index (live `_find` warning until `index_trackers/by_info_hash` existed), so the trackers bank ensures the prefix index beside the composite, per the mid-build `Landing` row | y - user delegated |
| Where ensure runs | Each repository's `__init__`, listing `_index` before each create (same per-request cadence as today's `ensure_view_exists`) | Keeps tests working without live CouchDB and mirrors the existing pattern | y - user delegated |

**Open questions:** none - all resolved or logged above.

## Differences from the source

None - the product matches the source

## Sources

- User request and discussion in this session - binding - create Mango indexes for the three selector banks (option 1), with the evidence from the live `_index` listing and the missing-index warning
