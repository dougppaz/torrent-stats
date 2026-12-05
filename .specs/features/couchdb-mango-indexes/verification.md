# Couchdb Mango indexes verification

**Verdict**: PASS
**Proofs**: `proofs.md` at 7c56652
**Verifier**: independent sub-agent (author != verifier)

## Checks

| Check | Test | Holds |
| --- | --- | --- |
| C1 | `tests/test_db_indexes.py` `test_tracker_stats_repository_ensures_selected_indexes` | yes - exact `call_args_list`: both definitions, their ddoc, name and fields; dropping either call or shifting a field fails it |
| C2 | `tests/test_db_indexes.py` `test_task_repository_ensures_selected_indexes` | yes - exact `call_args_list` for `index_tasks/by_info_hash` |
| C3 | `tests/test_db_indexes.py` `test_worker_key_repository_ensures_selected_indexes` | yes - exact `call_args_list` for `index_worker_keys/by_key_hash` |
| C4 | `tests/test_db_indexes.py` `test_ensure_json_index_skips_when_already_listed` (+ `test_ensure_json_index_recreates_when_definition_differs`, `test_ensure_json_index_recreates_when_ddoc_differs`) | yes after the fix - skip asserts no POST and no DELETE; wrong fields under the same ddoc are deleted and recreated with the requested fields; a same-named index under another ddoc also recreates (probed at `7c56652`) |
| C5 | `tests/test_db_indexes.py` `test_ensure_json_index_swallows_failure` | yes after the fix - both failure points assert their message and `record.levelno == logging.DEBUG` |
| C6 | `scripts/check_indexes.py` | yes - one entry per ddoc+name and no `warning` field; the no-warning assertion also holds the field lists, because a same-named index on any other field set makes `_find` answer the warning (probed) |

## Findings

> Verifier round 2 (gate re-run by the builder): findings below closed at `7c56652`.

| Finding | Evidence | Fix | Closed |
| --- | --- | --- | --- |
| C4's skip treats any index under the expected ddoc and name as its own: a bank whose `by_info_hash` sits on another field list is skipped, so AC1-AC3's index is never created, and the early return logs nothing | `torrent_stats/db/client.py:68-70`; live probe in a scratch database - `_design/index_tasks/by_info_hash` created on `["other"]`, then `TaskRepository(client=CouchDBClient(db_name=...))`: listing unchanged, and `_find` on `{"info_hash": "x"}` still answers `"No matching index found, create an index to optimize query time."` | compare the listed `entry["def"]["fields"]` (and `type == "json"`) with `fields`; on a mismatch delete the index (`del db.index()[ddoc, name]`) and recreate, logging a warning, since a POST to the same ddoc+name with other fields is rejected by CouchDB; add the mismatch case to C4's test | `7c56652` - `_fields_match` + heal-on-mismatch; C4 gains `test_ensure_json_index_recreates_when_definition_differs`; live heal probe: wrong-definition index recreated to `["info_hash"]`, `_find` clean |
| C5's test passes when the swallow logs at ERROR, so the check's "logs at debug" is not held | throwaway copy of the tree with `logger.debug` replaced by `logger.error` in the `except` body: `tests/test_db_indexes.py` 7 passed; the test only asserts the message text under `caplog.at_level(logging.DEBUG)` | assert `record.levelno == logging.DEBUG` on the swallow record | `7c56652` - C5 asserts `record.levelno == logging.DEBUG` |
| The plan's Assumptions row still claims the composite covers the prefix selector, and its Landing note names a delete path CouchDB refuses, so the next reader is told the single-field index is redundant and how to remove it wrongly | `plan.md` Assumptions row "(composite on trackers covers `find_by_info_hash` via prefix) ... Confirmed? y" against the mid-build Landing row; live: with only the composite present, `_find` on `{"info_hash": ...}` answers the missing-index warning, and `DELETE /torrent_trackers_stats/_design/index_trackers/json/by_info_hash` answers `{"error":"not_found","reason":"Document is missing attachment"}` while `DELETE /torrent_trackers_stats/_index/_design/index_trackers/json/by_info_hash` removes it | point the Assumptions rationale at the single-field index (or mark the row superseded by the Landing row) and correct the delete path to `DELETE <db>/_index/_design/<ddoc>/json/<name>` | `7c56652` - Assumptions rationale now cites the mid-build Landing row (planner evidence); Landing note rewritten to `DELETE /<db>/_index/<ddoc>/json/<name>` |

### Probed, no finding

- Index heal, live: dropped `torrent_trackers_stats/_design/index_trackers/json/by_info_hash`, `_find` on `{"info_hash": ...}` warned as the plan's mid-build row says; instantiating `TrackerStatsRepository` recreated the index on `["info_hash"]` and the warning stopped. The live banks end with the four indexes and no `_find` warning.
- Concurrency, the Swept row's claim: 8 concurrent initializings against an emptied `_design/index_trackers`, and 3 rounds of 6 against a scratch tasks database - losing POSTs answer `(500, error_saving_ddoc)`, the swallow hides them, and every round ends with exactly one index per ddoc+name and a clean `_find`. Convergence holds: the first writer to save a ddoc succeeds, so some attempt always lands.
- An identical ddoc+name POST answers `200 {"result": "exists"}`, so the name-keyed listing dict collapsing a same-named index held under another ddoc costs one redundant POST per init, never churn or an error.
- Selector shapes: the only `find_by_selector` call sites are `{"key_hash"}`, `{"info_hash"}` (tasks and trackers) and `{"info_hash", "tracker_url"}`, all four indexes covered; the two `$exists` count fallbacks are the known out-of-plan ones.
