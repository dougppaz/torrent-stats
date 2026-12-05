# Torrent Tasks Endpoint

**Approved**: 2026-12-05 - user: "siga com a implementacao"

> Build this with **tlc-implement**. Every criterion becomes a check with a proof; nothing under
> the open questions is settled while building.

## Problem

`GET /torrents/{hash}` couples torrent metadata and tracker statistics with background task records (`tasks` field in `TorrentDetailResponse`). Tasks are operational and debugging artifacts (`scrape_torrent`, `scrape_stats`) that track worker lifecycle state, rather than core torrent metadata consumed by end users. Querying `TaskRepository.find_by_info_hash` on every `GET /torrents/{hash}` call introduces unnecessary database reads on CouchDB and bloats the response payload with ephemeral task details used solely for debugging.

When this ships, `GET /torrents/{hash}` returns clean metadata and tracker statistics without the `tasks` attribute, and a dedicated endpoint `GET /torrents/{hash}/tasks` provides the complete list of tasks for debugging and operational visibility.

## Shape

This reuses `TorrentController`, `TaskRepository`, and `ValidatedInfoHash` instead of introducing new controllers or database queries. Rules for resolving torrent tasks and formatting responses run in FastAPI route handlers and controllers covered by the repository and API pytest suite.

1. `GET /torrents/{hash}` enters -> `torrents_router` (exists) - parses path and query parameters
2. `torrents_router` (exists) invokes `TorrentController.get_torrent` (exists)
3. `TorrentController.get_torrent` (exists) - records hits, enqueues to task queue, and returns `TorrentDetailResponse` without `tasks`
4. `GET /torrents/{hash}/tasks` enters -> `torrents_router` (exists) - validates `hash` format
5. `torrents_router` (exists) invokes `TorrentController.get_torrent_tasks` (door 1)
6. `TorrentController.get_torrent_tasks` (door 1) queries `TaskRepository` (exists) for tasks matching `info_hash`
7. `TorrentController.get_torrent_tasks` (door 1) maps task documents to `list[TaskResponse]` and returns HTTP 200

```mermaid
sequenceDiagram
    participant C as Client
    participant R as torrents_router
    participant TC as TorrentController
    participant TR as TaskRepository

    Note over C,TC: 1. Fetch Torrent Details
    C->>R: 1. GET /torrents/{hash}
    R->>TC: 2. get_torrent(hash)
    TC-->>R: 3. TorrentDetailResponse (no tasks)
    R-->>C: 200 OK (no tasks)

    Note over C,TR: 2. Fetch Debug Tasks
    C->>R: 4. GET /torrents/{hash}/tasks
    R->>TC: 5. get_torrent_tasks(hash)
    TC->>TR: 6. find_by_info_hash(hash)
    TR-->>TC: TaskDocument list
    TC-->>R: 7. list[TaskResponse]
    R-->>C: 200 OK (JSON array)
```

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | `TorrentDetailResponse` no longer includes `tasks: list[TaskResponse]` |
| stored data | nothing to migrate - `TaskDocument` and `TorrentMetadata` database documents are unchanged |
| readers | callers of `GET /torrents/{hash}` receive payload without `tasks`; debugging tools call `GET /torrents/{hash}/tasks` |

```mermaid
erDiagram
    TorrentMetadata ||--o{ TrackerStatDocument : "tracks"
    TorrentMetadata ||--o{ TaskDocument : "referenced_by"
```

New: nothing - read only.

## Surface

| Route | In | Out | Status | Who |
| --- | --- | --- | --- | --- |
| `GET /torrents/{hash}` | `hash: ValidatedInfoHash`, `trackers: list[str] (optional)` | `TorrentDetailResponse` | `200`, `422` | anyone |
| `GET /torrents/{hash}/tasks` | `hash: ValidatedInfoHash` | `list[TaskResponse]` | `200`, `422` | anyone |

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| Task inspection endpoint separation | `GET /torrents/{hash}/tasks` returning `list[TaskResponse]`, `TorrentDetailResponse` without `tasks` field | Keeping `tasks` as an optional query parameter `?include_tasks=true` on `GET /torrents/{hash}`; rejected because tasks are purely operational/debugging and the user requested a distinct endpoint |

- Nothing else in this change is hard to reverse

## Criteria

### S1: Separate task listing endpoint from torrent detail endpoint (P1)

Clients fetch torrent metadata without task overhead, and access task details via dedicated debug route.

**Acceptance Criteria**

1. WHEN `GET /torrents/{hash}` is called with a valid info hash THEN the system SHALL return HTTP 200 with `TorrentDetailResponse` that does not include the `tasks` attribute.
2. WHEN `GET /torrents/{hash}/tasks` is called with a valid info hash THEN the system SHALL return HTTP 200 with a JSON array `list[TaskResponse]` containing all task documents associated with `info_hash`.
3. WHEN `GET /torrents/{hash}/tasks` is called with a valid info hash that has no associated tasks THEN the system SHALL return HTTP 200 with an empty array `[]`.
4. IF `GET /torrents/{hash}/tasks` is called with an invalid info hash format THEN the system SHALL return HTTP 422.

## Out of scope

| Excluded | Why |
| --- | --- |
| Authentication / worker key requirement on `GET /torrents/{hash}/tasks` | The endpoint is a public read debugging interface matching `GET /torrents/{hash}` |
| Pagination and filtering on `GET /torrents/{hash}/tasks` | Total tasks per torrent are small (`scrape_torrent` + one `scrape_stats` per tracker), rendering pagination unnecessary |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Response shape of `GET /torrents/{hash}/tasks` | Direct JSON array `list[TaskResponse]` | Conforms to FastAPI list response conventions and simplifies consumer consumption | y - user delegated |
| `GET /torrents/{hash}` controller task querying | `TorrentController.get_torrent` removes `task_repository.find_by_info_hash` call | Avoids redundant CouchDB read on the primary metadata resolution path | y - user delegated |

**Open questions:** none - all resolved or logged above.

## Differences from the source

None - the product matches the source

## Sources

- User request - binding - remove task listing from `/torrents/{hash}` and create debug endpoint `/torrents/{hash}/tasks`
