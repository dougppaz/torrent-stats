# Scrape Torrent Task Lifecycle

**Approved**: 2026-12-05 - user: "aprovado, mas vou fazer a implementacao em outra sessao."

> Build this with **tlc-implement**. Every criterion becomes a check with a proof; nothing under
> the open questions is settled while building.

## Problem

Currently, `TaskReconcilerService` resets expired failed `scrape_torrent` tasks in place rather than replacing them, leaves expired claimed tasks untouched during reconciliation, and `TaskClaimController` executes an automatic duplicate task cleanup routine (`cleanup_duplicate_tasks`) on every task claim. This cleanup deletion removes completed or older tasks, creating a race condition where subsequent reconciliation cycles fail to find completed task records and trigger unwanted re-scraping.

When this ships, `TaskReconcilerService` creates a fresh `pending` `scrape_torrent` task when none exists, deletes expired `failed` (exceeding failure cooldown) or `claimed` (exceeding lease seconds) tasks and creates a new `pending` task, leaves `completed` tasks intact with zero re-scrape attempts, `POST /worker/torrents` only marks existing tasks as `completed`, and all non-CLI task cleanup routines are removed.

## Shape

This reuses existing `TaskReconcilerService`, `TaskClaimController`, `TorrentUploadController`, and `TaskRepository`. Rules for task reconciliation, task completion, and task claim without duplicate cleanup run in Python services and controllers reached by repository and API unit tests.

1. `TaskQueueService` (exists) dequeues `info_hash` and hands it to `TaskReconcilerService` (exists)
2. `TaskReconcilerService` (exists) queries `TaskRepository` (exists); if no `scrape_torrent` task exists, it saves a new `TaskDocument` with `status="pending"`
3. `TaskReconcilerService` (exists) queries `TaskRepository` (exists); if an expired `failed` or expired `claimed` `scrape_torrent` task exists, it deletes the expired task and saves a new `TaskDocument` with `status="pending"`
4. `TaskReconcilerService` (exists) queries `TaskRepository` (exists); if a `completed` `scrape_torrent` task exists, it takes no action
5. Worker claims a task via `TaskClaimController` (exists), updating task status to `claimed` in `TaskRepository` (exists) without duplicate task cleanup
6. Worker uploads torrent file to `TorrentUploadController` (exists), which marks matching `scrape_torrent` task(s) as `completed` in `TaskRepository` (exists) without task cleanup

```mermaid
sequenceDiagram
    participant TQS as TaskQueueService
    participant TRS as TaskReconcilerService
    participant TR as TaskRepository
    participant TCC as TaskClaimController
    participant TUC as TorrentUploadController

    Note over TQS,TR: 1-4. Reconciliation flow
    TQS->>TRS: 1. dequeue info_hash
    TRS->>TR: 2. find_by_info_hash (no scrape task -> save pending)
    TRS->>TR: 3. delete expired failed/claimed task, save pending
    TRS->>TR: 4. completed task exists -> no-op

    Note over TCC,TR: 5. Claim flow (no cleanup)
    TCC->>TR: 5. claim_task (updates to claimed, no cleanup)

    Note over TUC,TR: 6. Upload flow
    TUC->>TR: 6. upload_torrent (marks scrape task completed, no cleanup)
```

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | `scrape_torrent` task lifecycle: created `pending` when absent, deleted and recreated `pending` when failed past cooldown or claimed past lease, terminal when `completed`; non-CLI task cleanup is removed |
| stored data | No schema migrations; CouchDB task documents for expired `failed` or expired `claimed` `scrape_torrent` tasks are deleted and replaced by a fresh `TaskDocument` |
| readers | `TaskClaimController.claim_task()` no longer deletes duplicate tasks during claim; `TaskReconcilerService.reconcile()` manages `scrape_torrent` task lifecycle |

```mermaid
erDiagram
    TorrentMetadata ||--o{ TaskDocument : "has"
```

New: nothing - read only. CouchDB schema is unchanged.

```mermaid
stateDiagram-v2
    [*] --> pending : reconcile (no task exists)
    pending --> claimed : claim_task
    claimed --> scraping : worker processing
    scraping --> completed : upload_torrent
    claimed --> completed : upload_torrent
    scraping --> failed : fail_task
    claimed --> failed : fail_task
    claimed --> [*] : reconcile (lease expired -> deleted)
    failed --> [*] : reconcile (cooldown expired -> deleted)
    completed --> [*] : CLI tasks clear only
```

## Surface

None - nothing consumed outside (existing route signatures remain unchanged)

## Landing

None - no new persistence schema, external dependencies, or breaking contract changes

- Nothing else in this change is hard to reverse

## Criteria

### S1: Scrape Torrent Task Reconciliation and Lifecycle (P1)

Deterministic `scrape_torrent` task lifecycle during reconciliation and torrent upload without collateral cleanup deletions.

**Acceptance Criteria**

1. WHEN `TaskReconcilerService.reconcile(info_hash)` runs and no `scrape_torrent` task exists for `info_hash` THEN the system SHALL save a new `TaskDocument` with `task_type="scrape_torrent"` and `status="pending"`.
   - zero tasks exist → creates pending `scrape_torrent` task
2. WHEN `TaskReconcilerService.reconcile(info_hash)` runs and a `scrape_torrent` task exists with `status="failed"` whose elapsed time since `last_attempt_at` is greater than or equal to `worker_scrape_torrent_failure_cooldown_seconds` THEN the system SHALL delete the expired failed task from `TaskRepository` and save a new `TaskDocument` with `task_type="scrape_torrent"` and `status="pending"`.
   - `last_attempt_at` 3601s ago (cooldown 3600s) → old task deleted and new pending task created; `last_attempt_at` 1800s ago → no deletion and no new task created
3. WHEN `TaskReconcilerService.reconcile(info_hash)` runs and a `scrape_torrent` task exists with `status="claimed"` whose lease has expired (`now >= lease_expires_at` or `now - claimed_at >= worker_task_lease_seconds`) THEN the system SHALL delete the expired claimed task from `TaskRepository` and save a new `TaskDocument` with `task_type="scrape_torrent"` and `status="pending"`.
   - lease expired 10s ago → old task deleted and new pending task created; lease expires in 60s → no deletion and no new task created
4. WHEN `TaskReconcilerService.reconcile(info_hash)` runs and a `scrape_torrent` task exists with `status="completed"` THEN the system SHALL not delete or create any `scrape_torrent` task for that `info_hash`.
   - completed task exists → `TaskRepository.save` not called for `scrape_torrent`, `TaskRepository.delete` not called
5. WHEN a worker submits a `.torrent` file to `POST /worker/torrents` for an `info_hash` with an existing `scrape_torrent` task THEN the system SHALL mark that task with `status="completed"` and SHALL not invoke task deletion or cleanup routines.
   - claimed `scrape_torrent` task exists → updated to status "completed" with no deletions
6. WHEN a worker calls `POST /worker/tasks/claim` THEN the system SHALL claim the candidate task without executing duplicate task cleanup or deletion.
   - claim task executes → `cleanup_duplicate_tasks` is not called, no tasks deleted from repository
7. WHEN `python -m torrent_stats tasks clear` executes via CLI THEN the system SHALL retain its task queue deletion functionality and delete all task documents from the tasks database.
   - CLI command `tasks clear` → deletes task documents as configured

## Out of scope

| Excluded | Why |
| --- | --- |
| Changing `scrape_stats` task lifecycle | The user specified lifecycle review specifically for `scrape_torrent` tasks |
| Altering CouchDB document schema or IDs | `TaskDocument` existing model and auto-generated ID structure remain compatible |
| Changing CLI worker management commands | CLI workers commands are unrelated to task lifecycle |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Deleting expired tasks before creating new task | Delete expired `scrape_torrent` tasks for the `info_hash` and save one new `pending` task | User specified deleting current task and recreating pending task | y |
| Claimed lease expiration determination | `now >= lease_expires_at` if set, otherwise `now - claimed_at >= worker_task_lease_seconds` | Aligns with existing lease tracking and claimable view | y |
| Completed scrape task immutability | Completed `scrape_torrent` task remains terminal permanently | User specified completed tasks prevent unnecessary scrape attempts | y |
| Removal of `cleanup_duplicate_tasks` | Remove `cleanup_duplicate_tasks` entirely from `TaskClaimController` | User specified only CLI task clean must remain and others removed | y |

**Open questions:** none - all resolved or logged above.

## Differences from the source

None - the product matches the source

## Sources

- User prompt - binding - Reconcile missing scrape_torrent to pending, delete and recreate expired failed/claimed tasks, preserve completed tasks without scraping, mark upload as completed, and remove non-CLI task cleanup.
