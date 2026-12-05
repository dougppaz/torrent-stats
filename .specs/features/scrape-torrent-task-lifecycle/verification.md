# scrape-torrent-task-lifecycle verification

**Verdict**: PASS
**Proofs**: `proofs.md` at e1d97c4
**Verifier**: self-verified (degraded - no sub-agent in this harness)

## Checks

| Check | Test | Holds |
| --- | --- | --- |
| C1 | `tests/test_task_reconciler.py::test_reconcile_creates_missing_tasks` | yes - asserts the saved `scrape_torrent` task exists with `status="pending"` and its own id, plus no deletion; a run that saved another status or skipped the save fails |
| C2 | `tests/test_task_reconciler.py::test_reconcile_deletes_and_recreates_failed_scrape_torrent_after_cooldown`, `::test_reconcile_keeps_failed_scrape_torrent_within_cooldown`, `::test_reconcile_keeps_failed_scrape_torrent_without_attempt_timestamp`, `::test_reconcile_deletes_every_expired_failed_scrape_torrent` | yes - the expired case asserts the old id is deleted, a different id is saved as `pending` with `error_message` cleared; the cooldown-1 case asserts no save and no delete, so an in-place reset (the old defect) fails both halves |
| C3 | `tests/test_task_reconciler.py::test_reconcile_deletes_and_recreates_claimed_scrape_torrent_after_lease_expiry`, `::test_reconcile_keeps_claimed_scrape_torrent_within_lease`, `::test_reconcile_deletes_claimed_scrape_torrent_past_claimed_at_lease`, `::test_reconcile_keeps_claimed_scrape_torrent_without_lease_timestamps` | yes - both lease branches (`lease_expires_at`, then `claimed_at` elapsed) are asserted for delete-and-recreate, and the in-lease case asserts no save and no delete |
| C4 | `tests/test_task_reconciler.py::test_reconcile_preserves_completed_scrape_torrent`, `::test_reconcile_preserves_completed_scrape_torrent_beside_stats` | yes - asserts both `save` and `delete` are never called, so a recreate or a cleanup of a completed task fails the check |
| C5 | `tests/test_api_worker.py::test_upload_torrent_marks_scrape_task_completed` | yes - posts the `.torrent` to `/worker/torrents` and asserts both existing `scrape_torrent` tasks read `completed` with `updated_at` set and that `delete` was never called |
| C6 | `tests/test_api_worker.py::test_worker_claim_task_does_not_delete_duplicates` | yes - claims over a repo holding a completed and a stats duplicate, asserts exactly one status update, `delete` never called, and the pending task ends `claimed` |
| C7 | `tests/test_cli.py::test_cli_tasks_clear`, `::test_cli_tasks_clear_empty`, `::test_cli_tasks_clear_with_log_level` | yes - runs the CLI `tasks clear` and asserts the reported deletion counts, so the command survives the cleanup removal |

## Findings

| Finding | Evidence | Fix | Closed |
| --- | --- | --- | --- |
| C2's criterion fixes two outcomes (expired `failed` → delete and recreate; 1800s ago → nothing) but its proof selected only the positive test, leaving the no-deletion half unproven | `tasks.md` C2 `Proof` filter `-k test_reconcile_deletes_and_recreates_failed_scrape_torrent_after_cooldown` | widened to `-k failed_scrape_torrent`, which selects all four tests, both sides included | e1d97c4 |
| C3's proof likewise selected only the expired-lease test, leaving "lease expires in 60s → no deletion and no new task" without a proof | `tasks.md` C3 `Proof` filter `-k test_reconcile_deletes_and_recreates_claimed_scrape_torrent_after_lease_expiry` | widened to `-k claimed_scrape_torrent`, which selects all four tests | e1d97c4 |

## Own examples (run at HEAD, not committed)

- Exactly at the failure cooldown (`last_attempt_at = now - 3600s`) → deleted and recreated, so the `>=` bound holds.
- One second before the cooldown → nothing deleted, nothing saved.
- `lease_expires_at == now` → deleted and recreated, so `now >= lease_expires_at` holds.
- Two tracker documents and no tasks → one `scrape_torrent` plus two `scrape_stats` tasks.
- `completed` task beside an expired `failed` task → nothing deleted, nothing created (completed wins; the plan's Assumptions make completed terminal).

## Spec-precision gaps (not findings - no criterion covers them)

- A `pending` task plus an expired `failed` task yields two `pending` `scrape_torrent` tasks for one
  `info_hash`: AC 2 deletes only the expired task and adds one pending, as the Assumptions row states.
  Bounded (no third task is created on the next cycle, and upload marks every scrape task completed).
- `POST /worker/torrents` with no `scrape_torrent` task still stores one reading `completed`; AC 5 and
  `## Problem` ("only marks existing tasks as completed") do not settle that case, so it is unchanged.
