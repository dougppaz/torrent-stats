# Investigation: Worker Claiming Duplicate Tasks Multiple Times (`info_hash` task proliferation)

## 1. Description & Context

Production logs show instances where a worker successfully completes a `scrape_torrent` task for a specific `info_hash` (`0d323a3e19362269f3c759400a224ba94b68de8c`), only for another (or duplicate) task with a different `task_id` for the exact same `info_hash` to be claimed and processed shortly after:

```
Nov 29 22:37:47 ap403-ada torrent-stats-worker[2009253]: 2026/11/29 22:37:47 Claimed task task-0d323a3e19362269f3c759400a224ba94b68de8c-scrape_torrent-bf7bcdd5 (type: scrape_torrent, hash: 0d323a3e19362269f3c759400a224ba94b68de8c)
Nov 29 22:37:47 ap403-ada torrent-stats-worker[2009253]: 2026/11/29 22:37:47 [INFO] Executing scrape_torrent for task_id=task-0d323a3e19362269f3c759400a224ba94b68de8c-scrape_torrent-bf7bcdd5...
Nov 29 22:37:53 ap403-ada torrent-stats-worker[2009253]: 2026/11/29 22:37:53 [INFO] Successfully scraped and uploaded torrent info_hash=0d323a3e19362269f3c759400a224ba94b68de8c...
Nov 29 22:38:17 ap403-ada torrent-stats-worker[2009253]: 2026/11/29 22:38:17 Claimed task task-0d323a3e19362269f3c759400a224ba94b68de8c-scrape_torrent-99c98deb (type: scrape_torrent, hash: 0d323a3e19362269f3c759400a224ba94b68de8c)
Nov 29 22:38:17 ap403-ada torrent-stats-worker[2009253]: 2026/11/29 22:38:17 [INFO] Executing scrape_torrent for task_id=task-0d323a3e19362269f3c759400a224ba94b68de8c-scrape_torrent-99c98deb...
Nov 29 22:38:20 ap403-ada torrent-stats-worker[2009253]: 2026/11/29 22:38:20 [INFO] Successfully scraped and uploaded torrent info_hash=0d323a3e19362269f3c759400a224ba94b68de8c...
```

## 2. Case Data & Evidence

- **Info Hash**: `0d323a3e19362269f3c759400a224ba94b68de8c`
- **Task 1 ID**: `task-0d323a3e19362269f3c759400a224ba94b68de8c-scrape_torrent-bf7bcdd5` (Claimed at 22:37:47, completed successfully)
- **Task 2 ID**: `task-0d323a3e19362269f3c759400a224ba94b68de8c-scrape_torrent-99c98deb` (Claimed at 22:38:17, completed successfully)

Notice that two distinct task document IDs (`bf7bcdd5` and `99c98deb`) existed in the database for the same `info_hash` and task type (`scrape_torrent`).

## 3. Root Cause Analysis Hypothesis

1. **Duplicate Task Creation**:
   When clients query `GET /torrents/{hash}` or when torrents are inspected/created, new `TaskDocument` instances are generated. Because task IDs include a random hex suffix (`uuid4().hex[:8]`), multiple pending task documents can be created for the same `info_hash` and `task_type` if concurrency or race conditions occur (or if previous tasks were in certain states that allowed task recreation).
2. **Partial Task Completion Handling**:
   When a worker finishes uploading a torrent via `POST /worker/torrents`, `TorrentUploadController.upload_torrent()` (`torrent_stats/controllers/upload_torrent.py`) updates task completion:
   ```python
   tasks = self.task_repo.find_by_info_hash(info_hash)
   scrape_task = next((t for t in tasks if t.task_type == "scrape_torrent"), None)
   if scrape_task:
       scrape_task.status = "completed"
       self.task_repo.save(scrape_task)
   ```
   `next(...)` only marks the *first* matching task as `completed`, leaving any other duplicate `scrape_torrent` tasks (such as `99c98deb`) still in `pending` status.
3. **Repeated Claiming**:
   When the worker polls for tasks again (`POST /worker/tasks/claim`), `TaskRepository.find_claimable()` returns the remaining pending duplicate task (`99c98deb`), causing the worker to re-scrape and re-upload the same torrent unnecessarily.

## 4. Evaluation of the System's Task Deduplication Mechanism

- **Reactive Design**: The current task deduplication mechanism (`TaskClaimController.cleanup_duplicate_tasks(info_hash)`) is strictly **reactive**. It only triggers when a worker calls `POST /worker/tasks/claim` and selects a top task candidate. It does not prevent duplicate task creation at the API request or insertion layer.
- **Scope Limitations**: `cleanup_duplicate_tasks` groups by `(task_type, tracker_url)` and deletes older non-active tasks. However, it relies on `find_by_info_hash(info_hash)` and individual delete operations, which can be vulnerable to race conditions under concurrent API requests (`GET /torrents/{hash}`).
- **Completion Blind Spot**: When task completion is reported via `POST /worker/torrents` or `POST /worker/torrents/{hash}/stats`, controllers use `next(...)` to locate a single matching task rather than marking **all** duplicate pending/active tasks for that `info_hash` and `task_type` as completed or cleaning them up simultaneously.
- **Lack of Document-Level Uniqueness**: Task document IDs include random UUID fragments (`uuid4().hex[:8]`), allowing multiple task documents for the same `info_hash` and `task_type` to coexist in CouchDB without database-level unique key constraints.

## 5. Production Evidence Gathering via Docker (Auxiliary Script)

To assist operators in inspecting production state without `docker-compose`, an auxiliary helper script has been provided at **`scripts/investigate_tasks.sh`**. 

Operators can run it on the production server:
```bash
./scripts/investigate_tasks.sh [info_hash]
```
