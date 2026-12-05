# torrent-tasks-endpoint verification

**Verdict**: PASS
**Proofs**: `proofs.md` at a40d348
**Verifier**: independent sub-agent (author != verifier)

## Checks

| Check | Test | Holds |
| --- | --- | --- |
| C1 | `tests/test_api_torrents.py` `test_get_torrent_detail_has_no_tasks_field` | yes - the task repository is stubbed to return one task and the body is asserted to carry no `tasks` key, so a re-added schema field (`[]` default) or a re-populated field fails |
| C2 | `tests/test_api_torrents.py` `test_get_torrent_tasks_lists_all_tasks` | yes - two documents with distinct `_id`/`task_type` come back in repository order, `find_by_info_hash` is asserted call-once with the hash, and each field is asserted on one of the two entries; the `updated_at` precedence this test only touches through `last_attempt_at` is now pinned separately by C7 |
| C3 | `tests/test_api_torrents.py` `test_get_torrent_tasks_returns_empty_list_when_none` | yes - `response.json() == []`, not a truthiness or length check |
| C4 | `tests/test_api_torrents.py` `test_get_torrent_tasks_invalid_info_hash_returns_422` | yes - `/torrents/short/tasks` cannot match `/{hash}` (path params stop at the slash), so the 422 can only come from the new route's validation |
| C5 | `tests/test_api_torrents.py` `test_get_torrent_invalid_info_hash` | yes - real dependencies are left in place, so dropping validation yields a repository error (500) instead of 422 |
| C6 | `tests/test_api_torrents.py` `test_get_torrent_detail_does_not_query_task_repository` | yes - `mock_task_repo.mock_calls == []` records every call on the injected task repository and on any child of it, so a read, a write or a delete anywhere on the object fails the test; re-adding `self.task_repository.find_by_info_hash(hash)` to `get_torrent` turned it red with `Left contains one more item: call.find_by_info_hash('abcdef...')` |
| C7 | `tests/test_api_torrents.py` `test_get_torrent_tasks_updated_at_precedence` | yes - four documents pin every branch at the API layer: with all three timestamps set the row carries `updated_at` (`2026-11-07T03:00:00Z`), with `tracker_updated_at` + `last_attempt_at` it carries `02:00:00Z`, with `last_attempt_at` alone `01:00:00Z`, with none JSON `null`. Reordering the chain to tracker-first, dropping the `updated_at` branch, dropping the `tracker_updated_at` branch, dropping the `last_attempt_at` branch, and falling back to `created_at` instead of `null` each turned it red |

## Findings

| Finding | Evidence | Fix | Closed |
| --- | --- | --- | --- |
| `updated_at` precedence moved into `get_torrent_tasks` with no test: `updated_at or tracker_updated_at or last_attempt_at` is only exercised on its last branch, so inverting or dropping the first two branches keeps every proof green | `torrent_stats/controllers/torrents.py:101`; C2's fixture sets only `last_attempt_at` (`tests/test_api_torrents.py:237`). A probe at HEAD with `updated_at`, `tracker_updated_at` and `last_attempt_at` all set returned `2026-11-07T03:00:00Z`, `2026-11-07T02:00:00Z` and `null` - correct, but nothing asserts it | appended C7 with `test_get_torrent_tasks_updated_at_precedence`, asserting all three branches plus the `null` case; verified red when the order is inverted | a40d348 - C7 |
| C6's claim ("the metadata path stays one repository read") is broader than its assertion and untrue of the code: the test only asserts the task repository is untouched, while `get_torrent` still reads the torrent repository and the tracker repository once or twice | `torrent_stats/controllers/torrents.py:45-56`; `tests/test_api_torrents.py:93` asserts only `mock_task_repo.find_by_info_hash.assert_not_called()` | reworded C6 to "does not touch the task repository at all" and strengthened the assertion to `mock_task_repo.mock_calls == []` | a40d348 - C6 |
