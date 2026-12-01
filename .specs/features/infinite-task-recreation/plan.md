# Fix Infinite Task Re-Creation & Task Duplication (Task Existence & Reset Architecture)

**Approved**: 2026-11-29 - user: "tente outra abordagem (sem storage_params nem scrape_completed_at, por existencia e reset de tasks)"

## Problem

When workers complete a `scrape_torrent` task and upload a torrent, task maintenance routines or cleanup jobs occasionally delete completed task documents. Because `TorrentController.get_torrent()` previously checked only for *active* tasks (`pending`, `claimed`, `scraping`), deleting completed task documents caused the API to falsely conclude that no scrape task existed, triggering an infinite re-scraping loop and creating duplicate task documents.

When this ships, task creation guards rely strictly on task history in `TaskRepository`: if any `scrape_torrent` task already exists for an `info_hash` (regardless of status: `completed`, `pending`, `claimed`, `scraping`), a new task document is **never** created. If existing tasks are `failed` and their failure cooldown has expired, the system **resets the existing task to `pending`** instead of spawning a new duplicate document.

## Shape

This builds upon `TorrentController` and `TaskRepository` to enforce strict task existence and failure resetting.

1. **Strict Task Existence Guard (`TorrentController`)**:
   - In `TorrentController.get_torrent()` (`torrent_stats/controllers/torrents.py`), check if **any** `scrape_torrent` task exists for the `info_hash` across all statuses (`completed`, `pending`, `claimed`, `scraping`, `failed`).
   - If *any* non-failed task exists (or failed task within cooldown), do not create a new task.
   - If all existing tasks are `failed` and cooldown has expired, reset the latest failed task's status to `pending` and clear error/timestamps instead of creating a duplicate document.
   - Only create a brand new task document if **zero** `scrape_torrent` tasks exist for that `info_hash`.
2. **Comprehensive Completion (`TorrentUploadController`)**:
   - When a torrent upload succeeds, mark **all** matching `scrape_torrent` tasks for that `info_hash` as `"completed"`.

```mermaid
sequenceDiagram
    participant Client as API Client / GET /torrents/{hash}
    participant TC as TorrentController (existing)
    participant TR as TaskRepository (existing)
    Client->>TC: GET /torrents/{hash}
    TC->>TR: find_by_info_hash(hash)
    TR-->>TC: existing_tasks
    alt Any scrape_torrent task exists (completed, pending, claimed, scraping, or failed within cooldown)
        Note over TC: Do NOT create new task (or reset failed task if cooldown expired)
    else Zero scrape_torrent tasks exist
        TC->>TR: save(TaskDocument(status="pending"))
    end
```

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | Task existence check and failure reset logic in `TorrentController` (`torrent_stats/controllers/torrents.py`) |
| stored data | None (no new fields on `TorrentMetadata`) |
| readers | `TorrentController` (`torrent_stats/controllers/torrents.py`) |

```mermaid
erDiagram
    TaskRepository ||--o{ TaskDocument : "queries and resets existing tasks by info_hash"
```

New: task existence check and failure reset logic in `TorrentController` and completion marking in `TorrentUploadController`. One-way constraints: none.

## Surface

None - consumed internally by API controllers and remote workers.

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| Strict task existence check across all statuses in `TorrentController` | Checking if any task exists for info_hash and resetting failed tasks | Using proxy fields on `TorrentMetadata` like `scrape_completed_at` or `storage_params` (rejected per user feedback). |

- Nothing else in this change is hard to reverse

## Criteria

### S1: Strict Task Existence & Failure Reset (P1)

As a system operator, I want the system to prevent duplicate task creation by checking task existence across all statuses and resetting failed tasks in place.

**Acceptance Criteria**

1. WHEN `GET /torrents/{hash}` is called and at least one `scrape_torrent` task exists for that `info_hash` (with status `completed`, `pending`, `claimed`, or `scraping`) THEN the system SHALL **not** create a new `scrape_torrent` task.
2. WHEN `GET /torrents/{hash}` is called and all existing `scrape_torrent` tasks are `failed` with expired failure cooldown THEN the system SHALL reset the existing failed task to `pending` rather than creating a new task document.
3. WHEN `POST /worker/torrents` successfully uploads a torrent THEN the system SHALL mark **all** matching `scrape_torrent` tasks for that `info_hash` as `"completed"`.

## Out of scope

| Excluded | Why |
| --- | --- |
| External schema changes | Avoids adding proxy fields to `TorrentMetadata`. |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Resetting failed tasks | Reset existing failed task in place on cooldown expiration | Prevents creating duplicate task IDs and maintains clean task history | y |

**Open questions:** none - all resolved or logged above.

## Differences from the source

None - strictly implements existence-based deduplication and in-place reset.

## Sources

- User feedback - binding - implement task deduplication via task existence and reset instead of storage_params or scrape_completed_at.
