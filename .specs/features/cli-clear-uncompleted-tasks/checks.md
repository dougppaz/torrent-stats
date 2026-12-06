# cli-clear-uncompleted-tasks checks

Build: `poetry run ruff check torrent_stats/`; `poetry run ruff format --check torrent_stats/`; `poetry run mypy torrent_stats/`
Run unit: `poetry run pytest tests/test_cli.py -v --override-ini="addopts=" --no-cov`
Plan: none - small ticket (2 files, no one-way door)

## Intent

The operator cannot purge the reconciliation queue without destroying proof of what already
worked: `torrent_stats tasks clear` deletes **every** task document, including the `completed`
ones that took real work to produce (and that an operator may want to keep as history). Today,
an operator who wants to clean only the stuck/duplicated non-completed tasks has to hand-edit
documents in the database.

What is different when this ships: `torrent_stats tasks clear --not-completed` deletes only
task documents whose `status` is not `"completed"`, keeps every completed one and reports how
many were kept; the flagless form stays unchanged (deletes everything).

3 checks in 1 slice · 0 one-way doors · 0 open, of which 0 block

## Checks

### S1 - `tasks clear --not-completed` deletes only non-completed tasks (P1)

**Acceptance Criteria**

1. WHEN `torrent_stats tasks clear --not-completed` runs over a mix of statuses THEN the CLI SHALL delete every task whose `status` is not `"completed"` and SHALL keep every `completed` document, exiting 0 and reporting both counts (`Total N task(s) deleted.` and the kept count)
2. WHEN `torrent_stats tasks clear` runs without the flag THEN the CLI SHALL delete every task document exactly as before, exiting 0 with `Total N task(s) deleted.` and printing no kept count
3. IF no task matches (all completed under the flag, or the database is empty) THEN the CLI SHALL exit 0 with `Total 0 task(s) deleted.` and delete nothing

**C1** - Flag deletes only non-completed tasks and reports kept count (AC 1)
Proof: run unit | test_cli_tasks_clear_not_completed_keeps_completed PASSED

**C2** - Flagless form deletes everything, unchanged (AC 2; existing guard)
Proof: run unit | test_cli_tasks_clear PASSED

**C3** - No match under the flag → nothing deleted, exit 0 (AC 3)
Proof: run unit | test_cli_tasks_clear_not_completed_all_completed_keeps_all PASSED

## Coverage

| Set (size) | Member -> proof | Unproven |
| --- | --- | --- |
| `tasks clear` invocation forms (3) | flag C1 · no flag C2 · no match C3 | - |
| task statuses seen by the filter (4) | `completed` C1/C3 (kept) · `pending` C1 (deleted) · `claimed` C1 (deleted) · `failed` C1 (deleted) | - |

## Swept

- validation: n/a - no input beyond the boolean flag
- failure modes: n/a - same document loop as the existing command (existing - unchanged code path)
- idempotency: C3 (re-running with only completed left deletes nothing)
- authorization: n/a - CLI is operator-local
- concurrency: n/a - operator-driven, no server-side lock change
- data lifecycle: C1 (deletion scope narrowed, completed preserved)
- dependency failure: existing - CouchDB errors surface as today (no new swallowing)
- state transitions: n/a - tasks are deleted, not transitioned
- observability: C1 (kept count logged); existing per-100 delete debug logging unchanged

## Handoff

- **Settled mid-build:** none
- **Dispatched:** none yet
- **Boundary:** pending
- **Abandoned:** none
- **Walked:** none - CLI output only; the proof asserts the printed counts
