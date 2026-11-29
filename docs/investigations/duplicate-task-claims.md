# Investigation: Worker Claiming Duplicate Tasks Multiple Times (`info_hash` task proliferation)

## 1. Description & Context

Production logs show instances where a worker successfully completes a `scrape_torrent` task for a specific `info_hash` (`0d323a3e19362269f3c759400a224ba94b68de8c`), only for another (or duplicate) task with a different `task_id` for the exact same `info_hash` to be claimed and processed shortly after (e.g. task `e161f59e` at 22:56:23).

## 2. Case Data & Evidence

- **Info Hash**: `0d323a3e19362269f3c759400a224ba94b68de8c`
- **Task IDs observed**: `bf7bcdd5`, `99c98deb`, and now `e161f59e`.
- **Behavior**: Even after successfully completing a scrape and upload, subsequent calls to `GET /torrents/{hash}` trigger the recreation of a brand new `scrape_torrent` task.

## 3. Root Cause Analysis: The Task Re-Creation Loop

1. **Task Completion**: A worker successfully scrapes and uploads the torrent (`POST /worker/torrents`), marking the task status as `"completed"`.
2. **Task Deletion / Cleanup**: `TaskClaimController.cleanup_duplicate_tasks()` or other maintenance routines delete old or redundant task documents (including `"completed"` ones if multiple tasks exist).
3. **Flawed Re-Creation Guard (`TorrentController.get_torrent`)**:
   In `torrent_stats/controllers/torrents.py`:
   ```python
   latest_scrape_torrent = next(
       (t for t in existing_tasks if t.task_type == "scrape_torrent"), None
   )
   should_create_torrent = False
   if not latest_scrape_torrent or (...):
       should_create_torrent = True
   ```
   If the completed task document was deleted or cleaned up, `latest_scrape_torrent` evaluates to `None`.
4. **Infinite Re-Scrape Loop**: Because `latest_scrape_torrent` is `None`, the API concludes that no scrape has ever been attempted for this torrent, and **re-creates a new `pending` task (`scrape_torrent`)**. The worker then claims and re-scrapes the already completed torrent indefinitely.

## 4. Evaluation of the System's Task Deduplication Mechanism

- **Reactive Design**: Task deduplication only runs during task claiming, not during task creation or torrent retrieval.
- **Missing Historical Memory**: Relying solely on the presence of a task document in `existing_tasks` to prevent task re-creation causes infinite re-scraping whenever completed task documents are cleaned up or deleted. A permanent record (or state flag on `TorrentMetadata`, such as `scraped: bool` or `scrape_completed_at`) is needed to prevent re-creating tasks for successfully processed torrents.

## 5. Production Evidence Gathering via Docker (Auxiliary Script)

To assist operators in inspecting production state without `docker-compose`, an auxiliary helper script has been provided at **`scripts/investigate_tasks.sh`**.
