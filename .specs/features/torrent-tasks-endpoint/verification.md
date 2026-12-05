# torrent-tasks-endpoint verification

**Verdict**: FAIL
**Proofs**: `proofs.md` at de1854e
**Verifier**: independent sub-agent (author != verifier)

## Checks

| Check | Test | Holds |
| --- | --- | --- |
| C1 | `tests/test_api_torrents.py` `test_get_torrent_detail_has_no_tasks_field` | yes - the task repository is stubbed to return one task and the body is asserted to carry no `tasks` key, so a re-added schema field (`[]` default) or a re-populated field fails |
| C2 | `tests/test_api_torrents.py` `test_get_torrent_tasks_lists_all_tasks` | yes - two documents with distinct `_id`/`task_type` come back in repository order, `find_by_info_hash` is asserted call-once with the hash, and each field is asserted on one of the two entries; the `updated_at` precedence is only exercised on `last_attempt_at` (F1) |
| C3 | `tests/test_api_torrents.py` `test_get_torrent_tasks_returns_empty_list_when_none` | yes - `response.json() == []`, not a truthiness or length check |
| C4 | `tests/test_api_torrents.py` `test_get_torrent_tasks_invalid_info_hash_returns_422` | yes - `/torrents/short/tasks` cannot match `/{hash}` (path params stop at the slash), so the 422 can only come from the new route's validation |
| C5 | `tests/test_api_torrents.py` `test_get_torrent_invalid_info_hash` | yes - real dependencies are left in place, so dropping validation yields a repository error (500) instead of 422 |
| C6 | `tests/test_api_torrents.py` `test_get_torrent_detail_does_not_query_task_repository` | yes - `find_by_info_hash.assert_not_called()` on the injected task repository is exactly the landing door; the check's "one repository read" claim is broader than that and false (F2) |

## Findings

| Finding | Evidence | Fix | Closed |
| --- | --- | --- | --- |
| `updated_at` precedence moved into `get_torrent_tasks` with no test: `updated_at or tracker_updated_at or last_attempt_at` is only exercised on its last branch, so inverting or dropping the first two branches keeps every proof green | `torrent_stats/controllers/torrents.py:101`; C2's fixture sets only `last_attempt_at` (`tests/test_api_torrents.py:237`). A probe at HEAD with `updated_at`, `tracker_updated_at` and `last_attempt_at` all set returned `2026-11-07T03:00:00Z`, `2026-11-07T02:00:00Z` and `null` - correct, but nothing asserts it | in C2's test, add `updated_at` to one document and `tracker_updated_at` to another and assert the three chosen values, pinning the order | |
| C6's claim ("the metadata path stays one repository read") is broader than its assertion and untrue of the code: the test only asserts the task repository is untouched, while `get_torrent` still reads the torrent repository and the tracker repository once or twice | `torrent_stats/controllers/torrents.py:45-56`; `tests/test_api_torrents.py:93` asserts only `mock_task_repo.find_by_info_hash.assert_not_called()` | reword C6 to "`GET /torrents/{hash}` does not touch the task repository" (and assert `mock_task_repo.mock_calls == []` if the wording is to keep the door) | |
