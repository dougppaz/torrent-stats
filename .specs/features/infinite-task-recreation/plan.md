# Fix Infinite Task Re-Creation & Task Duplication

**Approved**: 2026-11-29 - user: "sim, vamos implementar"

## Problem

When workers complete a `scrape_torrent` task and upload a torrent, task maintenance routines or cleanup jobs occasionally delete completed task documents. Because `TorrentController.get_torrent()` relies solely on the presence of an active or recent task document in CouchDB to determine whether a scrape has been attempted, deleting the completed task document causes the API to falsely conclude that the torrent has never been scraped. 

This triggers an infinite re-scraping loop where the API continuously re-creates new `pending` tasks for already completed torrents, and multiple duplicate task documents proliferate in the database.

When this ships, successfully scraped torrents record permanent completion state on `TorrentMetadata`, preventing any future re-creation of `scrape_torrent` tasks even if task documents are cleaned up or deleted, and upload controllers properly resolve and complete all duplicate tasks.

## Shape

This builds upon `TorrentMetadata` model fields, `TorrentController` (existing), and `TorrentUploadController` (existing) to decouple task history from task re-creation guards.

1. **Persistent Completion State (`TorrentMetadata`)**:
   - Add `scrape_completed_at: datetime | None = None` to `TorrentMetadata` model in `torrent_stats/db/models.py`.
2. **Guarded Task Re-Creation (`TorrentController`)**:
   - In `TorrentController.get_torrent()` (`torrent_stats/controllers/torrents.py`), check `if torrent.scrape_completed_at is not None` in addition to checking active tasks. If `scrape_completed_at` is set, do not re-create a `scrape_torrent` task.
3. **Comprehensive Task Completion & State Update (`TorrentUploadController`)**:
   - In `TorrentUploadController.upload_torrent()` (`torrent_stats/controllers/upload_torrent.py`), update `torrent.scrape_completed_at = now` and mark **all** matching `scrape_torrent` tasks for that `info_hash` as `"completed"` (instead of using `next(...)` for only the first task).

```mermaid
sequenceDiagram
    participant Client as API Client / GET /torrents/{hash}
    participant TC as TorrentController (existing)
    participant TOR as TorrentMetadataRepository (existing)
    participant TR as TaskRepository (existing)
    Client->>TC: GET /torrents/{hash}
    TC->>TOR: get_or_create(hash)
    TOR-->>TC: TorrentMetadata (scrape_completed_at)
    alt scrape_completed_at is not None or active task exists
        Note over TC: Do NOT create new scrape_torrent task
    else No active task and scrape_completed_at is None
        TC->>TR: save(TaskDocument(status="pending"))
    end
```

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | `TorrentMetadata` model (`torrent_stats/db/models.py`) with `scrape_completed_at` |
| stored data | `TorrentMetadata` documents gain `scrape_completed_at` field |
| readers | `TorrentController` (existing) and `TorrentUploadController` (existing) |

```mermaid
erDiagram
    TorrentMetadata ||--o{ TaskDocument : "guards re-creation via scrape_completed_at"
```

New: `scrape_completed_at` field on `TorrentMetadata`, updated task guard logic in `TorrentController` and `TorrentUploadController`. One-way constraints: none.

## Surface

None - consumed internally by API controllers and remote workers.

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| Persistent `scrape_completed_at` timestamp on `TorrentMetadata` | Field on `TorrentMetadata` model preventing task re-creation | Relying purely on transient task document existence in CouchDB (rejected: leads to infinite re-scraping when tasks are cleaned up/deleted). |

- Nothing else in this change is hard to reverse

## Criteria

### S1: Persistent Completion State & Guarded Task Re-Creation (P1)

As a system operator, I want completed torrent scrapes to be permanently recorded on torrent metadata so that tasks are never infinitely re-created.

**Acceptance Criteria**

1. WHEN a torrent is successfully uploaded via `POST /worker/torrents` THEN the system SHALL set `torrent.scrape_completed_at` to the current timestamp and mark **all** `scrape_torrent` tasks for that `info_hash` as `"completed"`.
2. WHEN `GET /torrents/{hash}` is called and `torrent.scrape_completed_at` is not `None` THEN the system SHALL **not** create a new `scrape_torrent` task, even if no active task documents exist in the task repository.
3. WHEN a torrent has never been scraped (`scrape_completed_at` is `None` and no active/failed task exists outside cooldown) THEN `GET /torrents/{hash}` SHALL create a new `scrape_torrent` task with status `"pending"`.

## Out of scope

| Excluded | Why |
| --- | --- |
| Automatic bulk migration of old torrent documents | Existing torrents without `scrape_completed_at` will naturally evaluate and set it upon next detail fetch or upload. |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Field name on `TorrentMetadata` | `scrape_completed_at` | Clean, descriptive datetime field following project conventions (`last_hit_at`, `updated_at`, etc.) | y |

**Open questions:** none - all resolved or logged above.

## Differences from the source

None - resolves infinite task re-creation and duplicate task proliferation robustly.

## Sources

- Production logs & investigation - binding - eliminates infinite task re-creation loop and handles duplicate task completion.
