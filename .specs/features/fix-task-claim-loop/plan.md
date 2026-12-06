# Fix task claim loop

**Approved**: 2026-12-06 - user: "ok"> Build this with **tlc-implement**. Every criterion becomes a check with a proof; nothing under
> the open questions is settled while building.

## Problem

`scrape_torrent` tasks for infohashes with ≥ 25 `scrape_stats` tasks are invisible to every
consumer of `TaskRepository.find_by_info_hash`: the Mango query (`POST /{db}/_find`) in CouchDB
has a **default limit of 25 results** with no pagination, and `_id` ordering places every
`scrape_stats` task before any `scrape_torrent` one. Who pays:

- **The worker**: tasks stuck in `claimed` are re-claiming every lease expiry (5 min) and being
  rescraped forever, always successfully — 2,476 "ghost" uploads created (`rev=1`,
  `claimed_at=null`) in the `torrent_stats_tasks` database up to 2026-12-06;
- **The API**: 19,208 task documents in the database (15,639 duplicated
  `scrape_stats pending`), claim averaging **11.09 s**
  (`http_request_duration_seconds_sum/count`), reconciliation queue backlog of 36–97 hashes
  with ~32 min latency;
- **The operator** (debugging): `GET /torrents/{hash}/tasks` lists zero `scrape_torrent` tasks
  for precisely the most active hashes in the system — the opposite of reality (172 documents).

Full evidence: `docs/investigations/scrape-torrent-task-loop.md` (branch
`investigate/scrape-torrent-task-loop`, raw link in `Sources`) — recommendations 1, 2, 3 and 4
of that document bind this plan.

When this ships: a claimed `scrape_torrent` task is completed exactly once by the upload that
delivered its metadata, `GET /torrents/{hash}/tasks` lists **every** task of the hash
(including `scrape_torrent`), the reconciler no longer multiplies tasks across consecutive
runs, and production's stuck tasks heal through the normal flow (claim → scrape → upload →
completed) — no one-off script.

## Shape

The fix reuses the existing modules entirely (`TaskRepository`, `TrackerStatsRepository`,
`CouchDBClient`, worker controllers, `TaskReconcilerService`, Redis queue) and does not change
the task state machine. Task/tracker identity is **by fields** (`info_hash`, `task_type`,
`tracker_url`) — never by `_id` parsing (AD-002); document ids stay randomized by the current
generator (`task-<info_hash>-<type>-<uuid8>`, `task-<info_hash>-<type>-<number>-<uuid8>` —
AD-002).

1. Every consumer of a hash's tasks (routers, controllers, reconciler) enters through
   `TaskRepository.find_by_info_hash` (exists) — the listing now **pages until exhausted**
   (assumption A1: `_all_docs` prefix scan `task-<info_hash>-`), returning ALL rows; the
   full-database fallback is removed (pagination is the mechanism — AD-002).
2. `TrackerStatsRepository.find_by_info_hash` (exists) — same complete-listing fix on the
   trackers database, consumed by the claim (scrape tracker list), `GET /torrents/{hash}` and
   the reconciler.
3. `worker/client.go` / `worker/tasks/scrape_torrent.go` (exists) — upload sends the optional
   `task_id` field received from the claim; legacy workers without the field stay valid.
4. `TorrentUploadController` (exists) — completes the task referenced by `task_id`
   (direct `update_task_status`; tolerates a missing id), then completes **every other**
   `scrape_torrent` task of the hash (any status) via the complete listing; when no
   `scrape_torrent` task is registered, creates **one** `completed` (randomized id).
5. `TaskReconcilerService.reconcile` (exists) — dedup beyond the 25 window with the
   consolidation rules of AD-004 (`scrape_torrent`) and keep-newest by `tracker_url`
   (`scrape_stats`); expire→delete→recreate preserved.
6. out: `TaskClaimResponse` shape unchanged; `GET /torrents/{hash}/tasks` now includes the
   `scrape_torrent` tasks; database converges through normal reconciliation.

```mermaid
sequenceDiagram
    participant W as worker/client.go (exists)
    participant U as TorrentUploadController (exists)
    participant TR as TaskRepository (exists)
    participant DB as CouchDBClient (exists)

    W->>U: 3. POST /worker/torrents (form: info_hash, name, total_size, task_id?, ...)
    U->>TR: 1. find_by_info_hash(hash) — complete listing
    TR->>DB: paginated _all_docs scan, prefix task-<hash>-
    TR-->>U: every task of the hash
    U->>TR: 4a. complete referenced task_id (tolerates missing)
    U->>TR: 4b. complete remaining scrape_torrent of the hash (any status)
    U->>TR: 4c. if none registered → create 1 completed (randomized id)
    U-->>W: 7. 201 ActionSuccessResponse
```

```mermaid
flowchart TD
    R["TaskReconcilerService.reconcile (exists)"] --> L["TaskRepository.find_by_info_hash (exists) — complete listing"]
    L --> T1{"TaskReconcilerService.reconcile (exists): AD-004 r1 — > 1 scrape_torrent and some completed?"}
    T1 -->|yes| D1["TaskRepository.delete + save (exists) — keep completed, delete the others"]
    T1 -->|no| T2{"TaskReconcilerService.reconcile (exists): AD-004 r2 — > 1 scrape_torrent and none completed?"}
    T2 -->|yes| D2["TaskRepository.delete (exists) — keep the newest created_at, delete the others"]
    T2 -->|no| T3{"TaskReconcilerService.reconcile (exists): single/persisted task expired? expired lease or failed past cooldown"}
    T3 -->|yes| D3["TaskRepository.delete + save (exists) — expire→delete→recreate pending (current logic)"]
    T3 -->|no| K["TaskRepository (exists) — keep, create nothing"]
    D1 --> S["TrackerStatsRepository.find_by_info_hash (exists) — trackers + stats tasks"]
    D2 --> S
    K --> S
    D3 --> S
    S --> S1N["TaskRepository.save (exists) — tracker_url absent from complete listing → create 1 pending"]
    S --> SDUP["TaskRepository.delete (exists) — > 1 scrape_stats per tracker_url → keep the newest"]
    S --> SEXP["TaskRepository.delete + save (exists) — expired scrape_stats → delete→recreate"]
```

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | "Task identity" becomes the field tuple (`info_hash`, `task_type`, `tracker_url`) instead of `_id` structure — who branches on `_id` today: `TaskDocument.set_id` (generation only), callers already filtering by fields; AD-002 |
| stored data | **nothing to migrate** — ids keep the current scheme; legacy randomized-id documents stay valid; consolidation (AD-004) happens on each hash's next reconciliation; production's stuck tasks heal through claim→scrape→upload |
| readers | `GET /torrents/{hash}/tasks` (now includes `scrape_torrent`), `TaskClaimResponse.trackers` (complete tracker list), `TorrentDetailResponse.tracker_stats` (complete), worker logs (tasks completed once) |

```mermaid
erDiagram
    INFOHASH ||--o{ TASK : "generates"
    INFOHASH ||--o{ TRACKER_STAT : "announces at"
    TRACKER_STAT ||--o| TASK : "scrape_stats ties to"
```

New: nothing — current entities and fields, no new shape. One-way constraints: none new (ids
unchanged — AD-002).

```mermaid
stateDiagram-v2
    [*] --> pending : reconciler creates
    pending --> claimed : claim (300s lease)
    claimed --> completed : worker upload (task_id and/or hash)
    pending --> completed : upload with no registered task (creates completed directly)
    claimed --> claimed : re-claim after lease expiry (today; heals via upload)
    completed --> [*] : consolidated by reconciler (AD-004 r1)
    claimed --> [*] : consolidated (AD-004 r2) or expire→delete→recreate
    pending --> [*] : consolidated (AD-004 r1/r2) or expire→delete→recreate
    pending --> failed : fail endpoint
    failed --> pending : expire→delete→recreate (cooldown elapsed)
```

## Surface

| Route | In | Out | Status | Who |
| --- | --- | --- | --- | --- |
| `POST /worker/torrents` (signature change) | current fields (`info_hash`, `name`, `total_size`, `torrent_file`, `storage_profile_key?`, `storage_params?`, `files?`) **+ optional `task_id`** (multipart Form, string, absent by default) | `ActionSuccessResponse` | `201`, `422` invalid info_hash, `401` without `X-Worker-Key` | authenticated Go worker; without `task_id` → legacy behaviour (completes all tasks of the hash) |

No other route changes signature: `POST /worker/tasks/claim`, `POST /worker/tasks/{task_id}/fail`
and `GET /torrents/{hash}/tasks` keep their shape (the latter starts including
`scrape_torrent` — content change, not contract change).

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| Optional field in the upload contract consumed by the Go worker | `POST /worker/torrents` multipart: `task_id: str \| None = None` (Form). Worker sends it whenever the claim returned one; absent ⇒ API completes all tasks of the hash. FastAPI/`pydantic` accepts absence ⇒ legacy worker stays valid | Dedicated ACK (`POST /worker/tasks/{id}/complete`): new route + new Go client method + yet another surface for claim/upload to already cover — the source's rec 2 explicitly reuses the upload as the ACK; the optional field achieves the same without a new route |

- Nothing else here is hard to reverse: ids kept (AD-002), no data migration, no new mandatory
  index (the prefix scan uses the natural `_id` order; the existing Mango index `index_tasks`
  need not exist or be removed).

## Criteria

### S1: Complete listing — every consumer sees every task/tracker of the hash (P1)

**Outcome:** with ≥ 25 `scrape_stats` for a hash, `scrape_torrent` tasks become visible again
and no operation lists only the first 25 rows.

**Acceptance Criteria**

1. WHEN `GET /torrents/{hash}/tasks` is called for a hash with 30 `scrape_stats` tasks and 3 `scrape_torrent` tasks THEN the response SHALL contain **33** tasks, including the 3 `scrape_torrent` (today: only the first 25 by `_id`)
2. WHEN a hash has any count N of tasks THEN `TaskRepository.find_by_info_hash` SHALL return exactly N rows, paging until exhausted, including N > 25
3. IF no task matches the hash THEN `find_by_info_hash` SHALL return an empty list without scanning the whole database (old fallback removed — AD-002)
4. WHEN a hash has 30 tracker documents THEN `TrackerStatsRepository.find_by_info_hash` SHALL return 30 rows, and the `TaskClaimResponse.trackers` of a `scrape_torrent` claim SHALL contain 30 URLs (today: 25 by the Mango limit)
5. WHEN `GET /torrents/{hash}` responds THEN `tracker_stats` SHALL list every tracker document of the hash, with no 25 cutoff
6. IF a listing is used for matching THEN callers SHALL compare fields (`task_type`, `tracker_url`, `info_hash`) and SHALL NOT depend on `_id` parsing/structure (AD-002)

### S2: Upload completes by id and idempotently for the hash (P2)

**Outcome:** the claimed task is completed by the upload that executed it — and so are the
hash's remaining ones; no new ghost tasks.

**Acceptance Criteria**

1. WHEN the worker uploads with `task_id=T` (claimed) and the hash has remaining `scrape_torrent` tasks THEN the API SHALL mark T `completed` (with `updated_at`) and SHALL mark `completed` every other `scrape_torrent` task of the hash — status `pending`, `claimed` (even with an active lease) and `failed` included — responding `201`
   - boundary example: a `claimed` task leased for +5 min → also completed (that is what cures re-claim across cycles)
2. IF the sent `task_id` no longer exists (consolidated by the reconciler mid-scrape) THEN the API SHALL still complete the hash's remaining tasks and respond `201` (idempotent; no 404)
3. WHEN the upload arrives without `task_id` (legacy worker) THEN the API SHALL complete every `scrape_torrent` task of the hash and respond `201`
4. WHEN the upload arrives and the hash has **no registered** `scrape_torrent` task THEN the API SHALL create exactly **one** `completed` `scrape_torrent` task (randomized id; AD-002) and respond `201`
5. WHEN the upload marks the in-flight task `completed` THEN `find_claimable()` SHALL NOT return that `task_id` again (a `completed` status is not claimable) — end of the loop
6. IF the worker reports a failure via `POST /worker/tasks/{task_id}/fail` THEN the task SHALL become `failed` with `error_message` (current fail path preserved)
7. WHEN the upload succeeds THEN the response SHALL be `201 ActionSuccessResponse(status="success", info_hash=...)` exactly as today

### S3: Reconciler dedup beyond the window (P3)

**Outcome:** consecutive reconciler runs neither create nor multiply tasks; production's
duplicates converge through the AD-004 rules.

**Acceptance Criteria**

1. WHEN reconcile runs and the complete listing shows > 1 `scrape_torrent` task with one or more `completed` THEN the reconciler SHALL delete the non-`completed` ones and keep the `completed` task (AD-004 r1) — production case: 4 `claimed` + 1 `completed` ends with 1 document
2. WHEN reconcile runs and the complete listing shows > 1 `scrape_torrent` task and none `completed` THEN the reconciler SHALL delete the older ones and keep the newest by `created_at` (tiebreak by `_id`) (AD-004 r2)
3. WHEN exactly 1 `scrape_torrent` task exists as `claimed` with an expired lease (or `failed` past cooldown) THEN the reconciler SHALL keep the current behaviour of delete + recreate `pending` with a randomized id (AD-004, logic preserved)
4. WHEN a `tracker_url` has > 1 `scrape_stats` tasks in the complete listing THEN the reconciler SHALL keep the most recent by `created_at` and delete the others (today: only acts within the 25)
5. WHEN a tracker document exists and no `scrape_stats` task with the same `tracker_url` is in the complete listing THEN the reconciler SHALL create exactly **1** `pending` task (randomized id), and SHALL NOT create another on following reconciliations without tracker changes (field-based idempotency)
6. WHEN reconcile runs twice in a row for the same hash with no new input THEN the second pass SHALL report `created=0` and `deleted=0` in the `Reconciliation finished` log (converged state)
7. IF the reconciler evaluates `scrape_stats` tasks THEN the match SHALL check the `tracker_url` field task by task over the complete listing, never by `_id` suffix/position (AD-002)

## Out of scope

| Excluded | Why |
| --- | --- |
| One-off cleanup script/CLI for production documents (investigation rec 5) | Excluded by the user; self-heal happens through the normal flow (S2 + S3) |
| New alerting/observability (rec 6; `reconciliation_queue_size` already exists in rc9) | Excluded by the user |
| Deterministic ids for tasks/trackers (investigation rec 3) | Replaced by the user: ids stay randomized, identity by fields (AD-002) |
| Claim protocol change (`TaskClaimResponse`), cooldowns and prioritisation | Out of the problem; `find_claimable` (view) already pays without a limit |
| Claim slowness (11.09 s) and burst profile of the queue drain | Separate follow-up (investigation open question) |
| Version bump / merge to `main` | `main` stays without the investigation document (Q5 decision); release later via the `version-bump` skill |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| A1: complete-listing mechanism | `_all_docs` prefix scan (`startkey="task-<hash>-"`, `endkey="task-<hash>."`, `include_docs=True`), also on the trackers database | The source delegates ("chose one" among bookmark / prefix / loop) — `_all_docs` prefix chosen: pagination by `_id` in natural order, covers legacy and new ids, no dependency on the Mango index/`ddoc` | y - delegated by the source (rec 1: "escolher uma") |
| A2: reconciler consolidates before evaluating expiry | Order: consolidate first (AD-004 r1/r2 over the complete listing), then apply expire→delete→recreate on the survivor | Makes both of the user's rules compose without conflict; if the survivor is expired it is recreated as `pending` | n |
| A3: no change to `TaskItem` (embedded in `TorrentMetadata`) and `count_by_type_and_status` | Untouched | `TaskItem` has no id and no consumer in the touched paths; the metric uses a view (no limit) | n |
| A4: no change to the `/fail` endpoint | Preserve | Fail path already works and was exercised in production (40 `failed` documents) | n |

**Open questions:** none — all answered in conversation (Q1→a, Q2→a, Q3→fields/randomized ids,
Q4→b, Q5→raw doc; recorded as AD-002, AD-003, AD-004).

## Differences from the source

| Source shows | Product shows | Confirmed |
| --- | --- | --- |
| Rec 3: "IDs determinísticos ... `task-<hash>-<tipo>` e `task-<hash>-<tipo>-<hash estável do tracker_url>` (sha256 truncado)" (deterministic ids with a stable sha256 tracker hash) | Ids stay randomized by the current generator; identity/matching by fields; complete (paginated) listings for tasks **and** trackers | y - AD-002 (user's Q3 answer) |
| Rec 1: "tornar o fallback explícito/logado" (make the fallback explicit/logged) | Full-scan fallback **removed**: pagination is the sole listing mechanism (a full scan would mask truncated windows) | y - AD-002 (user's Q3: "listamos todas as tarefas ... paginar para recuperar todas") |
| Rec 2: "o upload deve marcar `completed` **via `task_id`**" (upload completes via `task_id`) | `task_id` completes the referenced task **and** the hash's remaining `scrape_torrent` tasks (needed to cure stuck ones on the first execution) | y - AD-003 (user's Q2(a) answer) |
| Rec 4: "prune das duplicatas existentes em produção" (prune production duplicates) | Consolidation by the reconciler in production (r1: keep completed; r2: keep newest; expire→delete→recreate preserved), **without** a one-off script (rec 5 out of scope) | y - AD-004 (user's Q4(b) answer) |

## Sources

- `docs/investigations/scrape-torrent-task-loop.md` (branch
  `investigate/scrape-torrent-task-loop`; raw:
  `https://raw.githubusercontent.com/dougppaz/torrent-stats/investigate/scrape-torrent-task-loop/docs/investigations/scrape-torrent-task-loop.md`)
  - **binding** - establishes the problem (limit-25 + `scrape_stats` window), the forensic
    evidence and recommendations 1-4; the user instructed fetching the doc from the GitHub raw
    and keeping it out of `main`
- User answers (turn 3): Q1→a, Q2→a, Q3→"os ids do torrent stats devem ser indiferentes, ja que
  utilizamos os campos para fazer as operacoes... listamos todas as tarefas (paginar para
  recuperar todas)... conferindo o tracker url... o id sera randomizado" (verbatim — ids stay
  indifferent/randomized; all listings paginate to full recovery; matching checks the
  `tracker_url` field), Q4→b (reconciler consolidation), Q5→doc via raw / no merge to main -
  **binding** - recorded in `.specs/STATE.md` as AD-002, AD-003, AD-004
