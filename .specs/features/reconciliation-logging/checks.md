# Reconciliation Logging checks

Build: `poetry run ruff check torrent_stats/`; `poetry run ruff format --check torrent_stats/`; `poetry run mypy torrent_stats/`
Run tests: `poetry run pytest -v`
Plan: `.specs/features/reconciliation-logging/plan.md`

## Checks

8 checks in 2 slices · 0 one-way doors · 0 open

### S1 - One INFO line closes every reconciled info hash

**C1** - A finished pass emits exactly one INFO record on `torrent_stats.worker` carrying `info_hash=`, `created=`, `deleted=` and `kept=` (AC 1)
Proof: run tests | tests/test_task_reconciler.py::test_reconcile_logs_summary_info_with_counters PASSED

**C2** - The INFO counters report what the pass did: a fresh hash with one tracker reads `created=2 deleted=0 kept=0`, a fresh hash with no trackers reads `created=1 deleted=0 kept=0`, a completed scrape_torrent plus completed scrape_stats reads `created=0 deleted=0 kept=2` (AC 2)
Proof: run tests | tests/test_task_reconciler.py::test_reconcile_logs_created_count_for_fresh_hash_with_tracker PASSED
Proof: run tests | tests/test_task_reconciler.py::test_reconcile_logs_created_count_without_trackers PASSED
Proof: run tests | tests/test_task_reconciler.py::test_reconcile_logs_kept_count_for_completed_tasks PASSED

**C3** - A missing torrent document still closes the pass with one INFO reading `outcome=skipped created=0 deleted=0 kept=0`, and no task is written (AC 3)
Proof: run tests | tests/test_task_reconciler.py::test_reconcile_logs_skipped_outcome_when_torrent_missing PASSED

**C4** - Two calls for the same hash emit two INFO records, and the second reads `created=0 deleted=0` (AC 4)
Proof: run tests | tests/test_task_reconciler.py::test_reconcile_logs_one_info_record_per_call PASSED

**C5** - A pass that raises from the repository emits no INFO record and propagates the exception (Assumption: failure path)
Proof: run tests | tests/test_task_reconciler.py::test_reconcile_emits_no_summary_when_repository_raises PASSED
Proof: run tests | tests/test_task_reconciler.py::test_reconcile_emits_no_summary_when_save_raises_mid_pass PASSED

### S2 - Every create and delete decision is visible at DEBUG

**C6** - Creating a task emits one DEBUG naming `task_type`, `info_hash`, `tracker_url` when the task has one, and `reason=missing`, for both `scrape_torrent` and `scrape_stats` (AC 5)
Proof: run tests | tests/test_task_reconciler.py::test_reconcile_logs_missing_task_creation_at_debug PASSED

**C7** - Re-creating an expired task emits one DEBUG with `reason=expired`, and deleting a task emits one DEBUG naming its `id`, `task_type` and `reason=expired` or `reason=duplicate` (AC 5, AC 6)
Proof: run tests | tests/test_task_reconciler.py::test_reconcile_logs_expired_task_creation_at_debug PASSED
Proof: run tests | tests/test_task_reconciler.py::test_reconcile_logs_expired_stats_creation_at_debug PASSED
Proof: run tests | tests/test_task_reconciler.py::test_reconcile_logs_expired_deletion_at_debug PASSED
Proof: run tests | tests/test_task_reconciler.py::test_reconcile_logs_duplicate_deletion_at_debug PASSED

**C8** - A pass that repairs nothing emits only the start DEBUG and the closing INFO, with no create or delete DEBUG record (AC 7)
Proof: run tests | tests/test_task_reconciler.py::test_reconcile_logs_nothing_but_start_and_summary_when_untouched PASSED

## Coverage

| Set (size) | Member -> proof | Unproven |
| --- | --- | --- |
| closing INFO outcome (3) | processed C1 · skipped C3 · repeat call C4 | - |
| C2 counter example (3) | fresh hash + 1 tracker C2 · fresh hash, 0 trackers C2 · completed torrent + completed stats C2 | - |
| create reason (2) | `missing` C6 · `expired` C7 | - |
| delete reason (2) | `expired` C7 · `duplicate` C7 | - |
| created task_type (2) | `scrape_torrent` C6 · `scrape_stats` C6 | - |
| expired recreate task_type (2) | `scrape_torrent` C7 · `scrape_stats` C7 | - |
| plan Surface routes (0) | none - `None` in plan: no route added or changed | - |

## Swept

- validation: n/a - values are read from repository documents, no user input reaches a log line
- failure modes: C5
- idempotency: C4
- authorization: n/a - `TaskReconcilerService.reconcile` is in-process, called only by `reconcile_loop`
- concurrency: existing - `reconcile_loop` is a single asyncio task consuming one hash at a time
- data lifecycle: C3
- dependency failure: C5
- state transitions: n/a - the service deletes and recreates task documents, it never transitions one
- observability: C1, C6, C7, C8

## Handoff

- **Settled mid-build:** none
- **Dispatched:** Verifier self-verified (degraded - no sub-agent) at `65a0f8a`, returned with 3 findings
- **Boundary:** C1-C5 closed at `b0db890`; C6-C8 closed at `aeb0cbc`; findings closed at `5724a35`, `65a0f8a`
- **Abandoned:** none
- **Walked:** n/a - no screen
