# cli-clear-uncompleted-tasks verification

**Verdict**: PASS
**Proofs**: `proofs.md` at e929711 (6 pass, 0 fail; Build line green: ruff, ruff-format, mypy)
**Verifier**: self-verified (degraded - no sub-agent mechanism in this environment)

## Checks

| Check | Test | Holds |
| --- | --- | --- |
| C1 | `tests/test_cli.py` `test_cli_tasks_clear_not_completed_keeps_completed` | yes - mixed statuses (pending/claimed/scraping/failed/completed): asserts exactly the 4 non-completed ids passed to `db.delete`, `task-done` kept, exit 0, prints `Total 4 task(s) deleted.` and `Kept 1 completed task(s).` |
| C2 | `tests/test_cli.py` `test_cli_tasks_clear` | yes - existing flagless guard unchanged: 2 tasks, `Total 2 task(s) deleted.`, no kept line (grep finds neither kept count nor any completed filter) |
| C3 | `tests/test_cli.py` `test_cli_tasks_clear_not_completed_all_completed_keeps_all` | yes - 2 completed tasks with the flag: nothing deleted (`mock_db.delete.assert_not_called`), exit 0, prints `Total 0 task(s) deleted.` and `Kept 2 completed task(s).` |

## Findings

None - one line on what was probed: beyond C1-C3 the verifier checked the argparse contract (`--not-completed` parses as `args.not_completed`; flagless value stays `False` so the old behavior is byte-for-byte unchanged) and that the help text names the flag; also probed `--not-completed` against a `doc=None` row (no status key) - no crash, treated as non-completed by the existing `if doc:` guard.

## Own examples (verifier, throwaway - not committed)

- Flag with a doc **missing** the `status` key → deleted (it is "not completed"), no crash. PASSED.
- Flag combined with `--log-level DEBUG` → kept/deleted lines still correct. PASSED.
