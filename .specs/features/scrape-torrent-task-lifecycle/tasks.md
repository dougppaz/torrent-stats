# Scrape Torrent Task Lifecycle Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, the walk, check_proofs, the Verifier and the screens sub-agent).

**If the skill cannot be activated, STOP and tell the user - do not proceed without it.**

---

**Design**: none - implementation reuses existing services and controllers without architectural changes
**Status**: Approved
**Approved**: 2026-12-05 - user: "aprovado, mas vou fazer a implementacao em outra sessao."
**Build**: `poetry run ruff check torrent_stats/ tests/ && poetry run ruff format --check torrent_stats/ tests/ && poetry run mypy torrent_stats/ && poetry run pytest --cov-fail-under=90`

---

## Test Coverage Matrix

> Generated from codebase, project guidelines, and spec - confirm before Execute. Guidelines found: `AGENTS.md` (minimum 90% test coverage required).

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command |
| ---------- | ------------------ | -------------------- | ---------------- | ----------- |
| Controllers (`torrent_stats/controllers/claim_task.py`, `upload_torrent.py`) | unit | All claim and upload branches; >=90% coverage | `tests/test_api_worker.py` | `poetry run pytest tests/test_api_worker.py` |
| Services (`torrent_stats/services/task_reconciler.py`) | unit | 1:1 AC mapping for lifecycle states; >=90% coverage | `tests/test_task_reconciler.py` | `poetry run pytest tests/test_task_reconciler.py` |
| CLI (`torrent_stats/interfaces/cli.py`) | unit | Retention of tasks clear command; >=90% coverage | `tests/test_cli.py` | `poetry run pytest tests/test_cli.py` |

## Gate Check Commands

> Generated from codebase - confirm before Execute.

| Gate Level | When to Use | Command |
| ---------- | ----------- | ------- |
| Quick | After tasks with unit tests only | `poetry run pytest tests/test_task_reconciler.py tests/test_api_worker.py` |
| Full | After tasks with multi-layer integration | `poetry run pytest` |
| Build | After phase completion or config/entity-only tasks | `poetry run ruff check torrent_stats/ tests/ && poetry run ruff format --check torrent_stats/ tests/ && poetry run mypy torrent_stats/ && poetry run pytest --cov-fail-under=90` |

---

## Execution Plan

Phases are ordered and run sequentially - each phase completes before the next begins, and tasks within a phase execute in order.

### Phase 1: Controller Task Cleanup Removal

Remove task cleanup routines from claim and upload flows.

```
T1 -> T2
```

### Phase 2: Reconciliation Task Lifecycle

Implement expired task deletion and recreation during reconciliation.

```
T2 -> T3
```

---

## Task Breakdown

### T1: Remove duplicate task cleanup from `TaskClaimController`

**What**: Remove `cleanup_duplicate_tasks` method and its invocation from `TaskClaimController` so task claiming does not delete existing task documents.
**Where**: `torrent_stats/controllers/claim_task.py`
**Depends on**: none
**Reuses**: `TaskClaimController` existing claim candidate logic
**Requirement**: S1 (AC 6)

**Done when**:

- [x] `cleanup_duplicate_tasks` method and its invocation are removed from `TaskClaimController`
- [x] `claim_task()` claims task without calling `self.task_repo.delete`
- [x] Unit tests pass in `tests/test_api_worker.py`
- [x] Gate check passes: `poetry run pytest tests/test_api_worker.py`

**Tests**: unit
**Gate**: quick
**Status**: done

---

### T2: Ensure `TorrentUploadController` marks scrape tasks completed without cleanup

**What**: Update `TorrentUploadController.upload_torrent()` to mark existing `scrape_torrent` tasks as `completed` with updated timestamp without any task deletion.
**Where**: `torrent_stats/controllers/upload_torrent.py`
**Depends on**: T1
**Reuses**: `TorrentUploadController` existing metadata and upload logic
**Requirement**: S1 (AC 5)

**Done when**:

- [x] `upload_torrent()` updates matching `scrape_torrent` tasks to `status="completed"`
- [x] No task deletion or cleanup routines are triggered during upload
- [x] Unit tests pass in `tests/test_api_worker.py`
- [x] Gate check passes: `poetry run pytest tests/test_api_worker.py`

**Tests**: unit
**Gate**: quick
**Status**: done

---

### T3: Implement scrape torrent task deletion and recreation in `TaskReconcilerService`

**What**: Update `TaskReconcilerService.reconcile()` to delete expired `failed` or expired `claimed` tasks and create a new `pending` task, create `pending` when absent, and preserve `completed` tasks.
**Where**: `torrent_stats/services/task_reconciler.py`
**Depends on**: T2
**Reuses**: `TaskReconcilerService` existing repository dependencies and worker cooldown settings
**Requirement**: S1 (AC 1, AC 2, AC 3, AC 4)

**Done when**:

- [x] If no `scrape_torrent` task exists, creates a new `TaskDocument(info_hash=info_hash, task_type="scrape_torrent", status="pending")`
- [x] If a `completed` `scrape_torrent` task exists, does nothing
- [x] If an expired `failed` task exists (`elapsed >= worker_scrape_torrent_failure_cooldown_seconds`), deletes the old task and saves a new `pending` task
- [x] If an expired `claimed` task exists (`now >= lease_expires_at` or `elapsed >= worker_task_lease_seconds`), deletes the old task and saves a new `pending` task
- [x] If a task is `claimed` within lease, `scraping`, `pending`, or `failed` within cooldown, does nothing
- [x] Unit tests pass in `tests/test_task_reconciler.py`
- [x] Gate check passes: `poetry run pytest tests/test_task_reconciler.py`

**Tests**: unit
**Gate**: quick
**Status**: done

---

## Checks

**C1** - WHEN no scrape_torrent task exists THEN reconcile SHALL create a new pending task (S1, AC 1)
Proof: `poetry run pytest tests/test_task_reconciler.py -k test_reconcile_creates_missing_tasks --no-cov`

**C2** - WHEN failed scrape_torrent task cooldown expired THEN reconcile SHALL delete old task and create new pending task (S1, AC 2)
Proof: `poetry run pytest tests/test_task_reconciler.py -k test_reconcile_deletes_and_recreates_failed_scrape_torrent_after_cooldown --no-cov`

**C3** - WHEN claimed scrape_torrent task lease expired THEN reconcile SHALL delete old task and create new pending task (S1, AC 3)
Proof: `poetry run pytest tests/test_task_reconciler.py -k test_reconcile_deletes_and_recreates_claimed_scrape_torrent_after_lease_expiry --no-cov`

**C4** - WHEN completed scrape_torrent task exists THEN reconcile SHALL neither recreate nor delete it (S1, AC 4)
Proof: `poetry run pytest tests/test_task_reconciler.py -k test_reconcile_preserves_completed_scrape_torrent --no-cov`

**C5** - WHEN worker uploads torrent THEN system SHALL mark scrape task completed without deleting tasks (S1, AC 5)
Proof: `poetry run pytest tests/test_api_worker.py -k test_upload_torrent_marks_scrape_task_completed --no-cov`

**C6** - WHEN worker claims task THEN system SHALL not execute duplicate task cleanup or deletion (S1, AC 6)
Proof: `poetry run pytest tests/test_api_worker.py -k test_worker_claim_task_does_not_delete_duplicates --no-cov`

**C7** - WHEN CLI tasks clear runs THEN system SHALL retain task queue deletion functionality (S1, AC 7)
Proof: `poetry run pytest tests/test_cli.py -k test_cli_tasks_clear --no-cov`

---

## Handoff

The feature's live state, written as it happens - a compaction gives no warning.

**Settled mid-build:** none
**Dispatched:** none
**Walked:** none - no screen in this feature (no criterion cites a capture)
**Notes:** the tests that asserted the old in-place reset (`test_reconcile_resets_failed_scrape_torrent_after_cooldown`,
`test_reconcile_resets_latest_failed_scrape_torrent`) were replaced by spec-derived delete/recreate tests under S1 AC 2,
which the approved plan names as the defect being fixed.
