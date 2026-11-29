# Investigation: Worker Task Claim Timeout (`context deadline exceeded`)

## 1. Description & Context

Production logs from the Go worker report intermittent or recurring task claim failures:
```
Nov 29 20:52:12 ap403-ada torrent-stats-worker[2004940]: 2026/11/29 20:52:12 Error claiming task: Post "https://torrent-stats.dgls.me/worker/tasks/claim": context deadline exceeded (Client.Timeout exceeded while awaiting headers)
```

Remote workers communicate with the API endpoint `POST /worker/tasks/claim` using an HTTP client with a hardcoded timeout of **10 seconds** (`worker/client.go`):
```go
func NewClient(apiURL, workerKey string) *Client {
	return &Client{
		APIURL:     apiURL,
		WorkerKey:  workerKey,
		HTTPClient: &http.Client{Timeout: 10 * time.Second},
	}
}
```

When the API takes longer than 10 seconds to respond to `POST /worker/tasks/claim`, the worker aborts the request, logging `context deadline exceeded`.

## 2. Case Data & Evidence

1. **Endpoint Execution Flow (`POST /worker/tasks/claim`)**:
   - `TaskClaimController.claim_task()` (`torrent_stats/controllers/claim_task.py`) executes:
     1. `self.task_repo.find_claimable()` (`torrent_stats/db/repository.py`)
     2. Iterates over claimable tasks, evaluating failure cooldowns and tracker stats cooldowns.
     3. Prioritizes tasks using Redis hit counts (`self.hit_counter.get_hits(x.info_hash)`).
     4. Selects the top task candidate.
     5. Calls `self.cleanup_duplicate_tasks(task.info_hash)`, which queries `find_by_info_hash(info_hash)` and deletes redundant duplicate tasks.
     6. Updates task status to `claimed` in CouchDB.

2. **Identified Bottlenecks & Failure Modes**:
   - **CouchDB View Indexing and Blocking (`tasks/claimable`)**:
     `find_claimable()` queries CouchDB design view `tasks/claimable`:
     ```python
     res_pending = db.view("tasks/claimable", startkey=["pending", ""], endkey=["pending", {}], include_docs=True)
     ```
     By default, CouchDB views block and update indexes before returning results if documents were modified. If view compaction or heavy write concurrency occurs, view indexing can take several seconds or block.
   - **Full Table Scan Fallback Anti-Pattern (`O(N)`)**:
     In `TaskRepository.find_claimable()` (and `find_by_info_hash()`), exception handlers fall back to fetching all document IDs and performing individual `db.get(doc_id)` calls for every single document in the database:
     ```python
     db = self.client.get_db()
     all_docs = [db.get(doc_id) for doc_id in db if not doc_id.startswith("_")]
     ```
     As the database grows with thousands of torrents, tasks, and tracker stats, iterating over all doc IDs and issuing hundreds/thousands of individual HTTP requests to CouchDB takes tens of seconds, vastly exceeding the worker's 10-second timeout.
   - **Strict Worker Timeout**:
     The Go worker HTTP client timeout is hardcoded to 10 seconds, leaving little margin for transient database latency or index updates.

## 3. Root Cause Analysis

The root cause of `context deadline exceeded (Client.Timeout exceeded while awaiting headers)` is **CouchDB view query latency / blocking** (or fallback to full table scan `[db.get(doc_id) for doc_id in db]`), which causes `POST /worker/tasks/claim` to take longer than 10 seconds to complete, triggering the Go worker HTTP client timeout.

## 4. Recommendations & Correction Plan

1. **Optimize CouchDB View Queries (`stale="ok"` / `"update_after"`)**:
   Pass `stale="ok"` or `stale="update_after"` to CouchDB view queries in `TaskRepository.find_claimable()` so that queries never block waiting for real-time view re-indexing:
   ```python
   res_pending = db.view("tasks/claimable", startkey=["pending", ""], endkey=["pending", {}], include_docs=True, stale="update_after")
   ```
2. **Remove or Safe-Guard Full Table Scan Fallbacks**:
   Replace full table scan fallbacks (`[db.get(doc_id) for doc_id in db]`) with robust Mango selector queries or return empty lists / log errors instead of querying every document in the database.
3. **Make Worker HTTP Timeout Configurable**:
   Add a timeout configuration option (e.g., `--http-timeout` or `TORRENT_STATS_HTTP_TIMEOUT`, defaulting to 30s) in the Go worker `config.go` and `client.go`.
