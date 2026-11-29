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

## 4. Production Evidence Gathering via Docker (Pure Docker Commands)

To inspect production state without `docker-compose`, operators can use standard `docker` commands:

1. **Find CouchDB container ID or name**:
   ```bash
   docker ps
   ```
2. **Inspect task documents for the affected info_hash in CouchDB (`torrent_stats_tasks`)**:
   ```bash
   docker exec -it <couchdb_container_id_or_name> curl -s http://admin:password@localhost:5984/torrent_stats_tasks/_all_docs?include_docs=true
   ```
   *(Replace `admin:password` with actual credentials if needed, or query without auth if not required)*
3. **Query tasks by info_hash using Mango query inside container**:
   ```bash
   docker exec -it <couchdb_container_id_or_name> curl -s -X POST http://localhost:5984/torrent_stats_tasks/_find -H "Content-Type: application/json" -d '{"selector": {"info_hash": "0d323a3e19362269f3c759400a224ba94b68de8c"}}'
   ```
