# LESSONS - auto-maintained by scripts/lessons.py

> Machine-owned. Do NOT hand-edit. Changes are overwritten on the next `lessons.py` write.
> Canonical state lives in `.specs/lessons.json`. Edit lessons only via the script.
> promote_threshold=2 distinct features · window_days=45 · quarantine_threshold=2

## Confirmed (load these at Plan/Checks)

Corroborated across multiple features. Safe to apply as guidance.

_none_

## Candidates (under observation - do NOT load as guidance yet)

Seen once or not yet corroborated. Tracked, not trusted.

### L-001 - Point a check's proof filter at both halves of its criterion, not just the positive test
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `checks` · harmful: 0
- features: scrape-torrent-task-lifecycle
- evidence: tasks.md C2, C3 (checks)
- last seen: 2026-12-05T12:54:11Z

### L-002 - Select proofs with -k on the shared subject phrase so newly added negative tests are covered too
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `checks` · harmful: 0
- features: scrape-torrent-task-lifecycle
- evidence: tasks.md C2, C3 (checks)
- last seen: 2026-12-05T12:54:11Z

### L-003 - An idempotent ensure that decides from name plus ddoc must also compare the stored definition (fields and type) before adopting it; on drift delete and recreate under a warning
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `db` · harmful: 0
- features: couchdb-mango-indexes
- evidence: C4 findings table in .specs/features/couchdb-mango-indexes/verification.md (db)
- last seen: 2026-12-05T16:24:32Z

### L-004 - A test asserting a swallowed failure is logged must pin the log level that the criterion names, not only the message text
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `checks` · harmful: 0
- features: couchdb-mango-indexes
- evidence: C5 findings table in .specs/features/couchdb-mango-indexes/verification.md (checks)
- last seen: 2026-12-05T16:24:32Z

### L-005 - Write CouchDB API paths from a live probe, not from memory; the Mango index delete path is /db/_index/ddoc/json/name, which memory names wrongly
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `specs` · harmful: 0
- features: couchdb-mango-indexes
- evidence: plan.md Landing note in .specs/features/couchdb-mango-indexes (specs)
- last seen: 2026-12-05T16:24:32Z

### L-006 - Assert every key=value field a log criterion names, not a subset of them
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `logging` · harmful: 0
- features: reconciliation-logging
- evidence: verification.md C7 (logging)
- last seen: 2026-12-05T17:50:44Z

### L-007 - Prove each branch that carries a different field, not only the branch beside it
- signal: `ac_gap` · recurrence: 1 feature(s) · scope: `logging` · harmful: 0
- features: reconciliation-logging
- evidence: verification.md C7, Coverage expired recreate task_type (logging)
- last seen: 2026-12-05T17:50:44Z

### L-008 - Prove a failure path where state is already half-written, not only before any work
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `logging` · harmful: 0
- features: reconciliation-logging
- evidence: verification.md C5 (logging)
- last seen: 2026-12-05T17:50:44Z

### L-009 - Raise the failure where the code calls the repository, not where the client is constructed
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `metrics` · harmful: 0
- features: reconciliation-queue-metric
- evidence: verification.md C4 (metrics)
- last seen: 2026-12-05T17:54:04Z

### L-010 - Map every literal a Landing row fixes to a check, or the contract ships unproven
- signal: `ac_gap` · recurrence: 1 feature(s) · scope: `metrics` · harmful: 0
- features: reconciliation-queue-metric
- evidence: verification.md C6, Landing help text (metrics)
- last seen: 2026-12-05T17:54:04Z

## Quarantined (failed when applied - ignore)

A confirmed lesson that recurred alongside failure. Kept for the maintainer to review.

_none_

### L-011 - A guarantee that a state can never be reached again needs the enforcing mechanism in the test, not only the indirect structural argument (ranges/queries) - assert the rejected value when it leaks through.
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `backend/tests` · harmful: 0
- features: fix-task-claim-loop
- evidence: C11 (backend/tests)
- last seen: 2026-12-06T19:41:10Z

### L-012 - CouchDB Mango _find has a server-side default limit of 25 and couchdb-python find() drops the bookmark - any equality lookup that can exceed 25 rows must page (e.g. _all_docs prefix scan) or add an explicit limit
- signal: `spec_deviation` · recurrence: 1 feature(s) · scope: `backend/db` · harmful: 0
- features: fix-task-claim-loop
- evidence: SPEC_DEVIATION (backend/db)
- last seen: 2026-12-06T19:41:10Z
