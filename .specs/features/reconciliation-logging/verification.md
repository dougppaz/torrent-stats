# Reconciliation Logging verification

**Verdict**: PASS
**Proofs**: `proofs.md` at `65a0f8a`
**Verifier**: self-verified (degraded - no sub-agent)

## Checks

| Check | Test | Holds |
| --- | --- | --- |
| C1 | `test_task_reconciler.py::test_reconcile_logs_summary_info_with_counters` | yes - asserts one INFO record carrying all four `key=value` fields |
| C2 | `test_task_reconciler.py::test_reconcile_logs_created_count_for_fresh_hash_with_tracker` | yes - asserts `created=2 deleted=0 kept=0` |
| C2 | `test_task_reconciler.py::test_reconcile_logs_created_count_without_trackers` | yes - asserts `created=1 deleted=0 kept=0` |
| C2 | `test_task_reconciler.py::test_reconcile_logs_kept_count_for_completed_tasks` | yes - asserts `created=0 deleted=0 kept=2` |
| C3 | `test_task_reconciler.py::test_reconcile_logs_skipped_outcome_when_torrent_missing` | yes - asserts `outcome=skipped created=0 deleted=0 kept=0` and no save |
| C4 | `test_task_reconciler.py::test_reconcile_logs_one_info_record_per_call` | yes - stateful repository, second record reads `created=0 deleted=0 kept=2` |
| C5 | `test_task_reconciler.py::test_reconcile_emits_no_summary_when_repository_raises` | yes - read raises before any work, no INFO, exception propagates |
| C5 | `test_task_reconciler.py::test_reconcile_emits_no_summary_when_save_raises_mid_pass` | yes - write raises mid-pass, no INFO, exception propagates |
| C6 | `test_task_reconciler.py::test_reconcile_logs_missing_task_creation_at_debug` | yes - both task types, `reason=missing`, `tracker_url` only on the stats task |
| C7 | `test_task_reconciler.py::test_reconcile_logs_expired_task_creation_at_debug` | yes - `task_type`, `info_hash`, `reason=expired` |
| C7 | `test_task_reconciler.py::test_reconcile_logs_expired_stats_creation_at_debug` | yes - stats re-creation carries `tracker_url` and `reason=expired` |
| C7 | `test_task_reconciler.py::test_reconcile_logs_expired_deletion_at_debug` | yes - deleted `id`, `task_type`, `reason=expired` |
| C7 | `test_task_reconciler.py::test_reconcile_logs_duplicate_deletion_at_debug` | yes - deleted older `id`, `task_type`, `reason=duplicate` |
| C8 | `test_task_reconciler.py::test_reconcile_logs_nothing_but_start_and_summary_when_untouched` | yes - DEBUG records equal exactly the start line |

## Findings

| Finding | Evidence | Fix | Closed |
| --- | --- | --- | --- |
| C7's expired-creation test asserts `task_type` and `reason` but not `info_hash`, which the criterion names | `test_reconcile_logs_expired_task_creation_at_debug` | assert `info_hash=<hash>` on the created record | `5724a35` |
| C7 proved expired re-creation only for `scrape_torrent`, while the `scrape_stats` re-creation is a second branch carrying `tracker_url` | C7, Coverage `expired recreate task_type (2)` | new `test_reconcile_logs_expired_stats_creation_at_debug`, mapped in Coverage | `5724a35` |
| C5 proved only a read failure before any work; a write failing mid-pass is the case where a partial pass could wrongly close with INFO | `test_reconcile_emits_no_summary_when_repository_raises` | new `test_reconcile_emits_no_summary_when_save_raises_mid_pass` | `65a0f8a` |

Probes run outside the suite, all at `HEAD`: a second tracker with no stats task (`created=1 deleted=0 kept=2`, task saved for the missing tracker only), a missing torrent with tracker documents (`outcome=skipped`, no save), three duplicate stats tasks plus a completed torrent (`created=0 deleted=2 kept=2`).
